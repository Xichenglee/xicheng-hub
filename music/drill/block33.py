#!/usr/bin/env python3
"""BLOCK 33, class 119 — start vs continue, under music/preds/block33.txt (commit 95cb65b).

The prereg is the authority; this file only implements it. Question: of the repaired +3.088 pp
fixed-window number, how much rides on what makes a repeat run START and how much on what makes
a run CONTINUE, and does an order-2 grammar miss the continuation of a run already started?

Populations (prereg): C corpus, C2 block-32 trigram draw, H (C start + C length), A (C start +
C2 length), B (C2 start + C length), C2m (C2 start + C2 length). Start package = (p_start,
fresh-degree law); length law = empirical repeat-block lengths L >= 2; song lengths, first
degrees and seeds all come from C. Seeds fixed in the prereg: 330 (H), 331 (A and H rep),
332 (B), 333 (C2m), 322 bootstrap; C2 re-drawn at 330/331.

Nothing is printed until every population is computed, so a crash leaves no number seen (D7).
"""
import csv, re, sys, hashlib, os
import numpy as np

ROOT = {"C":0,"Cs":1,"D":2,"Ds":3,"E":4,"F":5,"Fs":6,"G":7,"Gs":8,"A":9,"As":10,"B":11}
MAJOR = {0,2,4,5,7,9,11}
DEG_NAME = {0:"I",2:"ii",4:"iii",5:"IV",7:"V",9:"vi",11:"vii"}
EXPECT = {0:"maj",2:"min",4:"min",5:"maj",7:"maj",9:"min",11:"dim"}
DEG_NAMES = ["I", "ii", "iii", "IV", "V", "vi", "vii"]
DEG_IDX = {name: i for i, name in enumerate(DEG_NAMES)}
SEC = re.compile(r"<[^>]*>")
TOK = re.compile(r"^([A-G]s?)(.*)$")
MIN_LEN = 8

# ---- registered constants (block-32 receipts and block-33 prereg) ----
GATE_SONGS, GATE_STEPS, GATE_REPEATS = 13037, 1005923, 34582
T1_N, T1_NEAR, T1_FAR, T1_M, T1_LO, T1_HI, T1_S = 3811, 14.493, 11.406, 3.088, 2.309, 3.866, 18.34
A2_N, A2_M = 9419, 4.328
N_BOOT = 10000
SEED_BOOT = 322
SEED_H, SEED_A, SEED_B, SEED_C2M = 330, 331, 332, 333
SEED_C2_330, SEED_C2_331 = 330, 331
M_TOL = 0.5          # P4 and Task-7 tolerance
P5_BAND = (2.0, 4.2)
IDENT_TOL = 0.5      # P1/P2 tolerance in pp
LEVEL_TOTAL_TOL, LEVEL_WARM_TOL = 0.30, 1.0


# ---------------- corpus parser (copied from block32_fix.py, unchanged) ----------------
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


def load_corpus():
    cands = ["/workspace/data/chord_part.csv", "/tmp/chord_part.csv"]
    path = next((p for p in cands if os.path.exists(p)), None)
    if path is None:
        raise SystemExit("no corpus file")
    raw = open(path, "rb").read()
    data = raw.decode("utf-8", "ignore")
    data = data[:data.rfind("\n")]
    rows = list(csv.DictReader(data.splitlines()))
    used = []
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
        if len(comp) >= MIN_LEN:
            used.append(comp)
    return path, hashlib.md5(raw).hexdigest(), used


# ---------------- block-31 profile (warm/cold), copied ----------------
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


def rate_stats(seqs):
    steps = reps = warm_n = warm_r = cold_n = cold_r = 0
    with_rep = 0
    for seq in seqs:
        rp, warm = profile_C(seq)
        total = len(seq) - 2
        steps += total
        reps += rp
        nw = len(warm)
        wr = sum(1 for d, r in warm if r)
        warm_n += nw
        warm_r += wr
        cold_n += total - nw
        cold_r += rp - wr
        if first_repeat(seq) is not None:
            with_rep += 1
    return {"songs": len(seqs), "steps": steps, "reps": reps,
            "total_rate": 100.0 * reps / steps,
            "warm_n": warm_n, "warm_rate": 100.0 * warm_r / warm_n,
            "cold_n": cold_n, "cold_rate": 100.0 * cold_r / cold_n,
            "with_rep": with_rep}


def first_repeat(seq):
    for i in range(2, len(seq)):
        if seq[i] == seq[i-1]:
            return i
    return None


# ---------------- repaired estimator (block-32 fix), with the run bookkeeping Task 3 needs ------
def fw_rows(seqs):
    rows = []
    for seq in seqs:
        L = len(seq)
        f = first_repeat(seq)
        if f is None or f + 12 > L - 1:
            continue
        rn = sum(1 for o in (2, 3, 4) if seq[f+o] == seq[f+o-1])
        rf = sum(1 for o in (10, 11, 12) if seq[f+o] == seq[f+o-1])
        d = seq[f]
        ls = f
        while ls - 1 >= 0 and seq[ls-1] == d:
            ls -= 1
        re_ = f
        while re_ + 1 < L and seq[re_+1] == d:
            re_ += 1
        Lr = re_ - ls + 1
        later_near = sum(1 for o in (2, 3, 4) if seq[f+o] == seq[f+o-1] and Lr < o + 2)
        later_far = sum(1 for o in (10, 11, 12) if seq[f+o] == seq[f+o-1] and Lr < o + 2)
        rows.append({"f": f, "L": L, "Lr": Lr, "rn": rn, "rf": rf,
                     "diff": 100.0 * (rn - rf) / 3.0,
                     "later_near": later_near, "later_far": later_far})
    return rows


def fw_stats(seqs):
    rows = fw_rows(seqs)
    n = len(rows)
    if n == 0:
        return {"n": 0, "rows": rows}
    diffs = np.array([r["diff"] for r in rows], dtype=np.float64)
    rng = np.random.default_rng(SEED_BOOT)
    boot = np.empty(N_BOOT)
    for start in range(0, N_BOOT, 500):
        b = min(500, N_BOOT - start)
        idx = rng.integers(0, n, size=(b, n))
        boot[start:start+b] = diffs[idx].mean(axis=1)
    lo, hi = np.percentile(boot, [2.5, 97.5])
    return {"n": n, "rows": rows, "M": float(diffs.mean()),
            "ci": (float(lo), float(hi)), "S": 100.0 * float((diffs > 0).mean()),
            "near": 100.0 * sum(r["rn"] for r in rows) / (3.0 * n),
            "far": 100.0 * sum(r["rf"] for r in rows) / (3.0 * n)}


def surv_hazard(rows):
    Lrs = np.array([r["Lr"] for r in rows], dtype=np.int64)
    n = len(Lrs)
    S = {d: 100.0 * float((Lrs >= d + 2).mean()) for d in range(2, 13)}
    h = {}
    for k in range(1, 13):
        den = int((Lrs >= k).sum())
        num = int((Lrs >= k + 1).sum())
        h[k] = (num / den) if den else float("nan")
    return S, h, Lrs


# ---------------- run-length laws and generator ----------------
def block_runs(seq):
    runs = []
    L = len(seq)
    i = 0
    while i < L:
        j = i
        while j + 1 < L and seq[j+1] == seq[i]:
            j += 1
        runs.append((seq[i], j - i + 1))
        i = j + 1
    return runs


def start_length_laws(seqs, string_degrees):
    nb = 0
    rep_blocks = 0
    lens = []
    fresh = np.zeros(7)
    for seq in seqs:
        runs = block_runs(seq)
        nb += len(runs)
        for d, l in runs:
            if l >= 2:
                rep_blocks += 1
                lens.append(l)
        for j in range(1, len(runs)):
            d = runs[j][0]
            fresh[DEG_IDX[d] if string_degrees else int(d)] += 1
    lens = np.array(lens, dtype=np.int64)
    return {"p_start": rep_blocks / nb if nb else float("nan"),
            "lens": lens, "fresh": fresh / fresh.sum(),
            "blocks": nb, "rep_blocks": rep_blocks,
            "mean_rep_len": float(lens.mean()) if lens.size else float("nan")}


def gen_runlength(rng, laws, lengths, fp, n):
    p = laws["p_start"]
    lens = laws["lens"]
    fresh = laws["fresh"]
    seqs = []
    for _ in range(n):
        L = int(lengths[rng.integers(0, lengths.size)])
        d = np.empty(L, dtype=np.int64)
        pos = 0
        prev = None
        while pos < L:
            if prev is None:
                deg = int(rng.choice(7, p=fp))
            else:
                w = fresh.copy()
                w[prev] = 0.0
                s = w.sum()
                if s <= 0:
                    w = np.ones(7)
                    w[prev] = 0.0
                    s = w.sum()
                deg = int(rng.choice(7, p=w / s))
            blk = int(lens[rng.integers(0, lens.size)]) if rng.random() < p else 1
            take = min(blk, L - pos)
            d[pos:pos+take] = deg
            pos += take
            prev = deg
        seqs.append(d.astype(np.int8))
    return seqs


# ---------------- block-32 generators (copied, unchanged) ----------------
def gen_bigram(rng, n, lengths, fp, pair_p):
    cum = np.cumsum(pair_p, axis=1)
    for b in range(7):
        cum[b] /= cum[b, -1]
    seqs = []
    for _ in range(n):
        L = int(lengths[rng.integers(0, lengths.size)])
        d = np.empty(L, dtype=np.int64)
        d[0] = int(rng.choice(7, p=fp))
        for pos in range(1, L):
            c = int(np.searchsorted(cum[int(d[pos-1])], rng.random()))
            d[pos] = min(c, 6)
        seqs.append(d.astype(np.int8))
    return seqs


def gen_trigram(rng, n, lengths, fp, pair_p, trip_cnt, ctx_sum):
    tri_cum = np.zeros((7, 7, 7))
    for a in range(7):
        for b in range(7):
            if ctx_sum[a, b] > 0:
                tri_cum[a, b] = np.cumsum(trip_cnt[a, b] / ctx_sum[a, b])
    pair_cum = np.cumsum(pair_p, axis=1)
    for b in range(7):
        pair_cum[b] /= pair_cum[b, -1]
    seqs = []
    for _ in range(n):
        L = int(lengths[rng.integers(0, lengths.size)])
        d = np.empty(L, dtype=np.int64)
        d[0] = int(rng.choice(7, p=fp))
        if L > 1:
            d[1] = min(int(np.searchsorted(pair_cum[int(d[0])], rng.random())), 6)
        for pos in range(2, L):
            a = int(d[pos-2])
            b = int(d[pos-1])
            if ctx_sum[a, b] > 0:
                c = int(np.searchsorted(tri_cum[a, b], rng.random()))
                if c > 6:
                    c = 6
            else:
                c = min(int(np.searchsorted(pair_cum[b], rng.random())), 6)
            d[pos] = c
        seqs.append(d.astype(np.int8))
    return seqs


def gen_geometric(rng, n, lengths, firsts, h0):
    seqs = []
    for _ in range(n):
        L = int(lengths[rng.integers(0, lengths.size)])
        d = np.empty(L, dtype=np.int64)
        d[0] = int(firsts[rng.integers(0, firsts.size)])
        u = rng.random(L - 1)
        q = rng.random(L - 1)
        prev = int(d[0])
        for pos in range(1, L):
            if u[pos-1] < h0:
                deg = prev
            else:
                j = int(q[pos-1] * 6)
                if j > 5:
                    j = 5
                deg = j if j < prev else j + 1
            d[pos] = deg
            prev = deg
        seqs.append(d.astype(np.int8))
    return seqs


# ---------------- main computation (no print until the end) ----------------
def main():
    path, corpus_md5, comp_seqs = load_corpus()
    steps = sum(len(s) - 2 for s in comp_seqs)
    reps = sum(1 for s in comp_seqs for i in range(2, len(s)) if s[i] == s[i-1])
    gate_ok = (len(comp_seqs) == GATE_SONGS and steps == GATE_STEPS and reps == GATE_REPEATS)

    lengths = np.array([len(s) for s in comp_seqs], dtype=np.int64)
    firsts = np.array([DEG_IDX[s[0]] for s in comp_seqs], dtype=np.int64)
    fp = np.bincount(firsts, minlength=7) / firsts.size

    pair_cnt = np.zeros((7, 7))
    for s in comp_seqs:
        for i in range(1, len(s)):
            pair_cnt[DEG_IDX[s[i-1]], DEG_IDX[s[i]]] += 1
    pair_row = pair_cnt.sum(axis=1)
    pair_p = np.array([pair_cnt[b] / pair_row[b] if pair_row[b] else
                       (np.bincount(firsts, minlength=7) / firsts.size) for b in range(7)])

    trip_cnt = np.zeros((7, 7, 7))
    for s in comp_seqs:
        for i in range(2, len(s)):
            trip_cnt[DEG_IDX[s[i-2]], DEG_IDX[s[i-1]], DEG_IDX[s[i]]] += 1
    ctx_sum = trip_cnt.sum(axis=2)

    # Task 1: C on the repaired estimator
    C_fw = fw_stats(comp_seqs)

    # C2: same draw path as block32_fix (seed 320: geometric 40k, then bigram, then trigram)
    rng320 = np.random.default_rng(320)
    _ = gen_geometric(rng320, 40000, lengths, firsts, 3.438 / 100.0)
    _ = gen_bigram(rng320, 13037, lengths, fp, pair_p)
    C2_seq = gen_trigram(rng320, 13037, lengths, fp, pair_p, trip_cnt, ctx_sum)
    C2_fw = fw_stats(C2_seq)

    # Task 7: C2 re-drawn at 330 and 331
    C2r330_seq = gen_trigram(np.random.default_rng(SEED_C2_330), 13037, lengths, fp,
                             pair_p, trip_cnt, ctx_sum)
    C2r331_seq = gen_trigram(np.random.default_rng(SEED_C2_331), 13037, lengths, fp,
                             pair_p, trip_cnt, ctx_sum)
    C2r330_fw = fw_stats(C2r330_seq)
    C2r331_fw = fw_stats(C2r331_seq)

    # laws
    laws_C = start_length_laws(comp_seqs, True)
    laws_C2 = start_length_laws(C2_seq, False)
    levels = {"C": rate_stats(comp_seqs), "C2": rate_stats(C2_seq)}

    # Task 6 models
    H_seq = gen_runlength(np.random.default_rng(SEED_H), laws_C, lengths, fp, 13037)
    H_fw = fw_stats(H_seq)
    Hrep_seq = gen_runlength(np.random.default_rng(SEED_A), laws_C, lengths, fp, 13037)
    Hrep_fw = fw_stats(Hrep_seq)

    # A: C start, C2 length
    laws_CA = {"p_start": laws_C["p_start"], "lens": laws_C2["lens"],
               "fresh": laws_C["fresh"], "blocks": 0, "rep_blocks": 0,
               "mean_rep_len": laws_C2["mean_rep_len"]}
    A_seq = gen_runlength(np.random.default_rng(SEED_A), laws_CA, lengths, fp, 13037)
    A_fw = fw_stats(A_seq)

    # B: C2 start, C length
    laws_CB = {"p_start": laws_C2["p_start"], "lens": laws_C["lens"],
               "fresh": laws_C2["fresh"], "blocks": 0, "rep_blocks": 0,
               "mean_rep_len": laws_C["mean_rep_len"]}
    B_seq = gen_runlength(np.random.default_rng(SEED_B), laws_CB, lengths, fp, 13037)
    B_fw = fw_stats(B_seq)

    # C2m: C2 start, C2 length
    C2m_seq = gen_runlength(np.random.default_rng(SEED_C2M), laws_C2, lengths, fp, 13037)
    C2m_fw = fw_stats(C2m_seq)

    for name, seq in (("H", H_seq), ("A", A_seq), ("B", B_seq), ("C2m", C2m_seq),
                      ("Hrep", Hrep_seq)):
        levels[name] = rate_stats(seq)

    # Task 3 identity
    S_C, h_C, Lr_C = surv_hazard(C_fw["rows"])
    S_C2, h_C2, Lr_C2 = surv_hazard(C2_fw["rows"])
    id_C_near = C_fw["near"] - float(np.mean([S_C[2], S_C[3], S_C[4]]))
    id_C_far = C_fw["far"] - float(np.mean([S_C[10], S_C[11], S_C[12]]))
    id_C2_near = C2_fw["near"] - float(np.mean([S_C2[2], S_C2[3], S_C2[4]]))
    id_C2_far = C2_fw["far"] - float(np.mean([S_C2[10], S_C2[11], S_C2[12]]))
    later_C = {"songs_far": sum(1 for r in C_fw["rows"] if r["later_far"] > 0),
               "cells_far": sum(r["later_far"] for r in C_fw["rows"]),
               "cells_near": sum(r["later_near"] for r in C_fw["rows"])}
    later_C2 = {"songs_far": sum(1 for r in C2_fw["rows"] if r["later_far"] > 0),
                "cells_far": sum(r["later_far"] for r in C2_fw["rows"]),
                "cells_near": sum(r["later_near"] for r in C2_fw["rows"])}

    # Task 5 start side
    def f_summary(seqs):
        fs = []
        rel = []
        for s in seqs:
            f = first_repeat(s)
            if f is not None:
                fs.append(f)
                rel.append(f / (len(s) - 1))
        fs = np.array(fs, dtype=float)
        rel = np.array(rel, dtype=float)
        q = lambda a: [float(np.percentile(a, p)) for p in (5, 25, 50, 75, 95)] if a.size else []
        return {"n": len(seqs), "with": len(fs), "share": 100.0 * len(fs) / len(seqs),
                "f_q": q(fs), "rel_q": q(rel), "f_min": float(fs.min()) if fs.size else None,
                "f_max": float(fs.max()) if fs.size else None}

    fC = f_summary(comp_seqs)
    fC2 = f_summary(C2_seq)

    # print everything
    print("=" * 100)
    print("BLOCK 33 — start vs continue (music/preds/block33.txt, commit 95cb65b)")
    print(f"corpus {path}  md5 {corpus_md5}")
    print(f"script md5 {hashlib.md5(open(__file__, 'rb').read()).hexdigest()}")
    print(f"copy anchor: songs {len(comp_seqs):,}/{GATE_SONGS:,}  steps {steps:,}/{GATE_STEPS:,}"
          f"  repeats {reps:,}/{GATE_REPEATS:,}  {'PASS' if gate_ok else 'FAIL (D1)'}")

    print("\nTASK 1 — copy anchor G4' on C (tolerance: counts exact, rates/M' 0.001 pp, CI 0.02 pp)")
    t1_checks = [
        ("qualifying", C_fw["n"], T1_N, 0.0),
        ("near", C_fw["near"], T1_NEAR, 0.001),
        ("far", C_fw["far"], T1_FAR, 0.001),
        ("M'", C_fw["M"], T1_M, 0.001),
        ("CI lo", C_fw["ci"][0], T1_LO, 0.02),
        ("CI hi", C_fw["ci"][1], T1_HI, 0.02),
        ("S", C_fw["S"], T1_S, 0.01),
    ]
    t1_ok = True
    for name, got, want, tol in t1_checks:
        ok = abs(got - want) <= tol + 1e-12
        t1_ok &= ok
        print(f"  {name:>11}: {got:+.3f}  want {want:+.3f}  {'ok' if ok else 'MISS'}")
    print(f"  TASK 1 {'PASS' if t1_ok else 'FAILED-TO-RUN (D1)'}")

    print("\nC2 receipt anchor (block-32 draw, seed 320 path): "
          f"qualifying {C2_fw['n']:,} (receipt {A2_N:,}), M' {C2_fw['M']:+.3f} (receipt {A2_M:+.3f})"
          f"  {'reproduced' if C2_fw['n'] == A2_N and abs(C2_fw['M'] - A2_M) <= 0.001 else 'MISS'}")

    print("\nTASK 2 — levels (total / warm after any repeat / cold before first repeat)")
    for name in ("C", "C2", "H", "A", "B", "C2m"):
        L = levels[name]
        print(f"  {name:<4}: total {L['total_rate']:.3f}%  warm {L['warm_rate']:.3f}% "
              f"(n {L['warm_n']:,})  cold {L['cold_rate']:.3f}% (n {L['cold_n']:,})  "
              f"songs {L['songs']:,}  with>=1 rep {L['with_rep']:,}")

    def level_gate(a, b):
        dt = abs(levels[a]["total_rate"] - levels[b]["total_rate"])
        dw = abs(levels[a]["warm_rate"] - levels[b]["warm_rate"])
        ok = (dt <= LEVEL_TOTAL_TOL) and (dw <= LEVEL_WARM_TOL)
        print(f"  gate {a}/{b}: d_total {dt:+.3f} pp (<= {LEVEL_TOTAL_TOL}), "
              f"d_warm {dw:+.3f} pp (<= {LEVEL_WARM_TOL})  {'PASS' if ok else 'FAIL (D2)'}")
        return ok

    gates = {("C", "C2"): level_gate("C", "C2"), ("C", "H"): level_gate("C", "H"),
             ("C", "A"): level_gate("C", "A"), ("C", "B"): level_gate("C", "B"),
             ("C2", "C2m"): level_gate("C2", "C2m")}

    print("\nTASK 3 — identity: is the fixed-window number a two-point run-length read? (P1, P2)")
    print(f"  C : near {C_fw['near']:.3f}% vs S_surv(2..4) {np.mean([S_C[2], S_C[3], S_C[4]]):.3f}% "
          f"-> diff {id_C_near:+.3f} pp")
    print(f"  C : far  {C_fw['far']:.3f}% vs S_surv(10..12) {np.mean([S_C[10], S_C[11], S_C[12]]):.3f}% "
          f"-> diff {id_C_far:+.3f} pp")
    print(f"  C2: near {C2_fw['near']:.3f}% vs S_surv(2..4) {np.mean([S_C2[2], S_C2[3], S_C2[4]]):.3f}% "
          f"-> diff {id_C2_near:+.3f} pp")
    print(f"  C2: far  {C2_fw['far']:.3f}% vs S_surv(10..12) {np.mean([S_C2[10], S_C2[11], S_C2[12]]):.3f}% "
          f"-> diff {id_C2_far:+.3f} pp")
    print(f"  later-run cells: C far {later_C['cells_far']} on {later_C['songs_far']} songs "
          f"(near {later_C['cells_near']}); C2 far {later_C2['cells_far']} on "
          f"{later_C2['songs_far']} songs (near {later_C2['cells_near']})")
    p1_ok = abs(id_C_near) <= IDENT_TOL and abs(id_C_far) <= IDENT_TOL
    p2_ok = abs(id_C2_near) <= IDENT_TOL and abs(id_C2_far) <= IDENT_TOL
    print(f"  P1 on C : {'PASS' if p1_ok else 'FAIL'}")
    print(f"  P2 on C2: {'PASS' if p2_ok else 'FAIL'}")
    if not p1_ok and not p2_ok:
        print("  -> D3: identity broken in both; stop, no 'run length explains it' sentence.")
    elif not p1_ok:
        print("  -> D3: identity broken on C; no decomposition sentence.")
    elif not p2_ok:
        print("  -> D3: identity broken on C2; C2-side decomposition void, Task 4 stands alone.")

    print("\nTASK 4 — continuation hazard h(k) = P(Lr >= k+1 | Lr >= k), k = 1..12")
    print("  k   " + "".join(f"{k:>8}" for k in range(1, 13)))
    print("  h_C " + "".join(f"{h_C[k]:>8.3f}" for k in range(1, 13)))
    print("  h_C2" + "".join(f"{h_C2[k]:>8.3f}" for k in range(1, 13)))
    r10_C = h_C[10] / h_C[3] if h_C[3] else float("nan")
    r10_C2 = h_C2[10] / h_C2[3] if h_C2[3] else float("nan")
    print(f"  adjacent decay r(3)=h3/h2: C {h_C[3]/h_C[2]:.4f}  C2 {h_C2[3]/h_C2[2]:.4f}")
    print(f"  adjacent decay r(10)=h10/h9: C {h_C[10]/h_C[9]:.4f}  C2 {h_C2[10]/h_C2[9]:.4f}")
    print(f"  level ratio h(10)/h(3): C {r10_C:.4f}  C2 {r10_C2:.4f}  (diff {r10_C-r10_C2:+.4f})")
    print(f"  deltas h_C-h_C2: k3 {h_C[3]-h_C2[3]:+.4f}  k4 {h_C[4]-h_C2[4]:+.4f}")
    if h_C2[3] >= h_C[3]:
        arm = "(c)"
        print("  P3 arm (c): the order-2 grammar already continues as strongly at short range;")
        print("  what the corpus has is elsewhere (starts or a longer regime); this block cannot")
        print("  place it.")
    elif h_C[3] > h_C2[3] and h_C[4] > h_C2[4]:
        if abs(r10_C - r10_C2) <= 0.05:
            arm = "(b)"
            print("  P3 arm (b): the grammar misses the LEVEL of continuation, not its decay.")
        elif r10_C > r10_C2:
            arm = "(a)"
            print("  P3 arm (a): the corpus's runs continue harder and fade slower; the gap in M'")
            print("  rides on continuation, not on starts.")
        else:
            arm = "unregistered"
            print("  P3 unregistered: h_C above h_C2 at k=3,4 but the level ratio h(10)/h(3) is")
            print("  LOWER for C; no arm covers a level win with a faster relative fade.")
    else:
        arm = "unregistered"
        print("  P3 unregistered: h_C above h_C2 at k=3 but not at k=4; no arm covers a mixed")
        print("  short-range contrast.")

    print("\nTASK 5 — start side (descriptive, no gate)")
    print(f"  C : songs {fC['n']:,}  with>=1 rep {fC['with']:,} ({fC['share']:.2f}%)  "
          f"f min {fC['f_min']:.0f} max {fC['f_max']:.0f}  quantiles 5/25/50/75/95 {fC['f_q']}")
    print(f"      f/len quantiles {['%.3f' % v for v in fC['rel_q']]}")
    print(f"  C2: songs {fC2['n']:,}  with>=1 rep {fC2['with']:,} ({fC2['share']:.2f}%)  "
          f"f min {fC2['f_min']:.0f} max {fC2['f_max']:.0f}  quantiles 5/25/50/75/95 {fC2['f_q']}")
    print(f"      f/len quantiles {['%.3f' % v for v in fC2['rel_q']]}")
    for name in ("C", "C2"):
        L = laws_C if name == "C" else laws_C2
        print(f"  {name} laws: blocks {L['blocks']:,}  repeat blocks {L['rep_blocks']:,}  "
              f"p_start {L['p_start']:.4f}  mean rep length {L['mean_rep_len']:.3f}  "
              f"fresh law {np.round(L['fresh'], 4).tolist()}")
    print(f"  H=Hrep use C's laws at seed {SEED_H}/{SEED_A}; A = C start + C2 length; "
          f"B = C2 start + C length; C2m = C2 start + C2 length at seed {SEED_C2M}")

    print("\nTASK 6 — 2x2 decomposition")
    print(f"  M'_C {C_fw['M']:+.3f} [{C_fw['ci'][0]:+.3f}, {C_fw['ci'][1]:+.3f}]  "
          f"M'_C2 {C2_fw['M']:+.3f} [{C2_fw['ci'][0]:+.3f}, {C2_fw['ci'][1]:+.3f}]")
    print(f"  M'_H {H_fw['M']:+.3f} [{H_fw['ci'][0]:+.3f}, {H_fw['ci'][1]:+.3f}]  "
          f"(rep seed {SEED_A}: {Hrep_fw['M']:+.3f} [{Hrep_fw['ci'][0]:+.3f}, {Hrep_fw['ci'][1]:+.3f}])")
    print(f"  M'_A {A_fw['M']:+.3f} [{A_fw['ci'][0]:+.3f}, {A_fw['ci'][1]:+.3f}]  "
          f"M'_B {B_fw['M']:+.3f} [{B_fw['ci'][0]:+.3f}, {B_fw['ci'][1]:+.3f}]")
    print(f"  M'_C2m {C2m_fw['M']:+.3f} [{C2m_fw['ci'][0]:+.3f}, {C2m_fw['ci'][1]:+.3f}]")

    p4_ok = abs(C2m_fw["M"] - A2_M) <= M_TOL
    print(f"  P4 (C2m vs C2 receipt {A2_M:+.3f}, tol {M_TOL}): {'PASS' if p4_ok else 'FAIL (D5)'}")
    p5_ok = P5_BAND[0] <= H_fw["M"] <= P5_BAND[1]
    print(f"  P5 (H in [{P5_BAND[0]:+.1f}, {P5_BAND[1]:+.1f}]): {'PASS' if p5_ok else 'FAIL (D4)'}")
    if p4_ok and p5_ok:
        dA = abs(A_fw["M"] - H_fw["M"])
        dB = abs(B_fw["M"] - H_fw["M"])
        print(f"  P6: |M'_A-M'_H| {dA:.3f} vs |M'_B-M'_H| {dB:.3f}")
        if dA > dB and dA > M_TOL:
            print("  P6 -> the LENGTH law moves M' more: continuation is the binding factor.")
        elif dB > dA and dB > M_TOL:
            print("  P6 -> the START law moves M' more: starts are the binding factor.")
        else:
            print("  P6 -> neither alone moves it by >0.5 pp: whatever carries the number is in the")
            print("  interaction (block length depending on degree or start position). Next question.")
    else:
        print("  D5/D4: the 2x2 is void; only Task 3 and Task 4 are reported.")

    print("\nTASK 7 — seeds")
    sr = {SEED_C2_330: C2r330_fw, SEED_C2_331: C2r331_fw}
    for sd, r in sr.items():
        agree = (np.sign(r["M"]) == np.sign(C2_fw["M"])) and abs(r["M"] - A2_M) <= M_TOL
        print(f"  C2 seed {sd}: qualifying {r['n']:,}  M' {r['M']:+.3f} "
              f"[{r['ci'][0]:+.3f}, {r['ci'][1]:+.3f}]  "
              f"{'stable vs receipt' if agree else 'FLIPPED/OUT (D6)'}")
    hflip = np.sign(H_fw["M"]) != np.sign(Hrep_fw["M"])
    print(f"  H seed {SEED_H} {H_fw['M']:+.3f} vs seed {SEED_A} {Hrep_fw['M']:+.3f}: "
          f"{'FLIP (D6, drop H arm)' if hflip else 'same sign'}")
    print("=" * 100)


if __name__ == "__main__":
    main()