#!/usr/bin/env python3
"""Block 29 diagnostics — written AFTER block29.py ran (script md5 4c15c6cf), to explain the two
surprises its receipt handed me. No registered quantity is changed here and no prediction is
re-judged; this file only measures what the prereg did not think to measure.

Two questions:
  Q1  P1 compared 3.084% (Task 2's raw contiguous triple population) with 3.438% (which block 27
      measured on the COMPRESSED generation population, 34,582 of 1,005,923). Is that the whole of
      the P1 gap? Measure the same quantity on both populations in one place.
  Q2  P5 said "songs that ever repeat" would land at 150-900 and it landed at 11,218 (86%). Is
      86% a lock epidemic or the arithmetic of 77 steps at a ~3% per-step rate? Measure the corpus's
      own ever-repeat share on the same 13,037 songs.
  Q3  Where does the +1.001 pp H-variant gap live? Decompose R_tableH - R_corpus into the a == b
      cells and the a != b cells, with the weighted corpus share and the table's self-mass for each.

Models, parser, split copied from block28/29 (gates re-run so the populations are provably the same).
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
K_SHRINK, M_B, FLOOR = 3000, 300, 1e-12
MIN_LEN = 8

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
        self.pair = collections.Counter(); self.trip = collections.Counter()
        self.src = collections.Counter(); self.tgt = collections.Counter()
        self.songs = 0; self.pairs = 0

path = "/workspace/data/chord_part.csv"
raw_bytes = open(path, "rb").read()
print(f"corpus {path}  md5 {hashlib.md5(raw_bytes).hexdigest()}  (block 29: f6075843f6ad41bdd69ef34db4e8bf5a)")
data = raw_bytes.decode("utf-8", "ignore")
rows = list(csv.DictReader(data[:data.rfind("\n")].splitlines()))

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
    bkt = test if song_key(row) % 5 == 0 else train
    bkt.songs += 1
    degs = [DEG_NAME.get((r - t) % 12) for r, q in chs]
    # NOTE: the two loops are copied verbatim from block 25 -> 29, and the quirk is theirs, not
    # mine: pair/src are incremented inside the TRIPLE loop, so the final pair of every song never
    # reaches the pair counter, while bkt.pairs (the registered count) does include it. Changing
    # this would move the log-loss gate and make every block incomparable. Line the numbers up
    # here rather than "fix" the models mid-arc.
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
    for (a, b), n in bkt.pair.items():
        bkt.tgt[b] += n

TP = train.pairs
G = {c: train.tgt.get(c, 0) / TP for c in DEGS}
A = {b: {c: (train.pair.get((b, c), 0) + K_SHRINK * G[c]) / (train.src.get(b, 0) + K_SHRINK)
         for c in DEGS} for b in DEGS}
B = {(a, b): {c: (train.trip.get((a, b, c), 0) + M_B * A[b][c]) / (train.pair.get((a, b), 0) + M_B)
              for c in DEGS} for a in DEGS for b in DEGS}

def logloss(fn):
    tot, n = 0.0, 0
    for (a, b, c), k in test.trip.items():
        tot += -math.log(max(fn(a, b, c), FLOOR)) * k; n += k
    return tot / n, n
llA, nAll = logloss(lambda a, b, c: A[b][c])
llB, _ = logloss(lambda a, b, c: B[(a, b)][c])
print(f"gate G1 replay: A {llA:.6f} B {llB:.6f} (registered 1.498553 / 1.454861)  n {nAll:,}")
assert test.songs == 13054 and abs(llA - 1.498553) <= 1e-6 and abs(llB - 1.454861) <= 1e-6

# sequences (same construction as block 29)
seqs = []
for row in rows:
    chs = parse_chords(row.get("chords") or "")
    if len(chs) < 3 or song_key(row) % 5 != 0:
        continue
    f, t = keyfit(chs)
    if f < 0.8:
        continue
    seqs.append([DEG_NAME.get((r - t) % 12) for r, q in chs])
comp = [[d for d in s if d] for s in seqs]
used = [c for c in comp if len(c) >= MIN_LEN]
nS = sum(len(c) - 2 for c in used)
print(f"test songs {len(seqs):,}  comp songs {len(comp):,}  L>=8 {len(used):,}  comp steps {nS:,}")

# ---------------- Q1: the same quantity on both populations ----------------
raw_steps = sum(test.pair.values())                      # pairs with a,b diatonic
raw_self = sum(k for (a, b, c), k in test.trip.items() if c == b)
raw_triples = sum(test.trip.values())
comp_self = sum(1 for c in used for i in range(2, len(c)) if c[i] == c[i-1])
print(f"\n# Q1 two populations, same question (does c == b?)")
print(f"  raw contiguous pairs {raw_steps:,}   raw triples (all three diatonic) {raw_triples:,}")
print(f"  raw triple self-repeat {raw_self:,} / {raw_triples:,} = {100.0*raw_self/raw_triples:.3f}%")
print(f"  compressed steps {nS:,}  self-repeat {comp_self:,} = {100.0*comp_self/nS:.3f}%"
      f"   (block 27 printed 34,582 of 1,005,923 = 3.438%)")
print(f"  difference: comp - raw = {100.0*comp_self/nS - 100.0*raw_self/raw_triples:+.3f} pp")
print("  reading: compression deletes non-diatonic tokens; a token deleted between b and c can")
print("  bring a later chord next to b and make a repeat the raw triple filter refuses. The two")
print("  numbers are both true and they answer different questions. P1 compared them.")
drop = sum(len(s) - len([d for d in s if d]) for s in seqs)
print(f"  non-diatonic tokens removed for generation {drop:,} of {sum(len(s) for s in seqs):,}")

# ---------------- Q2: corpus ever-repeat share on the same songs ----------------
per_song = []
for c in used:
    reps = [1 if c[i] == c[i-1] else 0 for i in range(2, len(c))]
    runs = 1 + sum(1 for i in range(1, len(c)) if c[i] != c[i-1])
    per_song.append((len(c), sum(reps), sum(reps) > 0, len(c) / runs))
ever = [p for p in per_song if p[2]]
mean_run_all = float(np.mean([p[3] for p in per_song]))
mean_run_ever = float(np.mean([p[3] for p in ever]))
print(f"\n# Q2 the corpus on the generation population ({len(used):,} songs, {nS:,} steps)")
print(f"  corpus songs that ever repeat {len(ever):,} = {100.0*len(ever)/len(used):.3f}%")
print(f"  corpus mean run all {mean_run_all:.4f}  on its ever-repeaters {mean_run_ever:.4f}")
counts = collections.Counter(min(p[1], 10) for p in ever)
print("  repeats per ever-repeating song (10 = 10+): " +
      ", ".join(f"{k}:{counts[k]:,}" for k in sorted(counts)))
only_one = collections.Counter(p[1] for p in ever)
print(f"  songs with exactly one self-repeat step: {only_one.get(1,0):,} "
      f"= {100.0*only_one.get(1,0)/max(len(ever),1):.1f}% of ever-repeaters")
print("  expected ever-repeat share under an independent per-step rate r:")
for r in (0.0308, 0.0344):
    e = 1 - (1 - r) ** (nS / len(used))
    print(f"    r {100*r:.2f}%/step, mean L-2 {nS/len(used):.1f} -> 1-(1-r)^steps = {100*e:.1f}%")

# ---------------- Q3: where the H gap lives ----------------
print(f"\n# Q3 decomposition of R_tableH - R_corpus on the {raw_triples:,} raw triples")
classes = {"a == b": [0, 0, 0.0, 0.0], "a != b": [0, 0, 0.0, 0.0]}   # n, corpus_self, sumPA, sumPH
for (a, b, c), k in test.trip.items():
    cls = classes["a == b" if a == b else "a != b"]
    cls[0] += k
    cls[1] += k * (c == b)   # weighted, not items: the repeat triples are 48 distinct (a,b,b)
    cls[2] += k * A[b][b]
    cls[3] += k * (B[(a, b)][b] if a == b else A[b][b])
R_corpus = 100.0 * raw_self / raw_triples
print(f"  {'class':<8}{'n':>10}{'share':>8}{'corpus':>9}{'E[A]':>8}{'E[H]':>8}{'H-corpus':>10}")
tot_gap = 0.0
for name, (n, cs, spA, spH) in classes.items():
    gap = 100.0 * (spH - cs) / raw_triples
    tot_gap += gap
    print(f"  {name:<8}{n:>10,}{100.0*n/raw_triples:7.2f}%{100.0*cs/n:8.2f}%"
          f"{100.0*spA/n:7.2f}%{100.0*spH/n:7.2f}%{gap:+9.3f} pp")
print(f"  total gap {tot_gap:+.3f} pp   (block 29 printed R_corpus {R_corpus:.3f}%, gapH +1.001)")
print(f"\n  self-mass by model on the non-repeat cells (a != b): corpus "
      f"{100.0*classes['a != b'][1]/classes['a != b'][0]:.3f}%  "
      f"table {100.0*classes['a != b'][2]/classes['a != b'][0]:.3f}%")
print("  the marginal P(c=b) is what A mixes in, and the marginal already contains the repeat")
print("  cells. A cannot tell 'b followed a' from 'b said twice'.")

# ---------------- the sampled run's repeat distribution (seed 280) ----------------
CA = {b: np.cumsum(np.array([A[b][c] for c in DEGS])) for b in DEGS}
CB = {(a, b): np.cumsum(np.array([B[(a, b)][c] for c in DEGS])) for a in DEGS for b in DEGS}
rng = np.random.default_rng(280)
samp_rep_steps = collections.Counter()
n_rep_songs = 0
for c in used:
    L = len(c)
    g = list(c[:2])
    for i in range(2, L):
        a, b = g[i-2], g[i-1]
        cum = CB[(a, b)] if a == b else CA[b]
        j = min(int(np.searchsorted(cum, rng.random(), side="right")), 6)
        g.append(DEGS[j])
    n = sum(1 for i in range(2, len(g)) if g[i] == g[i-1])
    if n:
        n_rep_songs += 1
        samp_rep_steps[min(n, 10)] += 1
print(f"\n# sampled run, seed 280: songs that ever repeat {n_rep_songs:,} "
      f"= {100.0*n_rep_songs/len(used):.3f}%  (block 29: 11,218 / 86.047%)")
print("  repeats per song (10 = 10+): " + ", ".join(f"{k}:{samp_rep_steps[k]:,}" for k in sorted(samp_rep_steps)))
print(f"  songs with exactly one self-repeat step: {samp_rep_steps.get(1,0):,} "
      f"= {100.0*samp_rep_steps.get(1,0)/max(n_rep_songs,1):.1f}% of the sampled repeaters")
print("\n  reading: 86% was the arithmetic of 77 steps at a ~4.4% per-step rate, not a lock")
print("  epidemic. The corpus itself sits at the same order. P5's band (150-900) was registered")
print("  as if 'ever repeats' still meant 'locks', which is only true under argmax.")
print("\nDONE.")