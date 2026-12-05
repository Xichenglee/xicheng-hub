#!/usr/bin/env python3
"""Block 22: can a source-aware three-knob scorer beat the target-frequency table?
Pre-registered in music/preds/block22.txt BEFORE this ran.
Same corpus slice as blocks 19-21 (/tmp/chord_part.csv), same parser, same keyfit,
same 500-use floor. Knob weights are the ones written in the pre-reg: 1.0 / +1.0 / -0.5.
No knob search afterwards.
"""
import csv, re, sys, collections, math
sys.path.insert(0, "/workspace/scripts-repo")
import chordlab

ROOT = {"C":0,"Cs":1,"D":2,"Ds":3,"E":4,"F":5,"Fs":6,"G":7,"Gs":8,"A":9,"As":10,"B":11}
MAJOR = {0,2,4,5,7,9,11}
DEG_NAME = {0:"I",2:"ii",4:"iii",5:"IV",7:"V",9:"vi",11:"vii"}
EXPECT = {0:"maj",2:"min",4:"min",5:"maj",7:"maj",9:"min",11:"dim"}
SEC = re.compile(r"<[^>]*>")
TOK = re.compile(r"^([A-G]s?)(.*)$")
ROOTS = chordlab.ROOTS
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


path = sys.argv[1] if len(sys.argv) > 1 else "/tmp/chord_part.csv"
data = open(path, "rb").read().decode("utf-8", "ignore")
data = data[:data.rfind("\n")]
rows = list(csv.DictReader(data.splitlines()))

trans = collections.Counter()
src_tot = collections.Counter()
target_tot = collections.Counter()
songs = diat = pairs = 0
for row in rows:
    chs = parse_chords(row.get("chords") or "")
    if len(chs) < 3:
        continue
    songs += 1
    f, t = keyfit(chs)
    if f >= 0.8:
        diat += 1
        degs = [DEG_NAME.get((r - t) % 12) for r, q in chs]
        for a, b in zip(degs, degs[1:]):
            if a and b:
                trans[(a, b)] += 1
                src_tot[a] += 1
                target_tot[b] += 1
                pairs += 1

n = pairs
P = {b: target_tot[b] / n for b in DEGS}
obs = {(a, b): trans.get((a, b), 0) / src_tot[a] for a in DEGS for b in DEGS}

print(f"songs parsed {songs}  strongly-diatonic {diat}  pairs {pairs}")


# ---- knobs, exactly as pre-registered -------------------------------------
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
    """normalise each source row to sum 1, so the score can be read as a probability"""
    out = {}
    for a in DEGS:
        tot = sum(weights[a, b] for b in DEGS)
        for b in DEGS:
            out[a, b] = weights[a, b] / tot if tot else 0.0
    return out


def resid_mass(cells, model):
    return sum(abs(100 * (obs[c] - model[c])) for c in cells)


EIGHT = [("IV", "I"), ("V", "I"), ("IV", "IV"), ("V", "V"), ("I", "I"),
         ("vi", "vi"), ("iii", "V"), ("iii", "I")]

pairs42 = [(a, b) for a in DEGS for b in DEGS if a != b]
kept = [p for p in pairs42 if trans.get(p, 0) >= 500]
print(f"pairs kept (>=500 uses): {len(kept)} of {len(pairs42)}")

base = rownorm({(a, b): score(a, b) for a in DEGS for b in DEGS})
print(f"\n# baseline (target frequency only) Spearman vs P(b|a), 42 pairs: "
      f"{spearman([obs[p] for p in kept], [base[p] for p in kept]):+.3f}")
print(f"# baseline on all 49 cells: {spearman([obs[c] for c in [(a,b) for a in DEGS for b in DEGS]], [base[c] for c in [(a,b) for a in DEGS for b in DEGS]]):+.3f}")

# P3 says cadence is tested FIRST (musical claim), repeat second (mass).
steps = [
    ("+cadence 1.0", dict(cadence=1.0)),
    ("+cadence 1.0 +repeat 1.0", dict(cadence=1.0, repeat=1.0)),
    ("+cadence 1.0 +repeat 1.0 +launchpad 0.5", dict(cadence=1.0, repeat=1.0, launchpad=0.5)),
]
print("\n# incremental build, in the pre-registered order")
for label, kw in steps:
    m = rownorm({(a, b): score(a, b, **kw) for a in DEGS for b in DEGS})
    r42 = spearman([obs[p] for p in kept], [m[p] for p in kept])
    r49 = spearman([obs[c] for c in [(a, b) for a in DEGS for b in DEGS]],
                   [m[c] for c in [(a, b) for a in DEGS for b in DEGS]])
    mass = resid_mass(EIGHT, m)
    print(f"  {label:<44} rho42 {r42:+.3f}   rho49 {r49:+.3f}   |resid| on 8 cells {mass:6.1f}pp")

print(f"\n# residual mass on the 8 cells, baseline: {resid_mass(EIGHT, base):6.1f}pp")

# which knob recovers the most mass on its own
for label, kw in [("repeat 1.0 alone", dict(repeat=1.0)),
                  ("cadence 1.0 alone", dict(cadence=1.0)),
                  ("launchpad 0.5 alone", dict(launchpad=0.5))]:
    m = rownorm({(a, b): score(a, b, **kw) for a in DEGS for b in DEGS})
    print(f"  {label:<22} |resid| on 8 cells {resid_mass(EIGHT, m):6.1f}pp   "
          f"rho42 {spearman([obs[p] for p in kept], [m[p] for p in kept]):+.3f}")

# P4: the worst cell left over
final = rownorm({(a, b): score(a, b, cadence=1.0, repeat=1.0, launchpad=0.5) for a in DEGS for b in DEGS})
byc = sorted(((abs(100 * (obs[c] - final[c])), c) for c in EIGHT), reverse=True)
print("\n# P4 worst residuals left after all three knobs")
for v, c in byc[:4]:
    print(f"  {c[0]:>4}->{c[1]:<4} |resid| {v:5.1f}pp  observed {100*obs[c]:5.1f}%  model {100*final[c]:5.1f}%  uses {trans.get(c,0):7d}")

print("\n# final table, observed vs model (percent)")
print("      " + "".join(f"{b:>13}" for b in DEGS))
for a in DEGS:
    print(f"  {a:>4}" + "".join(f"{100*obs[a,b]:6.1f}/{100*final[a,b]:5.1f}" for b in DEGS))

# ---- POST-HOC MEASUREMENT (added after the pre-registered numbers were printed) ----------
# Not a knob search: no weight was changed or re-fit. These two questions are the ones a
# songwriter actually asks, and the global Spearman above mixes them with a cross-row level
# question a songwriter never asks, because the source chord is given.
print("\n# POST-HOC: per-source ordering vs per-source argmax")
rows_rho = []
for a in DEGS:
    opts = [b for b in DEGS if b != a]
    r = spearman([obs[a, b] for b in opts], [final[a, b] for b in opts])
    rows_rho.append(r)
    obest = max(opts, key=lambda b: obs[a, b])
    mbest = max(opts, key=lambda b: final[a, b])
    print(f"  from {a:>4}: within-row rho {r:+.3f}   corpus picks {obest:<4} ({100*obs[a,obest]:4.1f}%)   "
          f"model picks {mbest:<4} ({100*final[a,mbest]:4.1f}%)   {'HIT' if obest==mbest else 'MISS'}")
mean_row = sum(rows_rho)/len(rows_rho)
print(f"  mean within-row rho {mean_row:+.3f}")
# the same two numbers for the target-frequency baseline
rows_rho_b = [spearman([obs[a,b] for b in DEGS if b!=a], [base[a,b] for b in DEGS if b!=a]) for a in DEGS]
hits_b = sum(1 for a in DEGS if max((b for b in DEGS if b!=a), key=lambda b: obs[a,b]) == max((b for b in DEGS if b!=a), key=lambda b: base[a,b]))
print(f"  baseline: mean within-row rho {sum(rows_rho_b)/len(rows_rho_b):+.3f}   argmax hits {hits_b}/7")
