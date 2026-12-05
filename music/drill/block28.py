#!/usr/bin/env python3
"""Block 28: is the lock in the counts or in the decoder?

Written against music/preds/block28.txt (pre-registered 2026-11-29 ~14:5x Manila, commit bf56244,
BEFORE this file existed). No retuning, no knobs, no new exclusion rules.

  A  P_A(c|b)    = (n(b,c) + k*P(c)) / (n(b) + k),   k = 3000
  B  P_B(c|a,b)  = (n(a,b,c) + m*P_A(c|b)) / (n(a,b) + m),  m = 300
  H  hybrid      = B when a == b, A otherwise.

TASK 1  replication gates G1 (counts + block-25 log-loss), G2 (block-27 teacher-forced),
        G3 (block-27 generation diagnostics 13,037 / 696 / 574 / 4.670 / 84.4).
TASK 2  on the RAW contiguous test triples with a == b (block-26 population):
        C(a) corpus share of c == a, M(a) = P_B(c == a | a, a), T(a) = argmax, D(a) = M - C,
        bootstrap CI on D(a) over test songs (1,000 resamples, seed 28).
TASK 3  free-run the same 13,037 songs with SAMPLING from P_B on the a == b cells
        (numpy Generator seed 280, temperature 1, one draw per step in song order),
        plus a seed-281 pass for the D4 gate and an argmax replay through the same code path.

Parser, split, counters, k/m, H definition: copied from block27.py (which copied block26.py), not
rewritten, so the 1e-6 self-check is meaningful.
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
SEED = 28          # block 28 bootstrap seed
SEED_SAMP = 280    # block 28 sampling seed (registered)
SEED_SAMP2 = 281   # second sampling pass (D4)
LOCKABLE = ("I", "vi", "ii")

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

def predict_A(a, b):
    return top(A[b])
def predict_H(a, b):
    return top(B[(a, b)]) if a == b else top(A[b])

# ---------------- self-check: block-25 log-loss (G1) ----------------
def logloss(fn):
    tot, n = 0.0, 0
    for (a, b, c), k in test.trip.items():
        tot += -math.log(max(fn(a, b, c), FLOOR)) * k
        n += k
    return tot / n, n

llA, nAll = logloss(lambda a, b, c: A[b][c])
llB, _ = logloss(lambda a, b, c: B[(a, b)][c])
print(f"\n# G1 SELF-CHECK (full test set, {nAll:,} triples)")
print(f"  A {llA:.6f} (registered {SELF_CHECK_A:.6f})   B {llB:.6f} (registered {SELF_CHECK_B:.6f})")
repro = abs(llA - SELF_CHECK_A) <= 1e-6 and abs(llB - SELF_CHECK_B) <= 1e-6
print(f"  reproduce to 1e-6: {'YES' if repro else 'NO -> block failed-to-run'}")
if not repro:
    sys.exit(3)

# ---------------- G2: block-27 teacher-forced replication ----------------
hitsA = hitsH = 0
for (a, b, c), k in test.trip.items():
    if predict_A(a, b) == c:
        hitsA += k
    if predict_H(a, b) == c:
        hitsH += k
accA, accH = 100.0 * hitsA / nAll, 100.0 * hitsH / nAll
print(f"\n# G2 teacher-forced argmax ({nAll:,} triples)")
print(f"  A {accA:.3f}%  (registered {REG_ACC_A:.2f})")
print(f"  H {accH:.3f}%  (registered {REG_ACC_H:.2f})")
print(f"  delta {accH-accA:+.3f} pp  (registered {REG_DELTA:+.2f})")
g2 = (abs(accA - REG_ACC_A) <= G1_TOL and abs(accH - REG_ACC_H) <= G1_TOL
      and abs((accH - accA) - REG_DELTA) <= G1_TOL)
print(f"  G2 {'PASS' if g2 else 'FAIL'} (tolerance {G1_TOL} pp)")
if not g2:
    print("  -> FAILED-TO-RUN: teacher-forced replication off; no claims.")
    sys.exit(4)

# ---------------- song sequences ----------------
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
print(f"\n# SEQUENCES: {len(test_seqs):,} test songs; non-diatonic tokens removed for generation "
      f"{removed:,} of {rawd:,} ({100.0*removed/max(rawd,1):.1f}%)")
used = [(sid, comp) for sid, degs, comp in test_seqs if len(comp) >= MIN_LEN]
print(f"  songs with L >= {MIN_LEN} after compression: {len(used):,} of {len(test_seqs):,}")

# ---------------- TASK 1 / G3: argmax free-run (block-27 diagnostics) ----------------
def argmax_run(seqs):
    """Block-27 style argmax free-run. Returns aggregate dict + per-song rows."""
    out = []
    steps = 0
    selfrep = [0, 0]
    runs_sum = 0.0
    for sid, comp in seqs:
        L = len(comp)
        g = list(comp[:2])
        for i in range(2, L):
            g.append(predict_H(g[i-2], g[i-1]))
        steps += L - 2
        out.append((sid, comp, g))
    # per-song mean run length = len / numruns
    mean_runs = [len(g) / (1 + sum(1 for i in range(1, len(g)) if g[i] != g[i-1]))
                 for sid, comp, g in out]
    for sid, comp, g in out:
        for i in range(2, len(g)):
            selfrep[1] += 1
            if g[i] == g[i-1]:
                selfrep[0] += 1
    repeat_songs = [i for i, (sid, comp, g) in enumerate(out)
                    if any(g[j] == g[j-1] for j in range(2, len(g)))]
    seed_rep = [i for i, (sid, comp, g) in enumerate(out) if comp[0] == comp[1]]
    return out, steps, selfrep, mean_runs, repeat_songs, seed_rep

amarg, am_steps, am_self, am_runs, am_rep, am_seed = argmax_run(used)
import statistics as st
mean_all = st.mean(am_runs)
mean_rep = st.mean([am_runs[i] for i in am_rep]) if am_rep else float("nan")
s1_arg = 100.0 * len(am_rep) / len(used)
s2_arg = 100.0 * am_self[0] / max(am_self[1], 1)
print(f"\n# G3 block-27 argmax free-run reproduction ({len(used):,} songs, {am_steps:,} steps)")
print(f"  seed-repeat songs {len(am_seed):,}  (registered 696)")
print(f"  songs that ever repeat {len(am_rep):,} = {s1_arg:.2f}%  (registered 574 / 4.40%)")
print(f"  S2 self-repeat {s2_arg:.3f}%  (registered 4.699%)")
print(f"  S3 mean run all {mean_all:.4f} (registered 4.670)  on repeaters {mean_rep:.2f} (registered 84.4)")
g3 = (len(am_seed) == 696 and len(am_rep) == 574 and abs(mean_all - 4.670) <= 0.1
      and abs(mean_rep - 84.4) <= 0.1 and abs(s2_arg - 4.699) <= 0.05)
print(f"  G3 {'PASS' if g3 else 'FAIL'}")
if not g3:
    print("  -> FAILED-TO-RUN: block-27 diagnostics do not reproduce; no claims.")
    sys.exit(5)

# ---------------- TASK 2: per-cell C / M / T / D on the raw contiguous population ----------------
print(f"\n# TASK 2 self-cell table (raw contiguous test triples with a == b)")
rows_by_song = []   # per song: dict a -> [n, events(c==a)]
cell_n = collections.Counter()
cell_ev = collections.Counter()
for sid, degs, comp in test_seqs:
    d = {}
    for i in range(2, len(degs)):
        a, b, c = degs[i-2], degs[i-1], degs[i]
        if not (a and b and c) or a != b:
            continue
        k = d.setdefault(a, [0, 0])
        k[0] += 1
        k[1] += (c == a)
        cell_n[a] += 1
        cell_ev[a] += (c == a)
    rows_by_song.append(d)

print(f"  {'cell':<6}{'n':>9}  {'C(a)':>7}  {'M(a)':>7}  {'T(a)':>6}  {'D(a)':>8}   95% CI on D (song bootstrap, seed {SEED})")
table = {}
rng = np.random.default_rng(SEED)
NS = len(rows_by_song)
idx = rng.integers(0, NS, size=(N_BOOT, NS))
for a in DEGS:
    n = cell_n.get(a, 0)
    if n < 100:
        print(f"  {a:<6}{n:>9,}  (n < 100, not reported)")
        continue
    C = cell_ev[a] / n
    M = B[(a, a)][a]
    T = top(B[(a, a)])
    D = M - C
    nv = np.array([r.get(a, [0, 0])[0] for r in rows_by_song], dtype=np.float64)
    ev = np.array([r.get(a, [0, 0])[1] for r in rows_by_song], dtype=np.float64)
    nb = nv[idx].sum(axis=1)
    evb = ev[idx].sum(axis=1)
    Db = (M - evb / np.maximum(nb, 1))[nb > 0]
    lo, hi = np.percentile(Db, [2.5, 97.5])
    table[a] = dict(n=n, C=C, M=M, T=T, D=D, lo=float(lo), hi=float(hi))
    print(f"  {a:<6}{n:>9,}  {C:7.3f}  {M:7.3f}  {T:>6}  {D:+8.3f}   [{lo:+.3f}, {hi:+.3f}]")

# ---------------- TASK 3: sampled free-run on the same songs ----------------
def decode_run(seqs, seed=None, mode="argmax", temp=1.0):
    """Free-run H. On a == b cells: argmax if mode == 'argmax', else sample from P_B.
    On a != b cells the answer is always A's argmax (A does not change).
    One Generator per call, one draw per sampled step, in song order."""
    rng = np.random.default_rng(seed) if mode == "sample" else None
    out = []
    for sid, comp in seqs:
        L = len(comp)
        g = list(comp[:2])
        for i in range(2, L):
            a, b = g[i-2], g[i-1]
            if a == b and mode == "sample":
                row = B[(a, b)]
                p = np.array([row[c] for c in DEGS], dtype=np.float64)
                if temp != 1.0:
                    # temp -> 0 degenerates to argmax; kept for the D4 replay
                    w = np.power(p, 1.0 / max(temp, 1e-9))
                    p = w / w.sum()
                u = rng.random()
                acc = 0.0
                chosen = DEGS[-1]
                for ci, c in enumerate(DEGS):
                    acc += p[ci]
                    if u <= acc:
                        chosen = c
                        break
                g.append(chosen)
            else:
                g.append(top(B[(a, b)]) if a == b else top(A[b]))
        out.append((sid, comp, g))
    return out

def summarize(out, seqs):
    steps = sum(len(g) - 2 for sid, comp, g in out)
    rep = [i for i, (sid, comp, g) in enumerate(out) if any(g[j] == g[j-1] for j in range(2, len(g)))]
    self_steps = sum(1 for sid, comp, g in out for j in range(2, len(g)) if g[j] == g[j-1])
    ret_steps = sum(len(g) - 2 for sid, comp, g in out)
    runs = [len(g) / (1 + sum(1 for j in range(1, len(g)) if g[j] != g[j-1])) for sid, comp, g in out]
    lengths_ok = all(len(g) == len(comp) for sid, comp, g in out)
    alpha_ok = all(c in DEGS for sid, comp, g in out for c in g)
    return dict(steps=steps, rep=rep, s1=100.0 * len(rep) / len(out), s2=100.0 * self_steps / max(ret_steps, 1),
                runs=runs, lengths_ok=lengths_ok, alpha_ok=alpha_ok,
                n_rep_steps=ret_steps, self_steps=self_steps)

s280 = summarize(decode_run(used, seed=SEED_SAMP, mode="sample"), used)
s281 = summarize(decode_run(used, seed=SEED_SAMP2, mode="sample"), used)
s_arg = summarize(decode_run(used, mode="argmax"), used)

print(f"\n# TASK 3 sampled free-run ({len(used):,} songs, temperature 1, seed {SEED_SAMP})")
print(f"  S1 songs that ever repeat {len(s280['rep']):,} = {s280['s1']:.3f}%   (argmax 574 / {s1_arg:.2f}%)")
print(f"  S2 self-repeat on generation steps {s280['s2']:.3f}%   (argmax H {s2_arg:.3f}%, corpus 3.438%)")
print(f"  S3 mean run overall {st.mean(s280['runs']):.4f}   argmax {mean_all:.4f}")
if s280['rep']:
    print(f"  S3 mean run on songs that ever repeat {st.mean([s280['runs'][i] for i in s280['rep']]):.2f}")
else:
    print("  S3 mean run on songs that ever repeat n/a (none)")

opener_idx = [i for i, (sid, comp, g) in enumerate(amarg) if comp[0] == comp[1]]
opener_runs = [s280['runs'][i] for i in opener_idx]
meanM_lock = st.mean(table[a]["M"] for a in LOCKABLE if a in table)
geo = 1.0 / (1.0 - meanM_lock)
print(f"\n# P6 arithmetic: mean M over lockable cells {meanM_lock:.4f} -> 1/(1-M) = {geo:.3f}")
print(f"  opener songs (true first pair repeats): {len(opener_idx):,}")
print(f"  sampled mean run on opener songs: {st.mean(opener_runs):.4f}  (|diff| {abs(st.mean(opener_runs)-geo):.3f})")

# ---------------- D4 bug gates ----------------
print(f"\n# D4 bug gates")
steps_expected = sum(len(c) - 2 for _, c in used)
steps_ok = s280['steps'] == steps_expected
print(f"  sampled steps {s280['steps']:,} == expected {steps_expected:,}: {'OK' if steps_ok else 'D4 FIRES'}")
print(f"  lengths equal to truth: {'OK' if s280['lengths_ok'] and s281['lengths_ok'] else 'D4 FIRES'}")
print(f"  all sampled chords inside the 7 degrees: {'OK' if s280['alpha_ok'] and s281['alpha_ok'] else 'D4 FIRES'}")
print(f"  seed {SEED_SAMP2} S1 {s281['s1']:.3f}%  vs seed {SEED_SAMP} {s280['s1']:.3f}%  "
      f"gap {abs(s281['s1']-s280['s1']):.3f} pp -> {'OK' if abs(s281['s1']-s280['s1'])<=0.5 else 'D4 FIRES'}")
arg_rep = len(s_arg['rep'])
arg_s2 = s_arg['s2']
print(f"  argmax through the same code path: songs that repeat {arg_rep:,} (registered 574)  "
      f"self-repeat {arg_s2:.3f}% (registered 4.699%)")
d4 = (s280['steps'] == sum(len(c) - 2 for _, c in used) and s280['lengths_ok'] and s281['lengths_ok']
      and s280['alpha_ok'] and s281['alpha_ok'] and abs(s281['s1'] - s280['s1']) <= 0.5
      and arg_rep == 574 and abs(arg_s2 - 4.699) <= 0.05)
print(f"  D4 {'PASS' if d4 else 'FIRES'}")
if not d4:
    print("  -> D4 fires; S-numbers below are not to be read.")
    sys.exit(6)

# ---------------- P4: the 122 walkers, per cell ----------------
print(f"\n# P4 opener split (argmax H): locked vs walked, per opening cell")
opener_split = collections.Counter()   # a -> [locked, walked]
for i, (sid, comp, g) in enumerate(amarg):
    if comp[0] != comp[1]:
        continue
    a = comp[0]
    k = opener_split.setdefault(a, [0, 0])
    k[0 if any(g[j] == g[j-1] for j in range(2, len(g))) else 1] += 1
for a in DEGS:
    lo_l, wa = opener_split.get(a, [0, 0])
    T = table.get(a, {}).get("T")
    if lo_l or wa:
        print(f"  {a:<4} openers {lo_l+wa:>4}: locked {lo_l:>4}  walked {wa:>4}   T(a)={T}")

# ---------------- predictions ----------------
print("\n# PREDICTIONS")
p1 = all(table.get(a, {}).get("T") == a for a in LOCKABLE) and \
     all(table.get(a, {}).get("T") not in (None, a) for a in ("IV", "V"))
print(f"  P1 T(a)==a on I/vi/ii and T(a)!=a on IV/V: {'HOLDS' if p1 else 'FAILS'}"
      f"  (T: " + ", ".join(f"{a}={table.get(a,{}).get('T')}" for a in DEGS if a in table) + ")")
p2 = all(0.25 <= table[a]["C"] <= 0.70 for a in LOCKABLE if a in table)
print(f"  P2 0.25 <= C(a) <= 0.70 on I/vi/ii: {'HOLDS' if p2 else 'FAILS'}"
      f"  (C: " + ", ".join(f"{a}={table[a]['C']:.3f}" for a in LOCKABLE if a in table) + ")")
p3 = all(table[a]["D"] > 0 and table[a]["lo"] > 0 and 0.10 <= table[a]["D"] <= 0.50
         for a in LOCKABLE if a in table)
print(f"  P3 D(a) > 0, CI excludes 0, point in [+0.10,+0.50] on I/vi/ii: {'HOLDS' if p3 else 'FAILS'}"
      f"  (D: " + ", ".join(f"{a}={table[a]['D']:+.3f} [{table[a]['lo']:+.3f},{table[a]['hi']:+.3f}]" for a in LOCKABLE if a in table) + ")")
walker_cells = collections.Counter()
for sid, comp, g in amarg:
    if comp[0] == comp[1] and not any(g[j] == g[j-1] for j in range(2, len(g))):
        walker_cells[comp[0]] += 1
p4 = all(table.get(a, {}).get("T") != a for a in walker_cells)
print(f"  walkers by opening cell: " + ", ".join(f"{a}={n}" for a, n in walker_cells.items()))
print(f"  P4 walkers leave on cells where T(a)!=a: {'HOLDS' if p4 else 'FAILS'}")
p5 = s280['s1'] <= 1.0
print(f"  P5 S1 <= 1.0%: {'HOLDS' if p5 else 'FAILS'} ({s280['s1']:.3f}%)")
p6 = abs(st.mean(opener_runs) - geo) <= 1.0
print(f"  P6 opener mean run within +/-1.0 of 1/(1-M): {'HOLDS' if p6 else 'FAILS'}")
p7 = s280['s2'] >= s2_arg
print(f"  P7 sampled S2 >= argmax S2: {'HOLDS' if p7 else 'FAILS'} ({s280['s2']:.3f} vs {s2_arg:.3f})")

print("\n# DROP CONDITIONS")
print(f"  D1 T(a)!=a on a lockable cell: {'FIRES' if not p1 else 'silent'}")
d2 = all(table[a]["D"] <= 0.05 and table[a]["lo"] <= 0 <= table[a]["hi"] for a in LOCKABLE if a in table)
print(f"  D2 D(a)<=0.05 on all lockable cells with CI covering 0: {'FIRES' if d2 else 'silent'}")
d3 = abs(s280['s1'] - s1_arg) <= 1.0
print(f"  D3 sampled S1 within 1.0 pp of argmax 4.40%: {'FIRES' if d3 else 'silent'} "
      f"(gap {abs(s280['s1']-s1_arg):.2f} pp)")

if p1 and p3:
    print("\nLINE: \"the record only leans toward staying; my argmax is what holds it down\"")
else:
    print("\nLINE: not published (P1 and P3 did not both hold).")

print("\nDONE.")