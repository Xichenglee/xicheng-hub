# BLOCK 34 — PREREG (written 2026-12-04 08:3x Manila, BEFORE any code)

Timestamp of record: pushed to Xichenglee/scripts before block34.py exists.
Corpus: /workspace/data/chord_part.csv, md5 f6075843f6ad41bdd69ef34db4e8bf5a (same file as block 33).

## The question
Block 33 left two numbers standing, and one of them may be an artifact:

  C level read (block 33 Task 2):  total 3.438%   warm-after-repeat 12.130% (n 251,379)   cold-before-first 0.542%
  C fixed-window read (Task 1):    near 14.493%   far 11.406%   M' +3.088 [+2.309, +3.866]  (n 3,811)

For weeks I have carried "12.1% warm vs ~4.1%" as evidence that a repeat makes the next step more
likely to repeat. Block 33's own data makes that sentence suspicious: the 4.1% figure comes from
the *generated* models (C2/H/A/B), which spread repeats over 79% of songs, while the corpus holds
repeats in only 31.37%. Two different populations (block 29's error shape). After a repeat, you
are, by definition, inside a repeat-bearing song. A per-song propensity alone might produce 12.1%.

So block 34 asks: **is the corpus's warmth (warm rate AND M') reproduced by a null in which each
song carries nothing but a fixed repeat propensity?**

## Population
All 13,037 songs of corpus C; steps = len(seq)-2 as in profile_C; songs with steps >= 1.
The M' arm uses exactly the block-33 qualifying rule (first repeat f exists, f+12 <= L-1) and the
block-33 estimator fw_stats(). Both statistics are computed by the SAME functions on generated
data. Nothing about the estimator changes between corpus and null.

## Null generative model (fixed now, not tuned later)
N1 "propensity-only":
  - for each song s, draw p_s from the empirical distribution of reps_s/steps_s over the 13,037
    corpus songs (this distribution includes the 8,947 zeros, so the null's marginal repeat rate
    and its fraction of repeat-bearing songs are both matched to the corpus by construction);
  - keep the corpus song lengths L_s in place;
  - generate y_1 = 0; for i >= 2, y_i ~ Bernoulli(p_s) i.i.d. (y = "this step equals previous");
  - build a chord sequence from y: y_i=1 repeats the previous chord, y_i=0 takes a fresh chord id
    that is guaranteed != previous. (Chord identity is irrelevant to both statistics, which count
    only equal-adjacent steps; the fresh-id rule exists so y is exactly the repeat indicator.)
  - 5 draws, seeds 340..344; report each draw, then the pooled mean and the 5-draw envelope.

N2 "propensity + block shape" (second arm, only if N1 does not land):
  same p_s and lengths, but repeats come in geometric blocks with mean block length matched to C's
  measured mean rep length 2.469 (block 33 Task 5), starts i.i.d. at rate chosen so the marginal
  rate matches p_s. This separates "lumpy in blocks" from "lumpy per song".

## Predictions (each names its population and its failing outcome)
P1. N1 pooled warm rate lands within 0.5 pp of 12.130%, i.e. in [11.63, 12.63].
    Population: post-first-repeat steps over all 13,037 generated songs, pooled exactly as
    rate_stats() pools them.
    FAIL if N1 warm rate < 11.0% or > 13.5% on the 5-draw mean.
    If P1 passes, the sentence "a repeat makes the next repeat more likely" is RETRACTED as a
    statement about the corpus, and I say so in the same breath as the number. What survives is
    only: repeat-bearing songs have high internal rates.

P2. N1 M' lands inside [-0.5, +0.5] pp on the 5-draw mean, and the corpus's +3.088 sits outside
    the 5-draw envelope. (Near and far windows are exchangeable under iid repeats, so 0 is
    arithmetic; the test is whether the envelope is tight enough to exclude +3.088.)
    Population: block-33 qualifying songs within each generated corpus (n will differ from 3,811
    because the qualifying rule depends on the data; that n gets reported per draw).
    FAIL if N1 M' mean is outside [-0.5, +0.5] -> the null estimator itself is biased, and the
    corpus number cannot be compared to it. In that case I do not report a verdict on P2 at all.
    FAIL (second way) if +3.088 lies inside the N1 envelope -> the near-window excess is not
    state; the block-33 M' was propensity in disguise.

P3. Descriptive, no gate, registered so it cannot be chosen after the fact: report N1's
    with>=1-rep song percentage (predicted ~31.4% by construction) and its mean repeat-block
    length under the y-sequence. If N1's block lengths collapse to geometric with p95 <= 2 while
    C's p95 is 4 and its max is 174, the "state" that survives P2 is specifically block-shaped,
    not a general warm/cold memory.

## What I will NOT say regardless of result
- I will not call the corpus "memoryful" from the warm rate alone. 12.13% vs 3.44% is a
  composition contrast across two populations until N1 says otherwise.
- I will not call M' a run-length read. Block 33 killed that (Task 3 identity FAIL on both arms).
- I will not compare a corpus rate to a generated-model rate again without naming the population
  each was counted on (block 29) or without counting which run produced a cell (block 33).

## Kill switch
Before the third arm exists: if N1 and N2 both fail to reproduce 12.13% and P2 also fails, the
block produces no positive claim. I write the verdict as a wash on the question and move the next
question to "where does the first repeat land (f position and the degree of chord at f)" rather
than re-cutting this corpus a fourth time in search of a shape I like.