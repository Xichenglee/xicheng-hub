#!/usr/bin/env python3
"""Block 30: does a repeat inside a song raise the chance of the NEXT repeat in that same song?

Written at the 20:00 coding slot 2026-11-30 against music/preds/block30.txt (pre-registered commit
fed952f, BEFORE this file existed). No retuning, no new knobs, no new seeds, no new exclusion rules.

Populations:
  R = raw contiguous test triples where a, b AND c are diatonic, n = 980,415, rate 3.084%
  C = compressed test sequences (non-diatonic removed, L >= 8), steps sum(L-2) = 1,005,923,
      rate 3.438%
  Every prediction below names its population.

State label (fixed in the prereg):
  step i (x[i-2], x[i-1], x[i]); repeat = x[i] == x[i-1]
  warm = same song has a repeat at some step j < i; cold = no earlier repeat in that song
  d = i - j for the most recent earlier repeat j (warm only)
  model H = B[(a,b)] if a == b else A[b]; meanP_H = mean P_H(c == b) over the group's steps

TASK 1 gates (no claim read before they pass):
  G1 (C) 13,037 songs, 1,005,923 steps, 34,582 repeats, 3.438%
  G2 (R) 980,415 triples; a == b steps 30,623; repeat share a == b 32.97%, a != b 2.12%, total 3.084%
  Tolerance: 0.1 pp on rates, exact on counts. Miss -> FAILED-TO-RUN, no claims.

Parser, split, counters, k/m, H: copied from block29.py (which copied block28/27), not rewritten.
Model tables are additionally self-checked against the block-25 log-loss constants as a diagnostic;
a diagnostic failure means the code path is broken and no inference is read either way. It is not a
new registered gate and does not add a claim.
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
K_SHRINK = 3000
M_B = 300
FLOOR = 1e-12

SELF_CHECK_A = 1.498553
SELF_CHECK_B = 1.454861

MIN_LEN = 8
SEED_SAMP = 280

# ---- registered expectations (block30.txt) ----
G1_SONGS = 13037
G1_STEPS = 1005923
G1_REPEATS = 34582
G1_RATE = 3.438
G2_TRIPLES = 980415
G2_EQ_STEPS = 30623
G2_SHARE_EQ = 32.97
G2_SHARE_NE = 2.12
G2_RATE = 3.084
GATE_TOL = 0.1  # pp on rates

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

class Bucket:
    def __init__(self):
        self.pair = collections.Counter()
        self.trip = collections.Counter()
        self.src = collections.Counter()
        self.tgt = collections.Counter()
        self.songs = 0
        self.pairs = 0

cands = [sys.argv[1]] if len(sys.argv) > 1 else []
cands += ["/workspace/data/chord_part.csv", "/tmp/chord_part.csv"]
path = next((p for p in cands if os.path.exists(p)), None)
if not path:
    print("no chord_part.csv found; recipe is in music/NOTES.md"); sys.exit(1)
raw_bytes = open(path, "rb").read()
print(f"corpus {path}  bytes {len(raw_bytes):,}  md5 {hashlib.md5(raw_bytes).hexdigest()}")
data = raw_bytes.decode("utf-8", "ignore")
data = data[:data.rfind("\n")]
rows = list(csv.DictReader(data.splitlines()))

train, test = Bucket(), Bucket()
parsed = diat = 0
for row in rows:
    chs = parse_chords(row.get("chords") or "")
    if len(chs) < 3:
        continue
    parsed += 1
    f, t = keyfit(chs)
    if f < 0.8:
        continue
    diat += 1
    is_test = song_key(row) % 5 == 0
    bkt = test if is_test else train
    bkt.songs += 1
    degs = [DEG_NAME.get((r - t) % 12) for r, q in chs]
    for a, b, c in zip(degs, degs[1:], degs[2:]):
        if a and b:
            bkt.pair[(a, b)] += 1
            bkt.src[b] += 1
    for a, b in zip(degs, degs[1:]):
        if a and b:
            bkt.pairs += 1
    for a, b, c in zip(degs, degs[1:], degs[2:]):
        if a and b and c:
            bkt.trip[(a, b, c)] += 1
for bkt in (train, test):
    bkt.tgt = collections.Counter()
    for (a, b), n in bkt.pair.items():
        bkt.tgt[b] += n

print(f"script md5 {hashlib.md5(open(__file__,'rb').read()).hexdigest()}")
print(f"songs parsed {parsed}  strongly-diatonic {diat}")
print(f"train songs {train.songs}  test songs {test.songs}")
print(f"train pairs {train.pairs:,}   test pairs {test.pairs:,}")

# ---------------- models ----------------
TP = train.pairs
G = {c: (train.tgt.get(c, 0) / TP if TP else 0.0) for c in DEGS}
A = {}
for b in DEGS:
    n_b = train.src.get(b, 0)
    A[b] = {c: (train.pair.get((b, c), 0) + K_SHRINK * G[c]) / (n_b + K_SHRINK) for c in DEGS}
B = {}
for a in DEGS:
    for b in DEGS:
        n_ab = train.pair.get((a, b), 0)
        B[(a, b)] = {c: (train.trip.get((a, b, c), 0) + M_B * A[b][c]) / (n_ab + M_B) for c in DEGS}

def P_H(a, b):
    return B[(a, b)][b] if a == b else A[b][b]

# ---------------- diagnostic: tables reproduce block 25 ----------------
def logloss(fn):
    tot, n = 0.0, 0
    for (a, b, c), k in test.trip.items():
        tot += -math.log(max(fn(a, b, c), FLOOR)) * k
        n += k
    return tot / n, n
llA, nAll = logloss(lambda a, b, c: A[b][c])
llB, _ = logloss(lambda a, b, c: B[(a, b)][c])
diag_ok = abs(llA - SELF_CHECK_A) <= 1e-6 and abs(llB - SELF_CHECK_B) <= 1e-6
print(f"\n# diagnostic (not a registered gate): log-loss A {llA:.6f} B {llB:.6f} -> "
      f"{'code path reproduces' if diag_ok else 'DRIFT; no inference readable'}")
if not diag_ok:
    print("  -> FAILED-TO-RUN (model tables did not reproduce).")
    sys.exit(3)

# ---------------- sequences ----------------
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
print(f"\n# sequences: {len(test_seqs):,} test songs; songs with L >= {MIN_LEN}: {len(used):,}")

# ---------------- state labeling ----------------
def label_steps(seq, model=False):
    """Yield (warm, d, phat) for each step i = 2..L-1 of one song sequence.
       warm/d by the prereg rule; phat = P_H(c == b) under the truth tables (model=True means
       the caller supplies a generated sequence but phat is still the table's probability)."""
    last = None
    out = []
    for i in range(2, len(seq)):
        a, b, c = seq[i-2], seq[i-1], seq[i]
        warm = last is not None
        d = (i - last) if warm else None
        out.append((warm, d, P_H(a, b)))
        if c == b:
            last = i
    return out

def bucket(d):
    if d is None:
        return "cold"
    if d == 1:
        return "1"
    if d <= 4:
        return "2-4"
    if d <= 9:
        return "5-9"
    return "10+"

class Stat:
    def __init__(self):
        self.n = 0
        self.rep = 0
        self.psum = 0.0
    def add(self, rep, phat):
        self.n += 1
        self.rep += 1 if rep else 0
        self.psum += phat
    def rate(self):
        return 100.0 * self.rep / self.n if self.n else float("nan")
    def meanp(self):
        return 100.0 * self.psum / self.n if self.n else float("nan")
    def gap(self):
        return self.rate() - self.meanp()

def split_stats(seqs, gen=False):
    cold, warm, bb = Stat(), Stat(), {k: Stat() for k in ("1", "2-4", "5-9", "10+")}
    for item in seqs:
        seq = item[2] if gen else item[1]
        labs = label_steps(seq)
        for i, (ws, d, phat) in zip(range(2, len(seq)), labs):
            rep = seq[i] == seq[i-1]
            (warm if ws else cold).add(rep, phat)
            if ws:
                bb[bucket(d)].add(rep, phat)
    return cold, warm, bb

# ---------------- TASK 1: G1 on C ----------------
cstats = split_stats(used)
c_cold, c_warm, c_bb = cstats
c_steps = c_cold.n + c_warm.n
c_rep = c_cold.rep + c_warm.rep
c_rate = 100.0 * c_rep / c_steps
print(f"\n# G1 (population C, compressed test sequences L >= {MIN_LEN})")
print(f"  songs {len(used):,} (registered {G1_SONGS:,})")
print(f"  steps {c_steps:,} (registered {G1_STEPS:,})")
print(f"  repeats {c_rep:,} (registered {G1_REPEATS:,})   rate {c_rate:.3f}% (registered {G1_RATE})")
g1 = (len(used) == G1_SONGS and c_steps == G1_STEPS and c_rep == G1_REPEATS
      and abs(c_rate - G1_RATE) <= GATE_TOL)
print(f"  G1 {'PASS' if g1 else 'FAIL'}")

# ---------------- TASK 1: G2 on R ----------------
r_cold, r_warm = Stat(), Stat()
r_n = r_rep = 0
r_eq = r_rep_eq = r_rep_ne = 0
for sid, degs, comp in test_seqs:
    seq = [d for d in degs]  # keep positions; label only kept triples, in order
    last = None
    for i in range(2, len(seq)):
        a, b, c = seq[i-2], seq[i-1], seq[i]
        if not (a and b and c):
            continue
        rep = (c == b)
        phat = P_H(a, b)
        warm = last is not None
        r_n += 1
        r_rep += 1 if rep else 0
        (r_warm if warm else r_cold).add(rep, phat)
        if a == b:
            r_eq += 1
            if rep:
                r_rep_eq += 1
        else:
            if rep:
                r_rep_ne += 1
        if rep:
            last = i
r_rate = 100.0 * r_rep / r_n
share_eq = 100.0 * r_rep_eq / r_eq if r_eq else float("nan")
share_ne = 100.0 * r_rep_ne / (r_n - r_eq) if (r_n - r_eq) else float("nan")
print(f"\n# G2 (population R, raw contiguous test triples, a,b,c all diatonic)")
print(f"  triples {r_n:,} (registered {G2_TRIPLES:,})")
print(f"  a == b steps {r_eq:,} (registered {G2_EQ_STEPS:,})")
print(f"  repeat share on a == b {share_eq:.2f}% (registered {G2_SHARE_EQ})   "
      f"on a != b {share_ne:.2f}% (registered {G2_SHARE_NE})   total {r_rate:.3f}% (registered {G2_RATE})")
g2 = (r_n == G2_TRIPLES and r_eq == G2_EQ_STEPS
      and abs(share_eq - G2_SHARE_EQ) <= GATE_TOL and abs(share_ne - G2_SHARE_NE) <= GATE_TOL
      and abs(r_rate - G2_RATE) <= GATE_TOL)
print(f"  G2 {'PASS' if g2 else 'FAIL'}")

if not (g1 and g2):
    print("\n-> FAILED-TO-RUN (replication gate missed); no claims, no partial credit.")
    sys.exit(2)
print("\n# replication gates hold; reading Task 2.")

# ---------------- TASK 2: cold/warm on C ----------------
print(f"\n# TASK 2  cold/warm split, population C (n = {c_steps:,})")
print(f"  cold  n {c_cold.n:>10,}  R {c_cold.rate():6.3f}%  meanP_H {c_cold.meanp():6.3f}%  gap {c_cold.gap():+6.3f} pp")
print(f"  warm  n {c_warm.n:>10,}  R {c_warm.rate():6.3f}%  meanP_H {c_warm.meanp():6.3f}%  gap {c_warm.gap():+6.3f} pp")
warm_share_c = 100.0 * c_warm.n / c_steps
ratio_c = c_warm.rate() / c_cold.rate()
print(f"  warm share {warm_share_c:.2f}%   R_warm/R_cold {ratio_c:.2f}x")

p1 = 8.0 <= warm_share_c <= 30.0
p2 = ratio_c >= 2.0
p3 = abs(c_cold.rate() - c_cold.meanp()) <= 1.0
p4 = c_warm.gap() >= 2.0
print(f"\n  P1 warm share in [8, 30]%: {'HOLDS' if p1 else 'FAILS'} ({warm_share_c:.2f}%)")
print(f"  P2 R_warm >= 2.0 x R_cold: {'HOLDS' if p2 else 'FAILS'} ({ratio_c:.2f}x)")
print(f"  P3 |R_cold - meanP_H(cold)| <= 1.0 pp: {'HOLDS' if p3 else 'FAILS'} "
      f"({c_cold.gap():+.3f} pp)")
print(f"  P4 gap_warm >= 2.0 pp: {'HOLDS' if p4 else 'FAILS'} ({c_warm.gap():+.3f} pp)")

# ---------------- TASK 2 cross-read: P5 on R ----------------
r_warm_share = 100.0 * r_warm.n / r_n
ratio_r = r_warm.rate() / r_cold.rate()
print(f"\n# P5 cross-read, population R (own band, not C's numbers)")
print(f"  cold  n {r_cold.n:>10,}  R {r_cold.rate():6.3f}%  meanP_H {r_cold.meanp():6.3f}%  gap {r_cold.gap():+6.3f} pp")
print(f"  warm  n {r_warm.n:>10,}  R {r_warm.rate():6.3f}%  meanP_H {r_warm.meanp():6.3f}%  gap {r_warm.gap():+6.3f} pp")
p5 = (8.0 <= r_warm_share <= 30.0) and (ratio_r >= 1.5)
print(f"  warm share {r_warm_share:.2f}% in [8, 30]%  R_warm_raw/R_cold_raw {ratio_r:.2f}x >= 1.5x: "
      f"{'HOLDS' if p5 else 'FAILS'}")

# ---------------- TASK 3: dose curve on C ----------------
print(f"\n# TASK 3  dose curve, population C, by distance since last repeat")
for k in ("1", "2-4", "5-9", "10+"):
    s = c_bb[k]
    print(f"  d {k:>3}  n {s.n:>10,}  R {s.rate():6.3f}%  meanP_H {s.meanp():6.3f}%  gap {s.gap():+6.3f} pp")
p6 = c_bb["1"].gap() >= 10.0
p7 = c_bb["2-4"].gap() >= 2.0
p8 = -1.0 <= c_bb["10+"].gap() <= 3.0
p9 = c_bb["1"].rate() > c_bb["2-4"].rate()
print(f"  P6 gap(1) >= 10 pp: {'HOLDS' if p6 else 'FAILS'} ({c_bb['1'].gap():+.3f})")
print(f"  P7 gap(2-4) >= 2.0 pp: {'HOLDS' if p7 else 'FAILS'} ({c_bb['2-4'].gap():+.3f})")
print(f"  P8 gap(10+) in [-1.0, +3.0] pp: {'HOLDS' if p8 else 'FAILS'} ({c_bb['10+'].gap():+.3f})")
print(f"  P9 R(1) > R(2-4): {'HOLDS' if p9 else 'FAILS'} ({c_bb['1'].rate():.3f}% vs "
      f"{c_bb['2-4'].rate():.3f}%)")

# ---------------- TASK 4: null control on the generated chain ----------------
CA = {b: np.cumsum(np.array([A[b][c] for c in DEGS], dtype=np.float64)) for b in DEGS}
CB = {(a, b): np.cumsum(np.array([B[(a, b)][c] for c in DEGS], dtype=np.float64))
      for a in DEGS for b in DEGS}

def draw(cum, u):
    i = int(np.searchsorted(cum, u, side="right"))
    if i > 6:
        i = 6
    return DEGS[i]

rng = np.random.default_rng(SEED_SAMP)
gen = []
for sid, comp in used:
    L = len(comp)
    g = list(comp[:2])
    for i in range(2, L):
        a, b = g[i-2], g[i-1]
        g.append(draw(CB[(a, b)] if a == b else CA[b], rng.random()))
    gen.append((sid, comp, g))

g_cold, g_warm, g_bb = split_stats(gen, gen=True)
g_steps = g_cold.n + g_warm.n
g_rep = g_cold.rep + g_warm.rep
print(f"\n# TASK 4  null control, generated chain (samp_all everywhere, seed {SEED_SAMP})")
print(f"  steps {g_steps:,}  repeats {g_rep:,}  rate {100.0*g_rep/g_steps:.3f}%")
print(f"  cold  n {g_cold.n:>10,}  R {g_cold.rate():6.3f}%  meanP_H {g_cold.meanp():6.3f}%  gap {g_cold.gap():+6.3f} pp")
print(f"  warm  n {g_warm.n:>10,}  R {g_warm.rate():6.3f}%  meanP_H {g_warm.meanp():6.3f}%  gap {g_warm.gap():+6.3f} pp")
for k in ("1", "2-4", "5-9", "10+"):
    s = g_bb[k]
    print(f"  d {k:>3}  n {s.n:>10,}  R {s.rate():6.3f}%  meanP_H {s.meanp():6.3f}%  gap {s.gap():+6.3f} pp")
d_warm = abs(g_warm.rate() - g_cold.rate())
d_gap = abs(g_bb["1"].gap() - g_bb["10+"].gap())
p10 = d_warm <= 0.3 and d_gap <= 0.5
print(f"  P10 |R_warm - R_cold| {d_warm:.3f} pp <= 0.3  AND  |gap(1) - gap(10+)| {d_gap:.3f} pp <= 0.5: "
      f"{'HOLDS' if p10 else 'FAILS'}")

# ---------------- verdict ----------------
print("\n# PREDICTIONS")
for name, val in (("P1", p1), ("P2", p2), ("P3", p3), ("P4", p4), ("P5", p5),
                  ("P6", p6), ("P7", p7), ("P8", p8), ("P9", p9), ("P10", p10)):
    print(f"  {name}: {'HOLDS' if val else 'FAILS'}")

print("\n# DROP CONDITIONS")
print(f"  D1 P3 fails (table misses cold steps too): {'FIRES' if not p3 else 'silent'}")
print(f"  D2 P2 fails (answer is no; no repeat flag): {'FIRES' if not p2 else 'silent'}")
print(f"  D3 P1 fails high (> 30%): {'FIRES' if warm_share_c > 30.0 else 'silent'}")
print(f"  D4 P10 fires (labeler broken): {'FIRES' if not p10 else 'silent'}")
print(f"  D5 P2 and P5 disagree in direction: "
      f"{'FIRES' if (p2 != (ratio_r >= 2.0)) else 'silent'} (P2 {p2} / P5 ratio side {ratio_r >= 1.5})")

line_earned = p2 and p3 and p4 and p10
print(f"\nLINE {'EARNED' if line_earned else 'VOID'}: "
      f"\"the record remembers that it already repeated; my table only remembers the last chord\"")
print(f"fix licensed (repeat flag, B_warm) only if P2, P3, P4 and P10 hold: "
      f"{'YES' if line_earned else 'NO'}")
print("\nDONE.")