"""Offscreen OpenGL 3.3 implementation of display_filters.

The first texture row is the game's top row. Only a Windows DIB is inverted.
The source-sized passes keep scatter independent of the window resolution.
"""

import moderngl as gl
from PIL import Image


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

LIGHT = COMMON + """
uniform sampler2D local_glow, broad_glow;
uniform float scatter;
void main() {
    ivec2 p = ivec2(gl_FragCoord.xy);
    vec3 c = pow(read_at(p), vec3(1.85));
    vec3 glow = mix(texelFetch(local_glow,p,0).rgb, texelFetch(broad_glow,p,0).rgb, 0.31);
    color = vec4(c + scatter * glow * (1.0-c), 1.0);
}
"""

PHOSPHORS = """
uniform float lines, mask, saturation;
uniform bool arcade;
vec3 phosphors(vec3 c, vec2 screen, float step_y) {
    float luma = dot(c, vec3(0.23,0.69,0.08));
    float intensity = luma*luma;
    float pitch = 3.14159265 * step_y;
    float phase = -lines * sin(pitch)/pitch * cos(screen.y * 2.0*pitch);
    c = mix(vec3(luma),c,saturation) * (1.0 + phase*(1.0-0.66*intensity));
    ivec2 pos = ivec2(screen);
    if (arcade) {
        pos.x += (pos.y/3)%2;
        c *= (pos.y%3 == 2) ? 0.963 : 1.0185;
    }
    vec3 grille = vec3(-0.5);
    grille[pos.x%3] = 1.0;
    return c * (1.0 + grille*mask*(1.0-0.56*intensity));
}
"""

# Text, cards and map details are already drawn at output resolution. Keep
# their pixel centres and apply the tube's screen pattern in page coordinates
# so a patch has exactly the same pixels as part of a complete redraw.
INTERFACE = COMMON + PHOSPHORS + """
uniform vec2 origin;
uniform float step_y;
void main() {
    vec4 c = texelFetch(picture, ivec2(gl_FragCoord.xy), 0);
    vec2 screen = gl_FragCoord.xy + origin;
    // Padded PNG pages and dragged thumbnails can start left of the page.
    screen.x = mod(screen.x, 3.0);
    vec3 lit = phosphors(c.rgb, screen, step_y);
    color = vec4(mix(c.rgb, lit, c.a), 1.0);
}
"""

OUTPUT = COMMON + PHOSPHORS + """
uniform vec2 pixel, sigma;
uniform bool sharp;
uniform int dib_height;

vec4 weights(float pos, float radius, float step_size) {
    vec4 delta = vec4(-1,0,1,2) - pos;
    vec4 g = exp(-0.5 * delta * delta / (radius*radius + step_size*step_size/12.0));
    return g / dot(g,vec4(1));
}

vec3 sample_picture(vec2 screen) {
    vec2 z = screen * pixel - 0.5;
    ivec2 p = ivec2(floor(z));
    if (sharp) {
        vec2 t = clamp(0.5 + (fract(z)-0.5)/pixel, 0.0, 1.0);
        vec3 a = mix(read_at(p), read_at(p+ivec2(1,0)), t.x);
        vec3 b = mix(read_at(p+ivec2(0,1)), read_at(p+ivec2(1,1)), t.x);
        return mix(a,b,t.y);
    }
    vec4 wx = weights(fract(z.x),sigma.x,pixel.x);
    vec4 wy = weights(fract(z.y),sigma.y,pixel.y);
    vec3 c = vec3(0);
    for (int y=0; y<4; ++y)
        for (int x=0; x<4; ++x)
            c += wx[x]*wy[y]*read_at(p + ivec2(x-1,y-1));
    return phosphors(pow(c, vec3(1.0/1.85)), screen, pixel.y);
}

void main() {
    vec2 screen = gl_FragCoord.xy;
    if (dib_height > 0) screen.y = float(dib_height) - screen.y;
    vec3 rgb = sample_picture(screen);
    color = vec4(dib_height > 0 ? rgb.bgr : rgb, 1.0);
}
"""


class FilterContext:
    def __init__(self, size):
        self.ctx = gl.create_standalone_context(require=330)
        try:
            with self.ctx:
                self.source = self.ctx.texture(size, 4)
                self.output = None
                self.passes = []
                for fragment in (SCATTER, LIGHT, OUTPUT, INTERFACE):
                    program = self.ctx.program(vertex_shader=VERTEX, fragment_shader=fragment)
                    program['picture'] = 0
                    self.passes.append(self.ctx.vertex_array(program, []))
                self.buffers = [self.ctx.framebuffer(self.ctx.texture(size, 4, dtype='f2'))
                                for _ in range(3)]
        except Exception:
            self.close()
            raise

    @staticmethod
    def _draw(vao, source, target, **settings):
        for name, value in settings.items():
            vao.program[name] = value
        source.use(0)
        target.use()
        vao.render(vertices=3)

    def render(self, source, size, tube, arcade, *, dib=False):
        with self.ctx:
            if self.output is None or self.output.size != size:
                if self.output is not None:
                    self.output.color_attachments[0].release()
                    self.output.release()
                self.output = self.ctx.framebuffer(self.ctx.texture(size, 4))
            self.source.write(source.tobytes() if source.mode == 'RGBA' else source.convert('RGBA').tobytes())
            picture = self.source
            blur, light, output, _ = self.passes
            sx, sy, lines, mask, scatter, saturation = tube or (0, 0, 0, 0, 0, 1)
            if tube:
                scratch, near, far = self.buffers
                for i, (stride, buffer) in enumerate(((1, scratch), (1, near), (2, scratch), (4, far))):
                    self._draw(blur, picture, buffer, first=i == 0, stride=stride)
                    picture = buffer.color_attachments[0]
                near.color_attachments[0].use(1)
                far.color_attachments[0].use(2)
                self._draw(light, self.source, scratch, local_glow=1, broad_glow=2, scatter=scatter)
                picture = scratch.color_attachments[0]
            self._draw(output, picture, self.output, pixel=(source.width/size[0], source.height/size[1]),
                       sigma=(sx, sy), lines=lines, mask=mask, saturation=saturation,
                       arcade=arcade, sharp=tube is None, dib_height=size[1] if dib else 0)
            if dib:
                # Read straight into the format of ImageWin.Dib("RGB"), avoiding
                # two full-screen conversions and a second copy on the CPU.
                from pop2.bitmap_presenter import DibFrame
                return DibFrame(size, self.output.read(components=3, alignment=4))
            rgba = self.output.read(components=4, alignment=4)
            return Image.frombuffer('RGBA', size, rgba, 'raw', 'RGBA', 0, 1)

    def interface(self, image, tube, arcade, origin, height):
        # A patch can be any size. Leave the game's source, scatter buffers
        # and output intact for the next game frame.
        with self.ctx:
            data = image.tobytes() if image.mode == 'RGBA' else image.convert('RGBA').tobytes()
            source = self.ctx.texture(image.size, 4, data)
            target = self.ctx.framebuffer(self.ctx.texture(image.size, 4))
            try:
                _, _, lines, mask, _, saturation = tube
                self._draw(self.passes[3], source, target, origin=origin, step_y=384 / height,
                           lines=lines, mask=mask, saturation=saturation, arcade=arcade)
                rgba = target.read(components=4, alignment=4)
                return Image.frombuffer('RGBA', image.size, rgba, 'raw', 'RGBA', 0, 1)
            finally:
                target.color_attachments[0].release()
                target.release()
                source.release()

    def close(self):
        self.ctx.release()
