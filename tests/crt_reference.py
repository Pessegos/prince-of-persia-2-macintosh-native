"""Independent, full-precision NumPy reference for the two CRT profiles.

Only used for small synthetic rasters in test_display_filters. Keep the
reference separate from the GLSL, including the two scatter coefficients.
"""

import numpy as np
from PIL import Image


LUMA = np.array([.23, .69, .08])


def _smooth(a, b, x):
    u = np.clip((x-a)/(b-a), 0, 1)
    return u*u*(3-2*u)


def _mix(a, b, t):
    return a*(1-t) + b*t


def _peak(x):
    return x.max(axis=-1, keepdims=True)


def _grey(x):
    return (x @ LUMA)[..., None]


def _tone(v, neighbours, arcade):
    y, high, low = _grey(v), _peak(v), -_peak(-v)
    level = _mix(y, high, .16)
    shade = _smooth(.027, .178, level) * (1-_smooth(.206, .554 if arcade else .61, level))
    shoulder = _smooth(.407 if arcade else .483, .69, level) * (1-_smooth(.708, .964, level))
    gain = 1 - shade*(.172 if arcade else .198)
    gain += shoulder*(1-_smooth(.79, 1.005, high))*(.046 if arcade else .017)
    sat = (.115 if arcade else .078)*_smooth(.052, .265, level)*(1-_smooth(.745, 1.01, level))
    sat = np.minimum(sat, .66*low/np.maximum(y-low, .001))
    sat = np.minimum(sat, np.maximum(0, 1.02-high)/np.maximum(high-y, .001))
    delta = y-_grey(neighbours)
    window = _smooth(.02, .085, y)*(1-_smooth(.15, .295, y))
    gain += .26*delta*window*(1-_smooth(.032, .114, abs(delta)))/np.maximum(y, .035)
    return gain*(v+sat*(v-y))


def _palette(src, arcade):
    padded = np.pad(src, ((1, 1), (1, 1), (0, 0)), 'edge')
    a, b = padded[1:-1, :-2], padded[1:-1, 2:]
    c, d = padded[:-2, 1:-1], padded[2:, 1:-1]
    diagonals = padded[:-2, :-2], padded[2:, 2:], padded[:-2, 2:], padded[2:, :-2]
    neighbours = (a+b+c+d)/4
    loss = src-np.sqrt(_mix(src**2, (a*a+b*b+c*c+d*d)/4, .26))
    edge, bright = _peak(abs(src-neighbours)), _smooth(.35, .76, _peak(src))
    paired = np.minimum(abs(src-a), abs(src-b)) + np.minimum(abs(src-c), abs(src-d))
    texture = _mix(.55 if arcade else .28, .74+.64*bright, _smooth(0, .115, _peak(paired)))
    delta = loss*(1.76 if arcade else 1.17)*texture*(1-.81*_smooth(.055, .34, edge))
    delta += (src-_grey(src))*(.34 if arcade else .24)*bright*_smooth(.01, .105, _peak(abs(loss)))
    drive = src + np.clip(delta, -.075, .075)*_smooth(0, .15, src)
    support = 1-_smooth(.05, .34, edge)
    span = _peak(src)+_peak(-src)
    lift = (.016 if arcade else .011)+.015*(1-_smooth(.05, .3, span))
    lift += (.103 if arcade else .087)*_smooth(.32, .68, span)
    restored = np.clip(drive, 0, 1+.04*support) + support*lift*_smooth(.86, 1, src)
    flank = np.minimum(_peak(a+b), _peak(c+d))/2
    isolated = (1-_smooth(.06, .36, flank))*_smooth(.24, .45, edge)
    v = _mix(restored, src, isolated)

    residual = src-(8*neighbours+sum(diagonals))/12
    height = _peak(abs(residual))
    pairs = [(a, b), (c, d), diagonals[:2], diagonals[2:]]
    axes = [np.maximum(_peak(abs(src-x)), _peak(abs(src-y))) for x, y in pairs]
    gate = _smooth(.021, .076, height)*(1-_smooth(.203, .326, np.maximum.reduce(axes)))
    gate *= _smooth(.22, .78, np.minimum.reduce(axes)/np.maximum(height, .001))
    gate *= 1-_smooth(.123, .281, np.maximum.reduce([_peak(abs(x-y)) for x, y in pairs]))
    v = np.maximum(0, v-.55*gate*residual)
    r, g, blue = np.split(src, 3, axis=-1)
    h = np.clip((r-.885)/.115, 0, 1)
    amount = support*h*(.2+.8*h)*_smooth(.012, .104, r-g)*_smooth(.012, .158, g-blue)*_smooth(.46, .79, g)
    v[..., :1] += amount*(.088 if arcade else .071)
    v[..., 1:] *= 1-.013*amount
    return _mix(v, _mix(_tone(v, neighbours, arcade), src, isolated*_smooth(.57, .84, _peak(src))), .2)


def _diffuse(light, step):
    for axis in (0, 1):
        i = np.arange(light.shape[axis])
        light = (light.take(i - step, axis, mode='clip') + 2 * light
                 + light.take(i + step, axis, mode='clip')) * .25
    return light


def _radiance(src, arcade):
    light = src**1.85
    light *= np.maximum(0, (_peak(light)-.32)/.68)
    near = _diffuse(_diffuse(light, 1), 1)
    far = _diffuse(_diffuse(near, 2), 4)
    adjusted = _palette(src, arcade)
    base = adjusted**1.85
    small, large = (.042, .0062) if arcade else (.0138, .0024)
    glow = small*np.maximum(near-base, 0)+large*np.maximum(far-base, 0)
    dark = _smooth(.018, .054, _peak(far))*(1-_smooth(.04, .44, _grey(adjusted)))
    return base+glow*(1-base)*_mix(1, .58 if arcade else .145, dark)


def _area_weight(scale):
    return _smooth(1.91, 2, scale)*(1-_smooth(2.6, 3.3, scale))


def _weights(dist, step, sigma, radius):
    scale = 1/step
    low = _smooth(1.1, 1.8, scale)*(1-_smooth(1.98, 2, scale))
    low *= _mix(.52, 1, _smooth(0, .13, abs(scale-2)))
    variance = sigma**2 + step**2*(1/12+.225*low)
    g = np.exp(-.5*dist**2/variance)
    # Integrate the trapezoidal beam by subtracting shifted positive quadratics.
    def integral(x):
        t = x+(radius+step)/2
        return sum(sign*np.maximum(t-offset, 0)**2 for sign, offset in
                   [(1, 0), (-1, radius), (-1, step), (1, radius+step)])/(2*step*radius)
    return g/g.sum(axis=0), integral(dist+.5)-integral(dist-.5)


def _axis(src, size, vertical, arcade):
    axis = 0 if vertical else 1
    n = src.shape[axis]
    scale = size/n
    z = (np.arange(size)+.5)/scale-.5
    i = np.floor(z).astype(int)
    f = (z-i).reshape((-1, 1, 1) if vertical else (1, -1, 1))
    offsets = np.arange(-1, 3)
    taps = np.stack([src.take(i+j, axis, mode='clip') for j in offsets])
    a, b, c, d = taps
    levels = np.sqrt(_grey(taps[..., :3]))
    drive = np.sqrt(.79*levels**2+.21*_peak(taps[..., :3])) if vertical else levels
    slopes = np.diff(drive, axis=0)
    turns = abs(slopes[:-1])+abs(slopes[1:])-abs(slopes[:-1]+slopes[1:])
    detail = _smooth(.025, .25, _mix(*turns, f))
    if vertical:
        sigma = _mix(*((.224, .315) if arcade else (.232, .294)), _smooth(.08, .98, drive))
        radius = .390 if arcade else .323
    else:
        sigma, radius = (.358, .646) if arcade else (.268, .274)
    if not arcade:
        radius += .20*(1-_smooth(1.94, 2, scale))
    g, area = _weights(offsets[:, None, None, None]-f, 1/scale, sigma, radius)
    gaussian = (g*taps).sum(axis=0)
    if not vertical and not arcade:
        t = _smooth(.15, .85, f)
        sign, bound = np.sign(c-b), 2*abs(c-b)
        m0, m1 = (sign*np.clip(sign*j*.5, 0, bound) for j in (c-a, d-b))
        cubic = _mix(b, c, t*t*(3-2*t))+t*(1-t)*((1-t)*m0-t*m1)
        onset = 2.3-.8*_smooth(1.95, 2, scale)
        gaussian = _mix(gaussian, cubic, .55*_smooth(onset, 3.5, scale))
    values = _mix(gaussian, (area*taps).sum(axis=0), _area_weight(scale))
    lit = np.sqrt(_grey(values[..., :3]))
    excess = np.maximum(0, lit-(levels*_mix(g, area, _area_weight(scale))).sum(axis=0))
    left, first, second, right = levels
    outer = np.maximum(left*_smooth(0, .31, 1-f), right*_smooth(0, .31, f))
    support = np.maximum(np.minimum(first, second), np.minimum(outer, np.maximum(first, second)))
    strength = _smooth(.18, .58, support)*(1-_smooth(.2, .69, lit))
    rgb = values[..., :3]*(1-(.44 if arcade else .9)*strength*excess/np.maximum(lit, .001))**2
    if vertical:
        return rgb**(1/1.85), np.maximum(detail, values[..., 3:]), _smooth(.1, .65, abs(slopes[1]))
    return np.concatenate([rgb, detail*arcade], axis=-1)



def render_crt(source, size, profile):
    arcade = profile == 'crt_arcade'
    w, h = size
    src = np.asarray(source)[..., :3]/255
    rows = _axis(_radiance(src, arcade), w, False, arcade)
    c, detail, contrast = _axis(rows, h, True, arcade)
    bounded = np.minimum(c, 1)
    level = _mix(_grey(bounded), _peak(bounded), .24)
    mid = _smooth(.44, .77, _peak(c))*(1-_smooth(.78, 1, _peak(c)))
    c += (c-_grey(c))*(.014+.073*mid if arcade else .002+.030*mid)
    x = np.arange(w)[None, :, None]
    y = np.arange(h)[:, None, None]
    scale = h/source.height
    pair = _smooth(1.65, 2, scale)*(1-_smooth(2, 2.35, scale))
    wave = .35*(-1.)**y*pair*(1-.85*contrast)
    angle = 2*np.pi*(y+.5)/scale
    wave -= ((1-.82*contrast*_area_weight(scale))*np.cos(angle)
             * np.sinc(1/scale)*_smooth(2, 2.7, scale))
    wave -= .16*level*_smooth(4, 5, scale)*np.cos(2*angle)*np.sinc(2/scale)
    scan = wave*(.408 if arcade else .294)*(1-.78*level**2)
    strength = 1-.70*level**2
    if arcade:
        slot = (y+2*((x//3) % 2)) % 4
        join = (1-.8*detail*_area_weight(scale))*np.where(slot == 3, -.112, .112/3)*(1-.54*level**2)
        grille = np.where(x % 3 == np.arange(3), 1, -.5)
        gain = (1-.24*_smooth(.35, .85, _peak(c)+_peak(-c)))*(1-.30*detail)
        mask = gain*(.164*strength*grille+join)
    else:
        mask = (-1.)**x*np.array([.92, -.43, 1])*.084*strength
    signal = c*(1+scan)*(1+mask*_smooth(1.3, 2.9, w/source.width))
    above = np.maximum(0, signal-.91)
    pixels = np.clip(signal, 0, .91)+above/np.hypot(1, above/.09)
    return Image.fromarray(np.rint(pixels*255).astype('uint8')).convert('RGBA')
