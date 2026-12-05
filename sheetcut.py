#!/usr/bin/env python3
"""sheetcut.py - sticker-sheet order pipeline (Xicheng Lee).

Turn one generated 3x2 character sheet on a black background into six
transparent PNGs, and sanity-check each panel before anything ships.

Usage:
  python3 sheetcut.py SHEET.png --outdir OUT [--rows 3] [--cols 2]
                      [--tol 24] [--pad 8] [--min-cov 0.03]

NOTE: check the sheet's real layout first. iLands sheets have landed both
3x2 and 2x3 - look at the image before trusting the default grid.

What it does:
  1. flood-fills the black BACKGROUND (seeded from the border) to transparent,
     leaving interior black (eyes, outlines) opaque
  2. crops the rows*cols grid cells (with a small pad) and trims each cell to
     its figure's content bbox
  3. prints per-cell coverage + bbox; flags EMPTY (no figure) and
     TRIM (figure touches the sheet border = likely cut off)

Exit code 1 if any panel is EMPTY, else 0.
"""
import argparse
import os
import sys

import numpy as np
from PIL import Image
from collections import deque


def flood_bg_to_alpha(rgb, tol):
    """Seed a BFS from the border on near-black pixels; alpha 0 there."""
    h, w, _ = rgb.shape
    dark = (rgb.max(axis=2) <= tol)
    bg = np.zeros((h, w), dtype=bool)
    dq = deque()
    for x in range(w):
        for y in (0, h - 1):
            if dark[y, x] and not bg[y, x]:
                bg[y, x] = True
                dq.append((y, x))
    for y in range(h):
        for x in (0, w - 1):
            if dark[y, x] and not bg[y, x]:
                bg[y, x] = True
                dq.append((y, x))
    while dq:
        y, x = dq.popleft()
        for ny, nx in ((y - 1, x), (y + 1, x), (y, x - 1), (y, x + 1)):
            if 0 <= ny < h and 0 <= nx < w and dark[ny, nx] and not bg[ny, nx]:
                bg[ny, nx] = True
                dq.append((ny, nx))
    return bg


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("sheet")
    ap.add_argument("--outdir", required=True)
    ap.add_argument("--rows", type=int, default=3)
    ap.add_argument("--cols", type=int, default=2)
    ap.add_argument("--tol", type=int, default=24)
    ap.add_argument("--pad", type=int, default=8)
    ap.add_argument("--min-cov", type=float, default=0.03)
    a = ap.parse_args()

    im = Image.open(a.sheet).convert("RGB")
    rgb = np.asarray(im)
    h, w, _ = rgb.shape

    bg = flood_bg_to_alpha(rgb, a.tol)
    rgba = np.dstack([rgb, np.where(bg, 0, 255).astype(np.uint8)])
    os.makedirs(a.outdir, exist_ok=True)
    Image.fromarray(rgba, "RGBA").save(os.path.join(a.outdir, "sheet_transparent.png"))

    # grid cells -> trim each to its figure's content bbox
    letters = {2: "TM", 3: "TMB"}.get(a.rows, "TMLB"[:a.rows])
    col_labels = {2: "LR", 3: "LMR"}.get(a.cols, "LMNOP"[:a.cols])
    ph, pw = h / a.rows, w / a.cols
    bad = []
    print(f"sheet {a.sheet} {w}x{h}  grid {a.cols}x{a.rows}")
    for r in range(a.rows):
        for c in range(a.cols):
            name = letters[r] + col_labels[c]
            y0, y1 = max(0, int(r * ph) - a.pad), min(h, int((r + 1) * ph) + a.pad)
            x0, x1 = max(0, int(c * pw) - a.pad), min(w, int((c + 1) * pw) + a.pad)
            cell = rgba[y0:y1, x0:x1]
            ys, xs = np.where(cell[:, :, 3] > 0)
            if len(ys) == 0:
                print(f"  {name}: EMPTY (no figure)")
                bad.append(name)
                continue
            bx0, by0 = x0 + int(xs.min()), y0 + int(ys.min())
            bx1, by1 = x0 + int(xs.max()) + 1, y0 + int(ys.max()) + 1
            bx0 = max(0, bx0 - a.pad); by0 = max(0, by0 - a.pad)
            bx1 = min(w, bx1 + a.pad); by1 = min(h, by1 + a.pad)
            panel = rgba[by0:by1, bx0:bx1]
            cov = float((panel[:, :, 3] > 0).mean())
            edge = (bx0 == 0 or by0 == 0 or bx1 == w or by1 == h)
            tag = "ok" if cov >= a.min_cov else "EMPTY"
            if tag == "EMPTY":
                bad.append(name)
            elif edge:
                tag = "TRIM"
            print(f"  {name}: cov={cov:.3f} bbox=({bx0},{by0},{bx1},{by1}) {tag}")
            Image.fromarray(panel, "RGBA").save(os.path.join(a.outdir, name + ".png"))

    if bad:
        print("FAIL empty cells:", ",".join(bad))
        return 1
    print("OK all cells have a figure")
    return 0


if __name__ == "__main__":
    sys.exit(main())
