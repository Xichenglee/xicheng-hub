#!/usr/bin/env python3
"""Block 27: does the block-26 hybrid still advise when it is fed its own output?

Written against music/preds/block27.txt (pre-registered 2026-11-28 ~05:0x Manila, commit da4a3e9,
BEFORE this file existed). No retuning, no new knobs, no exclusion rules.

  A  P_A(c|b)    = (n(b,c) + k*P(c)) / (n(b) + k),   k = 3000
  B  P_B(c|a,b)  = (n(a,b,c) + m*P_A(c|b)) / (n(a,b) + m),  m = 300
  H  hybrid      = B when a == b, A otherwise.
  argmax over all 7 diatonic degrees, no exclusion (same as block 25 secondary / block 26).

GATE (Task 1, teacher-forced replication; the free-running questions are the finding):
  registered block-26 numbers A 37.89%, H 38.35%, delta +0.45 pp; tolerance 0.05 pp absolute.
D4 bug gates printed before any M-number is read.

DISCRETION POINT (registered file did not fix it): the pre-reg says "diatonic degree sequence
d[0..L-1]". Strongly-diatonic songs (fit >= 0.8) still contain non-diatonic chords; those have no
name in the 7-degree alphabet, so for GENERATION the sequence is the song's diatonic degrees with
the unnameable tokens removed (compressed in time), and the count of removed tokens is printed.
The teacher-forced REPLAY (D4, no generation) uses the raw sequence with truth injected and keeps
only steps whose a,b,c are all diatonic, so it covers exactly the block-26 population.

Counters/parser/counters-as-block-26: copied from music/drill/block26.py lines 44-105 (parse_chords,
keyfit, song_key, Bucket, the row loop, tgt rebuilt from pair). Copied, not rewritten, so the
1e-6 self-check is meaningful.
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
REG_ACC_A = 37.89
REG_ACC_H = 38.35
REG_DELTA = 0.45
G1_TOL = 0.05

MIN_LEN = 8
N_BOOT = 1000
SEED = 27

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

ok_songs = train.songs == 51908 and test.songs == 13054
ok_pairs = (abs(train.pairs - 4019959) / 4019959 <= 0.001
            and abs(test.pairs - 1005183) / 1005183 <= 0.001)
print(f"  comparability: songs {'OK' if ok_songs else 'DRIFT'}  pairs {'OK' if ok_pairs else 'DRIFT'}")
if not (ok_songs and ok_pairs):
    print("  -> STOP: parse or split drifted. Block failed-to-run.")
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

# one prediction function used by every task in this script
def predict_A(a, b):
    return top(A[b])
def predict_H(a, b):
    return top(B[(a, b)]) if a == b else top(A[b])

# ---------------- self-check: block-25 log-loss ----------------
def logloss(fn):
    tot, n = 0.0, 0
    for (a, b, c), k in test.trip.items():
        tot += -math.log(max(fn(a, b, c), FLOOR)) * k
        n += k
    return tot / n, n

llA, nAll = logloss(lambda a, b, c: A[b][c])
llB, _ = logloss(lambda a, b, c: B[(a, b)][c])
print(f"\n# SELF-CHECK (full test set, {nAll:,} triples)")
print(f"  A {llA:.6f} (registered {SELF_CHECK_A:.6f})   B {llB:.6f} (registered {SELF_CHECK_B:.6f})")
repro = abs(llA - SELF_CHECK_A) <= 1e-6 and abs(llB - SELF_CHECK_B) <= 1e-6
print(f"  reproduce to 1e-6: {'YES' if repro else 'NO -> block failed-to-run'}")
if not repro:
    sys.exit(3)

# ---------------- TASK 1: teacher-forced replication (gate) ----------------
hitsA = hitsH = 0
for (a, b, c), k in test.trip.items():
    if predict_A(a, b) == c:
        hitsA += k
    if predict_H(a, b) == c:
        hitsH += k
accA, accH = 100.0 * hitsA / nAll, 100.0 * hitsH / nAll
print(f"\n# TASK 1 teacher-forced argmax ({nAll:,} triples)")
print(f"  A {accA:.3f}%  (registered {REG_ACC_A:.2f})")
print(f"  H {accH:.3f}%  (registered {REG_ACC_H:.2f})")
print(f"  delta {accH-accA:+.3f} pp  (registered {REG_DELTA:+.2f})")
g1 = (abs(accA - REG_ACC_A) <= G1_TOL and abs(accH - REG_ACC_H) <= G1_TOL
      and abs((accH - accA) - REG_DELTA) <= G1_TOL)
print(f"  G1 {'PASS' if g1 else 'FAIL'} (tolerance {G1_TOL} pp)")
if not g1:
    print("  -> FAILED-TO-RUN: teacher-forced replication off; no free-running claims.")
    sys.exit(4)

# ---------------- song sequences (rebuilt; order fixed by test_song list) ----------------
test_seqs = []      # (sid, raw degs with None, compressed diatonic degs)
test_song_list = []
removed = 0
rawd = 0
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
    sid = row.get("id") or ""
    test_song_list.append(sid)
    test_seqs.append((sid, degs, comp))
    rawd += len(degs)
    removed += len(degs) - len(comp)
print(f"\n# SEQUENCES: {len(test_seqs):,} test songs; non-diatonic tokens removed for generation "
      f"{removed:,} of {rawd:,} ({100.0*removed/max(rawd,1):.1f}%)")
used = [(sid, comp) for sid, degs, comp in test_seqs if len(comp) >= MIN_LEN]
print(f"  songs with L >= {MIN_LEN} after compression: {len(used):,} of {len(test_seqs):,}")

# ---------------- D4 bug gates that do not need generation (printed before M1) ----------------
# D4c: teacher-forced replay over the RAW sequence with truth injected, same population as Task 1
hA2 = hH2 = n2 = 0
for sid, degs, comp in test_seqs:
    for i in range(2, len(degs)):
        a, b, c = degs[i-2], degs[i-1], degs[i]
        if not (a and b and c):
            continue
        n2 += 1
        if predict_A(a, b) == c:
            hA2 += 1
        if predict_H(a, b) == c:
            hH2 += 1
print(f"\n# D4 replay gate (truth injected, no generation)")
print(f"  replay triples {n2:,}  (Task 1 triples {nAll:,})")
print(f"  replay hits A {hA2:,} vs Task 1 {hitsA:,} | H {hH2:,} vs Task 1 {hitsH:,}")
d4c = (n2 == nAll and hA2 == hitsA and hH2 == hitsH)
print(f"  {'OK' if d4c else 'D4 FIRES: replay population or code path differs from Task 1'}")
if not d4c:
    sys.exit(5)

# ---------------- TASK 2: free-running generation ----------------
vec = []   # per song: (n_steps, hitsA, hitsH, n_rep_true, hitsA_tr, hitsH_tr)
steps_total = 0
d4a = d4b = True
selfrep = {m: [0, 0] for m in ("A", "H")}   # [self-repeat steps, total steps]
own = {m: [0, 0] for m in ("A", "H")}      # [steps on own repeat history, hits there]
runs_sum = {"d": 0.0, "A": 0.0, "H": 0.0}
for sid, comp in used:
    L = len(comp)
    genA = list(comp[:2])
    genH = list(comp[:2])
    n = hA = hH = nr = hAtr = hHtr = 0
    for i in range(2, L):
        pa = predict_A(genA[i-2], genA[i-1])
        ph = predict_H(genH[i-2], genH[i-1])
        genA.append(pa)
        genH.append(ph)
        truth = comp[i]
        n += 1
        hA += (pa == truth)
        hH += (ph == truth)
        if comp[i-2] == comp[i-1]:
            nr += 1
            hAtr += (pa == truth)
            hHtr += (ph == truth)
        for m, gen, p in (("A", genA, pa), ("H", genH, ph)):
            if gen[i-1] == gen[i-2]:
                own[m][0] += 1
                own[m][1] += (p == truth)
    steps_total += n
    vec.append((n, hA, hH, nr, hAtr, hHtr))
    # D4: length and alphabet
    if len(genA) != L or len(genH) != L:
        d4a = False
    if any(c not in DEGS for c in genA) or any(c not in DEGS for c in genH):
        d4b = False
    # M4 self-repeat on generation steps
    for m, gen in (("A", genA), ("H", genH)):
        for i in range(2, L):
            selfrep[m][1] += 1
            if gen[i] == gen[i-1]:
                selfrep[m][0] += 1
    # M3 mean run length
    for key, seq in (("d", comp), ("A", genA), ("H", genH)):
        runs = 1 + sum(1 for i in range(1, len(seq)) if seq[i] != seq[i-1])
        runs_sum[key] += len(seq) / runs

print(f"\n# D4 length/alphabet gates")
print(f"  total generated steps {steps_total:,}  expected {sum(len(c)-2 for _, c in used):,}")
print(f"  lengths equal: {'OK' if d4a else 'D4 FIRES'};  outputs inside 7 degrees: {'OK' if d4b else 'D4 FIRES'}")
if not (d4a and d4b and steps_total == sum(len(c)-2 for _, c in used)):
    sys.exit(6)

nS = sum(v[0] for v in vec)
hA_s = sum(v[1] for v in vec)
hH_s = sum(v[2] for v in vec)
m1A, m1H = 100.0 * hA_s / nS, 100.0 * hH_s / nS
print(f"\n# M1 free-running per-step accuracy ({nS:,} steps, {len(used):,} songs)")
print(f"  A {m1A:.3f}%  ({hA_s:,})")
print(f"  H {m1H:.3f}%  ({hH_s:,})")
print(f"  delta {m1H-m1A:+.3f} pp   (P2 predicted <= 0, point -0.5 to -3.0)")

V = np.array(vec, dtype=np.float64)
K = V.shape[0]
BOOT = np.random.default_rng(SEED).integers(0, K, size=(N_BOOT, K))
def boot(n_col, x_col, y_col):
    n = V[BOOT, n_col].sum(axis=1)
    x = V[BOOT, x_col].sum(axis=1)
    y = V[BOOT, y_col].sum(axis=1)
    d = 100.0 * (y - x) / np.maximum(n, 1)
    d = d[n > 0]
    return float(np.percentile(d, 2.5)), float(np.percentile(d, 97.5))
lo1, hi1 = boot(0, 1, 2)
print(f"  bootstrap M1 ({N_BOOT} resamples over {K} songs, seed {SEED}): "
      f"H-A 95% CI [{lo1:+.3f}, {hi1:+.3f}] pp")

nr_s = sum(v[3] for v in vec)
hAtr_s = sum(v[4] for v in vec)
hHtr_s = sum(v[5] for v in vec)
print(f"\n# M2 on steps whose TRUE history is a repeat (d[i-1]==d[i-2]): {nr_s:,} steps")
if nr_s:
    print(f"  A {100.0*hAtr_s/nr_s:.3f}%   H {100.0*hHtr_s/nr_s:.3f}%   delta {100.0*(hHtr_s-hAtr_s)/nr_s:+.3f} pp")
lo2, hi2 = boot(3, 4, 5)
print(f"  bootstrap M2 ({N_BOOT} resamples, seed {SEED}): 95% CI [{lo2:+.3f}, {hi2:+.3f}] pp")

# P5 per-chord breakdown on true-repeat steps
print(f"\n# P5 per-chord, true-history repeat steps")
cell = {}
for sid, comp in used:
    L = len(comp)
    genA = list(comp[:2]); genH = list(comp[:2])
    for i in range(2, L):
        pa = predict_A(genA[i-2], genA[i-1]); ph = predict_H(genH[i-2], genH[i-1])
        genA.append(pa); genH.append(ph)
        a, b, c = comp[i-2], comp[i-1], comp[i]
        if a == b:
            k = cell.setdefault(a, [0, 0, 0])
            k[0] += 1; k[1] += (pa == c); k[2] += (ph == c)
p5_win = []
for c_ in DEGS:
    n, hA_c, hH_c = cell.get(c_, (0, 0, 0))
    if n:
        print(f"  {c_:>4},{c_:<4}: {n:>6,}  A {100*hA_c/n:6.2f}%  H {100*hH_c/n:6.2f}%  "
              f"delta {100*(hH_c-hA_c)/n:+6.2f} pp")
        p5_win.append((c_, 100*(hH_c-hA_c)/n))

print(f"\n# M2b steps where the MODEL's own generated history is a repeat (own denominator)")
for m in ("A", "H"):
    tot, ok = own[m]
    print(f"  {m}: {tot:,} steps on its own repeat history, hit {100.0*ok/max(tot,1):.3f}%")

print(f"\n# M3 mean run length (per song, then averaged over {len(used):,} songs)")
for key, label in (("d", "corpus"), ("A", "A gen"), ("H", "H gen")):
    print(f"  {label:<7} {runs_sum[key]/len(used):.4f}")

# diagnostics: where do H's repeats live? (added after the first run showed mean run 4.67
# beside a 4.7% self-repeat rate, which can only be a bimodal distribution)
lens_l = []
locked = 0
seed_rep = 0
for sid, comp in used:
    if comp[0] == comp[1]:
        seed_rep += 1
    gen = list(comp[:2])
    for i in range(2, len(comp)):
        gen.append(predict_H(gen[i-2], gen[i-1]))
    r = sum(1 for i in range(2, len(gen)) if gen[i] == gen[i-1])
    if r:
        locked += 1
    lens_l.append((len(comp) / (1 + sum(1 for i in range(1, len(gen)) if gen[i] != gen[i-1])), len(comp), r))
import statistics as st
print(f"\n# H generation diagnostics ({len(used):,} songs)")
print(f"  songs whose true seed pair is already a repeat: {seed_rep:,} ({100.0*seed_rep/len(used):.2f}%)")
print(f"  songs where H ever repeats a chord: {locked:,} ({100.0*locked/len(used):.2f}%)")
print(f"  per-song mean run length: median {st.median(x[0] for x in lens_l):.3f}  "
      f"mean {st.mean(x[0] for x in lens_l):.3f}  "
      f"mean on the {locked:,} songs that ever repeat "
      f"{st.mean(x[0] for x in lens_l if x[2]):.2f}" if locked else "n/a")
print(f"\n# M4 self-repeat rate on generation steps")
cr = 0
for sid, comp in used:
    for i in range(2, len(comp)):
        cr += (comp[i] == comp[i-1])
corpus_rate = 100.0 * cr / nS
print(f"  corpus {corpus_rate:.3f}%  ({cr:,} of {nS:,})")
for m in ("A", "H"):
    print(f"  {m}      {100.0*selfrep[m][0]/max(selfrep[m][1],1):.3f}%  "
          f"({selfrep[m][0]:,} of {selfrep[m][1]:,})")

# ---------------- reading the registered predictions ----------------
print("\n# PREDICTIONS")
p1 = g1
print(f"  P1 replication in [0.40,0.50] and H ahead: {'HOLDS' if p1 else 'FAILS'}")
p2 = (m1H - m1A) <= 0
print(f"  P2 free-running delta <= 0: {'HOLDS' if p2 else 'FAILS'} (point {m1H-m1A:+.3f} pp)")
run_d = runs_sum["d"]/len(used)
p3 = (runs_sum["H"]/len(used) > run_d) and (runs_sum["H"] > runs_sum["A"])
print(f"  P3 H runs longer than corpus and A: {'HOLDS' if p3 else 'FAILS'}")
p4 = (selfrep["H"][0]/max(selfrep["H"][1],1) > cr/nS) and not (selfrep["A"][0]/max(selfrep["A"][1],1) > cr/nS)
print(f"  P4 H self-repeats above corpus, A does not: {'HOLDS' if p4 else 'FAILS'}")
p5_tbl = dict(p5_win)
print(f"\n# P5 cross-read: same per-cell delta on the RAW contiguous triples (block-26 population)")
print(f"  (added after run 1, because compression adds repeat adjacencies that were not literal repeats)")
raw5 = {}
for (a, b, c_), k in test.trip.items():
    if a == b:
        cell5 = raw5.setdefault(a, [0, 0, 0])
        cell5[0] += k
        cell5[1] += (predict_A(a, b) == c_) * k
        cell5[2] += (predict_H(a, b) == c_) * k
print(f"  {'cell':<9}{'n':>8}  {'A':>7}  {'H':>7}  {'delta':>8}   block 26 D3")
reg26 = {"I": 30.70, "vi": 9.80, "ii": 4.98, "IV": 0.00, "V": 0.00, "iii": -1.52}
for c_ in DEGS:
    n, hA_c, hH_c = raw5.get(c_, (0, 0, 0))
    if n:
        print(f"  {c_+','+c_:<9}{n:>8,}  {100*hA_c/n:6.2f}%  {100*hH_c/n:6.2f}%  "
              f"{100*(hH_c-hA_c)/n:+7.2f} pp   {reg26.get(c_, float('nan')):+6.2f}")
print(f"  raw repeat triples total: {sum(v[0] for v in raw5.values()):,}")
p5 = all(p5_tbl.get(c_, 0) > 0 for c_ in ("I", "vi", "ii")) and p5_tbl.get("iii", 0) <= 0
print(f"  P5 H wins I/vi/ii and loses iii on true-repeat steps: {'HOLDS' if p5 else 'FAILS'} "
      f"(I {p5_tbl.get('I',0):+.2f}, vi {p5_tbl.get('vi',0):+.2f}, ii {p5_tbl.get('ii',0):+.2f}, "
      f"iii {p5_tbl.get('iii',0):+.2f} pp)")

print("\n# DROP CONDITIONS")
if (m1H - m1A) > 0 and lo1 > 0:
    print("  D1 FIRES: free-running delta strictly positive, CI excludes 0 -> 'it loops' is wrong.")
elif not p3 and (selfrep["H"][0]/max(selfrep["H"][1],1) <= cr/nS):
    print("  D2 FIRES: no excess run length and no excess self-repeat for H -> mechanism not shown.")
else:
    print("  D1/D2 silent.")

if p2 and p3:
    print("\nLINE: \"it agreed with the record and played itself in circles\"")

print("\nDONE.")