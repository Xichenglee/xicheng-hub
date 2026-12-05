#!/usr/bin/env python3
"""Block 32 REPAIR, class 117. Run after block32.py fired D2 (instrument fault).

Registered fact: on population C0 (geometric, i.i.d. repeat indicators at h0 = 3.438%), block
32's song-weighted estimator M gives -2.058 pp with CI [-2.159, -1.954], where the prereg
expected 0 in expectation. The prereg's D2 licenses a repair in the same block, no threshold
moved. This file is that repair; block32.py is untouched and its output stands as the fault
record.

Mechanism named before the repair was coded: the estimator's near/far opportunity counts are
functions of the very repeat outcomes being measured. A repeat inside the near window re-anchors
the most recent repeat and shrinks the later far window, and qualification requires >= 3 far
cells, so qualifying songs are selected against near repeats. Exhaustive enumeration of a
memoryless process at h0 (L = 18/20/22, all 2^(L-2) sequences) gives the old estimator a mean of
-9.04 pp at L=20; qualification, not the process, is the source.

Repair: fixed-offset windows anchored on the song's FIRST repeat only.
  near cells i = f+2, f+3, f+4 ; far cells i = f+10, f+11, f+12 ; f = position of the first
  repeat. A song qualifies iff all six cells exist (f+12 <= L-1). The anchor f is determined by
  outcomes strictly before f (all non-repeats), and the six cells are not used to define the
  sample, so under a memoryless process each cell is an independent Bernoulli(h0) and
  E[diff_s] = 0 exactly. Same exhaustive enumeration: mean 0.000000, L=18/20/22.
  diff_s = 100*(r_near - r_far)/3 ; M' = song mean ; CI = song bootstrap, seed 322, 10,000.

Populations and generation are block 32's, unchanged (rng 320 drives C0 then C1 then C2;
lengths and first degrees from C; a song qualifies under the fixed-window rule). C0 remains the
instrument check, threshold unchanged: |M'_C0| <= 0.15 pp and CI contains 0. Any miss = repair
failed, no reading.

This file reports numbers, not a claim: the registered P3 sentences were written for the old
statistic and are not retro-fitted. The repaired instrument becomes the next block's question,
with its own prereg.
"""
import csv, re, sys, hashlib, os
import numpy as np

ROOT = {"C":0,"Cs":1,"D":2,"Ds":3,"E":4,"F":5,"Fs":6,"G":7,"Gs":8,"A":9,"As":10,"B":11}
MAJOR = {0,2,4,5,7,9,11}
DEG_NAME = {0:"I",2:"ii",4:"iii",5:"IV",7:"V",9:"vi",11:"vii"}
EXPECT = {0:"maj",2:"min",4:"min",5:"maj",7:"maj",9:"min",11:"dim"}
SEC = re.compile(r"<[^>]*>")
TOK = re.compile(r"^([A-G]s?)(.*)$")
MIN_LEN = 8
GATE_SONGS, GATE_STEPS, GATE_REPEATS = 13037, 1005923, 34582
H0 = 3.438 / 100.0
N_C0, N_C1 = 40000, 13037
SEED_MAIN, SEED_BOOT, SEED_REPL1, SEED_REPL2 = 320, 322, 323, 324
N_BOOT = 10000
P2_SOFT = 0.15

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

def song_key(row):
    return int(hashlib.md5(str(row.get("id") or "").encode("utf-8", "ignore")).hexdigest(), 16)

cands = [sys.argv[1]] if len(sys.argv) > 1 else []
cands += ["/workspace/data/chord_part.csv", "/tmp/chord_part.csv"]
path = next((p for p in cands if os.path.exists(p)), None)
raw_bytes = open(path, "rb").read()
print(f"corpus {path}  md5 {hashlib.md5(raw_bytes).hexdigest()}")
data = raw_bytes.decode("utf-8", "ignore")
data = data[:data.rfind("\n")]
rows = list(csv.DictReader(data.splitlines()))

test_seqs = []
for row in rows:
    chs = parse_chords(row.get("chords") or "")
    if len(chs) < 3:
        continue
    if song_key(row) % 5 != 0:
        continue
    f, t = keyfit(chs)
    if f < 0.8:
        continue
    degs = [DEG_NAME.get((r - t) % 12) for r, q in chs]
    comp = [d for d in degs if d]
    test_seqs.append((row.get("id") or "", degs, comp))
used = [(sid, comp) for sid, degs, comp in test_seqs if len(comp) >= MIN_LEN]
print(f"script md5 {hashlib.md5(open(__file__,'rb').read()).hexdigest()}")
print(f"test songs {len(test_seqs):,}  L >= 8: {len(used):,}")
steps = sum(len(comp) - 2 for sid, comp in used)
reps = sum(1 for sid, comp in used for i in range(2, len(comp)) if comp[i] == comp[i-1])
ok = (len(used) == GATE_SONGS and steps == GATE_STEPS and reps == GATE_REPEATS)
print(f"copy anchor: songs {len(used):,}/{GATE_SONGS:,}  steps {steps:,}/{GATE_STEPS:,}  "
      f"repeats {reps:,}/{GATE_REPEATS:,}  {'PASS' if ok else 'FAIL'}")
if not ok:
    sys.exit(2)

DEG_IDX = {name: i for i, name in enumerate(["I", "ii", "iii", "IV", "V", "vi", "vii"])}
lengths = np.array([len(comp) for sid, comp in used], dtype=np.int64)
firsts = np.array([DEG_IDX[comp[0]] for sid, comp in used], dtype=np.int64)
first_p = np.bincount(firsts, minlength=7) / firsts.size
pair_cnt = np.zeros((7, 7))
for sid, comp in used:
    for i in range(1, len(comp)):
        pair_cnt[DEG_IDX[comp[i-1]], DEG_IDX[comp[i]]] += 1
pair_row = pair_cnt.sum(axis=1)
pair_p = np.array([pair_cnt[b] / pair_row[b] if pair_row[b] else first_p for b in range(7)])
trip_cnt = np.zeros((7, 7, 7))
for sid, comp in used:
    for i in range(2, len(comp)):
        trip_cnt[DEG_IDX[comp[i-2]], DEG_IDX[comp[i-1]], DEG_IDX[comp[i]]] += 1
ctx_sum = trip_cnt.sum(axis=2)

def gen_geometric(rng, n):
    seqs = []
    for _ in range(n):
        L = int(lengths[rng.integers(0, lengths.size)])
        d = np.empty(L, dtype=np.int64)
        d[0] = firsts[rng.integers(0, firsts.size)]
        u = rng.random(L - 1); q = rng.random(L - 1)
        prev = int(d[0])
        for pos in range(1, L):
            if u[pos-1] < H0:
                deg = prev
            else:
                j = int(q[pos-1] * 6)
                if j > 5:
                    j = 5
                deg = j if j < prev else j + 1
            d[pos] = deg; prev = deg
        seqs.append(d.astype(np.int8))
    return seqs

def gen_bigram(rng, n):
    cum = np.cumsum(pair_p, axis=1)
    for b in range(7):
        cum[b] /= cum[b, -1]
    seqs = []
    for _ in range(n):
        L = int(lengths[rng.integers(0, lengths.size)])
        d = np.empty(L, dtype=np.int64)
        d[0] = int(rng.choice(7, p=first_p))
        for pos in range(1, L):
            c = int(np.searchsorted(cum[int(d[pos-1])], rng.random()))
            d[pos] = min(c, 6)
        seqs.append(d.astype(np.int8))
    return seqs

def gen_trigram(rng, n):
    tri_cum = np.zeros((7, 7, 7))
    for a in range(7):
        for b in range(7):
            if ctx_sum[a, b] > 0:
                tri_cum[a, b] = np.cumsum(trip_cnt[a, b] / ctx_sum[a, b])
    pair_cum = np.cumsum(pair_p, axis=1)
    for b in range(7):
        pair_cum[b] /= pair_cum[b, -1]
    seqs = []
    for _ in range(n):
        L = int(lengths[rng.integers(0, lengths.size)])
        d = np.empty(L, dtype=np.int64)
        d[0] = int(rng.choice(7, p=first_p))
        if L > 1:
            d[1] = min(int(np.searchsorted(pair_cum[int(d[0])], rng.random())), 6)
        for pos in range(2, L):
            a = int(d[pos-2]); b = int(d[pos-1])
            if ctx_sum[a, b] > 0:
                c = int(np.searchsorted(tri_cum[a, b], rng.random()))
                if c > 6:
                    c = 6
            else:
                c = min(int(np.searchsorted(pair_cum[b], rng.random())), 6)
            d[pos] = c
        seqs.append(d.astype(np.int8))
    return seqs

def fw_diff(seq):
    L = len(seq)
    first = None
    for i in range(2, L):
        if seq[i] == seq[i-1]:
            first = i
            break
    if first is None:
        return None
    if first + 12 > L - 1:
        return None
    rn = sum(1 for o in (2, 3, 4) if seq[first+o] == seq[first+o-1])
    rf = sum(1 for o in (10, 11, 12) if seq[first+o] == seq[first+o-1])
    return 100.0 * (rn - rf) / 3.0

def fw_measure(seqs):
    diffs = []
    nr = fr = 0
    for seq in seqs:
        v = fw_diff(seq)
        if v is None:
            continue
        diffs.append(v)
        first = None
        for i in range(2, len(seq)):
            if seq[i] == seq[i-1]:
                first = i
                break
        nr += sum(1 for o in (2, 3, 4) if seq[first+o] == seq[first+o-1])
        fr += sum(1 for o in (10, 11, 12) if seq[first+o] == seq[first+o-1])
    a = np.array(diffs, dtype=np.float64)
    if len(a) == 0:
        return None
    rng = np.random.default_rng(SEED_BOOT)
    boot = np.empty(N_BOOT)
    for start in range(0, N_BOOT, 500):
        b = min(500, N_BOOT - start)
        idx = rng.integers(0, len(a), size=(b, len(a)))
        boot[start:start+b] = a[idx].mean(axis=1)
    lo, hi = np.percentile(boot, [2.5, 97.5])
    return {"n": len(a), "M": float(a.mean()), "ci": (float(lo), float(hi)),
            "S": 100.0 * float((a > 0).mean()),
            "near_rate": 100.0 * nr / (3.0 * len(a)), "far_rate": 100.0 * fr / (3.0 * len(a))}

def show(label, r):
    if r is None:
        print(f"  {label}: no qualifying songs")
        return
    print(f"  {label}: qualifying {r['n']:,}   M' {r['M']:+.3f} pp   "
          f"CI [{r['ci'][0]:+.3f}, {r['ci'][1]:+.3f}]   S {r['S']:.2f}%   "
          f"near {r['near_rate']:.3f}%   far {r['far_rate']:.3f}%")

print("\n# REPAIRED INSTRUMENT (fixed windows at first repeat: +2..+4 vs +10..+12)")
show("C   corpus", fw_measure([comp for sid, comp in used]))
rng = np.random.default_rng(SEED_MAIN)
r0 = fw_measure(gen_geometric(rng, N_C0))
show("C0  geometric", r0)
r1 = fw_measure(gen_bigram(rng, N_C1))
show("C1  bigram   ", r1)
r2 = fw_measure(gen_trigram(rng, N_C1))
show("C2  trigram  ", r2)
r1a = fw_measure(gen_bigram(np.random.default_rng(SEED_REPL1), N_C1))
r1b = fw_measure(gen_bigram(np.random.default_rng(SEED_REPL2), N_C1))
show("C1  seed 323 ", r1a)
show("C1  seed 324 ", r1b)

print("\n# C0 INSTRUMENT CHECK (threshold unchanged: |M'_C0| <= 0.15 and CI contains 0)")
if r0 is None:
    print("  FAIL: no qualifying C0 songs")
elif abs(r0["M"]) <= P2_SOFT and r0["ci"][0] <= 0 <= r0["ci"][1]:
    print(f"  PASS: M'_C0 {r0['M']:+.3f}, CI [{r0['ci'][0]:+.3f}, {r0['ci'][1]:+.3f}]")
else:
    print(f"  FAIL: repair did not clear its own null ({r0['M']:+.3f})")

print("\n# REGISTERED RUN (block32.py) STANDS AS THE FAULT RECORD")
print("  old estimator on C0: M -2.058 pp CI [-2.159, -1.954]; D2 fired before any M_C1 read.")
print("  old estimator on C : M -1.281 pp CI [-1.904, -0.672] (block 31 G4 reproduced exactly).")
print("\n# REPAIR READ (descriptive; P3 letters were written for the old statistic, not re-used)")
if r1 is not None:
    print(f"  corpus M' {fw_measure([comp for sid, comp in used])['M']:+.3f} pp   "
          f"C1 M' {r1['M']:+.3f} pp   C2 M' {r2['M']:+.3f} pp"
          if r2 is not None else f"  corpus / C1 numbers above")
    signs = {np.sign(r1['M']), np.sign(r1a['M']), np.sign(r1b['M'])}
    print(f"  C1 sign stability across seeds 320/323/324: "
          f"{'stable' if len(signs) == 1 else 'unstable'} ({r1['M']:+.3f}, "
          f"{r1a['M']:+.3f}, {r1b['M']:+.3f})")
    if r2 is not None:
        print(f"  C2 agrees with C1 in sign: {np.sign(r2['M']) == np.sign(r1['M'])}")
print("\nDONE.")