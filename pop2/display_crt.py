"""GLSL fragments for the two PoP2 CRT profiles.

Correct colour and light scatter on the source raster. Expand each native
row once, then apply the vertical beam and the screen pattern in the final
pass. The horizontal pass carries texture detail in alpha. Pages drawn at
output resolution use only the screen pattern and their own coverage.
"""


_PROFILE = """
uniform bool arcade;
const vec3 luma = vec3(.23, .69, .08);
float peak(vec3 c) { return max(max(c.r, c.g), c.b); }
"""


LIGHT = _PROFILE + """
vec3 grade(vec3 v, vec3 a, vec3 b, vec3 c, vec3 d) {
    float y = dot(v,luma);
    float high = peak(v), low = -peak(-v);
    float intensity = mix(y,high,.16);
    float toe = smoothstep(.027,.178,intensity);
    float shade = toe*(1.-smoothstep(.206,arcade ? .554 : .61,intensity));
    float shoulder = smoothstep(arcade ? .407 : .483,.69,intensity)
                   *(1.-smoothstep(.708,.964,intensity));
    float headroom = 1.-smoothstep(.79,1.005,high);
    float gain = 1. - shade*(arcade ? 0.172 : 0.198)
                  + shoulder*headroom*(arcade ? 0.046 : 0.017);
    // Saturation is a rotation away from grey at constant luma.
    // Avoid clipping low channels and keep hues with bright primaries intact.
    float sat = (arcade ? 0.115 : 0.078)*smoothstep(.052,.265,intensity)
                       *(1.-smoothstep(.745,1.01,intensity));
    float room = min(.66*low/max(y-low,.001),max(0.,1.02-high)/max(high-y,.001));
    float boost = min(sat,room);
    // Near the toe, hold onto the faint differences between textured stones.
    float surround = dot(.25*(a+b+c+d),luma);
    float diff = y-surround;
    float window = smoothstep(.02,.085,y)*(1.-smoothstep(.15,.295,y));
    float restore = .26*diff*window*(1.-smoothstep(.032,.114,abs(diff)));
    return (gain+restore/max(y,.035)) * (v + boost*(v-y));
}

vec3 restore_palette(ivec2 p, vec3 src) {
    vec3 a = read_at(p-ivec2(1,0)), b = read_at(p+ivec2(1,0));
    vec3 c = read_at(p-ivec2(0,1)), d = read_at(p+ivec2(0,1));

    // Estimate colour mixing in light space with a square-law approximation
    // of the 1.85 beam. Constant fields have no local correction.
    vec3 surround = .25*(a*a + b*b + c*c + d*d);
    vec3 loss = src - sqrt(mix(src*src,surround,.26));
    float brightness = smoothstep(.35,.76,peak(src));
    float edge = peak(abs(src-.25*(a+b+c+d)));

    // Give repeated features more weight than a single step. Keep strong
    // silhouettes, near-black channels and isolated glints out of overdrive.
    vec3 paired = min(abs(src-a),abs(src-b)) + min(abs(src-c),abs(src-d));
    float texture_gain = mix(arcade ? .55 : .28, .74+.64*brightness,
                             smoothstep(0.0,.115,peak(paired)));
    float gain = texture_gain*(1.0-.81*smoothstep(.055,.34,edge));
    vec3 delta = loss*(arcade ? 1.76 : 1.17)*gain;
    vec3 chroma = src - dot(src,luma);
    delta += chroma*(arcade ? .34 : .24)*brightness*smoothstep(.01,.105,peak(abs(loss)));
    vec3 drive = src + clamp(delta,-.075,.075)*smoothstep(vec3(0),vec3(.15),src);

    // Keep headroom in the floating-point intermediate. Recover bright
    // saturated fields lost at the soft knee without flattening white text.
    float support = 1.0-smoothstep(.05,.34,edge);
    float span = peak(src)+peak(-src);
    float lift = (arcade ? .016 : .011) + .015*(1.0-smoothstep(.05,.3,span))
               + (arcade ? .103 : .087)*smoothstep(.32,.68,span);
    vec3 restored = clamp(drive,0.0,1.0+.04*support)
                  + support*lift*smoothstep(vec3(.86),vec3(1),src);
    // Keep an isolated, high-contrast moving point at its original energy.
    float flank = .5*min(peak(a+b),peak(c+d));
    float isolated = (1.0-smoothstep(.06,.36,flank))*smoothstep(.24,.45,edge);
    vec3 v = mix(restored,src,isolated);

    // Reduce low-contrast isolated flecks without softening larger features.
    vec3 ul = read_at(p+ivec2(-1,-1)), ur = read_at(p+ivec2(1,-1));
    vec3 dl = read_at(p+ivec2(-1,1)), dr = read_at(p+ivec2(1,1));
    vec3 ring = (2.0*(a+b+c+d)+ul+ur+dl+dr)/12.0;
    vec3 residual = src-ring;
    float height = peak(abs(residual));
    // Keep pixels that continue a line, even on a diagonal.
    vec4 axis = vec4(max(peak(abs(src-a)),peak(abs(src-b))),
                   max(peak(abs(src-c)),peak(abs(src-d))),
                   max(peak(abs(src-ul)),peak(abs(src-dr))),
                   max(peak(abs(src-ur)),peak(abs(src-dl))));
    float line = min(min(axis.x,axis.y),min(axis.z,axis.w));
    float span_max = max(max(axis.x,axis.y),max(axis.z,axis.w));
    float gate = smoothstep(.021,.076,height)*(1.-smoothstep(.203,.326,span_max));
    gate *= smoothstep(.22,.78,line/max(height,.001));
    float jump = max(peak(max(abs(a-b),abs(c-d))),peak(max(abs(ul-dr),abs(ur-dl))));
    gate *= 1.-smoothstep(.123,.281,jump);
    v = max(vec3(0.),v-.55*gate*residual);

    // A very bright dominant red is compressed harder than the secondary
    // channels by the CRT shoulder. Use the native hue and smooth support
    // of red-led highlights, before either the beam or the mask is applied.
    float highlight = clamp((src.r-.885)/.115,0.,1.);
    float gold = highlight*(.2+.8*highlight)*smoothstep(.012,.104,src.r-src.g)
              *smoothstep(.012,.158,src.g-src.b)*smoothstep(.46,.79,src.g);
    float amount = support*gold;
    v.r += amount*(arcade ? .088 : .071);
    v.gb *= 1.-amount*.013;

    // Give the contrast curve a fifth of the signal, protecting bright glints.
    float glint = isolated*smoothstep(.57,.84,peak(src));
    return mix(v,mix(grade(v,a,b,c,d),src,glint),.20);
}

uniform sampler2D near_light, far_light;
uniform vec2 scatter;
void main() {
    ivec2 p = ivec2(gl_FragCoord.xy);
    vec3 src = restore_palette(p,read_at(p));
    vec3 base = pow(src, vec3(1.85));
    vec3 local = texelFetch(near_light, p, 0).rgb;
    vec3 wide = texelFetch(far_light, p, 0).rgb;
    vec3 spill = scatter.x * max(local - base, 0.0)
               + scatter.y * max(wide - base, 0.0);
    float support = smoothstep(.018,.054,peak(wide));
    float dark = 1.0 - smoothstep(.04,.44, dot(src,luma));
    spill *= mix(1.0,arcade ? .58 : .145,support*dark);
    color = vec4(base+spill * (1.0 - base), 1.0);
}
"""


_PATTERN_INPUTS = _PROFILE + """
uniform float step_size;

// Blend in exact area coverage around 2x. Keep the high-resolution
// reconstruction and the original behaviour at very small scales.
float coverage_weight() {
    float scale = 1.0/step_size;
    return smoothstep(1.91,2.0,scale)*(1.0-smoothstep(2.60,3.30,scale));
}
"""


_BEAM = _PATTERN_INPUTS + """
// Integral from q to infinity of two normalized boxes convolved together.
// Their widths are the output pixel and the beam, both in source pixels.
vec4 tail(vec4 q, float radius) {
    vec4 extent = .5*(step_size+radius)-abs(q);
    vec4 ramp = clamp(extent,0.0,min(step_size,radius));
    vec4 area = (extent-.5*ramp)*ramp/(radius*step_size);
    return mix(area,1.0-area,lessThan(q,vec4(0.0)));
}

vec4 coverage(vec4 d, float mac, float slot) {
    float radius = arcade ? slot : mac+.20*(1.0-smoothstep(1.94,2.0,1.0/step_size));
    return tail(d-.5,radius)-tail(d+.5,radius);
}

vec4 gaussian(vec4 d, vec4 sigma) {
    // At low fractional scales the phase of a moving one-pixel highlight
    // matters. Approximate integration over the pixel at small scales.
    float scale = 1.0/step_size;
    float low = smoothstep(1.10,1.80,scale);
    // The aligned 2x pair already has stable coverage. Ease out the
    // extra integration just below 2x to keep the menu font crisp.
    low *= mix(.52,1.0,smoothstep(0.0,.13,abs(scale-2.0)));
    low *= 1.0-smoothstep(1.98,2.0,scale);
    vec4 variance = sigma*sigma + step_size*step_size*(1.0/12.0 + .225*low);
    vec4 g = exp(-.5*d*d/variance);
    return g / dot(g, vec4(1));
}

vec3 limit_bleed(vec3 rgb, vec4 levels, vec4 weights, float phase) {
    // Limit the positive difference between mixing in light space
    // and mixing the corresponding beam voltages. Keep the beam tint.
    float lit = sqrt(max(dot(rgb,luma),0.0));
    float diff = max(0.0,lit-dot(levels,weights));
    // Support needs two bright samples. Fade the two outer taps in and out
    // as the kernel crosses a cell so changing neighbours cannot pop.
    vec2 outer = levels.xw*smoothstep(vec2(0),vec2(.31),vec2(1.-phase,phase));
    float support = max(min(levels.y,levels.z),min(max(levels.y,levels.z),max(outer.x,outer.y)));
    float strength = smoothstep(.18,.58,support)*(1.-smoothstep(.20,.69,lit));
    float amount = arcade ? 0.44 : 0.9;
    float gain = 1.0 - amount*strength*diff/max(lit,.001);
    return rgb*gain*gain;
}
"""


HORIZONTAL = _BEAM + """
void main() {
    float z = gl_FragCoord.x*step_size - .5;
    ivec2 p = ivec2(floor(z), gl_FragCoord.y);
    float f = fract(z);
    vec4 w = gaussian(vec4(-1,0,1,2)-f, vec4(arcade ? .358 : .268));
    vec3 a = read_at(p-ivec2(1,0)), b = read_at(p);
    vec3 c = read_at(p+ivec2(1,0)), d = read_at(p+ivec2(2,0));
    vec3 row = a*w.x + b*w.y + c*w.z + d*w.w;
    vec4 levels = sqrt(max(vec4(dot(a,luma),dot(b,luma),dot(c,luma),dot(d,luma)),vec4(0)));
    float texture_strength = 0.0;
    if (!arcade) {
        // Limited Hermite slopes keep the fine edges of the sword intact.
        float t = smoothstep(.15,.85,f);
        vec3 delta = c-b, dir = sign(delta), cap = 2.0*abs(delta);
        vec3 m0 = dir*clamp(dir*.5*(c-a), vec3(0), cap);
        vec3 m1 = dir*clamp(dir*.5*(d-b), vec3(0), cap);
        vec3 cubic = mix(b,c,t*t*(3.0-2.0*t))
                   + t*(1.0-t)*((1.0-t)*m0-t*m1);
        float onset = 2.30-.8*smoothstep(1.95,2.0,1.0/step_size);
        row = mix(row, cubic, .55*smoothstep(onset,3.50,1.0/step_size));
    } else {
        // Repeated changes of slope indicate stone, dithering or fine line
        // art. A smooth gradient or a single step does not trigger this.
        vec3 e = levels.yzw-levels.xyz;
        vec2 reversal = abs(e.xy)+abs(e.yz)-abs(e.xy+e.yz);
        texture_strength = smoothstep(.025,.25,mix(reversal.x,reversal.y,f));
    }
    vec4 area = coverage(vec4(-1,0,1,2)-f,.274,.646);
    vec3 integrated = a*area.x + b*area.y + c*area.z + d*area.w;

    vec3 out_rgb = mix(row,integrated,coverage_weight());
    out_rgb = limit_bleed(out_rgb,levels,mix(w,area,coverage_weight()),f);
    color = vec4(out_rgb,texture_strength);
}
"""


_SCREEN = """
const float PI = 3.14159265359;
float sinc(float x) { return sin(x)/x; }

float scan(float y, float level, float contrast) {
    // At 2x both sample centres are zeros of the native cosine. Fade an
    // output-row pair in and out continuously instead of testing scale == 2.
    float scale = 1.0/step_size;
    // Fade out early on the game picture so that the pair does not
    // reinforce native scanlines and Arcade slot joins on flat sand at 900p.
#ifdef UI_PAGE
    const float end_pair = 2.57;
#else
    const float end_pair = 2.35;
#endif
    float pair = smoothstep(1.65,2.0,scale)*(1.0-smoothstep(2.0,end_pair,scale));
    float wave = ((int(floor(y)) & 1)==0 ? .35 : -.35)*pair*(1.0-.85*contrast);
    float pitch = step_size*PI;
    float angle = 2.0*pitch*y;
    wave -= (1.0-.82*contrast*coverage_weight())*cos(angle)*sinc(pitch)*smoothstep(2.0,2.7,scale);
    float harmonic = smoothstep(4.0,5.0,scale);
    wave -= .16*level*harmonic*cos(2.0*angle)*sinc(2.0*pitch);
    return wave*(arcade ? .408 : .294)*(1.0-.78*level*level);
}

vec3 phosphors(ivec2 pos, float level, float chroma, float detail) {
    float strength = 1.0-.70*level*level;
    if (!arcade) {
        vec3 pair = vec3(.92,-.43,1.0);
        return (pos.x%2==0 ? pair : -pair)*(.084*strength);
    }
    float join = 0.0;
#ifndef UI_PAGE
    int slot = (pos.y+2*((pos.x/3)%2))%4;
    join = (1.0-.80*detail*coverage_weight())*(slot==3 ? -.112 : .112/3.0)*(1.0-.54*level*level);
#endif
    vec3 grille = vec3(-.5);
    grille[pos.x%3] = 1.0;
    float gain = (1.0-.24*smoothstep(.35,.85,chroma))*(1.0-.30*detail);
    return gain*(.164*strength*grille + join);
}

vec3 screen_pattern(vec3 c, vec2 screen, float detail, float amount, float resolution, float contrast) {
    float lum = dot(c,luma);
#ifndef UI_PAGE
    // Extra highlight headroom must not turn down the grille or the lines.
    vec3 bounded = min(c,vec3(1));
    float level = mix(dot(bounded,luma),peak(bounded),.24);
    float mid = smoothstep(.44,.77,peak(c))*(1.0-smoothstep(.78,1.0,peak(c)));
    float sat = arcade ? .014+.073*mid : .002+.030*mid;
#else
    float level = mix(lum,peak(c),.24);
    float sat = (arcade ? .082 : .021)*(1.0-.74*smoothstep(.72,1.0,peak(c)));
#endif
    c += (c-lum)*sat*amount;
    float chroma = peak(c)-min(min(c.r,c.g),c.b);
    ivec2 pos = ivec2(floor(screen));
    vec3 mask = phosphors(pos,level,chroma,detail);
    vec3 signal = c*(1.0+amount*scan(screen.y,level,contrast))*(1.0+mask*amount*resolution);
    // Keep detail in the bright cores of flames and in white clothing.
    const float knee = .91;
    vec3 t = max(signal-knee,0.0)/(1.0-knee);
    return clamp(signal,0.0,knee)+(1.0-knee)*t*inversesqrt(1.0+t*t);
}
"""


VERTICAL = _BEAM + _SCREEN + """
uniform int dib_height;
uniform float resolution;

void main() {
    vec2 screen = gl_FragCoord.xy;
    if (dib_height>0) screen.y = float(dib_height)-screen.y;
    float z = screen.y*step_size-.5;
    int x = int(screen.x);
    int top = int(floor(z))-1;
    int bottom = textureSize(picture,0).y-1;
    vec4 rows[4];
    vec4 drive, u;
    for (int i = 0;i<4;i++) {
        vec4 row = texelFetch(picture,ivec2(x,clamp(top+i,0,bottom)),0);
        rows[i] = row;
        u[i] = sqrt(max(dot(row.rgb,luma),0.));
        drive[i] = sqrt(mix(dot(row.rgb,luma),peak(row.rgb),.21));
    }
    vec2 radius = arcade ? vec2(.224,.315) : vec2(.232,.294);
    vec4 sigma = mix(vec4(radius.x),vec4(radius.y),smoothstep(.08,.98,drive));
    vec4 w = gaussian(vec4(-1,0,1,2)-fract(z),sigma);
    w = mix(w,coverage(vec4(-1,0,1,2)-fract(z),.323,.390),coverage_weight());
    vec4 light = w.x*rows[0]+w.y*rows[1]+w.z*rows[2]+w.w*rows[3];
    light.rgb = limit_bleed(light.rgb,u,w,fract(z));
    vec3 c = pow(max(light.rgb,0.0), vec3(1.0/1.85));
    vec3 dy = drive.yzw-drive.xyz;
    vec2 turns = abs(dy.xy)+abs(dy.yz)-abs(dy.xy+dy.yz);
    float detail = max(light.a,smoothstep(.025,.25,mix(turns.x,turns.y,fract(z))));
    vec3 rgb = screen_pattern(c,screen,detail,1.0,resolution,
                             smoothstep(.1,.65,abs(dy.y)));
    color = vec4(dib_height>0 ? rgb.bgr : rgb,1.0);
}
"""


INTERFACE = _PATTERN_INPUTS + "#define UI_PAGE\n" + _SCREEN + """
uniform vec2 origin;
void main() {
    vec4 src = texelFetch(picture,ivec2(gl_FragCoord.xy),0);
    // The font is already rasterized at output resolution. Do not resample
    // it or borrow light from adjacent UI patches, thumbnails or previews.
    // Omit slot shadows on these 1:1 pages. The shelf then needs just
    // two Macintosh or three Arcade phases for every possible scroll.
    vec2 screen = gl_FragCoord.xy+origin;
    screen.x = mod(screen.x,6.0);
    vec3 c = screen_pattern(src.rgb,screen,0.0,.62,
                            smoothstep(1.30,2.90,1.0/step_size),0.0);
    color = vec4(mix(src.rgb,c,src.a),1.0);
}
"""
