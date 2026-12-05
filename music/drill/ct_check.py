#!/usr/bin/env python3
"""ct_check.py - is chordlab's #2 always the max-common-tone destination?

Block 12 asked this and left it unanswered. Run: python3 ct_check.py [KEY]
Prints, per starting chord: the tool's #2, how many common tones it shares, which
destinations tie for max CT, and whether #2 is among them. Also the top-3 by CT alone,
so the "smoothness column" claim can be read directly instead of assumed.
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))
import chordlab as cl

key = sys.argv[1] if len(sys.argv) > 1 else "D"
kp = cl.KEY_PC[key]
cd = cl.chords(key)
hits = 0
print(f"# key of {key} major - tool #2 vs max common tones\n")
print(f"{'start':<6}{'tool#2':<9}{'itsCT':>6}  {'maxCT destinations':<28}{'#2 = maxCT?'}")
for r in cl.ROOTS:
    a = cd[r]
    ranked = sorted(((cl.score(a, b, kp)[0], rr) for rr, b in cd.items() if rr != r), reverse=True)
    tool2 = ranked[1][1]
    cts = {rr: len(set(a["pcs"]) & set(b["pcs"])) for rr, b in cd.items() if rr != r}
    mx = max(cts.values())
    maxes = [rr for rr, v in cts.items() if v == mx]
    if tool2 in maxes:
        hits += 1
    print(f"{r:<6}{tool2:<9}{cts[tool2]:>6}  {str(maxes) + ' (' + str(mx) + ')':<28}"
          f"{'YES' if tool2 in maxes else 'no'}")
print(f"\n#2 is the max-CT destination {hits}/{len(cl.ROOTS)} times")
