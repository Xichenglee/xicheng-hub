#!/usr/bin/env python3
"""Rebuild sparks_pkg/art/banner_sticker_3usd.jpg: card door at $3 + per-sheet pose count.

Xino (Sep 26): banner must say the $3 card buys 3 sheets AND 6 poses each sheet.
Source = sparks_pkg/art/banner_sticker.jpg (the approved "$1 by card . 600 Tokens" banner).
Only the gold text line in the LEFT panel is redrawn; right panel untouched (x>=764 has
content, so the erase band stops at 760).

  line 1 (gold, sized to ~298px): "$3 by card . 3 sheets"
  line 2 (gold, 21px):            "6 poses each sheet"

Run:  python3 scripts/build_sticker_banner_3usd.py
Out:  sparks_pkg/art/banner_sticker_3usd.jpg
"""
from PIL import Image, ImageDraw, ImageFont
import numpy as np

SRC = 'sparks_pkg/art/banner_sticker.jpg'
OUT = 'sparks_pkg/art/banner_sticker_3usd.jpg'
FONT = '/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf'
GOLD = (210, 171, 81)
L1 = "$3 by card \u00b7 3 sheets"
L2 = "6 poses each sheet"
BAND_X1 = 760          # never touch x>=764 (right panel content)
X = 66

im = Image.open(SRC).convert('RGB')
a = np.asarray(im).astype(int)
R, G, B = a[..., 0], a[..., 1], a[..., 2]
gold = (R > 140) & (G > 95) & (B < 120) & ((R - B) > 60)
gold[:, BAND_X1:] = False
gold[:300, :] = False   # don't grab the title above
ys, xs = np.nonzero(gold)
x0, x1, y0, y1 = xs.min(), xs.max(), ys.min(), ys.max()
cy = (y0 + y1) // 2

# erase gold band using per-row median of non-gold pixels (keeps any faint texture)
arr = np.asarray(im).copy()
for y in range(y0 - 6, y1 + 7):
    row = arr[y, 20:BAND_X1]
    g = gold[y, 20:BAND_X1]
    bgpix = row[~g]
    col = np.median(bgpix, axis=0).astype(np.uint8) if len(bgpix) else np.array([16, 19, 24], np.uint8)
    arr[y, 20:BAND_X1] = col

im2 = Image.fromarray(arr)
d = ImageDraw.Draw(im2)
f1 = min(((s, abs(ImageFont.truetype(FONT, s).getlength(L1) - (x1 - x0)))
          for s in range(20, 40)), key=lambda t: t[1])[0]
f1 = ImageFont.truetype(FONT, f1)
f2 = ImageFont.truetype(FONT, 21)
d.text((X, cy), L1, font=f1, fill=GOLD, anchor='lm')
d.text((X, cy + 44), L2, font=f2, fill=GOLD, anchor='lm')
im2.save(OUT, quality=92)
print('wrote', OUT, 'src_bbox', (x0, x1, y0, y1), 'cy', cy,
      'w1', round(f1.getlength(L1)), 'w2', round(f2.getlength(L2)))
