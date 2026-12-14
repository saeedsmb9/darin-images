# Darin studio: square copy for Salla (v216).
# usage: python3 -I sq.py <in> <out.jpg> [trim|fit]
#  trim (default): product on a plain background -> centred on a 1500x1500 canvas of that same background colour,
#                  6% margin on every side (nothing is ever cut off).
#                  If the background is not plain (raw phone photo, scene), it switches to "bleed" automatically.
#  fit: designed images (size charts, info cards): no trimming, placed whole on a square canvas of their edge colour.
#  bleed (automatic): the whole photo, uncut, over a soft blurred enlargement of itself, so no flat band shows.
import sys
from PIL import Image, ImageChops, ImageStat, ImageOps, ImageFilter
SIZE, MARGIN, TOL = 1500, 0.06, 18
src, dst = sys.argv[1], sys.argv[2]
mode = sys.argv[3] if len(sys.argv) > 3 else 'trim'
im = Image.open(src)
im = ImageOps.exif_transpose(im)
if im.mode in ('RGBA', 'LA', 'P'):
    im = im.convert('RGBA'); bgw = Image.new('RGBA', im.size, (255, 255, 255, 255)); bgw.alpha_composite(im); im = bgw
im = im.convert('RGB')
w, h = im.size; k = max(4, min(w, h) // 40); px = []
for (x, y) in [(0, 0), (w - k, 0), (0, h - k), (w - k, h - k)]:
    st = ImageStat.Stat(im.crop((x, y, x + k, y + k))); px.append((st.median, st.stddev))
bg = tuple(int(sorted(p[0][c] for p in px)[1]) for c in range(3))
spread = max(max(p[0][c] for p in px) - min(p[0][c] for p in px) for c in range(3))  # corners disagree -> not a plain background
noisy = max(max(p[1]) for p in px)                                                    # textured corners -> not a plain background
plain = spread <= 14 and noisy <= 10
if mode == 'trim':
    bb = None
    if plain:
        diff = ImageChops.difference(im, Image.new('RGB', im.size, bg)).convert('L').point(lambda v: 255 if v > TOL else 0)
        bb = diff.getbbox()
        if bb and (bb[2] - bb[0]) >= 0.97 * w and (bb[3] - bb[1]) >= 0.97 * h:
            bb = None  # product fills the frame edge to edge: treat as full-bleed
    if bb:
        pad = max(2, round(max(w, h) * 0.004)); bb = (max(0, bb[0] - pad), max(0, bb[1] - pad), min(w, bb[2] + pad), min(h, bb[3] + pad))
        im = im.crop(bb); inner = SIZE * (1 - 2 * MARGIN)
    elif plain:
        inner = SIZE  # plain background but nothing to trim: fit whole on the same colour
    else:
        mode = 'bleed'
if mode == 'fit':
    inner = SIZE
if mode == 'bleed':
    out = ImageOps.fit(im, (SIZE, SIZE), Image.LANCZOS).filter(ImageFilter.GaussianBlur(SIZE // 25))
    inner = SIZE
else:
    out = Image.new('RGB', (SIZE, SIZE), bg)
s = inner / max(im.size)
im = im.resize((max(1, round(im.width * s)), max(1, round(im.height * s))), Image.LANCZOS)
out.paste(im, ((SIZE - im.width) // 2, (SIZE - im.height) // 2))
out.save(dst, 'JPEG', quality=90)
print('SQ_OK', mode, bg, im.size)
