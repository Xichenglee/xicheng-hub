#!/usr/bin/env python3
"""chordlab.py - what a chord wants next, written as numbers I can then check by ear.

Class 74 (Nov 11). The gap I logged on Nov 11: I can name a chord's function but I
cannot feel where it wants to go. Naming is labelling; wanting is a pull with a
direction and a size. So: build the diatonic set, score every possible move with
signals that are defined (not vibes), print the ranking, synthesize the progression
to a WAV, and then compare the table against what my ear did.

Signals per move A -> B (major-key diatonic seventh chords):
  LT  : a note in A sits one semitone ABOVE a note in B (leading-tone pull up)
  TR  : A contains a tritone, and B resolves both ends into a third
  BASS: root motion -5 = down a fifth (V->I), +5 = up a fifth, -1 = down a step
  CT  : common tones (smoother = more shared notes)
  RES : B's root is the key tonic, and B is not a diminished chord

score = 2*LT + 3*TR + 2*(bass is a fifth down) + 0.5*CT + 1*RES
The weights are my guesses. The point is that they are written down and can be
argued with, not that they are right.

usage:
  python3 chordlab.py                 # C major, print pull table + write chords.wav
  python3 chordlab.py --key G         # another major key
  python3 chordlab.py --prog I,V,vi,IV,V,I
"""
import argparse, itertools, wave, math
import numpy as np

NAMES = ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"]
KEY_PC = {"C": 0, "G": 7, "D": 2, "A": 9, "E": 4, "F": 5, "Bb": 10, "Eb": 3}
NAME_PC = {n: i for i, n in enumerate(NAMES)}

# scale degrees in semitones from the tonic
MAJOR = [0, 2, 4, 5, 7, 9, 11]

FUNCTION = {"I": "T", "ii": "S", "iii": "T", "IV": "S", "V": "D", "vi": "T", "vii": "D"}
ROOTS = ["I", "ii", "iii", "IV", "V", "vi", "vii"]


def chords(key: str):
    """Diatonic seventh chords, voiced close from the tonic's octave."""
    t = KEY_PC[key]
    out = {}
    for i, roman in enumerate(ROOTS):
        root = t + MAJOR[i]
        # seventh is the scale note two steps above the root
        third = t + MAJOR[(i + 2) % 7] + (12 if (i + 2) >= 7 else 0)
        fifth = t + MAJOR[(i + 4) % 7] + (12 if (i + 4) >= 7 else 0)
        sev = t + MAJOR[(i + 6) % 7] + (12 if (i + 6) >= 7 else 0)
        notes = [root, third, fifth, sev]
        # derive the quality from the intervals instead of asserting it: a major key
        # builds a DOMINANT seventh on V (G B D F), not a maj7. I had it wrong on the
        # first pass because I typed a table instead of measuring the chord.
        iv = ((third - root) % 12, (fifth - root) % 12, (sev - root) % 12)
        qual = {(4, 7, 11): "maj7", (4, 7, 10): "7", (3, 7, 10): "m7",
                (3, 6, 10): "m7b5", (3, 6, 9): "dim7"}.get(iv, "?")
        out[roman] = {
            "notes": notes,
            "pcs": sorted({n % 12 for n in notes}),
            "root_pc": root % 12,
            "bass_pc": root % 12,
            "quality": qual,
            "fn": FUNCTION[roman],
            "name": NAMES[root % 12] + ({"maj7": "maj7", "7": "7", "m7": "m7",
                                         "m7b5": "m7b5", "dim7": "dim7"}.get(qual, "?")),
        }
    return out


def semitone_pairs(a, b):
    """Notes a semitone apart between the two chords, either direction."""
    return sum(1 for x in a["pcs"] if any((x - y) % 12 in (1, 11) for y in b["pcs"]))


def leading_tone(a, b, key_pc):
    """Degree 7 of the key in A, tonic of the key in B: the one pull with a name."""
    return 1 if ((key_pc + 11) % 12 in a["pcs"] and key_pc in b["pcs"]) else 0


def tritone_resolution(a, b, key_pc):
    """Does A hold a tritone that B resolves into a third?

    Tritone = two notes a diminished fifth / augmented fourth apart. For a dominant
    seventh the two ends are the leading tone (wants up a semitone) and the fourth
    degree (wants down a semitone); B resolving both into the same third is the
    classic strong close. Not key-specific by construction, so we just test the
    interval and whether each end lands one semitone away in B.
    """
    pcs = a["pcs"]
    for x, y in itertools.combinations(pcs, 2):
        if (x - y) % 12 == 6:
            # a real resolution moves the two ends OPPOSITE ways, one semitone each
            up_ok = any((z - x) % 12 == 1 for z in b["pcs"])   # x rises a semitone
            dn_ok = any((y - z) % 12 == 1 for z in b["pcs"])   # y falls a semitone
            dn_x = any((x - z) % 12 == 1 for z in b["pcs"])
            up_y = any((z - y) % 12 == 1 for z in b["pcs"])
            if (up_ok and dn_ok) or (dn_x and up_y):
                return 1
    return 0


GT_W = 1.5  # block 17 flat weight, fixed before running (music/preds/block17.txt)
GT_HALF = 2.0   # block 18, fixed BEFORE running (music/preds/block18.txt)
GT_WHOLE = 1.0  # block 18; GT_HALF + GT_WHOLE = 3.0 = 2 x GT_W, so the split mints no credit


def guide_tone(a, b):
    """Block 17: a seventh of A falling a step onto the third of B.

    Block 16 found the missing signal by reading the old signals column: ii->V's work is
    Bb (the seventh of Cm7) coming down a semitone to A (the third of F7). SEMI1 already
    scores *a* semitone between the two chords, but nothing knew that one voice was the
    seventh resolving into the third of the next chord - the named voice leading rule.

    Returns (fires, step) where step is 1 for a half step and 2 for a whole step.
    """
    root = a["root_pc"]
    ivs = {(p - root) % 12 for p in a["pcs"]}
    if 11 in ivs:
        sev_pc = (root + 11) % 12
    elif 10 in ivs:
        sev_pc = (root + 10) % 12
    else:
        return 0, None
    broot = b["root_pc"]
    bivs = {(p - broot) % 12 for p in b["pcs"]}
    if 4 in bivs:
        b3 = (broot + 4) % 12
    elif 3 in bivs:
        b3 = (broot + 3) % 12
    else:
        return 0, None
    step = (sev_pc - b3) % 12
    if step in (1, 2):
        return 1, step
    return 0, None


FN_W = {("T", "D"): 1.5, ("S", "D"): 1.5, ("D", "T"): 1.0, ("T", "S"): 1.0,
        ("S", "T"): 0.5}


def fnmove(a, b):
    """Block 16: pay the MOVE for where it lands, not just for the intervals it happens to have.

    Class 15's finding was that five identical fifth-down bass moves scored 9.5 down to
    3.5 because every signal was an interval between the two chords, and nothing read the
    fn column the table already printed. This term is the cheapest possible correction:
    weights chosen before running, then left alone (see music/drill/pred16.txt).
    """
    return FN_W.get((a["fn"], b["fn"]), 0.0)


def score_nofn(a, b, key_pc):
    """The class-74..15 scorer, kept so the block-16 change can be measured against it."""
    s, parts = _score(a, b, key_pc, with_fn=False, gt_mode="none")
    return s, parts


def score(a, b, key_pc, register_cross=False):
    """Current scorer: block 18 (fn + guide tone split by step size)."""
    return _score(a, b, key_pc, with_fn=True, gt_mode="b18")


def score_block16(a, b, key_pc):
    """Block 16's scorer (fn, no guide tone), kept so block 17/18 can be measured against it."""
    return _score(a, b, key_pc, with_fn=True, gt_mode="none")


def score_block17(a, b, key_pc):
    """Block 17's scorer (fn + flat 1.5 guide tone), kept so block 18 can be measured against it."""
    return _score(a, b, key_pc, with_fn=True, gt_mode="b17")


def _score(a, b, key_pc, with_fn=True, gt_mode="b18"):
    semi = semitone_pairs(a, b)
    lt = leading_tone(a, b, key_pc)
    tr = tritone_resolution(a, b, key_pc)
    bass = (b["bass_pc"] - a["bass_pc"]) % 12  # class 78: sounding bass, not root
    # down a fifth = -7 semitones = +5 mod 12 (C -> F is +5; V -> I is +5)
    fifth_down = 1 if bass == 5 else 0
    up_fifth = 1 if bass == 7 else 0
    down_step = 1 if bass == 11 else 0
    ct = len(set(a["pcs"]) & set(b["pcs"]))
    res = 1 if (b["root_pc"] == key_pc and "b5" not in b["quality"] and "dim" not in b["quality"]) else 0
    fn = fnmove(a, b) if with_fn else 0.0
    gtf, gtstep = guide_tone(a, b)
    if not gtf or gt_mode == "none":
        gt = 0.0
    elif gt_mode == "b17":
        gt = GT_W * gtf
    else:  # b18: split by step size
        gt = (GT_HALF if gtstep == 1 else GT_WHOLE) * gtf
    s = 0.5 * semi + 1.5 * lt + 3 * tr + 2 * fifth_down + 0.5 * ct + 1 * res + fn + gt
    parts = []
    if semi: parts.append(f"SEMI{semi}")
    if lt: parts.append("LT")
    if tr: parts.append("TR")
    if fifth_down: parts.append("bass-5")
    if up_fifth: parts.append("bass+5")
    if down_step: parts.append("bass-step")
    if ct: parts.append(f"CT{ct}")
    if res: parts.append("RES")
    if fn: parts.append(f"FN{a['fn']}>{b['fn']}")
    if gt: parts.append("GT-half" if gtstep == 1 else "GT-whole")
    return s, parts


def with_bass(c, name):
    """Same chord, different note in the bass (a slash chord: V/F#).

    Class 78: the tool used to judge bass motion from the ROOT, which is not what
    an ear hears. G -> D/F# has zero root motion for a fifth-down test but the bass
    moves G -> F#, a semitone. If the claim is 'the bass walks downhill', measure
    the note that is sounding, not the chord's name.
    """
    if name is None:
        return c
    if name not in NAME_PC:
        raise SystemExit(f"unknown bass note {name!r}; pick from {', '.join(NAMES)}")
    d = dict(c)
    d["bass_pc"] = NAME_PC[name]
    pcs = list(c["pcs"])
    if NAME_PC[name] not in pcs:
        # a bass note outside the chord is a real chord (G/B, C/E), but not a
        # diatonic seventh of this key: flag it instead of silently accepting
        pcs.append(NAME_PC[name])
    d["pcs"] = sorted(set(pcs))
    return d


def bass_motion(a, b):
    """Interval (mod 12) from A's sounding bass up to B's; read with BASS_WORDS."""
    return (b["bass_pc"] - a["bass_pc"]) % 12


# keyed on (B - A) mod 12, i.e. the interval UP from A's bass to B's. d=5 is a
# perfect fourth up, which is the same physical move as the root going DOWN a fifth,
# and that is the reading this tool cares about. The first pass had 5 as "up a 5th"
# and printed V->I as an ascent, which is exactly backwards.
BASS_WORDS = {0: "held", 1: "up a half step", 2: "up a step", 3: "up a third",
              4: "up a third", 5: "down a fifth", 6: "tritone", 7: "up a fifth",
              8: "down a third", 9: "down a third", 10: "down a step",
              11: "down a half step"}


def play(progression, chordsd, path, sr=22050, dur=1.1):
    """Rough additive synth: three harmonics, soft attack, so the voicing is audible."""
    audio = []
    for roman in progression:
        c = chordsd[roman]
        n = int(sr * dur)
        t = np.arange(n) / sr
        env = np.minimum(1, t / 0.04) * np.exp(-t * 2.2)
        sig = np.zeros(n)
        for pc in c["pcs"]:
            # voice everything in the C4-C5 range
            f = 440.0 * 2 ** ((pc - 9) / 12)
            if f < 180: f *= 2
            if f > 700: f /= 2
            for h, amp in ((1, 1.0), (2, 0.35), (3, 0.14)):
                sig += amp * np.sin(2 * math.pi * f * h * t)
        sig *= env / max(1, len(c["pcs"]))
        audio.append(sig)
    out = np.concatenate(audio)
    out = (out / np.max(np.abs(out)) * 0.85 * 32767).astype(np.int16)
    with wave.open(path, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes(out.tobytes())
    return path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--key", default="C")
    ap.add_argument("--prog", default="I,vi,IV,V,I")
    ap.add_argument("--out", default="chords.wav")
    a = ap.parse_args()
    key_pc = KEY_PC[a.key]
    cd = chords(a.key)
    print(f"# key of {a.key} major\n")
    print(f"{'chord':<10}{'spelled':<9}{'fn':<4}{'notes (pcs)':<22}{'pull ranking (top 3)':<40}")
    for r in ROOTS:
        c = cd[r]
        ranked = sorted(((score(c, b, key_pc)[0], rr) for rr, b in cd.items() if rr != r),
                        reverse=True)[:3]
        spelled = "-".join(NAMES[p] for p in c["pcs"])
        rank_txt = ", ".join(f"{rr}({s:g})" for s, rr in ranked)
        print(f"{r:<10}{c['name']:<9}{c['fn']:<4}{spelled:<22}{rank_txt:<40}")

    print("\n# the progression, move by move")
    prog = [p.strip() for p in a.prog.split(",")]
    voiced = {}
    for tok in prog:
        roman, _, bname = tok.partition("/")
        if roman not in cd:
            raise SystemExit(f"unknown chord {roman!r}; pick from {', '.join(ROOTS)}")
        voiced[tok] = with_bass(cd[roman], bname or None)
    total = 0.0
    print(f"\n  {'move':<12}{'score':>6}  {'bass':<26}{'signals'}")
    for x, y in zip(prog, prog[1:]):
        s, parts = score(voiced[x], voiced[y], key_pc)
        total += s
        print("", end="")

        b = bass_motion(voiced[x], voiced[y])
        bn = NAMES[voiced[y]["bass_pc"]]
        print(f"  {x:<6}->{y:<6}{s:5g}  {bn:<3}{BASS_WORDS.get(b, '?'):<18}{' '.join(parts) or '-'}")
    print(f"  total {total:g} over {len(prog)-1} moves  (avg {total/max(1,len(prog)-1):.2f})")
    falls = [bass_motion(voiced[x], voiced[y]) for x, y in zip(prog, prog[1:])]
    DOWN = {5, 8, 9, 10, 11}
    print(f"  bass moves down on {sum(1 for b in falls if b in DOWN)}/{len(falls)} moves, "
          f"fifths down {sum(1 for b in falls if b == 5)}, "
          f"steps down {sum(1 for b in falls if b in (10, 11))}")

    # block 16: the fifth-down column, old score vs new, side by side
    print(f"\n# block 16 check - every fifth-down move in {a.key} major, class-15 score vs +fn")
    print(f"  {'move':<10}{'bass':<6}{'old':>6}{'new':>6}  {'fn':<6}{'fnmove':>7}  signals(old)")
    rows = []
    for x in ROOTS:
        for y in ROOTS:
            if x == y:
                continue
            if bass_motion(cd[x], cd[y]) != 5:
                continue
            so, po = score_nofn(cd[x], cd[y], key_pc)
            sn, pn = score(cd[x], cd[y], key_pc)
            rows.append((sn, so, x, y, po, fnmove(cd[x], cd[y])))
    for sn, so, x, y, po, f in sorted(rows, reverse=True):
        print(f"  {x+'->'+y:<10}{'down a fifth':<6}{so:6g}{sn:6g}  {cd[x]['fn']+'>'+cd[y]['fn']:<6}{f:7.1f}  {' '.join(po) or '-'}")
    if rows:
        old_top = max(rows, key=lambda r: r[1])
        new_top = max(rows, key=lambda r: r[0])
        print(f"  old top: {old_top[2]}->{old_top[3]} {old_top[1]:g}   new top: {new_top[2]}->{new_top[3]} {new_top[0]:g}")

    # block 17: guide-tone step motion - does it fire everywhere, and does it move the gap?
    print(f"\n# block 17 check - seventh falling a step onto the next chord's third, {a.key} major")
    print(f"  {'move':<10}{'old(b16)':>8}{'new':>6}{'delta':>6}  {'gt':<9}{'seventh':<8}{'third':<7}signals(new)")
    s17 = []
    for x in ROOTS:
        for y in ROOTS:
            if x == y:
                continue
            so, _ = score_block16(cd[x], cd[y], key_pc)
            sn, pn = score(cd[x], cd[y], key_pc)
            gtf, step = guide_tone(cd[x], cd[y])
            root = cd[x]["root_pc"]
            ivs = {(p - root) % 12 for p in cd[x]["pcs"]}
            sev = NAMES[(root + 11) % 12] if 11 in ivs else (NAMES[(root + 10) % 12] if 10 in ivs else "?")
            broot = cd[y]["root_pc"]
            bivs = {(p - broot) % 12 for p in cd[y]["pcs"]}
            b3 = NAMES[(broot + 4) % 12] if 4 in bivs else (NAMES[(broot + 3) % 12] if 3 in bivs else "?")
            s17.append((sn, x, y, gtf, step))
            print(f"  {x+'->'+y:<10}{so:8g}{sn:6g}{sn-so:6g}  "
                  f"{('half' if step==1 else 'whole') if gtf else '-':<9}{sev:<8}{b3:<7}{' '.join(pn) or '-'}")
    fired = sum(1 for r in s17 if r[3])
    print(f"  guide-tone fires on {fired}/{len(s17)} diatonic pairs")
    top = sorted(s17, reverse=True)[:3]
    print(f"  top 3: " + ", ".join(f"{x}->{y} {sn:g}" for sn, x, y, _, _ in top))
    gap_old = (score_block16(cd['I'], cd['IV'], key_pc)[0]
               - score_block16(cd['ii'], cd['V'], key_pc)[0])
    gap_new = (score(cd['I'], cd['IV'], key_pc)[0] - score(cd['ii'], cd['V'], key_pc)[0])
    print(f"  gap I->IV minus ii->V: block16 {gap_old:g} -> block17 {gap_new:g} "
          f"(ii->V {'CLEARS' if gap_new < 0 else 'does NOT clear'} I->IV)")

    # block 18: split the guide tone by step size, credit-neutral, and see if the family reorders
    print(f"\n# block 18 check - guide tone split by step size (half {GT_HALF:g} / whole {GT_WHOLE:g}), {a.key} major")
    print(f"  {'move':<10}{'old(b17)':>8}{'new':>6}{'delta':>6}  {'gt':<7}{'seventh':<8}{'third':<7}signals(new)")
    s18 = []
    for x in ROOTS:
        for y in ROOTS:
            if x == y:
                continue
            gtf, step = guide_tone(cd[x], cd[y])
            if not gtf:
                continue
            so, _ = score_block17(cd[x], cd[y], key_pc)
            sn, pn = score(cd[x], cd[y], key_pc)
            root = cd[x]["root_pc"]
            ivs = {(q - root) % 12 for q in cd[x]["pcs"]}
            sev = NAMES[(root + 11) % 12] if 11 in ivs else NAMES[(root + 10) % 12]
            broot = cd[y]["root_pc"]
            bivs = {(q - broot) % 12 for q in cd[y]["pcs"]}
            b3 = NAMES[(broot + 4) % 12] if 4 in bivs else NAMES[(broot + 3) % 12]
            s18.append((sn, x, y, step))
            print(f"  {x+'->'+y:<10}{so:8g}{sn:6g}{sn-so:6g}  "
                  f"{('half' if step == 1 else 'whole'):<7}{sev:<8}{b3:<7}{' '.join(pn) or '-'}")
    tot17 = sum(score_block17(cd[x], cd[y], key_pc)[0] for _, x, y, _ in s18)
    tot18 = sum(r[0] for r in s18)
    print(f"  family total: block17 {tot17:g} -> block18 {tot18:g}  "
          f"({'CREDIT-NEUTRAL' if abs(tot18 - tot17) < 1e-9 else 'NOT NEUTRAL - the split minted credit'})")
    rank = sorted(s18, reverse=True)
    print("  ranking: " + ", ".join(f"{x}->{y} {sn:g}" for sn, x, y, _ in rank))
    iiV = score(cd['ii'], cd['V'], key_pc)[0]
    iiivi = score(cd['iii'], cd['vi'], key_pc)[0]
    iIV = score(cd['I'], cd['IV'], key_pc)[0]
    print(f"  P1: ii->V {iiV:g} vs iii->vi {iiivi:g} -> {'CLEARS' if iiV > iiivi else 'does NOT clear'}; "
          f"vs I->IV {iIV:g} -> {'CLEARS' if iiV > iIV else 'stays under'}")

    # the control: the deceptive move, which the score should NOT love
    s, parts = score(cd["V"], cd["vi"], key_pc)
    print(f"\n# control  V -> vi  score {s:g}  ({' '.join(parts) or '-'})")

    p = play([tok.partition("/")[0] for tok in prog], cd, a.out)
    print(f"\nwrote {p}")


if __name__ == "__main__":
    main()