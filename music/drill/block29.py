#!/usr/bin/env python3
"""Block 29: take argmax out of every cell.

Written against music/preds/block29.txt (pre-registered 2026-11-29 ~21:2x Manila, commit d758367,
BEFORE this file existed). No retuning, no knobs, no new exclusion rules, no new seeds.

  A  P_A(c|b)    = (n(b,c) + k*P(c)) / (n(b) + k),   k = 3000
  B  P_B(c|a,b)  = (n(a,b,c) + m*P_A(c|b)) / (n(a,b) + m),  m = 300
  H  hybrid      = B when a == b, A otherwise.

TASK 1  gates, in order, before any claim is read:
        G1 counts + block-25 log-loss (A 1.498553, B 1.454861 to 1e-6)
        G2 block-27 teacher-forced (A 37.895%, H 38.347%, +0.451 pp)
        G3 block-27 argmax free-run (574 / 4.699% / 4.6703 / 84.36) AND block-28's sampler arm
           (sample from B on a == b only, argmax A everywhere else, seed 280 ->
           239 / 1.833% / 0.038% / 1.04)
TASK 2  the table's own expectation, deterministic, on the raw contiguous test triples that G1
        already counts (980,415):
          R_corpus = share of steps where c == b                       (registered 3.438%)
          R_table  = mean P_A(c == b | a,b)                            (literal registered quantity)
          R_tableH = mean P_H(c == b | a,b)                            (what Task 3 samples from;
                                                                        reported alongside, not
                                                                        substituted)
          gap      = R_table - R_corpus
        plus the full 49-cell table: n(a,b), corpus self-share, P_A(c==b), P_B(c==b),
        argmax_A, argmax_B.
TASK 3  free-run the same 13,037 songs, same step budget, sampling from H's own distribution on
        EVERY cell (B where a == b, A otherwise), seeds 280 and 281, plus an argmax replay through
        the identical code path (must return 574 / 4.699%).

Preregistration gloss, stated before the numbers exist: the prereg registers R_table with P_A on
every step, while Task 3 samples H. On a != b cells H's sampling distribution IS A, so the only
difference lives on the a == b steps (a small share of the 980,415). Both numbers are printed,
P4 is judged against the literal registered R_table AND against R_tableH; if the two verdicts
disagree, the stricter one is reported and the disagreement is named.

Parser, split, counters, k/m, H definition: copied from block28.py (which copied block27.py),
not rewritten, so the 1e-6 self-checks stay meaningful.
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
REG_ACC_A = 37.895
REG_ACC_H = 38.347
REG_DELTA = 0.451
G1_TOL = 0.05

REG_ARGMAX = dict(repeat_songs=574, s2=4.699, mean_all=4.6703, mean_rep=84.36, seed_rep=696)
REG_SAMP28 = dict(repeat_songs=239, s2=0.038, mean_rep=1.04)

REG_R_CORPUS = 3.438          # block 27, reproduced here as gate P1
REG_S27_STEPS = 1005923       # block 27/28 step budget

MIN_LEN = 8
SEED_SAMP = 280
SEED_SAMP2 = 281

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
print(f"train pairs {train.pairs:,}   test pairs {test.pairs:,}   (registered 4,019,959 / 1,005,183)")

ok = (train.songs == 51908 and test.songs == 13054
      and abs(train.pairs - 4019959) / 4019959 <= 0.001
      and abs(test.pairs - 1005183) / 1005183 <= 0.001)
print(f"  comparability: {'OK' if ok else 'DRIFT'}")
if not ok:
    print("  -> FAILED-TO-RUN (counts drifted); no claims.")
    sys.exit(2)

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

def top(row):
    return max(DEGS, key=lambda c: (row[c], -DEGS.index(c)))

def predict_A(a, b):
    return top(A[b])
def predict_H(a, b):
    return top(B[(a, b)]) if a == b else top(A[b])

# ---------------- G1 ----------------
def logloss(fn):
    tot, n = 0.0, 0
    for (a, b, c), k in test.trip.items():
        tot += -math.log(max(fn(a, b, c), FLOOR)) * k
        n += k
    return tot / n, n

llA, nAll = logloss(lambda a, b, c: A[b][c])
llB, _ = logloss(lambda a, b, c: B[(a, b)][c])
print(f"\n# G1 self-check (full test set, {nAll:,} triples)")
print(f"  A {llA:.6f} (registered {SELF_CHECK_A:.6f})   B {llB:.6f} (registered {SELF_CHECK_B:.6f})")
repro = abs(llA - SELF_CHECK_A) <= 1e-6 and abs(llB - SELF_CHECK_B) <= 1e-6
print(f"  G1 {'PASS' if repro else 'FAIL'}")
if not repro:
    print("  -> FAILED-TO-RUN (log-loss); no claims.")
    sys.exit(3)

# ---------------- G2 ----------------
hitsA = hitsH = 0
for (a, b, c), k in test.trip.items():
    if predict_A(a, b) == c:
        hitsA += k
    if predict_H(a, b) == c:
        hitsH += k
accA, accH = 100.0 * hitsA / nAll, 100.0 * hitsH / nAll
print(f"\n# G2 teacher-forced argmax ({nAll:,} triples)")
print(f"  A {accA:.3f}%  H {accH:.3f}%  delta {accH-accA:+.3f} pp")
g2 = (abs(accA - REG_ACC_A) <= G1_TOL and abs(accH - REG_ACC_H) <= G1_TOL
      and abs((accH - accA) - REG_DELTA) <= G1_TOL)
print(f"  G2 {'PASS' if g2 else 'FAIL'} (tolerance {G1_TOL} pp)")
if not g2:
    print("  -> FAILED-TO-RUN (teacher-forced); no claims.")
    sys.exit(4)

# ---------------- sequences ----------------
test_seqs = []
removed = rawd = 0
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
    rawd += len(degs)
    removed += len(degs) - len(comp)
print(f"\n# SEQUENCES: {len(test_seqs):,} test songs; non-diatonic removed for generation "
      f"{removed:,} of {rawd:,} ({100.0*removed/max(rawd,1):.1f}%)")
used = [(sid, comp) for sid, degs, comp in test_seqs if len(comp) >= MIN_LEN]
print(f"  songs with L >= {MIN_LEN}: {len(used):,} of {len(test_seqs):,}")

# ---------------- decoders (one code path, three modes) ----------------
CA = {b: np.cumsum(np.array([A[b][c] for c in DEGS], dtype=np.float64)) for b in DEGS}
CB = {(a, b): np.cumsum(np.array([B[(a, b)][c] for c in DEGS], dtype=np.float64))
      for a in DEGS for b in DEGS}
DI = {c: i for i, c in enumerate(DEGS)}

def draw(cum, u):
    i = int(np.searchsorted(cum, u, side="right"))
    if i > 6:
        i = 6
    return DEGS[i]

def decode_run(seqs, seed=None, mode="argmax"):
    """Free-run. mode:
         'argmax'    -> top(H) on every cell (block-27 replay)
         'samp28'    -> sample B on a == b, argmax A otherwise (block-28 arm, the G3 gate)
         'samp_all'  -> sample H on every cell: B where a == b, A otherwise (block 29)
       One Generator per call, one draw per sampled step, song order."""
    rng = np.random.default_rng(seed) if seed is not None else None
    out = []
    for sid, comp in seqs:
        L = len(comp)
        g = list(comp[:2])
        for i in range(2, L):
            a, b = g[i-2], g[i-1]
            if mode == "argmax":
                g.append(top(B[(a, b)]) if a == b else top(A[b]))
            elif mode == "samp28":
                if a == b:
                    g.append(draw(CB[(a, b)], rng.random()))
                else:
                    g.append(top(A[b]))
            else:  # samp_all
                g.append(draw(CB[(a, b)] if a == b else CA[b], rng.random()))
        out.append((sid, comp, g))
    return out

def summarize(out):
    steps = sum(len(g) - 2 for _, _, g in out)
    rep = [i for i, (_, _, g) in enumerate(out) if any(g[j] == g[j-1] for j in range(2, len(g)))]
    self_steps = sum(1 for _, _, g in out for j in range(2, len(g)) if g[j] == g[j-1])
    self_eq = sum(1 for _, _, g in out for j in range(2, len(g)) if g[j] == g[j-1] and g[j-2] == g[j-1])
    self_ne = self_steps - self_eq
    eq_steps = sum(1 for _, _, g in out for j in range(2, len(g)) if g[j-2] == g[j-1])
    runs = [len(g) / (1 + sum(1 for j in range(1, len(g)) if g[j] != g[j-1])) for _, _, g in out]
    return dict(steps=steps, rep=rep, s1=100.0 * len(rep) / len(out),
                s2=100.0 * self_steps / max(steps, 1), self_steps=self_steps,
                self_eq=self_eq, self_ne=self_ne, eq_steps=eq_steps,
                runs=runs, lengths_ok=all(len(g) == len(c) for _, c, g in out),
                alpha_ok=all(c in DEGS for _, _, g in out for c in g))

# ---------------- G3 ----------------
arg_run = decode_run(used, mode="argmax")
s_arg = summarize(arg_run)
print(f"\n# G3 argmax free-run ({len(used):,} songs, {s_arg['steps']:,} steps)")
print(f"  seed-repeat songs {sum(1 for _, c, g in arg_run if c[0] == c[1]):,} (registered {REG_ARGMAX['seed_rep']})")
print(f"  songs that ever repeat {len(s_arg['rep']):,} (registered {REG_ARGMAX['repeat_songs']})")
print(f"  self-repeat {s_arg['s2']:.3f}% (registered {REG_ARGMAX['s2']})")
m_all_arg = float(np.mean(s_arg['runs']))
m_rep_arg = float(np.mean([s_arg['runs'][i] for i in s_arg['rep']])) if s_arg['rep'] else float("nan")
print(f"  mean run all {m_all_arg:.4f} (registered {REG_ARGMAX['mean_all']})  "
      f"on repeaters {m_rep_arg:.2f} (registered {REG_ARGMAX['mean_rep']})")
g3_arg = (len(s_arg['rep']) == REG_ARGMAX['repeat_songs']
          and abs(s_arg['s2'] - REG_ARGMAX['s2']) <= 0.05
          and abs(m_all_arg - REG_ARGMAX['mean_all']) <= 0.1
          and abs(m_rep_arg - REG_ARGMAX['mean_rep']) <= 0.1)

b28 = summarize(decode_run(used, seed=SEED_SAMP, mode="samp28"))
m_rep_b28 = float(np.mean([b28['runs'][i] for i in b28['rep']])) if b28['rep'] else float("nan")
print(f"\n# G3 block-28 sampler arm (sample B on a == b only, argmax A elsewhere, seed {SEED_SAMP})")
print(f"  songs that ever repeat {len(b28['rep']):,} (registered {REG_SAMP28['repeat_songs']})")
print(f"  self-repeat {b28['s2']:.3f}% (registered {REG_SAMP28['s2']})")
print(f"  mean run on repeaters {m_rep_b28:.2f} (registered {REG_SAMP28['mean_rep']})")
g3_b28 = (len(b28['rep']) == REG_SAMP28['repeat_songs']
          and abs(b28['s2'] - REG_SAMP28['s2']) <= 0.05
          and abs(m_rep_b28 - REG_SAMP28['mean_rep']) <= 0.1)
print(f"  G3 argmax arm {'PASS' if g3_arg else 'FAIL'}   sampler arm {'PASS' if g3_b28 else 'FAIL'}")
if not (g3_arg and g3_b28):
    print("  -> FAILED-TO-RUN (block-28/27 diagnostics); no claims. D3 note: if only the sampler "
          "arm fails, the sampling code path is suspect and Task 3 is unreadable.")
    sys.exit(5)

# ---------------- TASK 2: R_corpus / R_table on the G1 population ----------------
print(f"\n# TASK 2 table's own expectation (raw contiguous test triples, n = {nAll:,})")
n_self_corpus = sum(k for (a, b, c), k in test.trip.items() if c == b)
R_corpus = 100.0 * n_self_corpus / nAll
sum_A = sum(k * A[b][b] for (a, b, c), k in test.trip.items())
sum_H = sum(k * (B[(a, b)][b] if a == b else A[b][b]) for (a, b, c), k in test.trip.items())
R_table = 100.0 * sum_A / nAll
R_tableH = 100.0 * sum_H / nAll
gap = R_table - R_corpus
gap_H = R_tableH - R_corpus
print(f"  R_corpus {R_corpus:.3f}%  (self-repeat steps {n_self_corpus:,} of {nAll:,}; registered {REG_R_CORPUS})")
print(f"  R_table  {R_table:.3f}%  (mean P_A(c==b), the literal registered quantity)")
print(f"  R_tableH {R_tableH:.3f}%  (mean P_H(c==b), the distribution Task 3 samples)")
print(f"  gap {gap:+.3f} pp (A)   gapH {gap_H:+.3f} pp (H)")

print(f"\n# TASK 2 cell table, all 49 (a,b):")
print(f"  {'a':<4}{'b':<5}{'n':>9}  {'corpus':>7}  {'P_A':>6}  {'P_B':>6}  {'T_A':>5}  {'T_B':>5}")
cell_n = collections.Counter()
cell_self = collections.Counter()
for (a, b, c), k in test.trip.items():
    cell_n[(a, b)] += k
    if c == b:
        cell_self[(a, b)] += k
for a in DEGS:
    for b in DEGS:
        n = cell_n.get((a, b), 0)
        if n == 0:
            continue
        print(f"  {a:<4}{b:<5}{n:>9,}  {100.0*cell_self[(a,b)]/n:7.3f}  {A[b][b]:6.3f}  "
              f"{B[(a,b)][b]:6.3f}  {top(A[b]):>5}  {top(B[(a,b)]):>5}")
n_ab_steps = cell_n.get(("I", "I"), 0) + cell_n.get(("vi", "vi"), 0)
eq_share = 100.0 * sum(k for (a, b, c), k in test.trip.items() if a == b) / nAll
print(f"  steps with a == b: {eq_share:.3f}% of the population")

# ---------------- TASK 3: sampling everywhere ----------------
t280 = summarize(decode_run(used, seed=SEED_SAMP, mode="samp_all"))
t281 = summarize(decode_run(used, seed=SEED_SAMP2, mode="samp_all"))
m_all_280 = float(np.mean(t280['runs']))
m_rep_280 = float(np.mean([t280['runs'][i] for i in t280['rep']])) if t280['rep'] else float("nan")
print(f"\n# TASK 3 sampled-everywhere free-run ({len(used):,} songs, seed {SEED_SAMP})")
print(f"  steps {t280['steps']:,} (registered budget {REG_S27_STEPS:,})")
print(f"  S1 songs that ever repeat {len(t280['rep']):,} = {t280['s1']:.3f}%")
print(f"  S2 self-repeat steps {t280['s2']:.3f}% = {t280['self_steps']:,} of {t280['steps']:,}")
print(f"     of those, arrived on a != b cells {t280['self_ne']:,}, on a == b cells {t280['self_eq']:,}"
      f"  (a == b steps in generation {t280['eq_steps']:,})")
print(f"  S3 mean run all {m_all_280:.4f}   on repeaters {m_rep_280:.2f}")
print(f"  seed {SEED_SAMP2}: S1 {t281['s1']:.3f}%  S2 {t281['s2']:.3f}%  "
      f"mean run all {float(np.mean(t281['runs'])):.4f}")

# ---------------- bug gates ----------------
steps_expected = sum(len(c) - 2 for _, c in used)
bugs = {
    "steps == budget": t280['steps'] == steps_expected,
    "lengths equal to truth": t280['lengths_ok'] and t281['lengths_ok'],
    "chords inside the 7 degrees": t280['alpha_ok'] and t281['alpha_ok'],
    "seed gap S1 <= 0.5 pp": abs(t281['s1'] - t280['s1']) <= 0.5,
    "seed gap S2 <= 0.2 pp": abs(t281['s2'] - t280['s2']) <= 0.2,
}
print("\n# BUG GATES")
for k, v in bugs.items():
    print(f"  {k}: {'OK' if v else 'FIRES'}")
if not all(bugs.values()):
    print("  -> bug gate fired; Task 3 numbers are not to be read.")
    sys.exit(6)

# ---------------- predictions ----------------
print("\n# PREDICTIONS")
p1 = abs(R_corpus - REG_R_CORPUS) <= 0.05
print(f"  P1 R_corpus = {REG_R_CORPUS}% (0.05 tol): {'HOLDS' if p1 else 'FAILS'} ({R_corpus:.3f}%)")
p2 = 2.8 <= R_table <= 4.2
print(f"  P2 R_table in [2.8, 4.2]%: {'HOLDS' if p2 else 'FAILS'} ({R_table:.3f}%)"
      f"   [H-variant {R_tableH:.3f}% {'in' if 2.8 <= R_tableH <= 4.2 else 'OUT of'} band]")
p3 = gap < 0
print(f"  P3 gap < 0: {'HOLDS' if p3 else 'FAILS'} ({gap:+.3f} pp; H-variant {gap_H:+.3f})")
p4_lit = abs(t280['s2'] - R_table) <= 0.4
p4_H = abs(t280['s2'] - R_tableH) <= 0.4
print(f"  P4 S2 within 0.4 pp of R_table: literal {'HOLDS' if p4_lit else 'FAILS'} "
      f"({t280['s2']:.3f} vs {R_table:.3f}, gap {abs(t280['s2']-R_table):.3f})"
      f" | vs R_tableH {'HOLDS' if p4_H else 'FAILS'} (gap {abs(t280['s2']-R_tableH):.3f})")
p5 = 150 <= len(t280['rep']) <= 900
print(f"  P5 repeaters in [150, 900]: {'HOLDS' if p5 else 'FAILS'} ({len(t280['rep'])})")
p6 = m_rep_280 < 3.0
print(f"  P6 mean run on repeaters < 3.0: {'HOLDS' if p6 else 'FAILS'} ({m_rep_280:.2f})")

print("\n# DROP CONDITIONS")
print(f"  D1 |S2 - R_table| > 0.5 pp: {'FIRES' if abs(t280['s2'] - R_table) > 0.5 else 'silent'}")
print(f"  D2 R_table outside the P2 band: {'FIRES' if not p2 else 'silent'}")
print(f"  D3 sampler arm of G3: {'FIRES' if not g3_b28 else 'silent (gate passed)'}")

if p2 and p6:
    if p3:
        print("\nLINE: \"the record repeats; my table never learned how often\"")
    else:
        print("\nLINE: (P3 failed, the table over-repeats) not the flattening line; "
              "report the gap as measured.")
else:
    print("\nLINE: not published (P2 or P6 failed).")

print("\nDONE.")