"""Convert the finished, top-down CRT texture straight to limited-range BT.709.

The shader sees the same 510 x 384 game picture at the same scale as F2.
Add the two black columns of the 512 x 384 video *after* filtering. Read
four adjacent bytes per RGBA texel, already laid out for the encoder pipe.
"""

from pop2.game_ui import VISIBLE_SIZE
from pop2.render_opening import VIEWPORT_HEIGHT, VIEWPORT_WIDTH


def video_size(visible):
    scale = visible[1] // VIEWPORT_HEIGHT
    if scale not in (2, 4, 6) or visible != tuple(v * scale for v in VISIBLE_SIZE):
        raise ValueError('Expected integer video scale')
    return VIEWPORT_WIDTH * scale, VIEWPORT_HEIGHT * scale


def byte_count(size, packing):
    width, height = video_size(size)
    if packing not in ('I420', 'I444'):
        raise ValueError('Unknown video planes')
    return 3 * width * height // (2 if packing == 'I420' else 1)


def packed_size(size, packing):
    # Keep the readback within the video dimensions, even with a 4096
    # texture limit. Stacking the planes vertically would need 6912 rows
    # at 6x. A row of RGBA texels holds four rows of full-width samples.
    width, _ = video_size(size)
    return width, byte_count(size, packing) // (4 * width)


PACK = """
#version 330
uniform sampler2D picture;
uniform bool full_colour;
uniform int border;
out vec4 bytes;

ivec3 rgb(ivec2 p) {
    // Recover the exact display bytes before averaging. A normalised
    // texture sample may have less precision than a shader float.
    return ivec3(round(255. * texelFetch(picture,p,0).rgb));
}

ivec3 pair(int x, int y) {
    return rgb(ivec2(x,y)) + rgb(ivec2(x,y+1));
}

ivec3 sample_rgb(ivec2 p, bool half_size, int width) {
    if (p.x < 0 || p.x >= width) return ivec3(0);
    if (!half_size) return rgb(p);
    // Chroma only. A 2-column box cancels alternating phosphors but
    // aliases RGB triads into a colour cast. Convolving boxes of widths
    // 2 and 3 removes both periods, centred over each 2x2 video sample.
    ivec3 central = pair(p.x,p.y) + pair(p.x+1,p.y);
    ivec3 outer = pair(max(0,p.x-1),p.y) + pair(min(width-1,p.x+2),p.y);
    return central*2 + outer;
}

int encode(ivec3 c, bool chroma, bool red, bool half_size) {
    // Exact BT.709 coefficients in ten-thousandths. Round once, after
    // combining the samples. All divisions have positive numerators.
    int y = 2126*c.r + 7152*c.g + 722*c.b;
    if (!chroma) return 16 + (219*y + 1275000)/2550000;
    int difference = (red ? c.r : c.b)*10000 - y;
    int divisor = 2*(10000 - (red ? 2126 : 722))*255;
    // I420 has total weight 12. Reduce the common factor 16 from
    // numerator and denominator before multiplying to stay within int32.
    if (half_size) divisor = (divisor*12)/16;
    int delta = difference * (half_size ? 14 : 224);
    return (128*divisor + delta + divisor/2)/divisor;
}

void main() {
    ivec2 size = textureSize(picture,0);
    int width = size.x + 2*border;
    ivec2 at = ivec2(gl_FragCoord.xy);
    int offset = 4*(at.y*width + at.x);
    int plane = width*size.y;
    bool chroma = offset >= plane;
    bool half_size = chroma && !full_colour;
    bool red = false;
    if (chroma) {
        offset -= plane;
        if (half_size) {
            width /= 2;
            plane /= 4;
        }
        red = offset >= plane;
        if (red) offset -= plane;
    }
    int x = offset % width, y = offset / width;
    for (int i=0; i<4; i++) {
        ivec2 p = ivec2(x+i,y) * (half_size ? 2 : 1) - ivec2(border,0);
        bytes[i] = float(encode(sample_rgb(p,half_size,size.x),chroma,red,half_size))/255.;
    }
}
"""


class VideoPlanes:
    """One encoder, one size and one GL context for the life of a clip."""

    def __init__(self, packing):
        self.packing = packing
        self.target = None

    def read(self, ctx, source, destination=None):
        if self.target is None:
            from pop2.display_gl import VERTEX

            size = packed_size(source.size, self.packing)
            program = ctx.program(vertex_shader=VERTEX, fragment_shader=PACK)
            program['picture'] = 0
            program['border'] = (size[0] - source.width) // 2
            program['full_colour'] = self.packing == 'I444'
            self.pass_ = ctx.vertex_array(program, [])
            self.target = ctx.framebuffer(ctx.texture(size, 4))
        ctx.clear_samplers(0, 1)
        source.use(0)
        self.target.use()
        self.pass_.render(vertices=3)
        if destination is None:
            return self.target.read(components=4, alignment=4)
        self.target.read_into(destination, components=4, alignment=4)
