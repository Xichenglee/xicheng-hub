#!/usr/bin/env python3
"""Block 32: does a chain with the corpus's chord grammar and no memory of d reproduce the
corpus's negative M?

Written at the 20:00 coding slot 2026-12-02 (class 117) against music/preds/block32.txt
(pre-registered commit ebbe26f, BEFORE this file existed). No retuning, no moved thresholds,
no new exclusion rules. Parser, split, profile and the fixed-effects estimator are copied from
block31.py; G4 is the proof the copy is faithful.

Populations (named in the prereg):
  C   = block-31 corpus (compressed test sequences, L >= 8), gate receipts only
  C0  = geometric control: 40,000 songs, lengths iid from C's length distribution, next degree
        repeats the previous with h0 = 3.438% else uniform over the other six degrees
  C1  = bigram control: 13,037 songs, one per corpus song at that song's exact length, first
        degree from C's first-degree distribution, then p(.|b) fitted on C's adjacent pairs
  C2  = trigram control: same, p(.|a,b) with backoff to p(.|b), backoff draws reported

Seeding (fixed in the prereg): rng(320) drives C0 then C1 then C2 in that order; rng(322) the
song-level bootstrap (fresh instance per use); rng(321) the permutation null on C1; rng(323) and
rng(324) the C1 sign-replication draws. The G4 block re-runs block-31's own null at seed 311.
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

# ---- G4 receipts (block 31, commit b8c7f53) ----
G4_SONGS, G4_STEPS, G4_REPEATS, G4_RATE = 13037, 1005923, 34582, 3.438
G4_WARM_N, G4_WARM_R, G4_COLD_N, G4_COLD_R = 251379, 12.130, 754544, 0.542
G4_W2, G4_K1, G4_QUAL = 3380, 9657, 2741
G4_M, G4_MPOOL, G4_S = -1.281, 7.448, 29.95
G4_NN, G4_NR, G4_FN, G4_FR = 41882, 5303, 91372, 4764
G4_CI = (-1.904, -0.672)
G4_W2R, G4_QUALR, G4_MR = 2877, 2284, -1.535
G4_NULL_MEAN, G4_NULL_SD = -0.018, 0.225

H0 = G4_RATE / 100.0                 # geometric control repeat probability
N_C0 = 40000
N_C1 = G4_SONGS
SEED_MAIN = 320
SEED_REPL1, SEED_REPL2 = 323, 324
SEED_NULL = 321
SEED_BOOT = 322
N_BOOT = 10000
N_NULL = 200
BOOT_QTILES = (2.5, 97.5)
NEAR_FAR_FACTOR = 2.0
P1_MIN_QUAL = 1500
P2_SOFT, P2_FAULT = 0.15, 0.50
P7_BAND = 0.30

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

DEG_IDX = {name: i for i, name in enumerate(["I", "ii", "iii", "IV", "V", "vi", "vii"])}
DEG_NAMES = ["I", "ii", "iii", "IV", "V", "vi", "vii"]

# ---------------- copied per-song profile (block31.py) ----------------
def profile_C(seq):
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

# ---------------- song-level estimator (copied) ----------------
def measure(seqs):
    steps = reps = warm_n = warm_r = cold_n = cold_r = 0
    w2 = k1 = 0
    songs = []
    kdist = collections.Counter()
    dbk = {"2-4": [0, 0], "5-9": [0, 0], "10+": [0, 0]}
    for seq in seqs:
        rp, warm = profile_C(seq)
        total = len(seq) - 2
        steps += total; reps += rp
        nw = len(warm); wr = sum(1 for d, r in warm if r)
        warm_n += nw; warm_r += wr
        cold_n += total - nw; cold_r += rp - wr
        if rp < 2:
            k1 += 1; continue
        w2 += 1; kdist[rp] += 1
        nn = nr = fn = fr = 0
        for d, r in warm:
            if 2 <= d <= 4:
                nn += 1; nr += 1 if r else 0
            elif d >= 10:
                fn += 1; fr += 1 if r else 0
        if nn >= 3 and fn >= 3:
            songs.append({"diff": 100.0 * (nr / nn - fr / fn),
                          "nn": nn, "nr": nr, "fn": fn, "fr": fr,
                          "k": rp, "warm": warm})
            for d, r in warm:
                if d >= 2:
                    key = "2-4" if d <= 4 else ("5-9" if d <= 9 else "10+")
                    dbk[key][0] += 1; dbk[key][1] += 1 if r else 0
    diffs = np.array([s["diff"] for s in songs], dtype=np.float64)
    M = float(diffs.mean()) if len(diffs) else float("nan")
    sum_nn = sum(s["nn"] for s in songs); sum_nr = sum(s["nr"] for s in songs)
    sum_fn = sum(s["fn"] for s in songs); sum_fr = sum(s["fr"] for s in songs)
    Mp = 100.0 * (sum_nr / sum_nn - sum_fr / sum_fn) if songs else float("nan")
    S = 100.0 * float((diffs > 0).mean()) if len(diffs) else float("nan")
    return {"n": len(seqs), "steps": steps, "reps": reps,
            "rate": 100.0 * reps / steps,
            "warm_n": warm_n, "warm_r": warm_r, "warm_rate": 100.0 * warm_r / warm_n,
            "cold_n": cold_n, "cold_r": cold_r, "cold_rate": 100.0 * cold_r / cold_n,
            "w2": w2, "k1": k1, "qual": len(songs), "songlist": songs,
            "diffs": diffs, "M": M, "M_pool": Mp, "S": S,
            "nn": sum_nn, "nr": sum_nr, "fn": sum_fn, "fr": sum_fr,
            "kdist": kdist, "dbk": dbk}

def boot_ci(diffs, seed=SEED_BOOT, n=N_BOOT, batch=500):
    """Song-level bootstrap, same seed and same resample count; draws batched only to keep the
    index matrix under memory (a single 10,000 x n_q int64 draw is >1 GB on large populations)."""
    if len(diffs) == 0:
        return (float("nan"), float("nan"))
    rng = np.random.default_rng(seed)
    n_q = len(diffs)
    out = np.empty(n)
    for start in range(0, n, batch):
        b = min(batch, n - start)
        idx = rng.integers(0, n_q, size=(b, n_q))
        out[start:start + b] = diffs[idx].mean(axis=1)
    lo, hi = np.percentile(out, BOOT_QTILES)
    return float(lo), float(hi)

def perm_null(songs, seed, n=N_NULL):
    """Same shuffle as block 31: keep each song's warm steps, d values and warm repeat count."""
    rng = np.random.default_rng(seed)
    out = np.empty(n)
    for t in range(n):
        tot = 0.0
        for s in songs:
            w = s["warm"]
            nw = len(w)
            k = sum(1 for d, r in w if r)
            perm = rng.permutation(nw)
            rep = np.zeros(nw, dtype=bool)
            rep[perm[:k]] = True
            nn = nr = fn = fr = 0
            for j, (d, r) in enumerate(w):
                if 2 <= d <= 4:
                    nn += 1; nr += 1 if rep[j] else 0
                elif d >= 10:
                    fn += 1; fr += 1 if rep[j] else 0
            tot += 100.0 * (nr / nn - fr / fn)
        out[t] = tot / len(songs)
    return float(out.mean()), float(out.std(ddof=1)), float(np.percentile(out, 99)), out

# =====================================================================
# TASK 1 — G4 replication gate, population C
# =====================================================================
gc = measure([comp for sid, comp in used])
r_triples = r_rep = 0
r_warm_n = r_warm_r = r_cold_n = r_cold_r = 0
for sid, degs, comp in test_seqs:
    triples, reps, warm = profile_R(degs)
    r_triples += triples; r_rep += reps
    nw = len(warm); wr = sum(1 for d, r in warm if r)
    r_warm_n += nw; r_warm_r += wr
    r_cold_n += triples - nw; r_cold_r += reps - wr
w2_r = 0; songs_R = []
for sid, degs, comp in test_seqs:
    triples, reps, warm = profile_R(degs)
    if reps < 2:
        continue
    w2_r += 1
    s = {"k": reps, "warm": warm, "nn": 0, "nr": 0, "fn": 0, "fr": 0}
    for d, r in warm:
        if 2 <= d <= 4:
            s["nn"] += 1; s["nr"] += 1 if r else 0
        elif d >= 10:
            s["fn"] += 1; s["fr"] += 1 if r else 0
    if s["nn"] >= 3 and s["fn"] >= 3:
        songs_R.append(s)
M_R = float(np.mean([100.0 * (s["nr"]/s["nn"] - s["fr"]/s["fn"]) for s in songs_R]))
ci = boot_ci(gc["diffs"], seed=312)
null_mean, null_sd, null_99, _ = perm_null(gc["songlist"], seed=311)

checks = [
    ("songs", gc["n"], G4_SONGS, "exact"),
    ("steps", gc["steps"], G4_STEPS, "exact"),
    ("repeats", gc["reps"], G4_REPEATS, "exact"),
    ("rate", gc["rate"], G4_RATE, "0.01"),
    ("warm n", gc["warm_n"], G4_WARM_N, "exact"),
    ("warm rate", gc["warm_rate"], G4_WARM_R, "0.01"),
    ("cold n", gc["cold_n"], G4_COLD_N, "exact"),
    ("cold rate", gc["cold_rate"], G4_COLD_R, "0.01"),
    ("W2_C", gc["w2"], G4_W2, "exact"),
    ("k1_C", gc["k1"], G4_K1, "exact"),
    ("qualifying", gc["qual"], G4_QUAL, "exact"),
    ("M", gc["M"], G4_M, "0.001"),
    ("M_pool", gc["M_pool"], G4_MPOOL, "0.001"),
    ("S", gc["S"], G4_S, "0.01"),
    ("near n", gc["nn"], G4_NN, "exact"),
    ("near r", gc["nr"], G4_NR, "exact"),
    ("far n", gc["fn"], G4_FN, "exact"),
    ("far r", gc["fr"], G4_FR, "exact"),
    ("CI lo", ci[0], G4_CI[0], "0.02"),
    ("CI hi", ci[1], G4_CI[1], "0.02"),
    ("W2_R", w2_r, G4_W2R, "exact"),
    ("qualifying R", len(songs_R), G4_QUALR, "exact"),
    ("M_R", M_R, G4_MR, "0.001"),
    ("null mean", null_mean, G4_NULL_MEAN, "0.02"),
    ("null sd", null_sd, G4_NULL_SD, "0.02"),
]
print("\n# G4 (replication of block 31 on population C; tolerances as registered)")
g4_ok = True
for name, got, want, tol in checks:
    if tol == "exact":
        ok = (got == want)
        print(f"  {name:>12}  got {got:,}  want {want:,}  {'ok' if ok else 'MISS'}")
    else:
        d = abs(got - want)
        ok = d <= float(tol)
        print(f"  {name:>12}  got {got:+.4f}  want {want:+.4f}  |d| {d:.4f} tol {tol}  "
              f"{'ok' if ok else 'MISS'}")
    g4_ok = g4_ok and ok
print(f"  G4 {'PASS' if g4_ok else 'FAIL'}")
if not g4_ok:
    print("\n-> FAILED-TO-RUN (G4 missed); no claims, no partial credit.")
    sys.exit(2)
print("\n# G4 holds; the copied instrument is the block-31 instrument. Reading Task 2.")

# =====================================================================
# TASK 2 — populations C0 (geometric), C1 (bigram), C2 (trigram)
# =====================================================================
lengths = np.array([len(comp) for sid, comp in used], dtype=np.int64)
firsts = np.array([DEG_IDX[comp[0]] for sid, comp in used], dtype=np.int64)
first_p = np.bincount(firsts, minlength=7) / firsts.size
print(f"\n# generation setup  lengths min {lengths.min()} max {lengths.max()} "
      f"mean {lengths.mean():.2f}   first-degree distribution "
      f"{np.round(first_p, 3).tolist()}   h0 {H0:.5f}")

def gen_geometric(rng, n):
    seqs = []
    for _ in range(n):
        L = int(lengths[rng.integers(0, lengths.size)])
        d = np.empty(L, dtype=np.int64)
        d[0] = firsts[rng.integers(0, firsts.size)]
        u = rng.random(L - 1)
        q = rng.random(L - 1)
        prev = int(d[0])
        for pos in range(1, L):
            if u[pos - 1] < H0:
                deg = prev
            else:
                j = int(q[pos - 1] * 6)
                if j > 5:
                    j = 5
                deg = j if j < prev else j + 1
            d[pos] = deg
            prev = deg
        seqs.append(d.astype(np.int8))
    return seqs

pair_cnt = np.zeros((7, 7), dtype=np.float64)
for sid, comp in used:
    for i in range(1, len(comp)):
        pair_cnt[DEG_IDX[comp[i-1]], DEG_IDX[comp[i]]] += 1
pair_row = pair_cnt.sum(axis=1)
pair_p = np.zeros((7, 7))
for b in range(7):
    if pair_row[b] > 0:
        pair_p[b] = pair_cnt[b] / pair_row[b]
    else:
        pair_p[b] = first_p            # unregistered fallback; reported if used
print(f"# bigram fit  pairs {int(pair_row.sum()):,}  rows with zero count "
      f"{int((pair_row == 0).sum())}")
print(f"  self-transition p(b|b) {np.round(np.diag(pair_p), 4).tolist()}")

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
            b = int(d[pos - 1])
            c = int(np.searchsorted(cum[b], rng.random()))
            if c > 6:
                c = 6
            d[pos] = c
        seqs.append(d.astype(np.int8))
    return seqs

trip_cnt = np.zeros((7, 7, 7), dtype=np.float64)
for sid, comp in used:
    for i in range(2, len(comp)):
        trip_cnt[DEG_IDX[comp[i-2]], DEG_IDX[comp[i-1]], DEG_IDX[comp[i]]] += 1
ctx_sum = trip_cnt.sum(axis=2)
ctx_row = trip_cnt.sum(axis=1)                 # (7,) count of first element of pair? no:
# trip_cnt[a,b,c]; context (a,b) total = ctx_sum[a,b]; bigram row for b = pair_row[b]
seen_ctx = int((ctx_sum > 0).sum())
print(f"# trigram fit  contexts seen {seen_ctx} / 49  backoff for the rest")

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
    backoffs = 0
    for _ in range(n):
        L = int(lengths[rng.integers(0, lengths.size)])
        d = np.empty(L, dtype=np.int64)
        d[0] = int(rng.choice(7, p=first_p))
        if L > 1:
            b = int(d[0])
            c = int(np.searchsorted(pair_cum[b], rng.random()))
            d[1] = min(c, 6)
        for pos in range(2, L):
            a = int(d[pos - 2]); b = int(d[pos - 1])
            if ctx_sum[a, b] > 0:
                c = int(np.searchsorted(tri_cum[a, b], rng.random()))
                if c > 6:
                    c = 6
            else:
                backoffs += 1
                c = int(np.searchsorted(pair_cum[b], rng.random()))
                if c > 6:
                    c = 6
            d[pos] = c
        seqs.append(d.astype(np.int8))
    return seqs, backoffs

rng_main = np.random.default_rng(SEED_MAIN)
c0_seqs = gen_geometric(rng_main, N_C0)
m0 = measure(c0_seqs)
ci0 = boot_ci(m0["diffs"], seed=SEED_BOOT)
print(f"\n# TASK 3  instrument check, population C0 (geometric, memoryless by construction)")
print(f"  songs {m0['n']:,}  steps {m0['steps']:,}  repeats {m0['reps']:,}  "
      f"rate {m0['rate']:.3f}%")
print(f"  W2 {m0['w2']:,}  k1 {m0['k1']:,}  qualifying {m0['qual']:,}")
print(f"  M_C0 {m0['M']:+.3f} pp    CI [{ci0[0]:+.3f}, {ci0[1]:+.3f}]  "
      f"{N_BOOT:,} resamples seed {SEED_BOOT}")
print(f"  M_pool {m0['M_pool']:+.3f}   S {m0['S']:.2f}%")
p1 = m0["qual"] >= P1_MIN_QUAL
p2 = abs(m0["M"]) <= P2_SOFT and ci0[0] <= 0 <= ci0[1]
print(f"  P1 qualifying >= {P1_MIN_QUAL:,}: {'HOLDS' if p1 else 'FAILS'}")
print(f"  P2 |M_C0| <= {P2_SOFT} and CI contains 0: {'HOLDS' if p2 else 'FAILS'}")
if abs(m0["M"]) > P2_FAULT:
    print(f"  D2 FIRES: |M_C0| {abs(m0['M']):.3f} > {P2_FAULT} -> instrument fault; "
          "no claim from any task.")
    sys.exit(3)
if not p2:
    print(f"  noise floor: |M_C0| = {abs(m0['M']):.3f} pp (used only as a stated floor)")
if not p1:
    print("  P1 failed: second C0 draw at seed 323, as registered.")
    m0b = measure(gen_geometric(np.random.default_rng(SEED_REPL1), N_C0))
    ci0b = boot_ci(m0b["diffs"], seed=SEED_BOOT)
    print(f"  C0b qualifying {m0b['qual']:,}  M_C0b {m0b['M']:+.3f} pp  "
          f"CI [{ci0b[0]:+.3f}, {ci0b[1]:+.3f}]")

c1_seqs = gen_bigram(rng_main, N_C1)
m1 = measure(c1_seqs)
ci1 = boot_ci(m1["diffs"], seed=SEED_BOOT)
print(f"\n# TASK 4  the question, population C1 (bigram grammar, no memory of d)")
print(f"  songs {m1['n']:,}  steps {m1['steps']:,}  repeats {m1['reps']:,}")
print(f"  rate {m1['rate']:.3f}% (C 3.438)   warm n {m1['warm_n']:,} at "
      f"{m1['warm_rate']:.3f}% (C 12.130)   cold n {m1['cold_n']:,} at "
      f"{m1['cold_rate']:.3f}% (C 0.542)")
g5 = (abs(m1["rate"] - G4_RATE) <= 0.30
      and abs(m1["warm_rate"] - G4_WARM_R) <= 1.0
      and abs(m1["cold_rate"] - G4_COLD_R) <= 0.30)
print(f"  G5 comparability {'PASS' if g5 else 'FAIL'}")
g6 = (G4_NN / NEAR_FAR_FACTOR <= m1["nn"] <= G4_NN * NEAR_FAR_FACTOR
      and G4_FN / NEAR_FAR_FACTOR <= m1["fn"] <= G4_FN * NEAR_FAR_FACTOR)
print(f"  near n {m1['nn']:,} (C 41,882; factor-2 lane "
      f"{G4_NN/2:,.0f}-{G4_NN*2:,.0f})   far n {m1['fn']:,} (C 91,372; lane "
      f"{G4_FN/2:,.0f}-{G4_FN*2:,.0f})")
print(f"  G6 comparability {'PASS' if g6 else 'FAIL'}")
if not (g5 and g6):
    print("  D7 FIRES: comparison invalid or underpowered; M_C1 is not read.")
    sys.exit(4)

print(f"  W2_C1 {m1['w2']:,}   k1 {m1['k1']:,}   qualifying {m1['qual']:,}")
kv = sorted(m1["kdist"].items())
print(f"  k_s distribution {kv[:12]}{' ...' if len(kv) > 12 else ''}")
print(f"  near n {m1['nn']:,} repeats {m1['nr']:,}   far n {m1['fn']:,} repeats {m1['fr']:,}")
print(f"  M_C1 {m1['M']:+.3f} pp   M_pool {m1['M_pool']:+.3f} pp   S {m1['S']:.2f}%")
print(f"  CI [{ci1[0]:+.3f}, {ci1[1]:+.3f}] pp   (C M {G4_M:+.3f}, CI {G4_CI})")
if ci1[1] < 0:
    p3 = "a"
elif ci1[0] > 0:
    p3 = "c"
else:
    p3 = "b"
print(f"  P3 outcome ({p3}) by the CI only")
print(f"  P4 pooled by d on qualifying C1 songs vs C (12.662 / 8.199 / 5.214):")
for k in ("2-4", "5-9", "10+"):
    n_, r_ = m1["dbk"][k]
    print(f"    d {k:>3}  n {n_:>9,}  R {100.0*r_/n_ if n_ else float('nan'):6.3f}%")

# P5 sign replication
m1_23 = measure(gen_bigram(np.random.default_rng(SEED_REPL1), N_C1))
m1_24 = measure(gen_bigram(np.random.default_rng(SEED_REPL2), N_C1))
p5 = (np.sign(m1["M"]) == np.sign(m1_23["M"]) == np.sign(m1_24["M"]))
print(f"\n  P5 seeds: 320 {m1['M']:+.3f}  323 {m1_23['M']:+.3f}  324 {m1_24['M']:+.3f}  "
      f"sign agreement {'HOLDS' if p5 else 'FAILS'}")

c2_seqs, backoffs = gen_trigram(rng_main, N_C1)
m2 = measure(c2_seqs)
ci2 = boot_ci(m2["diffs"], seed=SEED_BOOT)
print(f"\n# TASK 5  grammar order, population C2 (trigram, backoff to bigram)")
print(f"  songs {m2['n']:,}  steps {m2['steps']:,}  rate {m2['rate']:.3f}%  "
      f"warm {m2['warm_rate']:.3f}%  cold {m2['cold_rate']:.3f}%  backoff draws {backoffs:,}")
print(f"  qualifying {m2['qual']:,}  near n {m2['nn']:,}  far n {m2['fn']:,}")
print(f"  M_C2 {m2['M']:+.3f} pp   CI [{ci2[0]:+.3f}, {ci2[1]:+.3f}]   "
      f"M_pool {m2['M_pool']:+.3f}   S {m2['S']:.2f}%")
p6 = np.sign(m2["M"]) == np.sign(m1["M"])
print(f"  P6 agreement in sign with C1: {'HOLDS' if p6 else 'FAILS'}")

# TASK 6 — null on the control
nm, nsd, n99, _ = perm_null(m1["songlist"], seed=SEED_NULL)
print(f"\n# TASK 6  permutation null on C1 (own warm set, d values, warm repeat count, "
      f"{N_NULL} shuffles, seed {SEED_NULL})")
print(f"  null mean {nm:+.3f} pp   sd {nsd:.3f}   99th {n99:+.3f} pp")
if abs(nm) <= P7_BAND:
    p7 = "unbiased"
elif nm > P7_BAND:
    p7 = "positive bias"
else:
    p7 = "negative bias"
print(f"  P7 null mean {'in' if p7 == 'unbiased' else 'OUTSIDE'} [-{P7_BAND}, +{P7_BAND}]: "
      f"{p7}")

# ---------------- verdict ----------------
print("\n# VERDICT")
print(f"  P1 {'HOLDS' if p1 else 'FAILS'}   P2 {'HOLDS' if p2 else 'FAILS'}   "
      f"P3 ({p3})   P5 {'HOLDS' if p5 else 'FAILS'}   P6 {'HOLDS' if p6 else 'FAILS'}   "
      f"P7 {p7}")
sentences = {
    "a": "a chord that stutters once stutters again; the song did not put that repeat there, "
         "the grammar did.",
    "b": "the song's repeats land farther apart than its own chords would put them; that is the "
         "only thing block 31 has left standing.",
    "c": "the song holds its repeats off longer than its own grammar wants to.",
}
print(f"\n  sentence ({p3}) if clean: \"{sentences[p3]}\"")
clean = (p3 in "ac") and p5 and p6
print(f"  clean reading (P3 non-zero, P5 and P6 agree): {'YES' if clean else 'NO'}")
if p3 == "b":
    print("  D3 FIRES: block 31's M says nothing about musical placement; the B31 line stays "
          "void; no sampler change.")
elif p3 == "c":
    print("  D4 FIRES: a description of the corpus, not a license; no sampler change.")
elif p3 == "a":
    print("  D4-analogue: block 31's negative is grammar geometry; the B31 line stays void; "
          "no sampler change.")
if not p5:
    print("  D5 FIRES: seeds disagree in sign; answer is seed-unstable; no conclusion.")
if not p6:
    print("  D6 FIRES: C2 and C1 disagree in sign; grammar-order sensitive; no conclusion.")
print("\n  D8: no code changed after any block-32 number was printed; block stands.")
print("\nDONE.")