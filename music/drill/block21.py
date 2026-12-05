#!/usr/bin/env python3
"""Block 21: does the source matter? Fit log P(b|a) = u + s_a + t_b, then with the
pair interaction. Pre-registered in music/preds/block21.txt BEFORE this ran.
Same corpus slice as blocks 19-20 (/tmp/chord_part.csv), same parser, same keyfit."""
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

def parse_chords(s):
    out = []
    for tok in SEC.sub(" ", s).split():
        m = TOK.match(tok)
        if not m: continue
        root, rest = m.group(1), m.group(2)
        rest = rest.split("/")[0]
        if root not in ROOT: continue
        if rest.startswith("min") or (rest.startswith("m") and not rest.startswith("maj")): q = "min"
        elif "dim" in rest or rest.startswith("o"): q = "dim"
        else: q = "maj"
        out.append((ROOT[root], q))
    return out

def keyfit(chs):
    best = (-1.0, 0)
    for t in range(12):
        hit = sum(1 for r,q in chs if (r-t)%12 in MAJOR and EXPECT[(r-t)%12]==q)
        f = hit/len(chs)
        if f > best[0]: best = (f, t)
    return best

def rank(xs):
    order = sorted(range(len(xs)), key=lambda i: xs[i])
    r = [0.0]*len(xs); i = 0
    while i < len(order):
        j = i
        while j+1 < len(order) and xs[order[j+1]] == xs[order[i]]: j += 1
        avg = (i+j)/2.0 + 1
        for k in range(i, j+1): r[order[k]] = avg
        i = j+1
    return r

def spearman(a, b):
    ra, rb = rank(a), rank(b); n = len(a)
    ma, mb = sum(ra)/n, sum(rb)/n
    num = sum((x-ma)*(y-mb) for x,y in zip(ra,rb))
    den = math.sqrt(sum((x-ma)**2 for x in ra)*sum((y-mb)**2 for y in rb))
    return num/den if den else 0.0

path = sys.argv[1] if len(sys.argv)>1 else "/tmp/chord_part.csv"
data = open(path,"rb").read().decode("utf-8","ignore")
data = data[:data.rfind("\n")]
rows = list(csv.DictReader(data.splitlines()))
trans = collections.Counter(); src_tot = collections.Counter()
target_tot = collections.Counter(); songs = diat = pairs = 0
for row in rows:
    chs = parse_chords(row.get("chords") or "")
    if len(chs) < 3: continue
    songs += 1
    f, t = keyfit(chs)
    if f >= 0.8:
        diat += 1
        degs = [DEG_NAME.get((r-t)%12) for r,q in chs]
        for a,b in zip(degs, degs[1:]):
            if a and b:
                trans[(a,b)] += 1; src_tot[a] += 1; target_tot[b] += 1; pairs += 1

n = pairs
ptarget = {b: target_tot[b]/n for b in ROOTS}
# additive fit on counts with observed row totals: fitted = row_total * col_share, then row-normalised
fit = {(a,b): src_tot[a]*ptarget[b] for a in ROOTS for b in ROOTS}
obsP = {(a,b): trans.get((a,b),0)/src_tot[a] for a in ROOTS for b in ROOTS}

# G for the interaction (saturated vs additive), df = 36 for a 7x7 table
G = 0.0; gcell = {}
for a in ROOTS:
    for b in ROOTS:
        o = trans.get((a,b),0); e = fit[(a,b)]
        if o > 0 and e > 0:
            g = 2.0*o*math.log(o/e)
            gcell[(a,b)] = g; G += g
        else:
            gcell[(a,b)] = 0.0
df = 36

print(f"songs parsed {songs}  strongly-diatonic {diat}  pairs {pairs}")
print(f"\n# additive fit (independence, row totals observed, row-normalised)")
print("      " + "".join(f"{b:>8}" for b in ROOTS))
for a in ROOTS:
    print(f"  {a:>4}" + "".join(f"{100*fit[(a,b)]/src_tot[a]:8.1f}" for b in ROOTS))

print(f"\nG(interaction) = {G:.1f}   df = {df}   G/df = {G/df:.1f}")
# p-value for chi2 with df=36 via Wilson-Hilferty approximation
z = ((G/df)**(1/3) - (1 - 2/(9*df))) / math.sqrt(2/(9*df))
p = 0.5*math.erfc(z/math.sqrt(2))
print(f"chi2 p ~ {p:.3g}")
print(f"P1 source matters (G >> 36): {'YES' if G > 10*df else 'NO'}")

# P2 concentration of G
gp = sorted(((g, ab) for ab, g in gcell.items() if g > 0), reverse=True)
tot_g = sum(g for g, _ in gp); cum = 0.0; k80 = 0
for i, (g, ab) in enumerate(gp, 1):
    cum += g
    if not k80 and cum >= 0.8*tot_g: k80 = i
print(f"\n# P2 concentration: {len([1 for g,_ in gp if g>0])} cells positive, "
      f"{k80} cells carry 80% of G -> {'CONCENTRATED (<=8)' if k80 <= 8 else 'SPREAD'}")

# residuals in percentage points, structural Pearson z
res = {ab: 100*(obsP[ab] - fit[ab]/src_tot[ab[0]]) for ab in obsP}
zc = {}
for a in ROOTS:
    ra = src_tot[a]/n
    for b in ROOTS:
        e = fit[(a,b)]
        if e > 0:
            zc[(a,b)] = (trans.get((a,b),0) - e)/math.sqrt(e*(1-ra)*(1-ptarget[b]))
        else:
            zc[(a,b)] = 0.0

byres = sorted(res.items(), key=lambda kv: -kv[1])
print("\n# top 6 positive residuals (pp), uses, Pearson z")
for ab, r in byres[:6]:
    print(f"  {ab[0]:>4}->{ab[1]:<4} resid +{r:5.1f}pp  uses {trans.get(ab,0):7d}  z {zc[ab]:+6.1f}")
print("# top 6 negative residuals (pp)")
for ab, r in byres[-6:][::-1]:
    print(f"  {ab[0]:>4}->{ab[1]:<4} resid {r:6.1f}pp  uses {trans.get(ab,0):7d}  z {zc[ab]:+6.1f}")

il = [("IV","I"),("ii","I"),("V","I")]
vii_land = [(a,"vii") for a in ROOTS]
print(f"\nP3 I-landings positive: " + ", ".join(f"{a}->{b} {res[(a,b)]:+.1f}" for a,b in il))
print(f"P3 vii-landings negative: " + ", ".join(f"{a}->vii {res[(a,'vii')]:+.1f}" for a in ROOTS if a!="vii"))
print(f"P3 largest positive residual is IV->I: {'YES' if byres[0][0]==('IV','I') else 'NO ('+ '->'.join(byres[0][0]) + ')'}")

# P4: residual vs tool score on the 42 diatonic pairs, >=500 uses
cd = chordlab.chords("C"); key_pc = 0
pairs42 = [(a,b) for a in ROOTS for b in ROOTS if a != b]
tool = {ab: chordlab.score(cd[ab[0]], cd[ab[1]], key_pc)[0] for ab in pairs42}
kept = [ab for ab in pairs42 if trans.get(ab,0) >= 500]
print(f"\nP4 pairs kept (>=500 uses): {len(kept)} of 42")
rho = spearman([res[ab] for ab in kept], [tool[ab] for ab in kept])
print(f"P4 Spearman(residual, tool) on kept pairs: {rho:+.3f} -> "
      f"{'near zero (|rho|<0.3)' if abs(rho) < 0.3 else ('NEGATIVE: tool prices deviations backwards' if rho < 0 else 'POSITIVE')}")

print("\n# residual vs tool on the biggest deviations")
for ab, r in sorted(((ab, res[ab]) for ab in kept), key=lambda kv: -abs(kv[1]))[:10]:
    print(f"  {ab[0]:>4}->{ab[1]:<4} resid {r:+6.1f}pp  tool {tool[ab]:5g}  uses {trans.get(ab,0):7d}")