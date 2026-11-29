#!/usr/bin/env python3
"""
MedVision promo video renderer.
Programmatic motion-graphics, Zelios-style SaaS launch film.
1920x1080 @ 30fps, 55.5s, 7 scenes, piped straight into ffmpeg per scene.
"""
import os, sys, math, subprocess, random
from PIL import Image, ImageDraw, ImageFilter, ImageFont
import numpy as np

# ------------------------------------------------------------------ config
W, H, FPS = 1920, 1080, 30
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS = os.path.join(ROOT, 'promo_video', 'assets')
SEG_DIR = os.path.join(ROOT, 'promo_video', 'segments')
LOGO_PNG = '/tmp/sharp/fulllogo.png'
FONTS = '/tmp/fonts'
FFPROBE_FFMPEG = '/tmp/venv/lib/python3.11/site-packages/imageio_ffmpeg/binaries/ffmpeg-linux-x86_64-v9.0.2'
FF = FFPROBE_FFMPEG if os.path.exists(FFPROBE_FFMPEG) else 'ffmpeg'

SCENES = [
    dict(name='s0_problem',      start=0.0),
    dict(name='s1_reveal',       start=6.5),
    dict(name='s2_pipeline',     start=14.2),
    dict(name='s3_detection',    start=23.0),
    dict(name='s4_trend',        start=31.4),
    dict(name='s5_validate',     start=38.5),
    dict(name='s6_outro',        start=46.5),
]
ENDS = [6.5, 14.2, 23.0, 31.4, 38.5, 46.5, 55.5]

# ------------------------------------------------------------------ palette
BG      = (10, 16, 30)
INK     = (15, 23, 42)
WHITE   = (255, 255, 255)
SOFT    = (203, 213, 225)   # slate-200
SLATE   = (148, 163, 184)   # slate-400
SLATE2  = (100, 116, 139)
BLUE    = (59, 130, 246)    # #3b82f6
SKY     = (56, 189, 248)    # #38bdf8
CYAN    = (34, 211, 238)
GREEN   = (52, 211, 153)
RED     = (248, 113, 113)
AMBER   = (251, 191, 36)

# ------------------------------------------------------------------ easing
def clamp01(x): return 0.0 if x < 0 else (1.0 if x > 1 else x)
def eoc(t):  t = clamp01(t); return 1 - (1 - t) ** 3          # ease-out cubic
def eio(t):  t = clamp01(t); return t * t * (3 - 2 * t)       # smoothstep
def eoq(t):  t = clamp01(t); return 1 - (1 - t) ** 5          # ease-out quint
def lerp(a, b, t): return a + (b - a) * t
def mixc(c1, c2, t): return tuple(int(round(lerp(a, b, t))) for a, b in zip(c1, c2))
def A(color, alpha): return (color[0], color[1], color[2], int(alpha))

# ------------------------------------------------------------------ fonts
_font_cache = {}
def F(weight, size, mono=False):
    key = (weight, size, mono)
    if key not in _font_cache:
        fam = 'JetBrainsMono' if mono else 'Inter'
        wdir = {100:'100Thin',200:'200ExtraLight',300:'300Light',400:'400Regular',
                500:'500Medium',600:'600SemiBold',700:'700Bold',800:'800ExtraBold'}[weight]
        path = os.path.join(FONTS, wdir, f'{fam}_{wdir}.ttf')
        _font_cache[key] = ImageFont.truetype(path, size)
    return _font_cache[key]

# ------------------------------------------------------------------ text
_tc = {}
def text_img(text, font, fill, tracking=0.0):
    key = (text, font.path, font.size, fill, round(tracking, 1))
    if key in _tc: return _tc[key]
    if not text:
        im = Image.new('RGBA', (1, 1), (0, 0, 0, 0)); _tc[key] = im; return im
    if tracking == 0:
        bbox = font.getbbox(text)
        im = Image.new('RGBA', (bbox[2] - bbox[0] + 2, bbox[3] - bbox[1] + 2), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.text((-bbox[0], -bbox[1]), text, font=font, fill=fill)
    else:
        adv = [font.getlength(ch) for ch in text]
        total = int(sum(adv) + tracking * (len(text) - 1)) + 2
        asc, desc = font.getmetrics()
        im = Image.new('RGBA', (total, asc + desc + 2), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        x = 0.0
        for ch, a in zip(text, adv):
            d.text((x, 0), ch, font=font, fill=fill)
            x += a + tracking
    if len(_tc) > 6000: _tc.clear()
    _tc[key] = im
    return im

def paste(dst, img, cx, cy, alpha=1.0, scale=1.0, angle=0.0):
    if scale != 1.0:
        nw = max(1, int(img.width * scale)); nh = max(1, int(img.height * scale))
        img = img.resize((nw, nh), Image.LANCZOS)
    if angle != 0.0:
        img = img.rotate(angle, resample=Image.BICUBIC, expand=True)
    if alpha < 1.0:
        img = img.copy()
        if img.mode != 'RGBA': img = img.convert('RGBA')
        na = np.array(img).astype(np.float32)
        na[..., 3] *= alpha
        img = Image.fromarray(na.astype(np.uint8))
    dst.alpha_composite(img, (int(cx - img.width / 2), int(cy - img.height / 2)))

def paste_glow(dst, img, cx, cy, color=(59, 130, 246), radius=30, strength=0.85,
               alpha=1.0, scale=1.0, angle=0.0):
    if scale != 1.0:
        nw = max(1, int(img.width * scale)); nh = max(1, int(img.height * scale))
        img = img.resize((nw, nh), Image.LANCZOS)
    if angle != 0.0:
        img = img.rotate(angle, resample=Image.BICUBIC, expand=True)
    a = np.array(img).astype(np.float32)
    glow = np.zeros_like(a)
    glow[..., 0], glow[..., 1], glow[..., 2] = color
    glow[..., 3] = a[..., 3] * strength
    gim = Image.fromarray(glow.astype(np.uint8)).filter(
        ImageFilter.GaussianBlur(radius))
    if alpha < 1.0:
        g = np.array(gim).astype(np.float32); g[..., 3] *= alpha
        gim = Image.fromarray(g.astype(np.uint8))
    dst.alpha_composite(gim, (int(cx - gim.width / 2), int(cy - gim.height / 2)))

# ------------------------------------------------------------------ word-level kinetic line
def kinetic_line(dst, text, font, fill, x, y, t0, t, align='left', stagger=0.07,
                 dur=0.4, dy=38, tracking=0.0, glow=None, glow_radius=26,
                 alpha_end=None):
    words = text.split(' ')
    imgs = [text_img(w, font, fill, tracking) for w in words]
    gap = font.size * 0.32
    widths = [im.width for im in imgs]
    total = sum(widths) + gap * (len(imgs) - 1)
    if align == 'center': x0 = x - total / 2
    elif align == 'right': x0 = x - total
    else: x0 = x
    for i, im in enumerate(imgs):
        p = eoc((t - t0 - i * stagger) / dur)
        if p <= 0: continue
        a = p if alpha_end is None else p * alpha_end
        xx = x0 + widths[i] / 2
        yy = y + (1 - p) * dy
        if glow: paste_glow(dst, im, xx, yy, glow, glow_radius, 0.5, alpha=a)
        paste(dst, im, xx, yy, alpha=a)
    return total

def fade_text(dst, text, font, fill, x, y, t0, t, align='left', dy=22, glow=None,
              tracking=0.0):
    p = eoc((t - t0) / 0.5)
    if p <= 0: return
    im = text_img(text, font, fill, tracking)
    if align == 'center': x -= im.width / 2
    elif align == 'right': x -= im.width
    yy = y + (1 - p) * dy
    if glow: paste_glow(dst, im, x + im.width / 2, yy, glow, 20, 0.45, alpha=p)
    paste(dst, im, x + im.width / 2, yy, alpha=p)

# ------------------------------------------------------------------ backgrounds & shared layers
def _radial_orb(cx, cy, r, color, alpha):
    layer = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=A(color, alpha))
    return layer.filter(ImageFilter.GaussianBlur(r * 0.55))

def _dot_grid():
    layer = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    for gy in range(60, H, 96):
        for gx in range(60, W, 96):
            d.ellipse([gx - 1.5, gy - 1.5, gx + 1.5, gy + 1.5], fill=(120, 150, 200, 26))
    return layer

def _vignette():
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    cx, cy = W / 2, H / 2
    dist = np.sqrt(((xx - cx) / (W * 0.62)) ** 2 + ((yy - cy) / (H * 0.62)) ** 2)
    a = np.clip(dist ** 2.2, 0, 1) * 130
    arr = np.zeros((H, W, 4), np.uint8)
    arr[..., 3] = a.astype(np.uint8)
    return Image.fromarray(arr)

def _scrim_left(width=1000, max_a=185):
    a = np.linspace(1, 0, width) ** 1.6 * max_a
    arr = np.zeros((H, width, 4), np.uint8)
    arr[..., 3] = a.astype(np.uint8)[None, :].repeat(H, 0)
    return Image.fromarray(arr)

GRID = _dot_grid()
VIGNETTE = _vignette()
SCRIM = _scrim_left()
FLAT = Image.new('RGBA', (W, H), A(BG, 255))
BLACK = Image.new('RGBA', (W, H), (0, 0, 0, 255))

_bg_cache = {}
def scene_bg(name, orbs):
    if name in _bg_cache: return _bg_cache[name]
    img = Image.new('RGBA', (W, H), A(BG, 255))
    for (cx, cy, r, color, alpha) in orbs:
        img.alpha_composite(_radial_orb(cx, cy, r, color, alpha))
    img.alpha_composite(GRID)
    img.alpha_composite(VIGNETTE)
    _bg_cache[name] = img
    return img

# ------------------------------------------------------------------ particles
class _P:
    __slots__ = ('x', 'y', 'r', 'sp', 'ph', 'am')
    def __init__(self, x, y, r, sp, ph, am):
        self.x, self.y, self.r, self.sp, self.ph, self.am = x, y, r, sp, ph, am

_RNG = random.Random(42)
PARTS = [_P(_RNG.uniform(0, W), _RNG.uniform(0, H), _RNG.uniform(1.2, 3.2),
            _RNG.uniform(10, 34), _RNG.uniform(0, 6.28), _RNG.uniform(8, 34))
         for _ in range(46)]
def draw_particles(dst, t, alpha=0.8, tint=(150, 190, 255)):
    layer = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    for p in PARTS:
        y = (p.y - p.sp * t) % (H + 60) - 30
        x = p.x + math.sin(t * 0.45 + p.ph) * p.am
        efac = clamp01(min(y / 80.0, (H - y) / 80.0))
        a = int((0.28 + 0.22 * math.sin(t * 1.25 + p.ph * 2)) * alpha * efac * 255)
        if a <= 4: continue
        d.ellipse([x - p.r, y - p.r, x + p.r, y + p.r], fill=A(tint, a))
    dst.alpha_composite(layer)

# ------------------------------------------------------------------ assets
def _tight(im):
    a = np.array(im)[..., 3]
    ys, xs = np.where(a > 10)
    return im.crop((xs.min(), ys.min(), xs.max() + 1, ys.max() + 1))

def load_logo():
    full = Image.open(LOGO_PNG).convert('RGBA')
    full = _tight(full)
    a = np.array(full)[..., 3] > 10
    colsum = a.sum(axis=0)
    w = full.width
    empty = colsum == 0
    # largest empty gap between 20% and 80% of width = mark / wordmark split
    best, bi = 0, int(w * 0.45)
    i = int(w * 0.20)
    while i < int(w * 0.80):
        if not empty[i]:
            i += 1; continue
        j = i
        while j < w and empty[j]: j += 1
        if j - i > best:
            best, bi = j - i, (i + j) // 2
        i = j
    mark = _tight(full.crop((0, 0, bi, full.height)))
    word = _tight(full.crop((bi, 0, full.width, full.height)))
    return full, mark, word

LOGO, MARK, WORD = load_logo()

_xr_cache = {}
def xray_layer(film_w_target):
    key = int(film_w_target)
    if key in _xr_cache: return _xr_cache[key]
    src = Image.open(os.path.join(ASSETS, 'xray.png')).convert('RGBA')
    arr = np.array(src).astype(np.float32)
    lum = arr[..., :3].mean(axis=2)
    mask = lum > 120
    ys, xs = np.where(mask)
    fx0, fx1, fy0, fy1 = xs.min(), xs.max(), ys.min(), ys.max()
    scale = film_w_target / (fx1 - fx0)
    nw, nh = int(src.width * scale), int(src.height * scale)
    img = src.resize((nw, nh), Image.LANCZOS)
    film_c = ((fx0 + fx1) / 2 * scale, (fy0 + fy1) / 2 * scale)
    out = dict(img=img, fc=film_c, film_w=film_w_target, film_h=(fy1 - fy0) * scale)
    _xr_cache[key] = out
    return out

def paste_xray(dst, X, cx, cy, alpha=1.0, scale=1.0, angle=0.0, glow=True,
               glow_color=(56, 130, 250), glow_radius=60, glow_strength=0.55):
    img = X['img']
    if scale != 1.0:
        nw, nh = int(img.width * scale), int(img.height * scale)
        img = img.resize((nw, nh), Image.LANCZOS)
        fcx = X['fc'][0] * scale; fcy = X['fc'][1] * scale
    else:
        fcx, fcy = X['fc']
    px = cx - fcx; py = cy - fcy
    if glow: paste_glow(dst, img, px + img.width / 2, py + img.height / 2,
                        glow_color, glow_radius, glow_strength, alpha=alpha, angle=angle)
    paste(dst, img, px + img.width / 2, py + img.height / 2, alpha=alpha, angle=angle)

# heat blob with radial falloff
def heat_blob(dst, cx, cy, rx, ry, intensity, pulse=1.0):
    i = clamp01(intensity)
    if i < 0.12: return
    color = (mixc((59, 130, 246), (34, 211, 238), min(1, i * 1.6)) if i < 0.55 else
             mixc((34, 211, 238), (251, 191, 36), (i - 0.55) / 0.25) if i < 0.8 else
             (248, 113, 113))
    alpha = int(150 * i * pulse)
    layer = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.ellipse([cx - rx, cy - ry, cx + rx, cy + ry], fill=A(color, alpha))
    layer = layer.filter(ImageFilter.GaussianBlur(max(rx, ry) * 0.4))
    dst.alpha_composite(layer)

# vertical scan band inside [x0,x1] at row y
_scan_grad = None
def scanline(dst, x0, x1, yc, band=130, alpha=0.55, color=SKY):
    global _scan_grad
    if _scan_grad is None:
        g = np.abs(np.linspace(-1, 1, band)).astype(np.float32) ** 1.8
        _scan_grad = g
    yy0 = int(yc - band / 2)
    layer = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    arr = np.zeros((H, W, 4), np.float32)
    wpx = x1 - x0
    a = (1 - _scan_grad)[:, None] * alpha * 255
    arr[yy0:yy0 + band, x0:x1, 0] = color[0]
    arr[yy0:yy0 + band, x0:x1, 1] = color[1]
    arr[yy0:yy0 + band, x0:x1, 2] = color[2]
    arr[yy0:yy0 + band, x0:x1, 3] = np.repeat(a, wpx, axis=1)
    dst.alpha_composite(Image.fromarray(arr.astype(np.uint8)))

# corner brackets around a box
def brackets(dst, x0, y0, x1, y1, color=CYAN, alpha=200, L=34, w=4, t0=0, t=0):
    p = eoc((t - t0) / 0.5)
    if p <= 0: return
    layer = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    Le = L * p
    for (cx, cy, dx, dy) in [(x0, y0, 1, 1), (x1, y0, -1, 1), (x0, y1, 1, -1), (x1, y1, -1, -1)]:
        d.line([cx, cy, cx + dx * Le, cy], fill=A(color, alpha), width=w)
        d.line([cx, cy, cx, cy + dy * Le], fill=A(color, alpha), width=w)
    dst.alpha_composite(layer)

# rounded panel
def panel(dst, x, y, w, h, t0, t, fill=(17, 25, 46, 220), border=A((70, 130, 230), 120),
          radius=22, dy=26, scale_pop=0.0):
    p = eoc((t - t0) / 0.5)
    if p <= 0: return 0
    s = 1 + scale_pop * (1 - p)
    layer = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    yy = y + (1 - p) * dy
    ww, hh = w * s, h * s
    bx0, by0 = x - (ww - w) / 2, yy - (hh - h) / 2
    d.rounded_rectangle([bx0, by0, bx0 + ww, by0 + hh], radius=radius, fill=fill,
                        outline=border, width=2)
    dst.alpha_composite(layer)
    return p

# small chip
def chip(dst, x, y, text, font, t0, t, color=SKY, pad_x=18, pad_y=10,
         bg=(14, 46, 84, 190), border=(56, 150, 235, 130), align='left'):
    p = eoc((t - t0) / 0.45)
    if p <= 0: return 0
    im = text_img(text, font, A(color, 255), tracking=2)
    w = im.width + pad_x * 2; h = im.height + pad_y * 2
    layer = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    yy = y + (1 - p) * 14
    d.rounded_rectangle([x, yy, x + w, yy + h], radius=h // 2, fill=bg, outline=border, width=2)
    dst.alpha_composite(layer)
    paste(dst, im, x + pad_x + im.width / 2, yy + h / 2, alpha=p)
    return w * p

# progress bar
def hbar(dst, x, y, w, h, p, color=SKY, t=None, head_glow=True, track=(90, 110, 150, 60)):
    layer = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.rounded_rectangle([x, y, x + w, y + h], radius=h / 2, fill=track)
    if p > 0:
        fw = max(h, w * p)
        d.rounded_rectangle([x, y, x + fw, y + h], radius=h / 2, fill=A(color, 235))
        if head_glow:
            hx = x + fw - h / 2
            d.ellipse([hx - h * 0.9, y - h * 0.9, hx + h * 0.9, y + h * 1.9], fill=A(color, 70))
    dst.alpha_composite(layer)
    return layer

# counting number
def counter(dst, text_fn, t0, t, dur, font, fill, x, y, align='left'):
    p = eoc((t - t0) / dur)
    if p <= 0: return
    txt = text_fn(p)
    im = text_img(txt, font, fill)
    if align == 'right': x -= im.width
    elif align == 'center': x -= im.width / 2
    paste(dst, im, x + im.width / 2, y, alpha=1.0)

# line icons
def icon(dst, kind, cx, cy, s, color, alpha=255, lw=4):
    layer = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    c = A(color, alpha)
    if kind == 'shield':
        pts = [(cx, cy - s), (cx + s * 0.78, cy - s * 0.62), (cx + s * 0.78, cy + s * 0.1),
               (cx, cy + s), (cx - s * 0.78, cy + s * 0.1), (cx - s * 0.78, cy - s * 0.62)]
        d.polygon(pts, outline=c, width=lw)
        d.line([cx - s * 0.32, cy + s * 0.08, cx - s * 0.05, cy + s * 0.38, cx + s * 0.42, cy - s * 0.28], fill=c, width=lw)
    elif kind == 'scan':
        d.ellipse([cx - s * 0.62, cy - s * 0.62, cx + s * 0.62, cy + s * 0.62], outline=c, width=lw)
        d.line([cx - s, cy, cx - s * 0.35, cy], fill=c, width=lw)
        d.line([cx + s * 0.35, cy, cx + s, cy], fill=c, width=lw)
        d.line([cx, cy - s, cx, cy - s * 0.35], fill=c, width=lw)
        d.line([cx, cy + s * 0.35, cx, cy + s], fill=c, width=lw)
        d.ellipse([cx - s * 0.12, cy - s * 0.12, cx + s * 0.12, cy + s * 0.12], fill=c)
    elif kind == 'trend':
        d.line([cx - s, cy + s * 0.45, cx - s * 0.3, cy - s * 0.05, cx + s * 0.25, cy + s * 0.2, cx + s, cy - s * 0.5], fill=c, width=lw, joint='curve')
        d.line([cx + s * 0.62, cy - s * 0.5, cx + s, cy - s * 0.5, cx + s, cy - s * 0.15], fill=c, width=lw)
    elif kind == 'doc':
        d.rounded_rectangle([cx - s * 0.62, cy - s * 0.8, cx + s * 0.62, cy + s * 0.8], radius=int(s * 0.16), outline=c, width=lw)
        for k, yy in enumerate([-0.42, -0.1, 0.22]):
            d.line([cx - s * 0.36, cy + s * yy, cx + s * (0.36 if k < 2 else 0.05), cy + s * yy], fill=c, width=lw)
    elif kind == 'check':
        d.ellipse([cx - s * 0.72, cy - s * 0.72, cx + s * 0.72, cy + s * 0.72], outline=c, width=lw)
        d.line([cx - s * 0.32, cy + s * 0.02, cx - s * 0.06, cy + s * 0.32, cx + s * 0.38, cy - s * 0.3], fill=c, width=lw)
    elif kind == 'cross':
        d.line([cx - s * 0.7, cy - s * 0.7, cx + s * 0.7, cy + s * 0.7], fill=c, width=lw)
        d.line([cx + s * 0.7, cy - s * 0.7, cx - s * 0.7, cy + s * 0.7], fill=c, width=lw)
    elif kind == 'alert':
        d.polygon([(cx, cy - s * 0.85), (cx + s * 0.9, cy + s * 0.62), (cx - s * 0.9, cy + s * 0.62)], outline=c, width=lw)
        d.line([cx, cy - s * 0.3, cx, cy + s * 0.12], fill=c, width=lw)
        d.ellipse([cx - s * 0.05, cy + s * 0.3, cx + s * 0.05, cy + s * 0.4], fill=c)
    elif kind == 'mri':
        d.ellipse([cx - s * 0.75, cy - s * 0.75, cx + s * 0.75, cy + s * 0.75], outline=c, width=lw)
        d.arc([cx - s * 0.5, cy - s * 0.5, cx + s * 0.5, cy + s * 0.5], 120, 300, fill=c, width=lw)
        d.arc([cx - s * 0.28, cy - s * 0.28, cx + s * 0.28, cy + s * 0.28], 300, 120, fill=c, width=lw)
        d.ellipse([cx - s * 0.1, cy + s * 0.18, cx + s * 0.1, cy + s * 0.38], outline=c, width=lw)
    elif kind == 'arrow':
        d.line([cx - s, cy, cx + s * 0.55, cy], fill=c, width=lw)
        d.line([cx + s * 0.25, cy - s * 0.35, cx + s * 0.6, cy, cx + s * 0.25, cy + s * 0.35], fill=c, width=lw)
    dst.alpha_composite(layer)

# dashed flow dots between two points
def flow_dots(dst, x0, y0, x1, y1, t, speed=0.35, color=SKY, n=3, r=5):
    layer = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    L = math.hypot(x1 - x0, y1 - y0)
    for k in range(n):
        u = (t * speed + k / n) % 1.0
        x = lerp(x0, x1, u); y = lerp(y0, y1, u)
        fade = math.sin(u * math.pi)
        d.ellipse([x - r, y - r, x + r, y + r], fill=A(color, int(230 * fade)))
    dst.alpha_composite(layer)
    # static faint line
    layer = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.line([x0, y0, x1, y1], fill=A(color, 40), width=2)
    dst.alpha_composite(layer)

def stamp(dst, cx, cy, text, t0, t, color, angle=-7, scale_pop=1.6):
    p = eoc((t - t0) / 0.28)
    if p <= 0: return
    font = F(800, 44)
    im = text_img(text, font, A(color, 255), tracking=4)
    w = im.width + 56; h = im.height + 30
    layer = Image.new('RGBA', (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.rounded_rectangle([2, 2, w - 2, h - 2], radius=10, outline=A(color, 235), width=6)
    layer.alpha_composite(im, (28, 15))
    s = scale_pop - (scale_pop - 1) * p
    paste(dst, layer, cx, cy, alpha=min(1, p * 1.4), scale=s, angle=angle)

# blink dot
def blink_dot(dst, x, y, t, color=RED, r=8, hz=1.6):
    a = 0.35 + 0.65 * (0.5 + 0.5 * math.sin(t * 6.28 * hz))
    layer = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.ellipse([x - r, y - r, x + r, y + r], fill=A(color, int(255 * a)))
    dst.alpha_composite(layer)
    paste_glow(dst, Image.new('RGBA', (4 * r, 4 * r), A(color, 255)), x, y, color, 8, 0.3 * a)

# wordmark typing (char reveal)
def type_line(dst, text, font, fill, x, y, t0, t, cps=28, align='left'):
    el = eoc((t - t0) / 0.3)
    if el <= 0: return 0
    n = int(len(text) * clamp01((t - t0) * cps))
    if n <= 0: return 0
    shown = text[:n]
    im = text_img(shown, font, fill)
    paste(dst, im, x + im.width / 2, y, alpha=el)
    # caret
    if n < len(text) and int(t * 3) % 2 == 0:
        d = ImageDraw.Draw(dst)
        d.line([x + im.width + 6, y - font.size * 0.38, x + im.width + 6, y + font.size * 0.28],
               fill=A(SKY, 220), width=3)
    return im.width

def polyline_progress(dst, pts, p, color, lw=4, dot=True):
    if p <= 0: return
    layer = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    total = sum(math.hypot(pts[i+1][0]-pts[i][0], pts[i+1][1]-pts[i][1]) for i in range(len(pts)-1))
    dist = total * p
    acc = 0
    last = pts[0]
    for i in range(len(pts) - 1):
        seg = math.hypot(pts[i+1][0]-pts[i][0], pts[i+1][1]-pts[i][1])
        if acc + seg <= dist:
            d.line([pts[i], pts[i+1]], fill=A(color, 235), width=lw, joint='curve')
            last = pts[i+1]
        else:
            u = (dist - acc) / seg
            if u > 0:
                last = (lerp(pts[i][0], pts[i+1][0], u), lerp(pts[i][1], pts[i+1][1], u))
                d.line([pts[i], last], fill=A(color, 235), width=lw, joint='curve')
            break
        acc += seg
    if dot:
        d.ellipse([last[0]-6, last[1]-6, last[0]+6, last[1]+6], fill=A(color, 255))
    dst.alpha_composite(layer)

# ------------------------------------------------------------------ scenes
def s0_problem(dst, tl):
    draw_particles(dst, tl, 0.5)
    # X-ray floating right
    X = xray_layer(470)
    zoom = 1.0 + 0.06 * (tl / 6.5)
    ang = math.sin(tl * 0.35) * 0.8
    a = eoc(tl / 0.8)
    paste_xray(dst, X, 1290, 520, alpha=a, scale=zoom, angle=ang)
    if a > 0.05:
        # heat blobs on lungs (film-relative)
        pulse = 0.75 + 0.25 * math.sin(tl * 2 * math.pi * 0.7)
        appear = eoc((tl - 1.9) / 0.8)
        if appear > 0:
            heat_blob(dst, 1290 - 78 * zoom, 520 - 30 * zoom, 74 * zoom * appear, 92 * zoom * appear, 0.72 * appear, pulse)
            heat_blob(dst, 1290 + 62 * zoom, 520 + 66 * zoom, 60 * zoom * appear, 78 * zoom * appear, 0.9 * appear, 0.9 + 0.1 * pulse)
        # scan sweep
        ph = (tl - 0.5) % 2.4 / 2.4
        if 0 <= ph <= 1 and tl > 0.5:
            ytop = 520 - 250 * zoom; ybot = 520 + 250 * zoom
            scanline(dst, int(1290 - 240 * zoom), int(1290 + 240 * zoom), lerp(ytop, ybot, eio(ph)))
        brackets(dst, int(1290 - 252 * zoom), int(520 - 252 * zoom), int(1290 + 252 * zoom),
                 int(520 + 252 * zoom), CYAN, 160, 30, 3, 1.2, tl)
    # HUD top-left
    fade_text(dst, 'PACS · EMERGENCY QUEUE', F(600, 24, mono=True), A(SLATE, 255), 84, 90, 0.6, tl)
    blink_dot(dst, 84 + 20, 150, tl)
    fade_text(dst, '143 STUDIES WAITING', F(500, 24, mono=True), A(RED, 235), 120, 158, 0.7, tl)
    fade_text(dst, 'CHEST X-RAY · PATIENT 4837 · 2026-03-14', F(500, 22, mono=True), A(SLATE2, 255),
              84, 986, 0.9, tl)
    # scrim for text legibility
    dst.alpha_composite(SCRIM, (0, 0))
    # title block
    chip(dst, 90, 300, 'RADIOLOGY AT SCALE', F(600, 24, mono=True), 1.0, tl)
    kinetic_line(dst, 'Every chest X-ray', F(800, 88), WHITE, 170, 430, 1.35, tl, glow=(56, 130, 250))
    kinetic_line(dst, 'holds a story.', F(800, 88), WHITE, 170, 540, 1.55, tl, glow=(56, 130, 250))
    fade_text(dst, '…and barely any time to read it.', F(400, 40), A(SOFT, 255), 170, 660, 3.0, tl, dy=18)

def s1_reveal(dst, tl):
    draw_particles(dst, tl, 0.9)
    D = 7.7
    # kicker
    fade_text(dst, 'INTRODUCING', F(600, 26, mono=True), A(SKY, 240), 960, 250, 0.25, tl,
              align='center', tracking=10)
    # lockup: mark flies from center, word slides right
    mark_h = 225.0
    mw = MARK.width * (mark_h / MARK.height)
    word_h = mark_h * 0.42
    ww = WORD.width * (word_h / WORD.height)
    gap = 56
    total = mw + gap + ww
    lx = 960 - total / 2          # lockup left
    mark_x_t = lx + mw / 2
    word_x_t = lx + mw + gap + ww / 2
    p = eoc(tl / 1.1)
    mark_x = lerp(960, mark_x_t, p); word_x = lerp(960, word_x_t, p)
    mark_a = eoc(tl / 0.7); word_a = eoc((tl - 0.25) / 0.8)
    # expanding rings behind mark early
    for (rt, ra) in [(0.15, 1), (0.75, 0.8)]:
        rp = (tl - rt) / 1.2
        if 0 < rp < 1:
            rr = 60 + 240 * eoc(rp)
            layer = Image.new('RGBA', (W, H), (0, 0, 0, 0))
            d = ImageDraw.Draw(layer)
            d.ellipse([mark_x_t - rr, 540 - rr, mark_x_t + rr, 540 + rr],
                      outline=A(SKY, int(120 * (1 - rp))), width=3)
            dst.alpha_composite(layer)
    mark_s = 0.8 + 0.2 * p
    word_s = 0.8 + 0.2 * word_a
    mark_im = MARK.resize((int(mw * mark_s), int(mark_h * mark_s)), Image.LANCZOS)
    word_im = WORD.resize((int(ww * max(word_s, 0.01)), int(word_h * max(word_s, 0.01))), Image.LANCZOS)
    if mark_a > 0:
        paste_glow(dst, mark_im, mark_x, 540, (56, 150, 250), 44, 0.5 * mark_a, alpha=mark_a)
        paste(dst, mark_im, mark_x, 540, alpha=mark_a)
    if word_a > 0:
        paste_glow(dst, word_im, word_x, 540, (56, 130, 250), 30, 0.35 * word_a, alpha=word_a)
        paste(dst, word_im, word_x, 540, alpha=word_a)
    # tagline
    fade_text(dst, 'MULTI-AGENT RADIOLOGY INTELLIGENCE', F(600, 30, mono=True), A(SKY, 235),
              960, 690, 2.3, tl, align='center', tracking=9)
    # 5-node pipeline strip
    nodes = ['GUARD', 'DETECT', 'TREND', 'REPORT', 'VALIDATE']
    y = 800
    x0, x1 = 660, 1260
    step = (x1 - x0) / 4
    lp = eoc((tl - 2.9) / 1.2)
    if lp > 0:
        layer = Image.new('RGBA', (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        d.line([x0, y, x0 + (x1 - x0) * lp, y], fill=A((70, 130, 230), 180), width=3)
        dst.alpha_composite(layer)
    for i, nname in enumerate(nodes):
        nx = x0 + i * step
        np_ = eoc((tl - 2.9 - i * 0.16) / 0.4)
        if np_ <= 0: continue
        layer = Image.new('RGBA', (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        r = 11
        d.ellipse([nx - r, y - r, nx + r, y + r], fill=A(BG, 255), outline=A(SKY, 255), width=3)
        dst.alpha_composite(layer)
        im = text_img(nname, F(500, 21, mono=True), A(SLATE, 255), tracking=3)
        paste(dst, im, nx, y + 38, alpha=np_)
    # subtle zoom drift handled by global scale at end of build
    return

def s2_beatA(layer, bt):
    kinetic_line(layer, 'Five agents. One pipeline.', F(800, 66), WHITE, 960, 190, 0.15, bt,
                 align='center', glow=(56, 130, 250))
    nodes = [('shield', '0 · GUARD'), ('scan', '1 · VISION'), ('trend', '1.5 · TREND'),
             ('doc', '2 · REPORT'), ('check', '3 · VALIDATE')]
    y = 470
    xs = [300 + i * 330 for i in range(5)]
    for i in range(4):
        segp = eoc((bt - 0.45 - i * 0.28) / 0.3)
        if segp <= 0: continue
        seg = Image.new('RGBA', (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(seg)
        x0 = xs[i] + 62; x1 = xs[i + 1] - 62
        d.line([x0, y, lerp(x0, x1, segp), y], fill=A((70, 130, 230), 200), width=3)
        layer.alpha_composite(seg)
    u = (bt - 0.4) / 3.0
    if 0 < u < 1:
        seg = Image.new('RGBA', (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(seg)
        px = lerp(xs[0], xs[4], eio(u))
        d.ellipse([px - 9, y - 9, px + 9, y + 9], fill=A(CYAN, 235))
        layer.alpha_composite(seg)
        paste_glow(layer, Image.new('RGBA', (60, 60), A(CYAN, 255)), px, y, CYAN, 14, 0.5)
    for i, (ik, label) in enumerate(nodes):
        lit = eoc((bt - 0.4 - i * 0.62) / 0.35)
        a = eoc((bt - 0.15 - i * 0.14) / 0.4)
        if a <= 0: continue
        box = Image.new('RGBA', (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(box)
        w_, h_ = 124, 124
        yy = y + (1 - a) * 26
        border = mixc((60, 90, 140), (56, 189, 248), lit)
        d.rounded_rectangle([xs[i] - w_/2, yy - h_/2, xs[i] + w_/2, yy + h_/2], radius=26,
                            fill=(16, 24, 46, int(235 * a)),
                            outline=A(border, int(255 * a)), width=3)
        layer.alpha_composite(box)
        icon(layer, ik, xs[i], yy, 30, mixc(SLATE, WHITE, lit), int(255 * a), 4)
        im = text_img(label, F(600, 23, mono=True), A(SOFT, 255), tracking=2)
        paste(layer, im, xs[i], y + 106, alpha=a)
    fade_text(layer, 'guard → vision → trend → report → validation', F(500, 24, mono=True),
              A(SLATE, 235), 960, 680, 1.9, bt, align='center')

def s2_beatB(dst, gt):
    chip(dst, 90, 130, 'AGENT 0 · GUARD', F(600, 24, mono=True), 0.15, gt)
    kinetic_line(dst, 'Invalid scans never', F(800, 62), WHITE, 170, 250, 0.2, gt, glow=(56, 130, 250))
    kinetic_line(dst, 'reach the pipeline.', F(800, 62), WHITE, 170, 350, 0.35, gt, glow=(56, 130, 250))
    # left card: MRI rejected
    pc = panel(dst, 150, 460, 360, 420, 0.5, gt, radius=24)
    if pc > 0:
        fade_text(dst, 'UPLOAD', F(600, 22, mono=True), A(SLATE, 255), 330, 505, 0.7, gt, align='center', tracking=4)
        icon(dst, 'mri', 330, 625, 62, SKY, 235, 5)
        fade_text(dst, 'BRAIN MRI', F(500, 24, mono=True), A(SOFT, 255), 330, 745, 0.9, gt, align='center')
        rp = eoc((gt - 1.2) / 0.4)
        if rp > 0:
            layer = Image.new('RGBA', (W, H), (0, 0, 0, 0))
            d = ImageDraw.Draw(layer)
            d.rounded_rectangle([150, 460, 510, 880], radius=24, outline=A(RED, int(200 * rp)), width=4)
            dst.alpha_composite(layer)
        stamp(dst, 330, 625, 'REJECTED', 1.45, gt, RED, angle=-8)
    # right card: CXR accepted
    pc2 = panel(dst, 560, 460, 360, 420, 1.0, gt, radius=24)
    if pc2 > 0:
        fade_text(dst, 'UPLOAD', F(600, 22, mono=True), A(SLATE, 255), 740, 505, 1.2, gt, align='center', tracking=4)
        X = xray_layer(190)
        paste_xray(dst, X, 740, 635, alpha=eoc((gt - 1.2) / 0.5) * 0.95, glow=False)
        fade_text(dst, 'CHEST X-RAY', F(500, 24, mono=True), A(SOFT, 255), 740, 745, 1.4, gt, align='center')
        gp = eoc((gt - 1.9) / 0.4)
        if gp > 0:
            layer = Image.new('RGBA', (W, H), (0, 0, 0, 0))
            d = ImageDraw.Draw(layer)
            d.rounded_rectangle([560, 460, 920, 880], radius=24, outline=A(GREEN, int(200 * gp)), width=4)
            dst.alpha_composite(layer)
        stamp(dst, 740, 635, 'ACCEPTED', 2.15, gt, GREEN, angle=-6)
    # checks list right — drawn triangle bullets (no glyph dependency)
    checks = ['modality check', 'anatomy check', 'OOD score 0.03']
    for i, c in enumerate(checks):
        p = eoc((gt - 1.6 - i * 0.3) / 0.4)
        if p <= 0: continue
        y = 560 + i * 58
        layer = Image.new('RGBA', (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        tri = 9
        d.polygon([(1030 - tri, y - tri), (1030 + tri, y), (1030 - tri, y + tri)],
                  fill=A(SKY, int(235 * p)))
        dst.alpha_composite(layer)
        im = text_img(c, F(500, 27, mono=True), A(SOFT, 255))
        paste(dst, im, 1052 + im.width / 2, y, alpha=p)
    flow_dots(dst, 960, 560, 1000, 560, gt, speed=0.5)

def s2_pipeline(dst, tl):
    draw_particles(dst, tl, 0.5)
    # ---- beat A: pipeline diagram, fades out 3.4 -> 3.8 (own layer, clean crossfade)
    if tl < 3.8:
        LA = Image.new('RGBA', (W, H), (0, 0, 0, 0))
        s2_beatA(LA, tl)
        if tl > 3.4:
            fa = 1 - eio((tl - 3.4) / 0.4)
            arr = np.array(LA)
            arr[..., 3] = (arr[..., 3] * fa).astype(np.uint8)
            LA = Image.fromarray(arr)
        dst.alpha_composite(LA)
    # ---- beat B: guard demo, starts 3.8 (beat A fully gone)
    if tl >= 3.8:
        s2_beatB(dst, tl - 3.8)

def s3_detection(dst, tl):
    draw_particles(dst, tl, 0.5)
    D = 8.4
    X = xray_layer(560)
    zoom = 1.0 + 0.05 * (tl / D)
    a = eoc(tl / 0.6)
    paste_xray(dst, X, 1285, 540, alpha=a, scale=zoom, glow_strength=0.7)
    if a > 0.05:
        pulse = 0.7 + 0.3 * math.sin(tl * 2 * math.pi * 0.6)
        app = eoc((tl - 1.4) / 0.9)
        if app > 0:
            heat_blob(dst, 1285 - 100 * zoom, 540 - 55 * zoom, 100 * zoom, 120 * zoom, 0.8 * app, pulse)
            heat_blob(dst, 1285 + 82 * zoom, 540 + 60 * zoom, 82 * zoom, 100 * zoom, 0.66 * app, 0.85 + 0.15 * pulse)
            heat_blob(dst, 1285 - 20 * zoom, 540 + 150 * zoom, 55 * zoom, 60 * zoom, 0.5 * app, 0.9 + 0.1 * pulse)
        ph = (tl - 0.8) % 2.6 / 2.6
        if 0 <= ph <= 1 and tl > 0.8:
            ytop = 540 - 280 * zoom; ybot = 540 + 280 * zoom
            scanline(dst, int(1285 - 270 * zoom), int(1285 + 270 * zoom), lerp(ytop, ybot, eio(ph)))
        brackets(dst, int(1285 - 282 * zoom), int(540 - 282 * zoom), int(1285 + 282 * zoom),
                 int(540 + 282 * zoom), CYAN, 170, 34, 3, 0.9, tl)
    chip(dst, 1075, 120, 'GRAD-CAM · EXPLAINABLE', F(600, 22, mono=True), 2.6, tl)
    dst.alpha_composite(SCRIM, (0, 0))
    chip(dst, 90, 130, 'AGENT 1 · VISION', F(600, 24, mono=True), 0.15, tl)
    kinetic_line(dst, '14 pathologies.', F(800, 70), WHITE, 170, 260, 0.35, tl, glow=(56, 130, 250))
    fade_text(dst, 'Calibrated. Explainable.', F(600, 40), A(SKY, 250), 170, 350, 0.95, tl, dy=18)
    rows = [('Cardiomegaly', 92), ('Pleural Effusion', 87), ('Pulmonary Edema', 71),
            ('Consolidation', 64), ('Atelectasis', 58), ('Pneumothorax', 12)]
    for i, (label, val) in enumerate(rows):
        t0 = 1.7 + i * 0.42
        p = eoc((tl - t0) / 0.5)
        if p <= 0: continue
        y = 460 + i * 76
        color = SKY if val > 50 else SLATE
        im = text_img(label, F(500, 30), A(WHITE, 255))
        paste(dst, im, 170 + im.width / 2, y, alpha=p)
        hbar(dst, 170, y + 26, 430, 10, eoc((tl - t0 - 0.15) / 1.0), color)
        counter(dst, lambda pp, v=val: f'{int(round(v * pp))}%', t0 + 0.15, tl, 1.0,
                F(700, 28, mono=True), A(color, 255), 640, y, align='left')

def s4_trend(dst, tl):
    draw_particles(dst, tl, 0.5)
    D = 7.1
    chip(dst, 90, 120, 'AGENT 1.5 · TREND COMPARATOR', F(600, 24, mono=True), 0.1, tl)
    kinetic_line(dst, 'Grounded in patient history.', F(800, 60), WHITE, 170, 230, 0.25, tl, glow=(56, 130, 250))
    conds = [('Pleural Effusion', 22, 87, 'worse'), ('Pulmonary Edema', 40, 38, 'stable'),
             ('Consolidation', 55, 21, 'better')]
    dcol = {'worse': RED, 'stable': SLATE, 'better': GREEN}
    dsign = {'worse': '▲', 'stable': '◆', 'better': '▼'}
    dlabel = {'worse': 'WORSENING', 'stable': 'STABLE', 'better': 'RESOLVING'}
    # PRIOR card
    p1 = panel(dst, 130, 360, 430, 470, 0.6, tl)
    if p1 > 0:
        fade_text(dst, 'PRIOR · 2025', F(600, 23, mono=True), A(SLATE, 255), 345, 405, 0.8, tl, align='center', tracking=5)
        for i, (name, v0, v1, d) in enumerate(conds):
            t0 = 1.0 + i * 0.25
            pp = eoc((tl - t0) / 0.5)
            if pp <= 0: continue
            y = 480 + i * 112
            im = text_img(name, F(500, 27), A(SOFT, 255))
            paste(dst, im, 170 + im.width / 2, y, alpha=pp)
            hbar(dst, 170, y + 34, 350, 10, eoc((tl - t0 - 0.1) / 0.8) * v0 / 100, SLATE2, head_glow=False)
            vm = text_img(f'{v0}%', F(600, 25, mono=True), A(SLATE, 255))
            paste(dst, vm, 540 - vm.width / 2, y + 18, alpha=pp)  # right-aligned inside card
    # CURRENT card
    p2 = panel(dst, 640, 360, 430, 470, 0.85, tl, border=A((80, 150, 240), 200))
    if p2 > 0:
        fade_text(dst, 'CURRENT · 2026', F(600, 23, mono=True), A(SKY, 255), 855, 405, 1.05, tl, align='center', tracking=5)
        for i, (name, v0, v1, d) in enumerate(conds):
            t0 = 1.35 + i * 0.25
            pp = eoc((tl - t0) / 0.5)
            if pp <= 0: continue
            y = 480 + i * 112
            im = text_img(name, F(500, 27), A(WHITE, 255))
            paste(dst, im, 680 + im.width / 2, y, alpha=pp)
            hbar(dst, 680, y + 34, 350, 10, eoc((tl - t0 - 0.1) / 0.8) * v1 / 100,
                 dcol[d] if d != 'stable' else SLATE)
            vm = text_img(f'{v1}%', F(600, 25, mono=True), A(dcol[d], 255))
            paste(dst, vm, 1050 - vm.width / 2, y + 18, alpha=pp)  # right-aligned inside card
    # arrow between
    flow_dots(dst, 575, 595, 640, 595, tl - 1.0, speed=0.4)
    # chart panel right
    p3 = panel(dst, 1150, 360, 620, 470, 1.3, tl, border=A((80, 150, 240), 160))
    if p3 > 0:
        fade_text(dst, 'PROGRESSION', F(600, 23, mono=True), A(SLATE, 255), 1460, 405, 1.5, tl, align='center', tracking=5)
        gx0, gx1 = 1210, 1700
        gy0, gy1 = 450, 700
        layer = Image.new('RGBA', (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        d.line([gx0, gy1, gx1, gy1], fill=A(SLATE2, 130), width=2)
        d.line([gx0, gy0, gx0, gy1], fill=A(SLATE2, 130), width=2)
        dst.alpha_composite(layer)
        chart_p = eoc((tl - 1.7) / 1.6)
        for (name, v0, v1, d) in conds:
            y0v = gy1 - (v0 / 100) * (gy1 - gy0) * 0.85 - 12
            y1v = gy1 - (v1 / 100) * (gy1 - gy0) * 0.85 - 12
            mid = (y0v + y1v) / 2 - (18 if d == 'worse' else -18 if d == 'better' else 0)
            pts = [(gx0 + 10, y0v), (lerp(gx0, gx1, 0.5), mid), (gx1 - 10, y1v)]
            polyline_progress(dst, pts, chart_p, dcol[d], 4)
        for i, (name, v0, v1, d) in enumerate(conds):
            t0 = 3.4 + i * 0.3
            pp = eoc((tl - t0) / 0.4)
            if pp <= 0: continue
            y = 745 + i * 0
            im = text_img(f'{dsign[d]} {name}  {dlabel[d]}', F(600, 24, mono=True), A(dcol[d], 255), tracking=2)
            # place stacked to the right of cards bottom
            paste(dst, im, 1190 + im.width / 2, 738 - (1 - pp) * 12 + i * 34 - 20, alpha=pp)
    fade_text(dst, 'deterministic · longitudinal · zero hallucination', F(500, 23, mono=True),
              A(SLATE, 235), 960, 960, 4.6, tl, align='center')

def s5_validate(dst, tl):
    draw_particles(dst, tl, 0.5)
    D = 8.0
    chip(dst, 90, 110, 'AGENTS 2 & 3 · REPORT + VALIDATOR', F(600, 24, mono=True), 0.1, tl)
    kinetic_line(dst, 'Written by AI. Verified by AI.', F(800, 58), WHITE, 170, 210, 0.25, tl, glow=(56, 130, 250))
    # report card
    p1 = panel(dst, 130, 330, 780, 560, 0.5, tl)
    if p1 > 0:
        layer = Image.new('RGBA', (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        d.rounded_rectangle([130, 330, 910, 384], radius=16, fill=(24, 40, 72, 235))
        dst.alpha_composite(layer)
        fade_text(dst, 'CLINICAL REPORT — FINDINGS', F(600, 23, mono=True), A(SKY, 255),
                  162, 360, 0.7, tl, tracking=3)
        lines = [('Cardiomegaly with bilateral pleural effusions.', 1.2),
                 ('Mild pulmonary edema. No consolidation.', 2.2),
                 ('No pneumothorax. Support devices unchanged.', 3.2)]
        for i, (txt, t0) in enumerate(lines):
            type_line(dst, txt, F(400, 29), A(SOFT, 245), 162, 448 + i * 62, t0, tl, cps=30)
        fade_text(dst, 'IMPRESSION', F(600, 22, mono=True), A(SLATE, 255), 162, 660, 4.0, tl, tracking=4)
        type_line(dst, 'Congestive heart failure exacerbation.', F(600, 30), A(SKY, 255), 162, 716, 4.15, tl, cps=30)
        # PDF seal — drawn checkmark (no glyph dependency)
        seal_p = eoc((tl - 6.2) / 0.4)
        if seal_p > 0:
            layer = Image.new('RGBA', (W, H), (0, 0, 0, 0))
            d = ImageDraw.Draw(layer)
            d.rounded_rectangle([700, 770, 878, 830], radius=12, outline=A(GREEN, int(220 * seal_p)), width=3)
            dst.alpha_composite(layer)
            tv = text_img('VALIDATED', F(600, 22, mono=True), A(GREEN, 255))
            pd = text_img('PDF', F(600, 22, mono=True), A(GREEN, 255))
            cw = 34  # checkmark slot
            total = tv.width + cw + pd.width
            x0 = 789 - total / 2
            paste(dst, tv, x0 + tv.width / 2, 800, alpha=seal_p)
            paste(dst, pd, x0 + tv.width + cw + pd.width / 2, 800, alpha=seal_p)
            layer = Image.new('RGBA', (W, H), (0, 0, 0, 0))
            d = ImageDraw.Draw(layer)
            cxm = x0 + tv.width + cw / 2
            d.line([cxm - 9, 800, cxm - 2, 800 + 9], fill=A(GREEN, int(255 * seal_p)), width=4)
            d.line([cxm - 2, 800 + 9, cxm + 11, 800 - 8], fill=A(GREEN, int(255 * seal_p)), width=4)
            dst.alpha_composite(layer)
    # flow between
    flow_dots(dst, 930, 610, 1010, 610, tl - 1.5, speed=0.55, n=4)
    # validator card
    p2 = panel(dst, 1030, 330, 740, 560, 0.8, tl, border=A((90, 160, 245), 190))
    if p2 > 0:
        layer = Image.new('RGBA', (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        d.rounded_rectangle([1030, 330, 1770, 384], radius=16, fill=(38, 26, 62, 235))
        dst.alpha_composite(layer)
        fade_text(dst, 'AGENT 3 · AUTONOMOUS VALIDATOR', F(600, 23, mono=True), A(AMBER, 255),
                  1062, 360, 1.0, tl, tracking=3)
        rows = [(2.0, 'check', 'Findings match predictions', GREEN),
                (2.6, 'check', 'Negation logic verified', GREEN),
                (3.4, 'alert', 'Omission: Atelectasis', AMBER),
                (5.6, 'check', 'Self-corrected · Atelectasis added', GREEN),
                (6.6, 'check', 'LLM-judge pass · report sealed', GREEN)]
        # row 3 flips to row 4
        for (t0, ik, txt, col) in rows:
            if t0 == 5.6:
                fade = 1.0  # replaces alert row visually at same slot
            p = eoc((tl - t0) / 0.45)
            if p <= 0: continue
            idx = 2 if t0 == 5.6 else (2 if t0 == 3.4 else (0 if t0 == 2.0 else 1 if t0 == 2.6 else 3))
            y = 452 + idx * 84
            if t0 == 3.4 and tl > 5.6:
                continue
            icon(dst, ik, 1090, y, 20, col, int(255 * p), 4)
            im = text_img(txt, F(500, 27), A(col, 255))
            paste(dst, im, 1130 + im.width / 2, y, alpha=p)
        fade_text(dst, 'layer 1: rules & negation  ·  layer 2: LLM-as-a-judge', F(500, 23, mono=True),
                  A(SLATE, 240), 1400, 812, 4.4, tl, align='center')

def s6_outro(dst, tl):
    draw_particles(dst, tl + 20, 1.0)
    D = 9.0
    p = eoc(tl / 1.0)
    lock_h = 250.0
    lw = LOGO.width * (lock_h / LOGO.height)
    im = LOGO.resize((int(lw), int(lock_h)), Image.LANCZOS)
    s = 0.94 + 0.06 * p + 0.02 * (tl / D)
    glow_pulse = 0.45 + 0.15 * math.sin(tl * 2 * math.pi * 0.25)
    if p > 0:
        paste_glow(dst, im, 960, 460, (56, 130, 250), 46, glow_pulse * p)
        paste(dst, im, 960, 460, alpha=p, scale=s)
    kinetic_line(dst, 'Faster reads.', F(600, 46), A(SOFT, 255), 960, 620, 1.9, tl, align='center')
    kinetic_line(dst, 'Grounded reports.', F(600, 46), A(SOFT, 255), 960, 684, 2.5, tl, align='center')
    kinetic_line(dst, 'Safer decisions.', F(600, 46), A(SOFT, 255), 960, 748, 3.1, tl, align='center')
    # divider
    dp = eoc((tl - 4.2) / 0.6)
    if dp > 0:
        layer = Image.new('RGBA', (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        wln = 460 * dp
        d.line([960 - wln, 828, 960 + wln, 828], fill=A(SLATE2, 160), width=2)
        dst.alpha_composite(layer)
    fade_text(dst, 'MULTI-AGENT RADIOLOGY INTELLIGENCE', F(600, 26, mono=True), A(SLATE, 240),
              960, 872, 4.8, tl, align='center', tracking=8)
    fade_text(dst, 'github.com/Youssef-Khalfaoui/MedVision', F(500, 24, mono=True), A(SKY, 230),
              960, 922, 5.3, tl, align='center')

SCENE_FNS = [s0_problem, s1_reveal, s2_pipeline, s3_detection, s4_trend, s5_validate, s6_outro]
ORBS = {
    's0_problem':   [(1250, 480, 700, (30, 80, 190), 60), (300, 700, 500, (20, 50, 120), 45)],
    's1_reveal':    [(960, 540, 620, (25, 70, 170), 55), (600, 260, 380, (18, 44, 110), 40)],
    's2_pipeline':  [(960, 480, 640, (28, 72, 170), 50), (1450, 700, 460, (18, 44, 110), 40)],
    's3_detection': [(1300, 540, 700, (30, 84, 195), 62), (250, 300, 460, (18, 44, 110), 40)],
    's4_trend':     [(860, 560, 640, (26, 66, 160), 48), (1500, 400, 420, (18, 44, 110), 40)],
    's5_validate':  [(960, 560, 660, (26, 66, 160), 50), (1500, 300, 420, (20, 50, 120), 40)],
    's6_outro':     [(960, 470, 700, (24, 62, 150), 58), (500, 800, 420, (18, 44, 110), 42)],
}

def build_frame(t):
    si = 0
    for i in range(len(SCENES)):
        if SCENES[i]['start'] <= t < ENDS[i]:
            si = i; break
    else:
        si = len(SCENES) - 1
    sc = SCENES[si]
    name = sc['name']
    tl = t - sc['start']
    D = ENDS[si] - sc['start']
    dst = scene_bg(name, ORBS[name]).copy()
    SCENE_FNS[si](dst, tl)
    # scene fades
    fin = 0.42
    if si == 0:
        fade_in = eoc(t / 0.6)
        dst = Image.blend(BLACK, dst, fade_in)
    else:
        p = eoc(tl / fin)
        if p < 1: dst = Image.blend(FLAT, dst, p)
    if si < len(SCENES) - 1:
        rem = D - tl
        if rem < 0.32:
            dst = Image.blend(FLAT, dst, eio(rem / 0.32))
    return dst

# ------------------------------------------------------------------ render loop
def render_scene(si, out=None):
    sc = SCENES[si]
    os.makedirs(SEG_DIR, exist_ok=True)
    seg = out or os.path.join(SEG_DIR, f'{si:02d}_{sc["name"]}.mp4')
    if os.path.exists(seg) and os.path.getsize(seg) > 10000:
        print(f'  segment exists, skipping: {seg}', flush=True)
        return
    f0 = int(round(sc['start'] * FPS))
    f1 = int(round(ENDS[si] * FPS))
    cmd = [FF, '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24',
           '-s', f'{W}x{H}', '-r', str(FPS), '-i', 'pipe:0',
           '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '18',
           '-pix_fmt', 'yuv420p', seg]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.DEVNULL)
    for fi in range(f0, f1):
        frame = build_frame(fi / FPS)
        proc.stdin.write(frame.convert('RGB').tobytes())
        if fi % 60 == 0:
            print(f'  [{sc["name"]}] frame {fi}/{f1}', flush=True)
    proc.stdin.close()
    proc.wait()
    print(f'  segment done: {seg} (rc={proc.returncode})', flush=True)

def probe(stamps, outdir='preview'):
    os.makedirs(os.path.join(ROOT, 'promo_video', outdir), exist_ok=True)
    for (si, tl) in stamps:
        t = SCENES[si]['start'] + tl
        fr = build_frame(t)
        p = os.path.join(ROOT, 'promo_video', outdir, f'probe_s{si}_{tl:04.1f}.png')
        fr.convert('RGB').save(p)
        print('saved', p)

if __name__ == '__main__':
    args = sys.argv[1:]
    if args and args[0] == '--probe':
        stamps = []
        for spec in args[1].split(','):
            s, tl = spec.split(':'); stamps.append((int(s), float(tl)))
        probe(stamps)
    else:
        only = [int(x) for x in args] if args else range(len(SCENES))
        for si in only:
            render_scene(si)
