#!/usr/bin/env python3
"""Block 26: on repeat contexts only (a == b), does argmax P_B(c|a,a) beat argmax P_A(c|a)?

Written against music/preds/block26.txt (pre-registered 2026-11-26 ~20:55Z, commit 6ddd23e,
BEFORE this file existed). No retuning, no new knobs. Registered gates:

  A = shrunk row table P_A(c|b), k = 3000, target marginal P(c)
  B = P_B(c|a,b) = (n(a,b,c) + m*P_A(c|b)) / (n(a,b) + m), m = 300

  Self-check first: full-test log-loss must reproduce 1.498553 / 1.454861 to 1e-6,
  else the block is failed-to-run, not run.
  Repeat subset: test triples with a == b, must land in 25,000-36,000 pairs.
  Primary: hit% of argmax P_B(.|a,a) minus hit% of argmax P_A(.|a) on repeat pairs,
           paired bootstrap over TEST SONGS, 1000 resamples, seed 26.
  D1 interval includes 0 or point < 0 -> drop.
  D2 interval excludes 0 but point < +1.0 pp -> too small to rule.
  D3 per repeat cell (7 cells), counts printed, cells <500 pairs excluded from the count;
     win must hold in >= 4 of remaining cells and no remaining cell may lose > 3.0 pp.
  D4 hybrid identity: hybrid total hits == argmax_A total hits + repeat delta (else bug).
  Descriptive arm, printed BEFORE the scored comparison is read: A's row argmax vs the
     empirical argmax of P(c|a,a) for each of the 7 chords.

Counters mirror block 25 EXACTLY (pair counts only for non-final transitions, src = middle-element
of triples, tgt rebuilt from pair); that is what makes the 1e-6 self-check meaningful.
"""
import csv, re, sys, collections, math, hashlib, random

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
REPEAT_BAND = (25000, 36000)
CELL_MIN = 500
MIN_WIN_CELLS = 4
MAX_CELL_LOSS_PP = 3.0
MIN_RULE_PP = 1.0
N_BOOT = 1000
SEED = 26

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

path = sys.argv[1] if len(sys.argv) > 1 else "/tmp/chord_part.csv"
data = open(path, "rb").read().decode("utf-8", "ignore")
data = data[:data.rfind("\n")]
rows = list(csv.DictReader(data.splitlines()))

train, test = Bucket(), Bucket()
test_song_repeat = {}      # test song id -> Counter[(a,a,c)]
test_song_list = []        # every test song id, in order (bootstrap population)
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
    sid = row.get("id") or ""
    if is_test:
        test_song_list.append(sid)
    degs = [DEG_NAME.get((r - t) % 12) for r, q in chs]
    for a, b, c in zip(degs, degs[1:], degs[2:]):
        if a and b:
            bkt.pair[(a, b)] += 1
            bkt.src[b] += 1
    for a, b in zip(degs, degs[1:]):
        if a and b:
            bkt.pairs += 1
            bkt.tgt[b] += 1
    for a, b, c in zip(degs, degs[1:], degs[2:]):
        if a and b and c:
            bkt.trip[(a, b, c)] += 1
            if is_test and a == b:
                if sid not in test_song_repeat:
                    test_song_repeat[sid] = collections.Counter()
                test_song_repeat[sid][(a, b, c)] += 1
# tgt rebuilt from pair exactly as block 25 did
for bkt in (train, test):
    bkt.tgt = collections.Counter()
    for (a, b), n in bkt.pair.items():
        bkt.tgt[b] += n

print(f"script md5 {hashlib.md5(open(__file__,'rb').read()).hexdigest()}")
print(f"songs parsed {parsed}  strongly-diatonic {diat}")
print(f"train songs {train.songs}  test songs {test.songs}")
print(f"train pairs {train.pairs:,}   test pairs {test.pairs:,}   (registered 4,019,959 / 1,005,183, +-0.1%)")

# ---------------- comparability stop ----------------
ok_songs = train.songs == 51908 and test.songs == 13054
ok_pairs = (abs(train.pairs - 4019959) / 4019959 <= 0.001
            and abs(test.pairs - 1005183) / 1005183 <= 0.001)
print(f"  comparability: songs {'OK' if ok_songs else 'DRIFT'}  pairs {'OK' if ok_pairs else 'DRIFT'}")
if not (ok_songs and ok_pairs):
    print("  -> STOP: parse or split drifted; the 3.1% slice cannot be trusted. Block failed-to-run.")
    sys.exit(2)

# ---------------- models, fitted on train only ----------------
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

def top(model_row, exclude=None):
    cands = [c for c in DEGS if c != exclude] if exclude else DEGS
    return max(cands, key=lambda c: (model_row[c], -DEGS.index(c)))

# ---------------- SELF-CHECK: block-25 primary metric on full test ----------------
def logloss(fn):
    tot, n = 0.0, 0
    for (a, b, c), k in test.trip.items():
        tot += -math.log(max(fn(a, b, c), FLOOR)) * k
        n += k
    return tot / n, n

llA, nAll = logloss(lambda a, b, c: A[b][c])
llB, _ = logloss(lambda a, b, c: B[(a, b)][c])
print(f"\n# SELF-CHECK (block 25 primary reproduced on the full test set, {nAll:,} triples)")
print(f"  A {llA:.6f} (registered {SELF_CHECK_A:.6f})   B {llB:.6f} (registered {SELF_CHECK_B:.6f})")
repro = abs(llA - SELF_CHECK_A) <= 1e-6 and abs(llB - SELF_CHECK_B) <= 1e-6
print(f"  reproduce to 1e-6: {'YES' if repro else 'NO -> block failed-to-run, slice not trusted'}")
if not repro:
    sys.exit(3)

# ---------------- repeat subset ----------------
reps = {(a, b, c): k for (a, b, c), k in test.trip.items() if a == b}
n_rep = sum(reps.values())
print(f"\n# REPEAT SUBSET: {n_rep:,} test pairs with a == b "
      f"({100*n_rep/nAll:.2f}% of test), band {REPEAT_BAND[0]:,}-{REPEAT_BAND[1]:,}")
if not (REPEAT_BAND[0] <= n_rep <= REPEAT_BAND[1]):
    print("  -> STOP: repeat subset outside the registered band. Split/parser drifted.")
    sys.exit(4)

predA = {b: top(A[b]) for b in DEGS}
predB = {a: top(B[(a, a)]) for a in DEGS}

# ---------------- descriptive arm, printed BEFORE the scored result ----------------
print("\n# DESCRIPTIVE ARM (read this before the scored comparison below)")
same_all = True
for a in DEGS:
    obs = collections.Counter()
    tot = 0
    for c in DEGS:
        k = test.trip.get((a, a, c), 0)
        obs[c] += k
        tot += k
    best = max(DEGS, key=lambda c: (obs[c], -DEGS.index(c)))
    same_all = same_all and predA[a] == best
    print(f"  a={a:>4}: repeat pairs {tot:>6,}  empirical {best:<4} "
          f"({100*obs[best]/max(tot,1):4.1f}%)  A argmax {predA[a]:<4} "
          f"{'SAME' if predA[a] == best else 'DIFFERENT'}   B argmax {predB[a]:<4}")
if same_all:
    print("  -> registered note: A and the empirical argmax agree in all 7 repeat cells;")
    print("     B cannot win on hits, so D1's drop is an expected outcome, not a surprise.")

# ---------------- primary: hit rates on repeat pairs ----------------
hitsA = hitsB = 0
for (a, b, c), k in reps.items():
    if predA[a] == c:
        hitsA += k
    if predB[a] == c:
        hitsB += k
rateA, rateB = 100.0 * hitsA / n_rep, 100.0 * hitsB / n_rep
delta = rateB - rateA
print(f"\n# PRIMARY on repeat pairs ({n_rep:,})")
print(f"  argmax P_A(.|a)    {rateA:.3f}%  ({hitsA:,})")
print(f"  argmax P_B(.|a,a)  {rateB:.3f}%  ({hitsB:,})")
print(f"  delta              {delta:+.3f} pp")

# per-song vectors for the paired bootstrap (resampling unit: TEST SONG)
song_vec = {}
for sid, cnt in test_song_repeat.items():
    hA = hB = n = 0
    for (a, b, c), k in cnt.items():
        n += k
        if predA[a] == c:
            hA += k
        if predB[a] == c:
            hB += k
    song_vec[sid] = (n, hA, hB)
pop = [song_vec.get(sid, (0, 0, 0)) for sid in test_song_list]
assert len(pop) == test.songs, (len(pop), test.songs)
print(f"  songs carrying repeat pairs: {len(song_vec):,} of {test.songs:,} test songs; "
      f"bootstrap resamples all {test.songs:,} test song slots (zero-carry included)")

rng = random.Random(SEED)
K = len(pop)
deltas = []
for _ in range(N_BOOT):
    n = hA = hB = 0
    for _ in range(K):
        dn, dhA, dhB = pop[rng.randrange(K)]
        n += dn; hA += dhA; hB += dhB
    if n:
        deltas.append(100.0 * (hB - hA) / n)
deltas.sort()
lo, hi = deltas[int(0.025 * len(deltas))], deltas[int(0.975 * len(deltas)) - 1]
print(f"  bootstrap ({N_BOOT} resamples, seed {SEED}): 95% CI [{lo:+.3f}, {hi:+.3f}] pp")

# ---------------- gates ----------------
print("\n# GATES")
if (lo <= 0.0 <= hi) or delta <= 0.0:
    print(f"  D1 FIRES: interval includes 0 or point is negative (point {delta:+.3f}, CI [{lo:+.3f},{hi:+.3f}])")
    print("  -> the repeat rule is DROPPED. B stays a calibration note; I stop looking for value in more history.")
elif delta < MIN_RULE_PP:
    print(f"  D2 FIRES: real but too small to rule (point {delta:+.3f} pp < {MIN_RULE_PP} pp)")
else:
    print(f"  D1/D2 silent: interval excludes 0 and point {delta:+.3f} pp >= {MIN_RULE_PP} pp")

# D3 per-cell
cell = {}
for a in DEGS:
    n = hA = hB = 0
    for c in DEGS:
        k = test.trip.get((a, a, c), 0)
        n += k
        if predA[a] == c:
            hA += k
        if predB[a] == c:
            hB += k
    cell[a] = (n, hA, hB)
print("\n# D3 per repeat cell (a == a): count / A % / B % / delta pp")
scored = []
for a in DEGS:
    n, hA, hB = cell[a]
    d = 100.0 * (hB - hA) / n if n else float("nan")
    tag = ""
    if n < CELL_MIN:
        tag = f"  EXCLUDED (n < {CELL_MIN})"
    else:
        scored.append((a, d))
    print(f"  {a:>4},{a:<4}: {n:>6,}  {100*hA/max(n,1):6.2f}%  {100*hB/max(n,1):6.2f}%  {d:+6.2f}{tag}")
wins = sum(1 for a, d in scored if d > 0)
worst = min((d for a, d in scored), default=float("nan"))
print(f"  scored cells {len(scored)}; B wins {wins}; worst cell delta {worst:+.2f} pp "
      f"(allowed -{MAX_CELL_LOSS_PP} pp)")
if wins < MIN_WIN_CELLS or worst < -MAX_CELL_LOSS_PP:
    print(f"  -> D3 FIRES: local to named cells (needs >= {MIN_WIN_CELLS} wins and no cell worse than "
          f"-{MAX_CELL_LOSS_PP} pp).")
else:
    print("  D3 silent: the win is not one cell's story.")

# D4 hybrid identity
tot_A = tot_B = tot_H = 0
for (a, b, c), k in test.trip.items():
    if predA[b] == c:
        tot_A += k
    if predB[a] == c:
        tot_B += k
    pred_h = predB[a] if a == b else predA[b]
    if pred_h == c:
        tot_H += k
repeat_delta = hitsB - hitsA
print("\n# D4 hybrid identity (B on repeat contexts, A everywhere else)")
print(f"  argmax_A total test hits       {tot_A:,}")
print(f"  argmax_B total test hits       {tot_B:,}")
print(f"  repeat delta (B - A on a==b)   {repeat_delta:+,}")
print(f"  hybrid total hits (measured)   {tot_H:,}")
print(f"  expected (A total + delta)     {tot_A + repeat_delta:,}")
if tot_H != tot_A + repeat_delta:
    print("  -> D4 FIRES: the wiring is wrong. Reported as a bug, not a result.")
    sys.exit(5)
print("  D4 silent: identity holds exactly.")

print("\nDONE.")