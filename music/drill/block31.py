#!/usr/bin/env python3
"""Block 31: inside one song at a time, are a song's repeats placed nearer the preceding repeat
than chance, given that song's own repeat count?

Written at the 20:00 coding slot 2026-12-01 (class 115) against music/preds/block31.txt
(pre-registered commit ec155b7, BEFORE this file existed). No retuning, no moved thresholds,
no new exclusion rules.

Question: block 30's pooled dose curve could be (i) decaying afterglow inside the song, or
(ii) selection across songs with a constant per-song rate. The fixed-effects estimator tells them
apart: under (ii), a song compared with itself is zero in expectation.

Populations (named in the prereg before any number):
  C   = compressed test sequences (non-diatonic removed, L >= 8)
  R   = raw contiguous test triples, a,b,c all diatonic
  W_C / W_R = warm steps on each
  W2_C / W2_R = warm songs with k_s >= 2 repeats in the song (k_s == 1 songs carry a structural
                zero in any placement statistic: excluded, counted, reported)

Definitions: step i = (a,b,c); repeat = c == b; warm = earlier repeat at some j < i;
d = i - j for the most recent earlier repeat; near 2..4; far >= 10; d == 1 reported and EXCLUDED
from every contrast; qualifying song = n_near >= 3 AND n_far >= 3;
diff_s = 100*(r_near/n_near - r_far/n_far); M = mean song-level diff_s; M_pool = pooled
step-weighted difference on the same song set; S = share of songs with diff_s > 0.

Gates first, nothing read before they pass: G1 (C own numbers), G2 (R own numbers),
G3 (partition identity on W_C). Miss -> FAILED-TO-RUN.

Parser, split, sequence builder copied from block30.py (which copied block29.py), not rewritten.
"""
import csv, re, sys, collections, hashlib, os
import numpy as np

ROOT = {"C":0,"Cs":1,"D":2,"Ds":3,"E":4,"F":5,"Fs":6,"G":7,"Gs":8,"A":9,"As":10,"B":11}
MAJOR = {0,2,4,5,7,9,11}
DEG_NAME = {0:"I",2:"ii",4:"iii",5:"IV",7:"V",9:"vi",11:"vii"}
EXPECT = {0:"maj",2:"min",4:"min",5:"maj",7:"maj",9:"min",11:"dim"}
SEC = re.compile(r"<[^>]*>")
TOK = re.compile(r"^([A-G]s?)(.*)$")
MIN_LEN = 8

# ---- registered gates (block31.txt, quoting block 30 receipts) ----
G1_SONGS, G1_STEPS, G1_REPEATS, G1_RATE = 13037, 1005923, 34582, 3.438
G1_WARM_N, G1_WARM_R, G1_COLD_N, G1_COLD_R = 251379, 12.130, 754544, 0.542
G2_TRIPLES, G2_EQ, G2_SHARE_EQ, G2_SHARE_NE, G2_RATE = 980415, 30623, 32.97, 2.12, 3.084
G2_WARM_N, G2_WARM_R, G2_COLD_N, G2_COLD_R = 210425, 12.716, 769990, 0.452
G3_N = {1: 34137, "2-4": 58751, "5-9": 49707, "10+": 108784}
G3_R = {1: 10958, "2-4": 9362, "5-9": 5303, "10+": 4869}
G3_TOTAL_N, G3_TOTAL_R, G3_COLD_REP = 251379, 30492, 4090
GATE_TOL = 0.01  # pp, per the prereg
POOLED_NEAR_FAR = 11.459  # 15.935% - 4.476% on C (block 30 receipt), ratio denominator

SEED_BOOT = 312
SEED_NULL = 311
N_BOOT = 10000
N_NULL = 200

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
if not path:
    print("no chord_part.csv found; recipe is in music/NOTES.md"); sys.exit(1)
raw_bytes = open(path, "rb").read()
print(f"corpus {path}  bytes {len(raw_bytes):,}  md5 {hashlib.md5(raw_bytes).hexdigest()}")
data = raw_bytes.decode("utf-8", "ignore")
data = data[:data.rfind("\n")]
rows = list(csv.DictReader(data.splitlines()))

test_seqs = []   # (sid, degs, comp)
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
print(f"test songs {len(test_seqs):,}   songs with L >= {MIN_LEN}: {len(used):,}")

# ---------------- per-song profiles ----------------
def profile_C(seq):
    """reps_total (all repeats in the song), warm list of (d, rep)"""
    last = None
    warm = []
    reps = 0
    for i in range(2, len(seq)):
        b, c = seq[i-1], seq[i]
        rep = (c == b)
        if rep:
            reps += 1
            if last is not None:
                warm.append((i - last, True))
            last = i
        else:
            if last is not None:
                warm.append((i - last, False))
    return reps, warm

def profile_R(degs):
    last = None
    warm = []
    reps = 0
    triples = 0
    for i in range(2, len(degs)):
        a, b, c = degs[i-2], degs[i-1], degs[i]
        if not (a and b and c):
            continue
        triples += 1
        rep = (c == b)
        if rep:
            reps += 1
            if last is not None:
                warm.append((i - last, True))
            last = i
        else:
            if last is not None:
                warm.append((i - last, False))
    return triples, reps, warm

def bkt(d):
    if d == 1:
        return 1
    if d <= 4:
        return "2-4"
    if d <= 9:
        return "5-9"
    return "10+"

# ---------------- TASK 1 gates ----------------
c_songs = 0; c_steps = 0; c_rep = 0
c_warm_n = c_warm_r = c_cold_n = c_cold_r = 0
g3_n = {1: 0, "2-4": 0, "5-9": 0, "10+": 0}
g3_r = {1: 0, "2-4": 0, "5-9": 0, "10+": 0}
for sid, comp in used:
    c_songs += 1
    reps, warm = profile_C(comp)
    total = len(comp) - 2
    c_steps += total
    c_rep += reps
    nwarm = len(warm)
    c_warm_n += nwarm
    c_warm_r += sum(1 for d, r in warm if r)
    c_cold_n += total - nwarm
    c_cold_r += reps - sum(1 for d, r in warm if r)
    for d, r in warm:
        k = bkt(d)
        g3_n[k] += 1
        if r:
            g3_r[k] += 1

c_rate = 100.0 * c_rep / c_steps
warm_rate_c = 100.0 * c_warm_r / c_warm_n
cold_rate_c = 100.0 * c_cold_r / c_cold_n
g1 = (c_songs == G1_SONGS and c_steps == G1_STEPS and c_rep == G1_REPEATS
      and abs(c_rate - G1_RATE) <= GATE_TOL
      and c_warm_n == G1_WARM_N and c_cold_n == G1_COLD_N
      and abs(warm_rate_c - G1_WARM_R) <= GATE_TOL
      and abs(cold_rate_c - G1_COLD_R) <= GATE_TOL)
print(f"\n# G1 (population C, compressed test sequences L >= {MIN_LEN})")
print(f"  songs {c_songs:,} / {G1_SONGS:,}   steps {c_steps:,} / {G1_STEPS:,}   "
      f"repeats {c_rep:,} / {G1_REPEATS:,}   rate {c_rate:.3f}% / {G1_RATE}")
print(f"  warm n {c_warm_n:,} / {G1_WARM_N:,} at {warm_rate_c:.3f}% / {G1_WARM_R}")
print(f"  cold n {c_cold_n:,} / {G1_COLD_N:,} at {cold_rate_c:.3f}% / {G1_COLD_R}")
print(f"  G1 {'PASS' if g1 else 'FAIL'}")

r_triples = r_rep = r_eq = r_eq_rep = 0
r_warm_n = r_warm_r = r_cold_n = r_cold_r = 0
for sid, degs, comp in test_seqs:
    triples, reps, warm = profile_R(degs)
    r_triples += triples; r_rep += reps
    nwarm = len(warm)
    r_warm_n += nwarm
    r_warm_r += sum(1 for d, r in warm if r)
    r_cold_n += triples - nwarm
    r_cold_r += reps - sum(1 for d, r in warm if r)
    for i in range(2, len(degs)):
        a, b, c = degs[i-2], degs[i-1], degs[i]
        if a and b and c and a == b:
            r_eq += 1
            if c == b:
                r_eq_rep += 1
r_rate = 100.0 * r_rep / r_triples
share_eq = 100.0 * r_eq_rep / r_eq
share_ne = 100.0 * (r_rep - r_eq_rep) / (r_triples - r_eq)
warm_rate_r = 100.0 * r_warm_r / r_warm_n
cold_rate_r = 100.0 * r_cold_r / r_cold_n
g2 = (r_triples == G2_TRIPLES and r_eq == G2_EQ
      and abs(share_eq - G2_SHARE_EQ) <= GATE_TOL and abs(share_ne - G2_SHARE_NE) <= GATE_TOL
      and abs(r_rate - G2_RATE) <= GATE_TOL
      and r_warm_n == G2_WARM_N and r_cold_n == G2_COLD_N
      and abs(warm_rate_r - G2_WARM_R) <= GATE_TOL
      and abs(cold_rate_r - G2_COLD_R) <= GATE_TOL)
print(f"\n# G2 (population R, raw contiguous test triples, a,b,c diatonic)")
print(f"  triples {r_triples:,} / {G2_TRIPLES:,}   a==b {r_eq:,} / {G2_EQ:,}   "
      f"share a==b {share_eq:.2f}% / {G2_SHARE_EQ}   a!=b {share_ne:.2f}% / {G2_SHARE_NE}   "
      f"total {r_rate:.3f}% / {G2_RATE}")
print(f"  warm n {r_warm_n:,} / {G2_WARM_N:,} at {warm_rate_r:.3f}% / {G2_WARM_R}   "
      f"cold n {r_cold_n:,} / {G2_COLD_N:,} at {cold_rate_r:.3f}% / {G2_COLD_R}")
print(f"  G2 {'PASS' if g2 else 'FAIL'}")

g3_sum_n = sum(g3_n.values()); g3_sum_r = sum(g3_r.values())
g3 = (g3_n == G3_N and g3_r == G3_R and g3_sum_n == G3_TOTAL_N
      and g3_sum_r == G3_TOTAL_R and g3_sum_r == c_rep - G3_COLD_REP
      and c_cold_r == G3_COLD_REP)
print(f"\n# G3 (partition identity, population W_C; integers, no tolerance)")
print(f"  n by bucket {g3_n}  sum {g3_sum_n:,} / {G3_TOTAL_N:,}")
print(f"  repeats by bucket {g3_r}  sum {g3_sum_r:,} / {G3_TOTAL_R:,}   "
      f"total - cold = {c_rep:,} - {c_cold_r:,} = {c_rep - c_cold_r:,}")
print(f"  G3 {'PASS' if g3 else 'FAIL'}")

if not (g1 and g2 and g3):
    print("\n-> FAILED-TO-RUN (replication/partition gate missed); no claims, no partial credit.")
    sys.exit(2)
print("\n# gates hold; reading Task 2.")

# ---------------- per-song stats ----------------
class S:
    __slots__ = ("nn", "nr", "fn", "fr", "k", "warm")
    def __init__(self):
        self.nn = self.nr = self.fn = self.fr = self.k = 0
        self.warm = []   # (d, rep) of every warm step, for the permutation null
    def diff(self):
        return 100.0 * (self.nr / self.nn - self.fr / self.fn)

songs_C = []   # qualifying songs on C
w2_c = 0; k1_c = 0; kval_all = collections.Counter()
for sid, comp in used:
    reps, warm = profile_C(comp)
    if reps < 2:
        k1_c += 1
        continue
    w2_c += 1
    kval_all[reps] += 1
    s = S(); s.k = reps; s.warm = warm
    for d, r in warm:
        if 2 <= d <= 4:
            s.nn += 1; s.nr += 1 if r else 0
        elif d >= 10:
            s.fn += 1; s.fr += 1 if r else 0
    if s.nn >= 3 and s.fn >= 3:
        songs_C.append(s)

diffs = np.array([s.diff() for s in songs_C], dtype=np.float64)
M = float(diffs.mean())
sum_nn = sum(s.nn for s in songs_C); sum_nr = sum(s.nr for s in songs_C)
sum_fn = sum(s.fn for s in songs_C); sum_fr = sum(s.fr for s in songs_C)
M_pool = 100.0 * (sum_nr / sum_nn - sum_fr / sum_fn)
S_share = 100.0 * float((diffs > 0).mean())

rng_b = np.random.default_rng(SEED_BOOT)
boot = np.empty(N_BOOT)
n_q = len(songs_C)
if n_q:
    idx = rng_b.integers(0, n_q, size=(N_BOOT, n_q))
    boot = diffs[idx].mean(axis=1)
ci_lo, ci_hi = np.percentile(boot, [2.5, 97.5])

print(f"\n# TASK 2  fixed-effects contrast, population W2_C")
print(f"  W2_C songs (k_s >= 2) {w2_c:,}   k_s == 1 songs excluded as structural zeros {k1_c:,}")
print(f"  qualifying songs (n_near >= 3, n_far >= 3) {n_q:,}")
kq = sorted([s.k for s in songs_C])
print(f"  k_s of qualifying songs: min {kq[0]} median {kq[len(kq)//2]} max {kq[-1]}")
print(f"  near cells n {sum_nn:,} repeats {sum_nr:,}   far cells n {sum_fn:,} repeats {sum_fr:,}")
print(f"  M (song-weighted) {M:+.3f} pp   M_pool (same song set) {M_pool:+.3f} pp   "
      f"S(diff>0) {S_share:.2f}%")
print(f"  bootstrap CI on M (10,000 resamples, seed {SEED_BOOT}) [{ci_lo:+.3f}, {ci_hi:+.3f}] pp")
print(f"  M / {POOLED_NEAR_FAR} pp = {M / POOLED_NEAR_FAR:.3f}")

p1 = n_q >= 1500
p2 = M >= 3.0
p3 = S_share >= 55.0
p4 = abs(M - M_pool) >= 1.0
print(f"\n  P1 qualifying >= 1,500: {'HOLDS' if p1 else 'FAILS'} ({n_q:,})")
print(f"  P2 M >= +3.0 pp: {'HOLDS' if p2 else 'FAILS'} ({M:+.3f})")
print(f"  P3 S >= 55%: {'HOLDS' if p3 else 'FAILS'} ({S_share:.2f}%)")
print(f"  P4 |M - M_pool| >= 1.0 pp: {'HOLDS' if p4 else 'FAILS'} ({abs(M-M_pool):.3f})")

# ---------------- TASK 3 cross-read on R ----------------
songs_R = []
w2_r = 0
for sid, degs, comp in test_seqs:
    triples, reps, warm = profile_R(degs)
    if reps < 2:
        continue
    w2_r += 1
    s = S(); s.k = reps
    for d, r in warm:
        if 2 <= d <= 4:
            s.nn += 1; s.nr += 1 if r else 0
        elif d >= 10:
            s.fn += 1; s.fr += 1 if r else 0
    if s.nn >= 3 and s.fn >= 3:
        songs_R.append(s)
diffs_R = np.array([s.diff() for s in songs_R], dtype=np.float64)
M_R = float(diffs_R.mean()) if len(diffs_R) else float("nan")
S_R = 100.0 * float((diffs_R > 0).mean()) if len(diffs_R) else float("nan")
print(f"\n# TASK 3  cross-read, population W2_R")
print(f"  W2_R songs {w2_r:,}   qualifying {len(songs_R):,}   M_R {M_R:+.3f} pp   S_R {S_R:.2f}%")
p5 = len(songs_R) >= 1200
p6 = M_R >= 2.0 and M_R > 0 and M > 0
print(f"  P5 qualifying >= 1,200: {'HOLDS' if p5 else 'FAILS'} ({len(songs_R):,})")
print(f"  P6 M_R >= +2.0 pp and same sign as M: {'HOLDS' if p6 else 'FAILS'} ({M_R:+.3f})")

# ---------------- TASK 4 permutation null ----------------
rng_n = np.random.default_rng(SEED_NULL)
null_M = np.empty(N_NULL)
for t in range(N_NULL):
    tot = 0.0
    for s in songs_C:
        n = len(s.warm)
        k = sum(1 for d, r in s.warm if r)
        perm = rng_n.permutation(n)
        rep = np.zeros(n, dtype=bool)
        rep[perm[:k]] = True
        nn = nr = fn = fr = 0
        for j, (d, r) in enumerate(s.warm):
            if 2 <= d <= 4:
                nn += 1; nr += 1 if rep[j] else 0
            elif d >= 10:
                fn += 1; fr += 1 if rep[j] else 0
        tot += 100.0 * (nr / nn - fr / fn)
    null_M[t] = tot / len(songs_C)
nm, nsd = float(null_M.mean()), float(null_M.std(ddof=1))
n99 = float(np.percentile(null_M, 99))
z = (M - nm) / nsd if nsd > 0 else float("inf")
print(f"\n# TASK 4  permutation null (own warm step set + own d values + own warm repeat count, "
      f"{N_NULL} shuffles, seed {SEED_NULL})")
print(f"  null mean {nm:+.3f} pp   sd {nsd:.3f}   99th pct {n99:+.3f} pp")
print(f"  M {M:+.3f} pp   z {(z):+.2f}   M above 99th pct: {M > n99}")
p7 = (-0.3 <= nm <= 0.3) and (M > n99)
print(f"  P7 null mean in [-0.3, +0.3] and M above 99th pct: {'HOLDS' if p7 else 'FAILS'}")

# ---------------- TASK 5 where it lives ----------------
bins = {"2": [s for s in songs_C if s.k == 2],
        "3-4": [s for s in songs_C if 3 <= s.k <= 4],
        "5-9": [s for s in songs_C if 5 <= s.k <= 9],
        "10+": [s for s in songs_C if s.k >= 10]}
print(f"\n# TASK 5  within-song M by k_s bin, and pooled rates by d bucket on qualifying songs")
mb = {}
for name, grp in bins.items():
    if grp:
        mb[name] = float(np.mean([s.diff() for s in grp]))
        print(f"  k_s {name:>3}  songs {len(grp):>5,}  M {mb[name]:+7.3f} pp")
    else:
        mb[name] = float("nan")
        print(f"  k_s {name:>3}  songs 0")
print(f"  pooled by d, qualifying songs only:")
qn = {"2-4": 0, "5-9": 0, "10+": 0}; qr = {"2-4": 0, "5-9": 0, "10+": 0}
for s in songs_C:
    for d, r in s.warm:
        key = "2-4" if d <= 4 else ("5-9" if d <= 9 else "10+")
        if d >= 2:
            qn[key] += 1
            qr[key] += 1 if r else 0
for k in ("2-4", "5-9", "10+"):
    print(f"  d {k:>3}  n {qn[k]:>9,}  R {100.0*qr[k]/qn[k]:6.3f}%")
p8 = sum(1 for v in mb.values() if v == v and v > 0) >= 3 and mb["2"] >= 1.0
print(f"  P8 M positive in >= 3 of 4 bins and M(2) >= +1.0 pp: {'HOLDS' if p8 else 'FAILS'}")

# ---------------- verdict ----------------
print("\n# PREDICTIONS")
for name, val in (("P1", p1), ("P2", p2), ("P3", p3), ("P4", p4),
                  ("P5", p5), ("P6", p6), ("P7", p7), ("P8", p8)):
    print(f"  {name}: {'HOLDS' if val else 'FAILS'}")

print("\n# DROP CONDITIONS")
print(f"  D1 any gate missed: silent (all passed)")
print(f"  D2 P2 fails -> answer (ii), selection: {'FIRES' if not p2 else 'silent'}")
print(f"  D3 P7 fires -> no claim either way: {'FIRES' if not p7 else 'silent'}")
print(f"  D4 P1 fails -> underpowered: {'FIRES' if not p1 else 'silent'}")
print(f"  D5 C and R disagree in sign: {'FIRES' if (M_R > 0) != (M > 0) else 'silent'}")
print(f"  D6 P4 fails -> implementation fault check: {'FIRES' if not p4 else 'silent'}")

line = p2 and p6 and p7
print(f"\nLINE {'EARNED' if line else 'VOID'}")
if line:
    print('  "the song sets the pace, and the same song still moves faster right after it repeats."')
else:
    print('  "what repeats is the song; the moment after a repeat is nothing special."')
print("\nDONE.")