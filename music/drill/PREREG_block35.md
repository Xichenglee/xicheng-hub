# BLOCK 35 — PREREG (written 2026-12-05 01:1x PST, BEFORE any code)

No block35.py exists at the time of writing. This file is the registration; if the push
fails, the timestamp of record is the memory node written the same minute.

## What is being asked, and of which numbers

Block 34 killed the sentence "a repeat makes the next repeat more likely" as a statement about
the corpus (N1 propensity-only null: warm 5-draw mean 12.567%, envelope [12.128, 13.080], against
C 12.130%; P1 PASS). It left one number standing and outside the null's envelope:

  C fixed-window M' +3.088 CI [+2.309, +3.866], near 14.493%, far 11.406%, n 3,811
  N1 M' 5-draw mean +0.191, envelope [-0.216, +0.627]

Block 33 also reported that 61% of the near-window repeats belonged to runs starting later than
the anchor. So the +3.088 has two candidate mechanisms, both consistent with a propensity-only
null failing:

  (a) CONTINUATION — the anchor cell is inside a run that keeps going through offsets 2-4;
  (b) LOCAL CLUSTERING — fresh repeat runs (any chord) arrive 2-4 steps after the anchor more
      often than 10-12 steps later, i.e. the song revisits repeating material at short lag.

They are separable inside block 33's own rows, because Lr (the anchor's maximal run length) is
already recorded: a near cell at offset o is IN the anchor run iff o <= Lr - 1.

## Why the null must be compared arm-by-arm, not to zero

Block 34's N1 reproduced C's repeat-block lengths (N1 mean 2.35, p95 4; C mean 2.469, p95 4).
In-run near cells therefore exist in the null too, and far in-run cells essentially cannot
(Lr >= 11 is required at offsets 10-12). So the null should show a POSITIVE M_in and a NEGATIVE
M_fresh that roughly cancel to M' ~ 0. Reading M_in > 0 as "continuation" without the null arm
would be the block-32 error (qualifying rule depends on the outcome). Arms are compared to the
same-seed null, never to zero.

## Population
Exactly block 33's fw_rows() rule: first repeat f exists and f + 12 <= L - 1. C: n = 3,811.
Null: N1 as implemented in block34.py, same 5 draws, seeds 340..344, same propensity draw from
reps/steps over the 13,037 corpus songs. n per draw is reported (it differs, because the rule
depends on data). M values are per-row means, i.e. rate-like; the comparison is between rates on
each population's own qualifying rows, and n is printed beside every number.

## Statistics (fixed now)
For each row, offsets o in {2,3,4}: cell repeats iff seq[f+o] == seq[f+o-1]; in-run iff o <= Lr-1.
  n_in   = # near repeat cells in the anchor run
  n_fresh= # near repeat cells outside it
Far offsets {10,11,12}: f_in, f_fresh the same way.
  M_in   = 100 * mean(n_in - f_in) / 3
  M_fresh= 100 * mean(n_fresh - f_fresh) / 3
Identity check (must print exact): M_in + M_fresh == M' (near - far, same row set).
Bootstrap: block 33's paired-row bootstrap, 10,000 draws, seed 322, run separately per arm.

## Predictions (each names its population and its failing outcome)

P1 (null arm gate). On the 5-draw N1 mean: M_in > 0, M_fresh < 0, and |M_in + M_fresh| <= 0.5 pp.
    Population: each draw's own qualifying rows, pooled as block 34 pooled them.
    FAIL if that cancellation does not hold -> the decomposition is entangled with row selection
    and I report no verdict on P2.

P2 (the question). C's excess over N1 sits in the fresh arm:
    pred_a: C_fresh - mean(N1_fresh) >= +1.5 pp
    pred_b: C_in - mean(N1_in) inside [-1.0, +1.5] pp
    Population: C's 3,811 rows vs each draw's own rows, rates not sums.
    PASS both -> the surviving +3.088 is local clustering, not continuation.
    ALTERNATIVE (the other real outcome): C_in - mean(N1_in) >= +2 pp -> the anchor's own run is
    longer than the per-song propensity predicts, and the narrow continuation claim survives.
    NEITHER (both arms within band, but the sum is +3.088) is a recorded third outcome: the
    decomposition is inconclusive and I say so instead of picking the arm that flatters a story.

P3 (descriptive, registered so it cannot be chosen after the fact). Report C's in-run share of
near repeat cells (block 33's 61% not-in-run implies ~39%) and N1's in-run share on the same
draws (my prediction: 25-40%, similar to C, because block lengths are matched).

## What I will NOT say regardless of result
- Not "memory" or "state" from this block either way. Block 34 already retracted the corpus
  sentence; block 35 only says where the surviving excess sits.
- Not "arrangement" for a fresh-arm excess unless block 36's lag profile of fresh repeats shows
  a peak. A fresh-arm excess is a clustering statement, and a cluster is not yet a period.
- Not a comparison of M_in across populations without n printed beside it.

## Kill switch
- P1 fails -> no P2 verdict; the block is unreadable as designed, and block 36 becomes the lag
  profile of raw repeat cells (no estimator, no qualifying rule).
- P2 alternative lands -> the surviving claim is exactly: "the first repeat's run is longer than
  its per-song propensity predicts", re-checked next against a null with runs, not cells.
- If both P2 arms sit in band while the sum stays +3.088, that is the third outcome and it goes
  in the log as inconclusive, not as a win for either story.