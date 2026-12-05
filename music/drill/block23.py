#!/usr/bin/env python3
"""Block 23: song-level holdout for block 22's three-knob scorer.
Pre-registered in music/preds/block23.txt BEFORE this ran.
Split by song (md5(title+artist) % 5 == 0 -> test), fit P(b) on train songs only,
evaluate every metric on test songs only. Knob weights unchanged from block 22.
"""
import csv, re, sys, collections, math, hashlib
sys.path.insert(0, "/workspace/scripts-repo")
import chordlab

ROOT = {"C":0,"Cs":1,"D":2,"Ds":3,"E":4,"F":5,"Fs":6,"G":7,"Gs":8,"A":9,"As":10,"B":11}
MAJOR = {0,2,4,5,7,9,11}
DEG_NAME = {0:"I",2:"ii",4:"iii",5:"IV",7:"V",9:"vi",11:"vii"}
EXPECT = {0:"maj",2:"min",4:"min",5:"maj",7:"maj",9:"min",11:"dim"}
SEC = re.compile(r"<[^>]*>")
TOK = re.compile(r"^([A-G]s?)(.*)$")
DEGS = [DEG_NAME[k] for k in (0,2,4,5,7,9,11)]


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


def rank(xs):
    order = sorted(range(len(xs)), key=lambda i: xs[i])
    r = [0.0] * len(xs)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and xs[order[j + 1]] == xs[order[i]]:
            j += 1
        avg = (i + j) / 2.0 + 1
        for k in range(i, j + 1):
            r[order[k]] = avg
        i = j + 1
    return r


def spearman(a, b):
    ra, rb = rank(a), rank(b)
    n = len(a)
    ma, mb = sum(ra) / n, sum(rb) / n
    num = sum((x - ma) * (y - mb) for x, y in zip(ra, rb))
    den = math.sqrt(sum((x - ma) ** 2 for x in ra) * sum((y - mb) ** 2 for y in rb))
    return num / den if den else 0.0


def song_key(row):
    # DEVIATION from the pre-reg, stated in the log: this slice has no title/artist
    # columns (header = id, chords, release_date, genres, decade, rock_genre,
    # artist_id, main_genre, spotify_song_id, spotify_artist_id), so song identity
    # is the row id. Hashed so the raw id order cannot bias the split.
    s = str(row.get("id") or "")
    return int(hashlib.md5(s.encode("utf-8", "ignore")).hexdigest(), 16)


path = sys.argv[1] if len(sys.argv) > 1 else "/tmp/chord_part.csv"
data = open(path, "rb").read().decode("utf-8", "ignore")
data = data[:data.rfind("\n")]
rows = list(csv.DictReader(data.splitlines()))

tr_trans, tr_src, tr_tgt = collections.Counter(), collections.Counter(), collections.Counter()
te_trans, te_src, te_tgt = collections.Counter(), collections.Counter(), collections.Counter()
songs = diat = 0
tr_songs = te_songs = 0
for row in rows:
    chs = parse_chords(row.get("chords") or "")
    if len(chs) < 3:
        continue
    songs += 1
    f, t = keyfit(chs)
    if f < 0.8:
        continue
    diat += 1
    test = song_key(row) % 5 == 0
    if test:
        te_songs += 1
    else:
        tr_songs += 1
    degs = [DEG_NAME.get((r - t) % 12) for r, q in chs]
    for a, b in zip(degs, degs[1:]):
        if a and b:
            (te_trans if test else tr_trans)[(a, b)] += 1
            (te_src if test else tr_src)[a] += 1
            (te_tgt if test else tr_tgt)[b] += 1

tr_pairs = sum(tr_trans.values())
te_pairs = sum(te_trans.values())
print(f"songs parsed {songs}  strongly-diatonic {diat}  "
      f"train songs {tr_songs} / test songs {te_songs}")
print(f"train pairs {tr_pairs}  test pairs {te_pairs}   (test share {te_pairs/(tr_pairs+te_pairs):.3%})")

P = {b: tr_tgt[b] / tr_pairs for b in DEGS}          # fitted on TRAIN only
obs_te = {(a, b): te_trans.get((a, b), 0) / te_src[a] if te_src[a] else 0.0
          for a in DEGS for b in DEGS}


def score(a, b, cadence=0.0, repeat=0.0, launchpad=0.0):
    s = P[b]
    if a == b:
        s -= repeat * P[b]
    if a in ("IV", "V") and b == "I":
        s += cadence * P[b]
    if a == "iii":
        s -= launchpad * P[b]
    return s


def rownorm(weights):
    out = {}
    for a in DEGS:
        tot = sum(weights[a, b] for b in DEGS)
        for b in DEGS:
            out[a, b] = weights[a, b] / tot if tot else 0.0
    return out


ALL = [(a, b) for a in DEGS for b in DEGS]
pairs42 = [(a, b) for a in DEGS for b in DEGS if a != b]
base = rownorm({(a, b): score(a, b) for a in DEGS for b in DEGS})
final = rownorm({(a, b): score(a, b, cadence=1.0, repeat=1.0, launchpad=0.5)
                 for a in DEGS for b in DEGS})

# 500-use floor taken from TRAIN counts (a fitting-time decision), and the test uses printed
kept = [p for p in pairs42 if tr_trans.get(p, 0) >= 500]
print(f"pairs kept (train uses >= 500): {len(kept)} of 42   "
      f"test uses on those pairs: min {min(te_trans.get(p,0) for p in kept)}  "
      f"median {sorted(te_trans.get(p,0) for p in kept)[len(kept)//2]}")

print("\n# GLOBAL metric on TEST songs (block 22 in-sample: table +0.785, scorer +0.853)")
print(f"  table  rho42 {spearman([obs_te[p] for p in kept], [base[p] for p in kept]):+.3f}")
print(f"  scorer rho42 {spearman([obs_te[p] for p in kept], [final[p] for p in kept]):+.3f}")
print(f"  (all 49 cells) table {spearman([obs_te[c] for c in ALL], [base[c] for c in ALL]):+.3f}   "
      f"scorer {spearman([obs_te[c] for c in ALL], [final[c] for c in ALL]):+.3f}")

print("\n# WITHIN-ROW metric on TEST songs (block 22 in-sample: table +0.739, scorer +0.739, argmax 4/7)")
res = {}
for name, m in (("table", base), ("scorer", final)):
    rr, hits = [], 0
    lines = []
    for a in DEGS:
        opts = [b for b in DEGS if b != a]
        r = spearman([obs_te[a, b] for b in opts], [m[a, b] for b in opts])
        rr.append(r)
        obest = max(opts, key=lambda b: obs_te[a, b])
        mbest = max(opts, key=lambda b: m[a, b])
        hit = obest == mbest
        hits += hit
        lines.append(f"    {a:>4}: rho {r:+.3f}  corpus {obest:<4} ({100*obs_te[a,obest]:4.1f}%)  "
                     f"model {mbest:<4} ({100*obs_te[a,mbest]:4.1f}%)  {'HIT' if hit else 'MISS'}")
    res[name] = (sum(rr) / len(rr), hits, lines)

for name in ("table", "scorer"):
    mr, hits, lines = res[name]
    print(f"\n  --- {name}: mean within-row rho {mr:+.3f}   argmax {hits}/7")
    for ln in lines:
        print(ln)

print(f"\n  tie check |drho| = {abs(res['scorer'][0]-res['table'][0]):.4f}  (P2 threshold 0.02)")

EIGHT = [("IV", "I"), ("V", "I"), ("IV", "IV"), ("V", "V"), ("I", "I"),
         ("vi", "vi"), ("iii", "V"), ("iii", "I")]
mass = sum(abs(100 * (obs_te[c] - final[c])) for c in EIGHT)
print(f"\n# P4 residual mass on the 8 cells, TEST conditionals vs TRAIN-fitted model: {mass:6.1f}pp"
      f"  (block 22 in-sample: 58.5pp)")
byc = sorted(((abs(100 * (obs_te[c] - final[c])), c) for c in EIGHT), reverse=True)
for v, c in byc:
    print(f"    {c[0]:>4}->{c[1]:<4} |resid| {v:5.1f}pp  test obs {100*obs_te[c]:5.1f}%  "
          f"model {100*final[c]:5.1f}%  test uses {te_trans.get(c,0):7d}")

print("\n# test observed vs model table (percent)")
print("      " + "".join(f"{b:>13}" for b in DEGS))
for a in DEGS:
    print(f"  {a:>4}" + "".join(f"{100*obs_te[a,b]:6.1f}/{100*final[a,b]:5.1f}" for b in DEGS))