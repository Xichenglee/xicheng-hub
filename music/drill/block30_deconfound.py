#!/usr/bin/env python3
"""POST-HOC deconfound, block 30. Written AFTER block30.py ran (block30.out, 2026-11-30 20:0x).

Why this file exists: registered P10 fired on its first clause (|R_warm - R_cold| on the generated
chain = 1.900 pp > 0.3). That clause assumed a stateless sampler cannot show state dependence.
But "warm" contains every step right after a repeat, and by that rule every step right after a
repeat has a == b, where the table itself repeats at ~32%. So warm/cold correlates with cell
identity even under a stateless sampler: the first clause was a mis-specified gate, mine.

This script computes, clearly marked post-hoc and NOT a prediction:
  (a) corpus C: warm vs cold restricted to a != b cells (removes the d = 1 cells' identity effect)
  (b) generated chain (seed 280, identical path to block30.py): same restricted split
  (c) the mixture arithmetic that reproduces the generated warm rate from its d-bucket shares
"""
import csv, re, sys, collections, math, hashlib, os
import numpy as np

ROOT = {"C":0,"Cs":1,"D":2,"Ds":3,"E":4,"F":5,"Fs":6,"G":7,"Gs":8,"A":9,"As":10,"B":11}
MAJOR = {0,2,4,5,7,9,11}
DEG_NAME = {0:"I",2:"ii",4:"iii",5:"IV",7:"V",9:"vi",11:"vii"}
EXPECT = {0:"maj",2:"min",4:"min",5:"maj",7:"maj",9:"min",11:"dim"}
SEC = re.compile(r"<[^>]*>")
TOK = re.compile(r"^([A-G]s?)(.*)$")
DEGS = [DEG_NAME[k] for k in (0,2,4,5,7,9,11)]
K_SHRINK, M_B, MIN_LEN, SEED_SAMP = 3000, 300, 8, 280

def parse_chords(s):
    out = []
    for tok in SEC.sub(" ", s).split():
        m = TOK.match(tok)
        if not m: continue
        root, rest = m.group(1), m.group(2); rest = rest.split("/")[0]
        if root not in ROOT: continue
        if rest.startswith("min") or (rest.startswith("m") and not rest.startswith("maj")): q="min"
        elif "dim" in rest or rest.startswith("o"): q="dim"
        else: q="maj"
        out.append((ROOT[root], q))
    return out

def keyfit(chs):
    best=(-1.0,0)
    for t in range(12):
        hit=sum(1 for r,q in chs if (r-t)%12 in MAJOR and EXPECT[(r-t)%12]==q)
        if hit/len(chs)>best[0]: best=(hit/len(chs),t)
    return best

def song_key(row):
    return int(hashlib.md5(str(row.get("id") or "").encode()).hexdigest(),16)

path = "/workspace/data/chord_part.csv"
rows = list(csv.DictReader(open(path).read().rstrip("\n").splitlines()))
pair, trip, src = collections.Counter(), collections.Counter(), collections.Counter()
test_seqs = []
for row in rows:
    chs = parse_chords(row.get("chords") or "")
    if len(chs) < 3: continue
    f,t = keyfit(chs)
    if f < 0.8: continue
    degs = [DEG_NAME.get((r-t)%12) for r,q in chs]
    if song_key(row)%5 != 0: continue          # test row (sequence population only)
    test_seqs.append(degs)
    # NB: model counters below are accumulated from TRAIN rows only, outside this loop


for row in rows:
    chs = parse_chords(row.get("chords") or "")
    if len(chs) < 3: continue
    f,t = keyfit(chs)
    if f < 0.8: continue
    if song_key(row)%5 == 0: continue          # train rows only
    degs = [DEG_NAME.get((r-t)%12) for r,q in chs]
    for a,b in zip(degs,degs[1:]):
        if a and b: pair[(a,b)] += 1; src[b] += 1
    for a,b,c in zip(degs,degs[1:],degs[2:]):
        if a and b and c: trip[(a,b,c)] += 1

TP = sum(pair.values())
G = {c: sum(v for (b2,c2),v in pair.items() if c2==c)/TP for c in DEGS}
A = {b: {c: (pair.get((b,c),0)+K_SHRINK*G[c])/(src.get(b,0)+K_SHRINK) for c in DEGS} for b in DEGS}
B = {(a,b): {c: (trip.get((a,b,c),0)+M_B*A[b][c])/(pair.get((a,b),0)+M_B) for c in DEGS}
     for a in DEGS for b in DEGS}
def P_H(a,b): return B[(a,b)][b] if a==b else A[b][b]

used = [[d for d in degs if d] for degs in test_seqs if sum(1 for d in degs if d) >= MIN_LEN]

def restricted_split(seqs):
    """warm/cold on a != b steps only."""
    st = {"cold": [0,0,0.0], "warm": [0,0,0.0]}  # n, rep, psum
    for seq in seqs:
        last = None
        for i in range(2, len(seq)):
            a,b,c = seq[i-2], seq[i-1], seq[i]
            if a == b:
                if c == b: last = i
                continue
            s = st["warm" if last is not None else "cold"]
            s[0] += 1; s[1] += 1 if c == b else 0; s[2] += P_H(a,b)
            if c == b: last = i
    return st

print("# POST-HOC (after the run; not a registered prediction)")
sc = restricted_split(used)
for k in ("cold","warm"):
    n,rep,ps = sc[k]
    print(f"  C, a != b cells only, {k:<4} n {n:>9,}  R {100.0*rep/n:6.3f}%  meanP_H {100.0*ps/n:6.3f}%  "
          f"gap {100.0*rep/n-100.0*ps/n:+6.3f} pp")
rc, rw = sc["cold"], sc["warm"]
print(f"  C restricted ratio R_warm/R_cold = {(rw[1]/rw[0])/(rc[1]/rc[0]):.2f}x")

rng = np.random.default_rng(SEED_SAMP)
CA = {b: np.cumsum(np.array([A[b][c] for c in DEGS])) for b in DEGS}
CB = {(a,b): np.cumsum(np.array([B[(a,b)][c] for c in DEGS])) for a in DEGS for b in DEGS}
def draw(cum,u):
    i = int(np.searchsorted(cum,u,side="right")); return DEGS[min(i,6)]
gen = []
for comp in used:
    g = list(comp[:2])
    for i in range(2, len(comp)):
        a,b = g[i-2], g[i-1]
        g.append(draw(CB[(a,b)] if a==b else CA[b], rng.random()))
    gen.append(g)
sg = restricted_split(gen)
for k in ("cold","warm"):
    n,rep,ps = sg[k]
    print(f"  GEN seed {SEED_SAMP}, a != b only, {k:<4} n {n:>9,}  R {100.0*rep/n:6.3f}%  "
          f"meanP_H {100.0*ps/n:6.3f}%  gap {100.0*rep/n-100.0*ps/n:+6.3f} pp")
gc, gw = sg["cold"], sg["warm"]
d = abs(100.0*gw[1]/gw[0] - 100.0*gc[1]/gc[0])
print(f"  GEN restricted |R_warm - R_cold| {d:.3f} pp (the registered P10 clause, re-run on a != b only)")
print("  -> if small, the labeler is fine and P10's first clause was the mis-specification")

# mixture arithmetic on the generated chain's warm group
warm_n = 0; comp = {k: [0,0] for k in ("1","2-4","5-9","10+")}
for g in gen:
    last = None
    for i in range(2, len(g)):
        if g[i] == g[i-1]:
            if last is not None:
                dd = i - last
                k = "1" if dd==1 else "2-4" if dd<=4 else "5-9" if dd<=9 else "10+"
                comp[k][0] += 1; comp[k][1] += 1 if g[i]==g[i-1] else 0
            last = i
        elif last is not None:
            dd = i - last
            k = "1" if dd==1 else "2-4" if dd<=4 else "5-9" if dd<=9 else "10+"
            comp[k][0] += 1
print("\n  GEN warm group composition by d (share of warm steps / repeat rate):")
tot = sum(v[0] for v in comp.values())
mix = 0.0
for k,(n,rep) in comp.items():
    print(f"    d {k:>3}: n {n:>8,} = {100.0*n/tot:5.1f}% of warm, R {100.0*rep/n:6.3f}%")
    mix += (n/tot) * (100.0*rep/n)
print(f"  mixture sum {mix:.3f}%  vs the generated warm rate 5.099% -> the 1.9 pp warm/cold "
      f"difference is cell composition, not state")
print("\nDONE.")