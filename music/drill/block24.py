#!/usr/bin/env python3
"""Block 24: does the source chord carry usable information beyond the global exit table?

Pre-registered in music/preds/block24.txt BEFORE this was written or run (commit 8408f43,
2026-11-26 afternoon). Nothing here may change the registered design after seeing TEST.

Same slice / parser / keyfit / 500-use floor / song split as block 23 so the two are comparable.

  P_glob(b)     <- TRAIN target counts
  P_row(b|a)    <- shrunk: (n_a*P_obs_train(b|a) + k*P_glob(b)) / (n_a + k),  k = 3000
  P_mix(b|a)    <- (1-lam)*P_glob(b) + lam*P_row(b|a),  lam in {0.30, 0.60, 1.00}
  lam chosen on TRAIN ONLY by internal song split (md5(id) % 2), tie -> 1.00 by the written rule.
  Verdict metric: argmax hits out of 7 source rows on TEST songs only.
"""
import csv, re, sys, collections, math, hashlib

ROOT = {"C":0,"Cs":1,"D":2,"Ds":3,"E":4,"F":5,"Fs":6,"G":7,"Gs":8,"A":9,"As":10,"B":11}
MAJOR = {0,2,4,5,7,9,11}
DEG_NAME = {0:"I",2:"ii",4:"iii",5:"IV",7:"V",9:"vi",11:"vii"}
EXPECT = {0:"maj",2:"min",4:"min",5:"maj",7:"maj",9:"min",11:"dim"}
SEC = re.compile(r"<[^>]*>")
TOK = re.compile(r"^([A-G]s?)(.*)$")
DEGS = [DEG_NAME[k] for k in (0,2,4,5,7,9,11)]
K_SHRINK = 3000
LAMS = (0.30, 0.60, 1.00)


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
    s = str(row.get("id") or "")
    return int(hashlib.md5(s.encode("utf-8", "ignore")).hexdigest(), 16)


def row_obs(trans, src, a):
    n = src.get(a, 0)
    return {b: (trans.get((a, b), 0) / n if n else 0.0) for b in DEGS}, n


def glob_from(tgt, pairs):
    return {b: (tgt.get(b, 0) / pairs if pairs else 0.0) for b in DEGS}


def mix_row(glob, trans, src, a, lam):
    obs, n = row_obs(trans, src, a)
    out = {}
    for b in DEGS:
        shrunk = (n * obs[b] + K_SHRINK * glob[b]) / (n + K_SHRINK) if (n + K_SHRINK) else glob[b]
        out[b] = (1.0 - lam) * glob[b] + lam * shrunk
    return out


def argmax_hits(model_fn, obs_fn):
    hits, misses, detail = 0, [], []
    for a in DEGS:
        opts = [b for b in DEGS if b != a]
        m = model_fn(a)
        ob = obs_fn(a)
        mbest = max(opts, key=lambda b: (m[b], -DEGS.index(b)))
        obest = max(opts, key=lambda b: (ob[b], -DEGS.index(b)))
        hit = mbest == obest
        hits += hit
        if not hit:
            misses.append((a, obest, mbest))
        detail.append((a, obest, 100 * ob[obest], mbest, 100 * ob[mbest], hit))
    return hits, misses, detail


path = sys.argv[1] if len(sys.argv) > 1 else "/tmp/chord_part.csv"
data = open(path, "rb").read().decode("utf-8", "ignore")
data = data[:data.rfind("\n")]
rows = list(csv.DictReader(data.splitlines()))

# three buckets: fit-half (train even), eval-half (train odd), TEST (%5==0)
T = {k: (collections.Counter(), collections.Counter(), collections.Counter())
     for k in ("fit", "eval", "test")}   # trans, src, tgt
songs = {"fit": 0, "eval": 0, "test": 0}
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
    h = song_key(row)
    bucket = "test" if h % 5 == 0 else ("fit" if h % 2 == 0 else "eval")
    songs[bucket] += 1
    degs = [DEG_NAME.get((r - t) % 12) for r, q in chs]
    tr, sr, tg = T[bucket]
    for a, b in zip(degs, degs[1:]):
        if a and b:
            tr[(a, b)] += 1
            sr[a] += 1
            tg[b] += 1

print(f"songs parsed {parsed}  strongly-diatonic {diat}")
print(f"fit-half songs {songs['fit']}  eval-half songs {songs['eval']}  test songs {songs['test']}")
for k in ("fit", "eval", "test"):
    print(f"  {k:>4}: pairs {sum(T[k][0].values()):>9,}  uses per source "
          + " ".join(f"{a}={T[k][1].get(a,0)}" for a in DEGS))

# ---- step 1: choose lam on TRAIN ONLY (fit-half fits, eval-half judges) ----
g_fit = glob_from(T["fit"][2], sum(T["fit"][0].values()))
print("\n# LAM SELECTION (train-only internal split; TEST not read)")
chosen, scores = LAMS[-1], {}
for lam in LAMS:
    model = {a: mix_row(g_fit, T["fit"][0], T["fit"][1], a, lam) for a in DEGS}
    hits, misses, _ = argmax_hits(lambda a: model[a],
                                 lambda a: row_obs(T["eval"][0], T["eval"][1], a)[0])
    scores[lam] = hits
    print(f"  lam {lam:.2f}: eval-half argmax {hits}/7   misses "
          + ", ".join(f"{a}->{ob}(model {mb})" for a, ob, mb in misses))
base_hits_eval, base_miss_eval, _ = argmax_hits(lambda a: g_fit,
                                               lambda a: row_obs(T["eval"][0], T["eval"][1], a)[0])
print(f"  baseline (row-uniform) on the same eval half: {base_hits_eval}/7")
best = max(scores.values())
if sum(1 for v in scores.values() if v == best) > 1:
    chosen = 1.00
    print(f"  -> all/tied at {best}/7: written rule applies, lam = 1.00 (use the row directly)")
else:
    chosen = max(scores, key=lambda k: scores[k])
    print(f"  -> chose lam {chosen:.2f}")

# ---- step 2: refit on the whole TRAIN set, verdict on TEST ----
# full-train fit
tr_trans = T["fit"][0] + T["eval"][0]
tr_src = T["fit"][1] + T["eval"][1]
tr_tgt = T["fit"][2] + T["eval"][2]
G = glob_from(tr_tgt, sum(tr_trans.values()))
print(f"\n# VERDICT on TEST songs. global top option: "
      f"{max(DEGS, key=lambda b: G[b])} ({100*max(G.values()):.1f}%)  lam = {chosen:.2f}")

base_hits, base_miss, base_detail = argmax_hits(lambda a: G,
                                               lambda a: row_obs(T["test"][0], T["test"][1], a)[0])
model = {a: mix_row(G, tr_trans, tr_src, a, chosen) for a in DEGS}
mix_hits, mix_miss, mix_detail = argmax_hits(lambda a: model[a],
                                            lambda a: row_obs(T["test"][0], T["test"][1], a)[0])

print(f"  row-uniform model : {base_hits}/7   misses "
      + ", ".join(f"{a}->{ob}" for a, ob, mb in base_miss))
print(f"  lam {chosen:.2f} model    : {mix_hits}/7   misses "
      + ", ".join(f"{a}->{ob}" for a, ob, mb in mix_miss))

print("\n  per row (TEST observed %, train uses n_a, test uses n_a):")
for (a, ob, pob, mb, pmb, hit) in mix_detail:
    n_tr = tr_src.get(a, 0)
    n_te = T["test"][1].get(a, 0)
    print(f"    {a:>4}: corpus {ob:<4} ({pob:4.1f}%)  lam-model {mb:<4}  "
          f"{'HIT' if hit else 'MISS'}   n_train {n_tr:>7,}  n_test {n_te:>6,}")

print("\n# P1: registered >= 6/7 for the chosen lam (row-uniform baseline 4/7 registered)")
print(f"  actual {mix_hits}/7  -> " + ("P1 HELD" if mix_hits >= 6 else "P1 FAILED"))

flipped = [d[0] for d, b in zip(mix_detail, base_detail) if d[5] and not b[5]]
print(f"\n# P2: rows fixed vs the row-uniform model: {flipped if flipped else 'none'}"
      " (registered: exactly ii, iii, vi)")
print("# P3: registered at most the three flagged rows move"
      + ("  -> HELD" if len(flipped) <= 3 else "  -> VIOLATED, investigate leakage"))
print("\n# P4: small-row guard (registered 500 test uses)")
for a in flipped:
    n_te = T["test"][1].get(a, 0)
    print(f"    {a:>4}: test uses {n_te:,}  -> " + ("OK" if n_te >= 500 else "SMALL ROW, flip is noise"))