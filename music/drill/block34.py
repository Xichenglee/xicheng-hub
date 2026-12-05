#!/usr/bin/env python3
"""BLOCK 34, class 121 — propensity-only null for the corpus's warmth.

Prereg: scripts-repo/music/drill/PREREG_block34.md (pushed before this file existed).
Question: are corpus warm-after-repeat 12.130% (n 251,379) and M' +3.088 reproduced by a
null where each song carries only a fixed repeat propensity drawn from the corpus's own
reps/steps distribution, iid Bernoulli repeats, corpus song lengths?

Arms:
  N1 propensity-only, 5 draws seeds 340..344 (prereg).
  N2 propensity + geometric block shape (mean rep length 2.469), run ONLY if N1 does not land.

Nothing printed until N1 fully computed (crash leaves no number seen).
"""
import csv, re, sys, hashlib, os
import numpy as np

ROOT = {"C":0,"Cs":1,"D":2,"Ds":3,"E":4,"F":5,"Fs":6,"G":7,"Gs":8,"A":9,"As":10,"B":11}
MAJOR = {0,2,4,5,7,9,11}
DEG_NAME = {0:"I",2:"ii",4:"iii",5:"IV",7:"V",9:"vi",11:"vii"}
EXPECT = {0:"maj",2:"min",4:"min",5:"maj",7:"maj",9:"min",11:"dim"}
DEG_IDX = {n: i for i, n in enumerate(["I","ii","iii","IV","V","vi","vii"])}
SEC = re.compile(r"<[^>]*>")
TOK = re.compile(r"^([A-G]s?)(.*)$")
MIN_LEN = 8

# ---- corpus gate (block 33 receipt) ----
GATE_SONGS, GATE_STEPS, GATE_REPEATS = 13037, 1005923, 34582
GATE_MD5 = "f6075843f6ad41bdd69ef34db4e8bf5a"

# ---- corpus numbers this block asks about (block 33 receipt, Task 1 + Task 2) ----
C_WARM, C_WARM_N = 12.130, 251379
C_TOTAL, C_COLD = 3.438, 0.542
C_M, C_M_LO, C_M_HI, C_M_N = 3.088, 2.309, 3.866, 3811
C_WITHREP = 4090
C_REP_BLOCK_MEAN, C_REP_BLOCK_P95, C_REP_BLOCK_MAX = 2.469, 4.0, 174

# ---- registered constants (prereg block 34) ----
SEEDS_N1 = [340, 341, 342, 343, 344]
SEED_N2 = 350
N2_MEAN_REP_LEN = 2.469
N_BOOT = 10000
SEED_BOOT = 322
P1_BAND = (11.63, 12.63)
P1_FAIL = (11.0, 13.5)
P2_BAND = (-0.5, 0.5)


# ---------------- corpus parser (copied from block33.py, unchanged) ----------------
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


# ---------------- the SAME statistics block 31/32/33 use ----------------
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
        rows.append({"f": f, "L": L, "Lr": Lr, "rn": rn, "rf": rf,
                     "diff": 100.0 * (rn - rf) / 3.0})
    return rows


def fw_stats(seqs):
    rows = fw_rows(seqs)
    n = len(rows)
    if n == 0:
        return {"n": 0}
    diffs = np.array([r["diff"] for r in rows], dtype=np.float64)
    rng = np.random.default_rng(SEED_BOOT)
    boot = np.empty(N_BOOT)
    for start in range(0, N_BOOT, 500):
        b = min(500, N_BOOT - start)
        idx = rng.integers(0, n, size=(b, n))
        boot[start:start+b] = diffs[idx].mean(axis=1)
    lo, hi = np.percentile(boot, [2.5, 97.5])
    return {"n": n, "M": float(diffs.mean()),
            "ci": (float(lo), float(hi)),
            "near": 100.0 * sum(r["rn"] for r in rows) / (3.0 * n),
            "far": 100.0 * sum(r["rf"] for r in rows) / (3.0 * n)}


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


def rep_run_lens(seqs):
    out = []
    for seq in seqs:
        for d, l in block_runs(seq):
            if l >= 2:
                out.append(l)
    return np.array(out, dtype=np.int64)


# ---------------- N1 generator (prereg, fixed) ----------------
def gen_N1(rng, props, lengths):
    """y_1 = 0; y_i ~ Bernoulli(p_s) iid for i>=2. a fresh chord id whenever y_i=0."""
    seqs = []
    n = len(lengths)
    ps = rng.choice(props, size=n, replace=True)
    for s in range(n):
        L = int(lengths[s])
        y = rng.random(L) < ps[s]
        y[0] = False
        y[1] = False            # y_1 = 0 (seq[1] != seq[0]); step indexing starts at 2
        seq = np.concatenate(([0], np.cumsum(~y[1:]))).astype(np.int64)
        seqs.append(seq.tolist())
    return seqs, ps


# ---------------- N2 generator (prereg; only run if N1 does not land) ----------------
def gen_N2(rng, props, lengths):
    """repeat blocks of geometric length with mean 2.469; starts iid at a rate set so the
    marginal repeat rate matches p_s within each song."""
    q = 1.0 / N2_MEAN_REP_LEN            # geometric mean 2.469 counting the first repeat
    seqs = []
    n = len(lengths)
    ps = rng.choice(props, size=n, replace=True)
    for s in range(n):
        L = int(lengths[s])
        # p_start = p_s / mean_block_len  (marginal rate = p_start * mean_len)
        p_start = min(1.0, ps[s] / N2_MEAN_REP_LEN)
        y = np.zeros(L, dtype=bool)
        i = 2
        while i < L:
            if rng.random() < p_start:
                k = 1
                while k < 60 and rng.random() > q and i + k < L:
                    k += 1
                # k repeats at positions i..i+k-1
                for j in range(i, min(i + k, L)):
                    y[j] = True
                i += k + 1
            else:
                i += 1
        seq = np.concatenate(([0], np.cumsum(~y[1:]))).astype(np.int64)
        seqs.append(seq.tolist())
    return seqs, ps


# ---------------- reporting ----------------
def block_desc(seqs):
    lens = rep_run_lens(seqs)
    if lens.size == 0:
        return {"n": 0}
    return {"n": int(lens.size), "mean": float(lens.mean()),
            "p50": float(np.percentile(lens, 50)),
            "p95": float(np.percentile(lens, 95)),
            "max": int(lens.max())}


def main():
    path, md5, C = load_corpus()
    steps = sum(len(s) - 2 for s in C)
    reps = sum(1 for s in C for i in range(2, len(s)) if s[i] == s[i-1])
    gate_ok = (len(C) == GATE_SONGS and steps == GATE_STEPS and reps == GATE_REPEATS
               and md5 == GATE_MD5)
    lengths = np.array([len(s) for s in C], dtype=np.int64)
    props = np.array([sum(1 for i in range(2, len(s)) if s[i] == s[i-1]) /
                      max(1, len(s) - 2) for s in C], dtype=np.float64)
    C_stats = rate_stats(C)
    C_fw = fw_stats(C)
    C_desc = block_desc(C)

    out = []
    out.append("=" * 100)
    out.append("BLOCK 34 — propensity-only null (PREREG_block34.md, pushed before this file)"
               "  class 121")
    out.append("corpus %s  md5 %s" % (path, md5))
    out.append("script md5 %s" % hashlib.md5(open(__file__, "rb").read()).hexdigest())
    out.append("copy anchor: songs %d/%d  steps %d/%d  repeats %d/%d  md5 %s  %s"
               % (len(C), GATE_SONGS, steps, GATE_STEPS, reps, GATE_REPEATS,
                  "ok" if md5 == GATE_MD5 else "MISMATCH", "PASS" if gate_ok else "FAIL"))
    if not gate_ok:
        print("\n".join(out))
        raise SystemExit("gate fail: nothing else computed")

    out.append("")
    out.append("C (the thing being asked about): total %.3f%%  warm %.3f%% (n %d)  cold %.3f%%"
               % (C_stats["total_rate"], C_stats["warm_rate"], C_stats["warm_n"],
                  C_stats["cold_rate"]))
    out.append("C M' %+.3f  CI [%+.3f, %+.3f]  n %d  near %.3f  far %.3f"
               % (C_fw["M"], C_fw["ci"][0], C_fw["ci"][1], C_fw["n"],
                  C_fw["near"], C_fw["far"]))
    out.append("C with>=1 rep %d/%d (%.2f%%)   rep-block lengths mean %.3f p95 %.0f max %d"
               % (C_stats["with_rep"], len(C), 100.0 * C_stats["with_rep"] / len(C),
                  C_desc["mean"], C_desc["p95"], C_desc["max"]))
    out.append("propensity distribution: zeros %d  mean %.5f  max %.4f"
               % (int((props == 0).sum()), float(props.mean()), float(props.max())))

    draws = []
    for seed in SEEDS_N1:
        rng = np.random.default_rng(seed)
        seqs, ps = gen_N1(rng, props, lengths)
        st = rate_stats(seqs)
        fw = fw_stats(seqs)
        de = block_desc(seqs)
        draws.append({"seed": seed, "stats": st, "fw": fw, "desc": de,
                      "pmean": float(ps.mean())})
    warm_vals = np.array([d["stats"]["warm_rate"] for d in draws])
    m_vals = np.array([d["fw"]["M"] for d in draws])
    warm_mean = float(warm_vals.mean())
    m_mean = float(m_vals.mean())
    # pooled across draws exactly as rate_stats pools within a draw
    pool_steps = sum(d["stats"]["steps"] for d in draws)
    pool_reps = sum(d["stats"]["reps"] for d in draws)
    pool_warm_n = sum(d["stats"]["warm_n"] for d in draws)
    pool_warm_r = sum(d["stats"]["warm_rate"] * d["stats"]["warm_n"] / 100.0 for d in draws)
    pool_warm = 100.0 * pool_warm_r / pool_warm_n
    pool_withrep = sum(d["stats"]["with_rep"] for d in draws) / (5.0 * len(C))

    out.append("")
    out.append("N1 — propensity-only (5 draws, seeds %s)" % SEEDS_N1)
    out.append("  draw   p_mean   total     warm(n)      cold     with>=1rep   M'        n(fw) "
               " near    far    repblock mean/p95/max")
    for d in draws:
        st, fw, de = d["stats"], d["fw"], d["desc"]
        out.append("  %d  %.5f  %.3f%%  %.3f%% (%d)  %.3f%%  %.2f%%      %+.3f   %d     "
                   "%.3f  %.3f  %.2f/%.0f/%d"
                   % (d["seed"], d["pmean"], st["total_rate"], st["warm_rate"],
                      st["warm_n"], st["cold_rate"],
                      100.0 * st["with_rep"] / len(C), fw["M"], fw["n"],
                      fw["near"], fw["far"], de["mean"], de["p95"], de["max"]))
    out.append("")
    out.append("  warm: 5-draw mean %.3f%%  envelope [%.3f, %.3f]  |  pooled-across-draws "
               "%.3f%% (n %d)" % (warm_mean, warm_vals.min(), warm_vals.max(), pool_warm,
                                  pool_warm_n))
    out.append("  M':   5-draw mean %+.3f  envelope [%+.3f, %+.3f]  |  n per draw %s"
               % (m_mean, m_vals.min(), m_vals.max(),
                  [d["fw"]["n"] for d in draws]))
    out.append("  with>=1 rep: 5-draw mean %.2f%%   (C %.2f%%)"
               % (100.0 * pool_withrep, 100.0 * C_stats["with_rep"] / len(C)))

    # ---------------- P1 ----------------
    p1_pass = P1_BAND[0] <= warm_mean <= P1_BAND[1]
    p1_fail = warm_mean < P1_FAIL[0] or warm_mean > P1_FAIL[1]
    out.append("")
    out.append("P1 (warm in [%.2f, %.2f], fail outside [%.1f, %.1f]): mean %.3f%% -> %s"
               % (P1_BAND[0], P1_BAND[1], P1_FAIL[0], P1_FAIL[1], warm_mean,
                  "PASS" if p1_pass else ("FAIL" if p1_fail else "GRAY (between band and fail edge)")))

    # ---------------- P2 ----------------
    bias = not (P2_BAND[0] <= m_mean <= P2_BAND[1])
    covered = (m_vals.min() <= C_M <= m_vals.max())
    if bias:
        p2 = "NO VERDICT — N1 estimator itself biased (mean %+.3f outside [%.1f, %.1f])" % (
            m_mean, P2_BAND[0], P2_BAND[1])
    elif covered:
        p2 = "FAIL — corpus %+.3f lies inside N1 envelope [%+.3f, %+.3f]" % (
            C_M, m_vals.min(), m_vals.max())
    else:
        p2 = "PASS — N1 near/central, corpus %+.3f outside envelope [%+.3f, %+.3f]" % (
            C_M, m_vals.min(), m_vals.max())
    out.append("P2: N1 M' mean %+.3f, envelope [%+.3f, %+.3f], corpus %+.3f -> %s"
               % (m_mean, m_vals.min(), m_vals.max(), C_M, p2))

    # ---------------- P3 (descriptive) ----------------
    means = [d["desc"]["mean"] for d in draws]
    p95s = [d["desc"]["p95"] for d in draws]
    maxs = [d["desc"]["max"] for d in draws]
    out.append("P3 (descriptive): N1 rep-block mean %.2f, p95 range [%.0f, %.0f], max %d  |  "
               "C mean %.3f p95 %.0f max %d"
               % (float(np.mean(means)), min(p95s), max(p95s), max(maxs),
                  C_desc["mean"], C_desc["p95"], C_desc["max"]))

    # ---------------- N2 only if N1 does not land ----------------
    landed = p1_pass and (not bias) and (not covered)
    out.append("")
    if landed:
        out.append("N2: SKIPPED — N1 landed on both counts (P1 pass, P2 pass).")
    else:
        rng = np.random.default_rng(SEED_N2)
        n2_seq, _ = gen_N2(rng, props, lengths)
        n2_st = rate_stats(n2_seq)
        n2_fw = fw_stats(n2_seq)
        n2_de = block_desc(n2_seq)
        out.append("N2 — propensity + geometric blocks (seed %d, mean block %.3f): "
                   "total %.3f%%  warm %.3f%% (n %d)  with>=1rep %.2f%%  M' %+.3f  n %d  "
                   "repblock mean/p95/max %.2f/%.0f/%d  marginals p_mean %.5f"
                   % (SEED_N2, N2_MEAN_REP_LEN, n2_st["total_rate"], n2_st["warm_rate"],
                      n2_st["warm_n"], 100.0 * n2_st["with_rep"] / len(C), n2_fw["M"],
                      n2_fw["n"], n2_de["mean"], n2_de["p95"], n2_de["max"],
                      float(np.mean(_))))

    out.append("")
    out.append("VERDICT SENTENCES (fixed before the numbers above were seen):")
    out.append("  - If P1 passes: 'a repeat makes the next repeat more likely' is RETRACTED as a "
               "statement about the corpus; what survives is only that repeat-bearing songs have "
               "high internal rates.")
    out.append("  - If P1 fails: the warmth is not propensity-only and the sentence stands as "
               "state, with the block-shape arm as its qualifier.")
    out.append("  - P2 has a verdict only if the N1 estimator is unbiased on its own terms.")
    out.append("=" * 100)
    print("\n".join(out))
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "block34.out"), "w") as f:
        f.write("\n".join(out) + "\n")


if __name__ == "__main__":
    main()