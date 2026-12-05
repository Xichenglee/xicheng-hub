#!/usr/bin/env python3
"""Block 25: does MORE history help?  P(c|a,b) against P(c|b).

Written against music/preds/block25.txt (pre-registered 2026-11-26 ~12:05Z, commit 8ca7447,
BEFORE this file existed). Nothing here changes the registered design; the preds file does not
change after this run, and any change would be logged as a deviation in NOTES.md.

  A: P_A(c|b)   = (n(b,c) + k*P(c)) / (n(b) + k),      k = 3000 counts  (block 24's winner)
  B: P_B(c|a,b) = (n(a,b,c) + m*P_A(c|b)) / (n(a,b) + m),  m = 300 counts (fixed in the pre-reg)

Primary metric: mean per-pair LOG-LOSS on TEST pairs, nats. It can get worse; that is why it is primary.
D1 drop if logloss(B) >= logloss(A)  |  D2 tie band 0.002 nats = INDISTINGUISHABLE
D3 B must improve >= 18 of the 42 non-repeat cells  |  D4 per-row argmax cost printed
D5 decade transfer: X-fitted row table must beat marginal-only on a majority of usable (X,Y) pairs
D6 within-decade refit printed alongside so the transfer penalty is a number
"""
import csv, re, sys, collections, math, hashlib, itertools

ROOT = {"C":0,"Cs":1,"D":2,"Ds":3,"E":4,"F":5,"Fs":6,"G":7,"Gs":8,"A":9,"As":10,"B":11}
MAJOR = {0,2,4,5,7,9,11}
DEG_NAME = {0:"I",2:"ii",4:"iii",5:"IV",7:"V",9:"vi",11:"vii"}
EXPECT = {0:"maj",2:"min",4:"min",5:"maj",7:"maj",9:"min",11:"dim"}
SEC = re.compile(r"<[^>]*>")
TOK = re.compile(r"^([A-G]s?)(.*)$")
DEGS = [DEG_NAME[k] for k in (0,2,4,5,7,9,11)]
K_SHRINK = 3000
M_B = 300          # fixed in the pre-registration, not tuned anywhere
FLOOR = 1e-12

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
        self.pair = collections.Counter()    # (a,b)
        self.trip = collections.Counter()    # (a,b,c)
        self.src = collections.Counter()     # b
        self.tgt = collections.Counter()     # c
        self.songs = 0
        self.pairs = 0

path = sys.argv[1] if len(sys.argv) > 1 else "/tmp/chord_part.csv"
data = open(path, "rb").read().decode("utf-8", "ignore")
data = data[:data.rfind("\n")]
rows = list(csv.DictReader(data.splitlines()))

train, test = Bucket(), Bucket()
dec = collections.defaultdict(Bucket)
dec_songs = collections.Counter()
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
    bkt = test if song_key(row) % 5 == 0 else train
    bkt.songs += 1
    d = (row.get("decade") or "").strip()
    if d:
        dec_songs[d] += 1
        db = dec[d]
    else:
        db = None
    degs = [DEG_NAME.get((r - t) % 12) for r, q in chs]
    for a, b, c in zip(degs, degs[1:], degs[2:]):
        if a and b:
            bkt.pair[(a, b)] += 1
            bkt.src[b] += 1
            bkt.tgt[c if c else None] += 0
    for a, b in zip(degs, degs[1:]):
        if a and b:
            bkt.pairs += 1
            bkt.tgt[b] += 1
            if db is not None:
                db.pair[(a, b)] += 1
                db.pairs += 1
                db.tgt[b] += 1
                db.src[b] += 1
    for a, b, c in zip(degs, degs[1:], degs[2:]):
        if a and b and c:
            bkt.trip[(a, b, c)] += 1
            if db is not None:
                db.trip[(a, b, c)] += 1
# fix tgt counters that were bumped only in the pair loop (tgt counts targets, not sources)
for bkt in [train, test] + list(dec.values()):
    bkt.tgt = collections.Counter()
    for (a, b), n in bkt.pair.items():
        bkt.tgt[b] += n

print(f"songs parsed {parsed}  strongly-diatonic {diat}")
print(f"train songs {train.songs}  test songs {test.songs}")
print(f"train pairs {train.pairs:,}   test pairs {test.pairs:,}   "
      f"(block 24: 4,019,959 / 1,005,183; registered stop if off by >2%)")
print(f"train triples {sum(train.trip.values()):,}  test triples {sum(test.trip.values()):,}")
print("uses per source (train | test): " + "  ".join(
    f"{a}={train.src.get(a,0):,}|{test.src.get(a,0):,}" for a in DEGS))

# ---------------- pre-printed sample check, BEFORE any fitting ----------------
print("\n# PRE-PRINTED n(a,b) ON TRAIN (49 cells). Cells under 5,000 were named in the pre-reg")
thin = []
for a in DEGS:
    line = []
    for b in DEGS:
        n = train.pair.get((a, b), 0)
        if n < 5000:
            thin.append((a, b, n))
        line.append(f"{n:>8,}")
    print(f"  a={a:>4}: " + " ".join(line))
print(f"  cells under 5,000 train uses ({len(thin)}): "
      + (", ".join(f"{a}->{b} ({n:,})" for a, b, n in thin) if thin else "none"))

# ---------------- model A: shrunk row table, fitted on train only ----------------
TP = train.pairs
G = {c: (train.tgt.get(c, 0) / TP if TP else 0.0) for c in DEGS}
A = {}
for b in DEGS:
    n_b = train.src.get(b, 0)
    A[b] = {}
    for c in DEGS:
        nc = train.pair.get((b, c), 0)
        A[b][c] = (nc + K_SHRINK * G[c]) / (n_b + K_SHRINK)

# ---------------- model B: second-order, backed off to A with m = 300 ----------------
B = {}
for a in DEGS:
    for b in DEGS:
        n_ab = train.pair.get((a, b), 0)
        B[(a, b)] = {}
        for c in DEGS:
            n_abc = train.trip.get((a, b, c), 0)
            B[(a, b)][c] = (n_abc + M_B * A[b][c]) / (n_ab + M_B)

# ---------------- primary: mean per-pair log-loss on TEST ----------------
def logloss(pair_model_fn, trip_model_fn):
    tot = 0.0
    n = 0
    for (a, b, c), k in test.trip.items():
        p = max(trip_model_fn(a, b, c), FLOOR)
        tot += -math.log(p) * k
        n += k
    return tot / n, n

llA, nA = logloss(lambda a, b, c: A[b][c], lambda a, b, c: A[b][c])
llB, nB = logloss(lambda a, b, c: A[b][c], lambda a, b, c: B[(a, b)][c])
print(f"\n# PRIMARY: mean per-pair log-loss on TEST triples ({nB:,} pairs)")
print(f"  A  P(c|b)     {llA:.6f} nats/pair")
print(f"  B  P(c|a,b)   {llB:.6f} nats/pair")
gain = llA - llB
print(f"  gain A-B      {gain:+.6f} nats/pair  ({100*gain/llA:+.3f}% of A)")
if llB >= llA:
    print("  -> D1 FIRES: more history does NOT help. The claim is dropped.")
elif gain < 0.002:
    print("  -> D2 FIRES: inside the 0.002 tie band. Recorded as INDISTINGUISHABLE, not a win.")
else:
    print("  -> neither D1 nor D2: B improves by more than the tie band.")

# ---------------- D3: per-cell improvement on the 42 non-repeat cells ----------------
cell_A, cell_B, cell_n = {}, {}, {}
for (a, b, c), k in test.trip.items():
    if a == b:
        continue
    if (a, b) not in cell_A:
        cell_A[(a, b)] = 0.0; cell_B[(a, b)] = 0.0; cell_n[(a, b)] = 0
    cell_A[(a, b)] += -math.log(max(A[b][c], FLOOR)) * k
    cell_B[(a, b)] += -math.log(max(B[(a, b)][c], FLOOR)) * k
    cell_n[(a, b)] += k
better = [k for k in cell_A if cell_n[k] > 0 and cell_B[k] / cell_n[k] < cell_A[k] / cell_n[k]]
worse = [k for k in cell_A if cell_n[k] > 0 and cell_B[k] / cell_n[k] > cell_A[k] / cell_n[k]]
print(f"\n# D3: cells where B beats A on TEST log-loss: {len(better)} of {len(cell_A)} non-repeat cells")
print(f"  B worse on {len(worse)} cells; largest gains: "
      + ", ".join(f"{a}->{b} {1000*(cell_A[(a,b)]-cell_B[(a,b)])/cell_n[(a,b)]:+.1f}me" for a, b in
                  sorted(cell_A, key=lambda k: -(cell_A[k]-cell_B[k])/max(cell_n[k],1))[:6]))
print(f"  largest losses: "
      + ", ".join(f"{a}->{b} {1000*(cell_A[(a,b)]-cell_B[(a,b)])/cell_n[(a,b)]:+.1f}me" for a, b in
                  sorted(cell_A, key=lambda k: (cell_A[k]-cell_B[k])/max(cell_n[k],1))[:6]))
if len(better) < 18:
    print(f"  -> D3 FIRES: gain carried by fewer than 18 cells ({len(better)}). "
          "Recorded as local to those cells, not as 'second order is informative'.")

# ---------------- secondary: within-row argmax on TEST ----------------
def top(model_row, exclude):
    return max((c for c in DEGS if c != exclude),
               key=lambda c: (model_row[c], -DEGS.index(c)))

print("\n# SECONDARY: within-row argmax on TEST")
row_A = {b: top(A[b], b) for b in DEGS}
row_hits_A = 0
for b in DEGS:
    obs = collections.Counter()
    for c in DEGS:
        if c != b:
            obs[c] = test.pair.get((b, c), 0)
    best_obs = max((c for c in DEGS if c != b), key=lambda c: (obs[c], -DEGS.index(c)))
    hit = row_A[b] == best_obs
    row_hits_A += hit
    print(f"  b={b:>4}: corpus {best_obs:<4} ({100*obs[best_obs]/max(sum(obs.values()),1):4.1f}%)  "
          f"A {row_A[b]:<4} {'HIT' if hit else 'MISS'}")
print(f"  A argmax hits {row_hits_A}/7")

# D4 per row: B's cell-level suggestion vs A's row suggestion, on the test contexts of that row
drops = []
print("\n# D4: per-row argmax cost (B's suggestion counted over that row's TEST contexts)")
for b in DEGS:
    ctxs = [(a, cell_n[(a, b)]) for a in DEGS if a != b and (a, b) in cell_n and cell_n[(a, b)] > 0]
    if not ctxs:
        continue
    obs = collections.Counter({c: test.pair.get((b, c), 0) for c in DEGS if c != b})
    best_obs = max((c for c in DEGS if c != b), key=lambda c: (obs[c], -DEGS.index(c)))
    nA = sum(n for _, n in ctxs) if row_A[b] == best_obs else 0
    nB = sum(n for a, n in ctxs if top(B[(a, b)], b) == best_obs)
    tag = ""
    if nB < nA:
        drops.append(b)
        tag = "  <- B COSTS THIS ROW"
    elif nB > nA:
        tag = "  <- B gains"
    print(f"  b={b:>4}: corpus {best_obs:<4}   A correct on {nA:>7,} pairs   "
          f"B correct on {nB:>7,}{tag}")
print(f"  rows where B loses to A: {drops if drops else 'none'}")

# ---------------- second arm: decade transfer ----------------
print("\n# SECOND ARM: decade transfer (songs per decade, strongly diatonic)")
usable = sorted([d for d, n in dec_songs.items() if n >= 2000])
print("  " + "  ".join(f"{d or 'NA'}={n:,}" for d, n in sorted(dec_songs.items(), key=lambda x: -x[1])))
print(f"  usable decades (>=2,000 songs on both sides): {usable if usable else 'none'}")
if len(usable) >= 2:
    def fit_row(bkt):
        TPx = bkt.pairs
        Gx = {c: (bkt.tgt.get(c, 0) / TPx if TPx else 0.0) for c in DEGS}
        Ax = {}
        for b in DEGS:
            n_b = bkt.src.get(b, 0)
            Ax[b] = {c: (bkt.pair.get((b, c), 0) + K_SHRINK * Gx[c]) / (n_b + K_SHRINK) for c in DEGS}
        return Gx, Ax

    def ll_on(bkt, model, marginal_only=False):
        tot, n = 0.0, 0
        for (a, b, c), k in bkt.trip.items():
            p = model[b][c] if not marginal_only else model[c]
            tot += -math.log(max(p, FLOOR)) * k
            n += k
        return (tot / n if n else float("nan")), n

    wins = 0; pairs_total = 0
    print(f"  {'X(fit)':>8} {'Y(test)':>8} {'rowtable':>10} {'marginal':>10} {'gain':>9} {'same-dec?':>10}")
    for X in usable:
        Gx, Ax = fit_row(dec[X])
        same_ll, _ = ll_on(dec[X], Ax)
        for Y in usable:
            row_ll, n = ll_on(dec[Y], Ax)
            mar_ll, _ = ll_on(dec[Y], Gx, marginal_only=True)
            gain = mar_ll - row_ll
            pairs_total += 1
            if row_ll < mar_ll:
                wins += 1
            tag = f"{same_ll:.4f}" if X == Y else ""
            print(f"  {X:>8} {Y:>8} {row_ll:>10.4f} {mar_ll:>10.4f} {gain:>+9.4f} {tag:>10}")
    print(f"  row table beats marginal on {wins} of {pairs_total} ordered decade pairs "
          f"-> " + ("D5 does NOT fire (majority keeps time-stability)"
                    if wins * 2 > pairs_total else "D5 FIRES: source information is era-specific"))