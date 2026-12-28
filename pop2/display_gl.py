"""Offscreen OpenGL 3.3 implementation of display_filters.

The first texture row is the game's top row. Only a Windows DIB is inverted.
The source-sized passes keep scatter independent of the window resolution.
"""

import moderngl as gl
from PIL import Image

from pop2 import display_crt


VERTEX = """
#version 330
void main() {
    vec2 p = vec2((gl_VertexID << 1) & 2, gl_VertexID & 2);
    gl_Position = vec4(p * 2.0 - 1.0, 0.0, 1.0);
}
"""

COMMON = """
#version 330
uniform sampler2D picture;
out vec4 color;
vec3 read_at(ivec2 p) {
    return texelFetch(picture, clamp(p, ivec2(0), textureSize(picture, 0)-1), 0).rgb;
}
"""

SCATTER = COMMON + """
uniform int stride;
uniform bool first;
void main() {
    vec3 sum = vec3(0);
    for (int j=-1; j<=1; ++j) {
        for (int i=-1; i<=1; ++i) {
            vec3 c = read_at(ivec2(gl_FragCoord.xy) + stride * ivec2(i,j));
            if (first) {
                c = pow(c, vec3(1.85));
                c *= max(0.0, (max(max(c.r,c.g),c.b) - 0.32) / 0.68);
            }
            sum += c * float((2-abs(i)) * (2-abs(j)));
        }
    }
    color = vec4(sum / 16.0, 1.0);
}
"""

SHARP = COMMON + """
uniform vec2 pixel;
uniform int dib_height;

vec3 sample_picture(vec2 screen) {
    vec2 z = screen * pixel - 0.5;
    ivec2 p = ivec2(floor(z));
    vec2 t = clamp(0.5 + (fract(z)-0.5)/pixel, 0.0, 1.0);
    vec3 a = mix(read_at(p), read_at(p+ivec2(1,0)), t.x);
    vec3 b = mix(read_at(p+ivec2(0,1)), read_at(p+ivec2(1,1)), t.x);
    return mix(a,b,t.y);
}

void main() {
    vec2 screen = gl_FragCoord.xy;
    if (dib_height > 0) screen.y = float(dib_height) - screen.y;
    vec3 rgb = sample_picture(screen);
    color = vec4(dib_height > 0 ? rgb.bgr : rgb, 1.0);
}
"""


MEASURED_SCREEN = COMMON + """
uniform sampler2D pattern;
uniform ivec2 origin;
void main() {
    ivec2 pixel = ivec2(gl_FragCoord.xy);
    vec4 src = texelFetch(picture, pixel, 0);
    ivec2 extent = textureSize(pattern, 0);
    ivec2 at = pixel + origin;
    at.x = at.x % extent.x;
    at.y = clamp(at.y, 0, extent.y - 1);
    vec3 gain = texelFetch(pattern, at, 0).rgb;
    color = vec4(src.rgb * mix(vec3(1), gain, src.a), 1);
}
"""


class FilterContext:
    def __init__(self, size):
        self.ctx = gl.create_standalone_context(require=330)
        try:
            with self.ctx:
                self.source = self.ctx.texture(size, 4)
                self.output = self.rows = None
                self.sharp = self._pass(SHARP)
                self.blur = self._pass(SCATTER)
                self.light = self._pass(COMMON + display_crt.LIGHT)
                self.horizontal = self._pass(COMMON + display_crt.HORIZONTAL)
                self.vertical = self._pass(COMMON + display_crt.VERTICAL)
                self.page = self._pass(COMMON + display_crt.INTERFACE)
                self.measured = None
                self.buffers = [self.ctx.framebuffer(self.ctx.texture(size, 4, dtype='f2'))
                                for _ in range(3)]
        except Exception:
            self.close()
            raise

    def _pass(self, fragment):
        program = self.ctx.program(vertex_shader=VERTEX, fragment_shader=fragment)
        program['picture'] = 0
        return self.ctx.vertex_array(program, [])

    def _target(self, target, size, dtype):
        if target is not None:
            if target.size == size:
                return target
            target.color_attachments[0].release()
            target.release()
        return self.ctx.framebuffer(self.ctx.texture(size, 4, dtype=dtype))

    @staticmethod
    def _draw(vao, source, target, **settings):
        for name, value in settings.items():
            vao.program[name] = value
        source.use(0)
        target.use()
        vao.render(vertices=3)

    def _crt(self, size, scatter, arcade, dib_height):
        width, height = self.source.size
        self.rows = self._target(self.rows, (size[0], height), 'f2')
        scratch, near, far = self.buffers
        picture = self.source
        for i, (stride, buffer) in enumerate(((1, scratch), (1, near), (2, scratch), (4, far))):
            self._draw(self.blur, picture, buffer, first=i == 0, stride=stride)
            picture = buffer.color_attachments[0]
        near.color_attachments[0].use(1)
        far.color_attachments[0].use(2)
        self._draw(self.light, self.source, scratch, near_light=1, far_light=2,
                   scatter=scatter, arcade=arcade)
        self._draw(self.horizontal, scratch.color_attachments[0], self.rows,
                   step_size=width / size[0], arcade=arcade)
        # Fade in the output grille between 1.3x and 2.9x magnification.
        u = min(1.0, max(0.0, (size[0] / width - 1.3) / (2.9 - 1.3)))
        self._draw(self.vertical, self.rows.color_attachments[0], self.output,
                   step_size=height / size[1], arcade=arcade, resolution=u*u*(3.0 - 2.0*u),
                   dib_height=dib_height)

    def render(self, source, size, scatter, arcade, *, dib=False, video=None):
        with self.ctx:
            self.output = self._target(self.output, size, 'f1')
            self.source.write(source.tobytes() if source.mode == 'RGBA' else source.convert('RGBA').tobytes())
            dib_height = size[1] if dib else 0
            if scatter is None:
                self._draw(self.sharp, self.source, self.output,
                           pixel=(source.width/size[0], source.height/size[1]), dib_height=dib_height)
            else:
                self._crt(size, scatter, arcade, dib_height)
            if video is not None:
                return video.read(self.ctx, self.output.color_attachments[0])
            if dib:
                # Read straight into the format of ImageWin.Dib("RGB"), avoiding
                # two full-screen conversions and a second copy on the CPU.
                from pop2.bitmap_presenter import DibFrame
                return DibFrame(size, self.output.read(components=3, alignment=4))
            rgba = self.output.read(components=4, alignment=4)
            return Image.frombuffer('RGBA', size, rgba, 'raw', 'RGBA', 0, 1)

    def interface(self, image, arcade, origin, height, *, pattern=None):
        # A patch can be any size. Leave the game's source, scatter buffers
        # and output intact for the next game frame.
        with self.ctx:
            data = image.tobytes() if image.mode == 'RGBA' else image.convert('RGBA').tobytes()
            source = self.ctx.texture(image.size, 4, data)
            target = self.ctx.framebuffer(self.ctx.texture(image.size, 4))
            gains = None
            try:
                if pattern is None:
                    self._draw(self.page, source, target, origin=origin, step_size=384 / height, arcade=arcade)
                else:
                    if self.measured is None:
                        self.measured = self._pass(MEASURED_SCREEN)
                    # The left padding of a UI PNG has a negative origin.
                    # GLSL does not define integer remainder for that case.
                    origin = origin[0] % pattern.shape[1], origin[1]
                    gains = self.ctx.texture((pattern.shape[1], height), 3, pattern, dtype='f4')
                    gains.use(1)
                    self._draw(self.measured, source, target, origin=origin, pattern=1)
                rgba = target.read(components=4, alignment=4)
                return Image.frombuffer('RGBA', image.size, rgba, 'raw', 'RGBA', 0, 1)
            finally:
                if gains is not None:
                    gains.release()
                target.color_attachments[0].release()
                target.release()
                source.release()

    def close(self):
        self.ctx.release()
