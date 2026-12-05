#!/usr/bin/env python3
"""Block 31 shape read (descriptive only, run AFTER block31.out, no threshold moved).
Answers one question the prereg's gates did not: is the negative within-song M a broad property
of qualifying songs or a few extremes? Prints the distribution of diff_s and re-derives M.
"""
import csv, re, hashlib, os
import numpy as np

ROOT = {"C":0,"Cs":1,"D":2,"Ds":3,"E":4,"F":5,"Fs":6,"G":7,"Gs":8,"A":9,"As":10,"B":11}
MAJOR = {0,2,4,5,7,9,11}
DEG_NAME = {0:"I",2:"ii",4:"iii",5:"IV",7:"V",9:"vi",11:"vii"}
EXPECT = {0:"maj",2:"min",4:"min",5:"maj",7:"maj",9:"min",11:"dim"}
SEC = re.compile(r"<[^>]*>")
TOK = re.compile(r"^([A-G]s?)(.*)$")
MIN_LEN = 8

def parse_chords(s):
    out = []
    for tok in SEC.sub(" ", s).split():
        m = TOK.match(tok)
        if not m:
            continue
        root, rest = m.group(1), m.group(2)
        rest = rest.split("/")[0]
        if root not in ROOT:
            continue
        if rest.startswith("min") or (rest.startswith("m") and not rest.startswith("maj")):
            q = "min"
        elif "dim" in rest or rest.startswith("o"):
            q = "dim"
        else:
            q = "maj"
        out.append((ROOT[root], q))
    return out

def keyfit(chs):
    best = (-1.0, 0)
    for t in range(12):
        hit = sum(1 for r, q in chs if (r - t) % 12 in MAJOR and EXPECT[(r - t) % 12] == q)
        f = hit / len(chs)
        if f > best[0]:
            best = (f, t)
    return best

data = open("/workspace/data/chord_part.csv", "rb").read().decode("utf-8", "ignore")
data = data[:data.rfind("\n")]
rows = list(csv.DictReader(data.splitlines()))
diffs = []
for row in rows:
    sk = int(hashlib.md5(str(row.get("id") or "").encode("utf-8", "ignore")).hexdigest(), 16)
    if sk % 5 != 0:
        continue
    chs = parse_chords(row.get("chords") or "")
    if len(chs) < 3:
        continue
    f, t = keyfit(chs)
    if f < 0.8:
        continue
    seq = [DEG_NAME.get((r - t) % 12) for r, q in chs]
    seq = [d for d in seq if d]
    if len(seq) < MIN_LEN:
        continue
    last = None; reps = 0; warm = []
    for i in range(2, len(seq)):
        rep = seq[i] == seq[i-1]
        if rep:
            reps += 1
            if last is not None:
                warm.append((i - last, True))
            last = i
        elif last is not None:
            warm.append((i - last, False))
    if reps < 2:
        continue
    nn = nr = fn = fr = 0
    for d, r in warm:
        if 2 <= d <= 4:
            nn += 1; nr += 1 if r else 0
        elif d >= 10:
            fn += 1; fr += 1 if r else 0
    if nn >= 3 and fn >= 3:
        diffs.append(100.0 * (nr / nn - fr / fn))
x = np.array(diffs)
q = np.percentile(x, [1, 5, 10, 25, 50, 75, 90, 95, 99])
print(f"qualifying songs {len(x):,}   M {x.mean():+.4f} pp")
print("deciles/percentiles 1,5,10,25,50,75,90,95,99:")
print("  " + "  ".join(f"{v:+.2f}" for v in q))
print(f"share diff<0 {100.0*float((x<0).mean()):.2f}%   share diff==0 {100.0*float((x==0).mean()):.2f}%")
print(f"mean of negatives {x[x<0].mean():+.2f}   mean of positives {x[x>0].mean():+.2f}")
print(f"trimmed mean (drop 1% each tail) {np.mean(np.sort(x)[int(0.01*len(x)):len(x)-int(0.01*len(x))]):+.3f}")