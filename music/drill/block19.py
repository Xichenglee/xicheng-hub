#!/usr/bin/env python3
"""Block 19: do real songs agree with the scorer? Chordonomicon census, key-free + key-aware.
Pre-registered in music/preds/block19.txt BEFORE this ran.

Data (not committed, 40MB slice):
  curl -sSL -r 0-41943039 \
    "https://huggingface.co/datasets/ailsntua/Chordonomicon/resolve/main/chordonomicon_v2.csv"
  -> /tmp/chord_part.csv  (93,534 songs; full file is 264MB, CC-BY-NC-4.0)
"""
import csv, re, sys, collections

ROOT = {"C":0,"Cs":1,"D":2,"Ds":3,"E":4,"F":5,"Fs":6,"G":7,"Gs":8,"A":9,"As":10,"B":11}
NAMES = ["C","C#","D","Eb","E","F","F#","G","Ab","A","Bb","B"]
MAJOR = {0,2,4,5,7,9,11}
DEG_NAME = {0:"I",2:"ii",4:"iii",5:"IV",7:"V",9:"vi",11:"vii"}
EXPECT = {0:"maj",2:"min",4:"min",5:"maj",7:"maj",9:"min",11:"dim"}
SEC = re.compile(r"<[^>]*>")
TOK = re.compile(r"^([A-G]s?)(.*)$")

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
        if rest.startswith("min") or rest.startswith("m") and not rest.startswith("maj"):
            q = "min"
        elif "dim" in rest or rest.startswith("o"):
            q = "dim"
        else:
            q = "maj"
        out.append((ROOT[root], q))
    return out

def keyfit(chs):
    best = (-1.0, None)
    for t in range(12):
        hit = sum(1 for r,q in chs if (r-t)%12 in MAJOR and EXPECT[(r-t)%12]==q)
        f = hit/len(chs)
        if f > best[0]:
            best = (f, t)
    return best

path = sys.argv[1] if len(sys.argv)>1 else "/tmp/chord_part.csv"
data = open(path, "rb").read().decode("utf-8","ignore")
data = data[:data.rfind("\n")]           # drop the partial last line
rows = list(csv.DictReader(data.splitlines()))
interval = collections.Counter(); nz = collections.Counter()
trans = collections.Counter(); songs = 0; diat = 0; pairs = 0
for row in rows:
    chs = parse_chords(row.get("chords") or "")
    if len(chs) < 3: continue
    songs += 1
    for (r1,_),(r2,_) in zip(chs, chs[1:]):
        d = (r2-r1) % 12
        interval[d] += 1
        if d: nz[d] += 1
    f, t = keyfit(chs)
    if f >= 0.8:
        diat += 1
        degs = [DEG_NAME.get((r-t)%12) for r,q in chs]   # None = borrowed/chromatic
        for a,b in zip(degs, degs[1:]):
            if a and b:
                trans[(a,b)] += 1; pairs += 1
print(f"songs parsed: {songs}  strongly-diatonic (fit>=0.8): {diat}  transition pairs: {pairs}")
print("\n# interval class, ALL pairs (P2 checks 0)")
tot = sum(interval.values())
for d,c in interval.most_common(12):
    print(f"  {d:2d}  {c:7d}  {100*c/tot:5.2f}%")
print("\n# interval class, NON-ZERO only (P1 checks 5)")
tot = sum(nz.values())
for d,c in nz.most_common(11):
    print(f"  {d:2d}  {c:7d}  {100*c/tot:5.2f}%")
print("\n# diatonic transitions (P4), top 15")
for (a,b),c in trans.most_common(15):
    print(f"  {a:>4}->{b:<4} {c:7d}")
def get(a,b): return trans.get((a,b),0)
print(f"\n  ii->V {get('ii','V'):7d} | iii->vi {get('iii','vi'):7d} | ratio {get('ii','V')/max(1,get('iii','vi')):.2f}")
print(f"  V->I  {get('V','I'):7d} | I->IV  {get('I','IV'):7d}")
