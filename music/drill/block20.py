#!/usr/bin/env python3
"""Block 20: re-rank the tool against the conditional column. Pre-registered in
music/preds/block20.txt BEFORE this ran. Same corpus slice as block 19 (/tmp/chord_part.csv)."""
import csv, re, sys, collections, itertools, math
sys.path.insert(0, "/workspace/scripts-repo")
import chordlab

ROOT = {"C":0,"Cs":1,"D":2,"Ds":3,"E":4,"F":5,"Fs":6,"G":7,"Gs":8,"A":9,"As":10,"B":11}
NAMES = ["C","C#","D","Eb","E","F","F#","G","Ab","A","Bb","B"]
MAJOR = {0,2,4,5,7,9,11}
DEG_NAME = {0:"I",2:"ii",4:"iii",5:"IV",7:"V",9:"vi",11:"vii"}
EXPECT = {0:"maj",2:"min",4:"min",5:"maj",7:"maj",9:"min",11:"dim"}
SEC = re.compile(r"<[^>]*>")
TOK = re.compile(r"^([A-G]s?)(.*)$")
ROOTS = chordlab.ROOTS  # I ii iii IV V vi vii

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
    """average ranks, 1 = smallest"""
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
    ra, rb = rank(a), rank(b)
    n = len(a)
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

P = {k: v/src_tot[k[0]] for k,v in trans.items()}   # conditional P(target|source)
ptarget = {b: target_tot[b]/sum(target_tot.values()) for b in ROOTS}

cd = chordlab.chords("C"); key_pc = 0
pairs42 = [(a,b) for a in ROOTS for b in ROOTS if a != b]
tool = {ab: chordlab.score(cd[ab[0]], cd[ab[1]], key_pc)[0] for ab in pairs42}

print(f"songs parsed {songs}  strongly-diatonic {diat}  pairs {pairs}")
print("\n# conditional matrix P(target|source), rows = source, %")
print("      " + "".join(f"{b:>8}" for b in ROOTS))
for a in ROOTS:
    print(f"  {a:>4}" + "".join(f"{100*P.get((a,b),0):8.1f}" for b in ROOTS))

vect = lambda f: [f(ab) if callable(f) else f[ab] for ab in pairs42]
rho_tool = spearman(vect(tool), vect(lambda ab: P.get(ab,0)))
rho_marg = spearman(vect(lambda ab: ptarget[ab[1]]), vect(lambda ab: P.get(ab,0)))
rho_raw  = spearman(vect(tool), vect(lambda ab: trans.get(ab,0)))
print(f"\n# Spearman vs conditional: tool {rho_tool:+.3f}   target-frequency only {rho_marg:+.3f}")
print(f"# Spearman vs raw counts: tool {rho_raw:+.3f}")

# P1
print(f"\nP1 no-harmony baseline beats tool: {'YES' if rho_marg > rho_tool and rho_marg > 0.55 else 'NO'}")

# data ranking desc by P
by_p = sorted(pairs42, key=lambda ab: -P.get(ab,0))
drank = {ab: i+1 for i, ab in enumerate(by_p)}
by_tool = sorted(pairs42, key=lambda ab: -tool[ab])
trank = {ab: i+1 for i, ab in enumerate(by_tool)}
ilon = [ab for ab in pairs42 if ab[1]=="I"]
mean_d = sum(drank[ab] for ab in ilon)/len(ilon)
mean_t = sum(trank[ab] for ab in ilon)/len(ilon)
print(f"\nP2 I-landing pairs mean data rank {mean_d:.1f}, tool rank {mean_t:.1f} "
      f"(direction {'RIGHT' if mean_d<=14 else 'WRONG'}; magnitude {'OVERRATED by '+format(mean_d-mean_t,'.1f') if mean_t < mean_d-4 else 'not overrated >=4'})")

print("\n# top 12 by conditional (data) with tool rank/score")
for ab in by_p[:12]:
    print(f"  {ab[0]:>4}->{ab[1]:<4} P {100*P.get(ab,0):5.1f}%  uses {trans.get(ab,0):7d}  tool {tool[ab]:5g} (rank {trank[ab]})")

# P3
print("\n# per-source: data's top target vs tool's top target")
agree = 0
for a in ROOTS:
    cand = [b for b in ROOTS if b != a]
    dtop = max(cand, key=lambda b: P.get((a,b),0))
    ttop = max(cand, key=lambda b: tool[(a,b)])
    ok = dtop == ttop; agree += ok
    print(f"  from {a:>4}: data -> {dtop:<4} ({100*P.get((a,dtop),0):5.1f}%)   tool -> {ttop:<4} ({tool[(a,ttop)]:5g})   {'MATCH' if ok else 'MISS'}")
print(f"P3 tool calls the data's top target for {agree}/6 sources -> {'YES' if agree<=2 else 'NO'} (registered: <=2)")

# P4
deltas = sorted(((drank[ab]-trank[ab], ab) for ab in pairs42), reverse=True)
print("\nP4 biggest underrates (data rank - tool rank):")
for d, ab in deltas[:6]:
    print(f"  {ab[0]:>4}->{ab[1]:<4} tool {tool[ab]:5g} rank {trank[ab]:2d}  data rank {drank[ab]:2d}  delta +{d}")
print(f"P4 IV->I is the largest underrate: {'YES' if deltas[0][1]==('IV','I') else 'NO'}")

# what a frequency-table scorer would say, for the record
print("\n# tool score vs data rank, selected pairs")
for ab in [("IV","I"),("V","I"),("I","IV"),("ii","V"),("iii","vi"),("vii","I"),("V","vi")]:
    print(f"  {ab[0]:>4}->{ab[1]:<4} tool {tool[ab]:5g} (rank {trank[ab]:2d})  P {100*P.get(ab,0):5.1f}% (rank {drank[ab]:2d})")
