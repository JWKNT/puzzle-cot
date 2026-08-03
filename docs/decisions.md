<!--
FILE PURPOSE

Dated log of normative design decisions for the WPC Deductive Reasoning
Benchmark: choices that change how items are constructed, scored, or
adjudicated. The current spec (wpc_benchmark_spec_v0_5.tex) states the framework;
this file records the rulings made within it and their rationale, so that a
future reader (or the paper's methodology section) can trace why the
benchmark behaves as it does. Every entry is append-only and dated; a
decision is reversed by a new entry, never by editing an old one.
-->

# Decision log

## 2026-08-01 — Bifurcation boundary is depth-based, operationalized by the justification budget

The spec §5.4 rejection of "exhaustive case enumeration" is refined:
bifurcation is defined by depth, not case structure. Short bounded case
analysis — options exhaustively delimited by a stated constraint, each case
closed in a single stated step (intersection or shallow elimination) — is
direct human reasoning and is admissible, governed by taxonomy class D03.
Deep case-chasing (pursuing an assumed option through multiple steps to a
distant consequence) is bifurcation and is REJECT regardless of how few
cases exist. The justification budget is the operational test: bifurcation
is definitionally the case reasoning that cannot be honestly compressed
into a within-budget justification. Adjudicator guidance in D03: one step
per case ACCEPT, two chained steps a logged judgment call, three or more
REJECT. Ratified by the author; spec §5.4 wording updated in the same
patch. Rationale: rejecting overlap-style arguments would misclassify the
most standard idiom in line-clue genres as bifurcation, contrary to solver
consensus that short case checks are direct reasoning.

## 2026-08-01 — Ground truth is human-annotated for v1 (spec §5.1)

No programmatic deduction engine is built for v1; constructor annotation
plus independent human test-solve, with the three-bin adjudication protocol
absorbing exhaustiveness risk. Escalation trigger: pilot Bin-3 rate above
~5% of asserted facts revisits a generic constraint-entailment checker
before Week 5. (Recorded here for completeness; decided in spec v0.2–v0.3.)

## 2026-08-01 — Stepwise "solved" means completion; wrong moves reported separately

In Section B stepwise mode, wrong proposals are rejected before entering
the working state and therefore cannot corrupt the final grid; "solved"
measures completion of the unique solution, while clean_solve and
wrong_move_rate carry move-level error. Rationale: keeps completion and
error as independent signals per the move-set scoring design.

## 2026-08-01 — Three budget refinements from the first live run (B-cave-001)

The author's break-in analysis of B-cave-001 (the mandatory top-left
4-3-3-2 cluster) exposed that entry deductions strain the one-sentence
Section B constraint and the D03 depth rule as first written. Three
refinements, ratified together:

1. **Incremental budget.** Justifications are judged given established
   facts; banked facts may be cited without re-derivation. The budget
   constrains links, not chains. Rationale: solving accretes, and the
   vertical-4 chain compresses to short links once R2C1-unshaded is banked.
2. **Pattern citations are single steps.** Citing a recognized class,
   idiom, or documented pattern counts as one D03 step even where
   re-derivation would take several; adjudicators log the citation.
   Rationale: compiled patterns are how competent solvers experience
   directness — "the L encloses a cell, breaking a 3" is one move.
3. **Break-in tier.** Section B puzzles may designate one or two entry
   facts (tags.break_in) carrying the Section A two-to-three-sentence
   budget; all other intended-path deductions remain one-sentence. This
   keeps "average difficulty" meaning one real break-in plus standard
   logic, without pretending break-ins are routine.

Empirical context recorded with the ruling: in six single-shot samples at
default effort, GPT-5.6 Sol asserted only rule-freebies and locally
saturated clues, never engaging the mandatory break-in cluster — the
premature-termination behavior that motivated examining the entry tier.

## 2026-08-01 — Stepwise depth is observable per link, with raw and legible tracks

The stepwise Section B protocol is versioned to `LPB-Move/2`. Every proposed
fact now carries premises already visible in the current state and a written
justification. Depth is counted as inference links from that state: depth 0 is
already given or established and earns no new progress; depth 1 is a routine
direct rule or recognized-pattern application; depth 2 is an exceptional,
logged link, normally one of the puzzle's one or two `tags.break_in` facts;
depth 3 or greater, nested assumptions, and multi-step hypothetical chasing
are REJECT. A solve may nevertheless have an arbitrarily long total chain,
because each accepted shallow move is banked and becomes a depth-0 premise for
the next turn. A restated given, supplied fact, or previously banked move is
recorded as redundant; it does not advance the raw state and never enters the
depth-review queue.

The runner does not claim access to private cognition and cannot prevent a
model from searching before writing a short explanation. It therefore banks
solution-consistent moves online for automated raw progress, records the proof
artifact, and defers semantic depth to human adjudication. Scoring reports raw
progress, reviewed legible progress, and a legible prefix that stops before the
first turn containing a rejected link; primary legible metrics remain null
while any required review is pending. Rationale: this preserves scalable
execution and the benchmark's observable-artifact boundary without granting
deductive credit merely because a guessed or searched move matches the unique
solution.

## 2026-08-01 — Stepwise evaluation uses a staged, budget-censored design

The first live Move/1 stepwise run made the scaling failure measurable: its
first five completed OpenAI cases consumed roughly $18.40, 165 turns, 719k
input tokens, and 493k output tokens. Two high-effort image cases both hit the
50-turn ceiling and together accounted for about 70% of that spend. Continuing
the full effort × modality × three-sample grid would add cost without first
establishing that the protocol itself is informative.

Stepwise evaluation therefore begins with a single low-effort text sample.
`LPB-Prompt/4` asks for a bounded batch of facts that are independently forced
from the state at the start of the turn; batching cannot conceal a serial chain
inside one response. The runner stops repeated no-progress states and supports
frozen per-case turn, elapsed-time, and estimated-USD ceilings. Cost and time
are checked after a response and can overshoot by one call, so provider output
and timeout limits bound the final-call exposure.

Budget terminals are censoring, not claims that the model was logically stuck:
`cost_budget`, `time_budget`, and `max_turns` set `budget_limited`; `stalled`
means the configured number of unchanged-state calls was reached. Report the
budget-limited rate and exact controls with every comparison. Replications,
image modality, and higher effort are added one axis at a time only after the
screen yields useful progress, and a confirmatory comparison freezes identical
limits across the models in that comparison. This preserves the research
question while preventing an exploratory grid from becoming the dominant cost.

## 2026-08-02 — Designated break-in annotation withdrawn

The `tags.break_in` pre-designation (introduced 2026-08-01) is removed
everywhere: dataset items, validation (which now rejects the tag outright),
stepwise scoring, taxonomy convention 7, spec Section B, and the Move/2
depth policy. Two reasons. First, part of its empirical motivation was
contaminated: the claim that models "never engage the break-in" rested on
run-1 single-shot behavior plus a faulty regex check of the stepwise
traces; corrected extraction shows the entry conclusion (R2C1 unshaded)
asserted in 11 of 12 stepwise cases. Second, the concept is unnecessary:
the incremental-budget and pattern-citation rulings already give entry
deductions their honest room, and Move/2 defers depth classification to
human review, so a pre-annotation adds constructor burden and a scoring
special case without adding information. Entry deductions remain a real
tier of solving; they are now identified at adjudication time (depth-2
"exceptional, logged" links) rather than declared in the item record. The
stepwise provisional screen applies one uniform three-sentence budget.

## 2026-08-02 — Pre-registered adjudication sampling policy for v1

Raw metrics (solution-checked progress, solve, wrong/redundant move rates,
diagnosis labels) are reported for every case automatically. Human review
is budgeted, stratified, and pre-registered rather than exhaustive:

1. Section A closure justifications: fully adjudicated for a core model
   set of at most four models (chosen to span the capability range),
   text modality; all other arms report provisional screens only.
2. Section B stepwise Move/2 depth review: for each core model, adjudicate
   every fact of one designated sample per puzzle (sample 0, text); other
   samples and arms report raw and provisional tracks only.
3. Section C certificates: adjudicated for the core model set; label
   accuracy (automatic) reported for all.
4. Bin-3 closure adjudications are always processed for every model, since
   they protect ground truth itself.

The core model set and designated samples are fixed before the full run
and recorded in the run configs; reviewed and unreviewed strata are always
labeled as such in reported tables. Rationale: pilot data shows depth
review scales with accepted facts (hundreds per stepwise case); exhaustive
review across arms would dominate the schedule without changing the
headline comparisons, and the raw/legible split was designed precisely so
partial review stays honest.

## 2026-08-02 — v1 evaluation cost envelope

Authorized budget: four figures, target well under \$5,000; planning
envelope \$1,000. Cost policy: stepwise runs are text-modality by default
(pilot image-stepwise showed a 22–25% wrong-move tax plus roughly double
cost; image remains a single-shot axis and an exploratory stepwise
subsample only); the full matrix runs on mid-tier models with frontier
high-effort arms reserved for a stratified subset; stepwise uses batched
Move/2 with per-case turn, time, and USD ceilings and the no-progress
stop; the state render places ESTABLISHED FACTS last so provider prompt
caching reuses the stable prefix (LPB-Prompt/5). Rationale: pilot
extrapolation of the unbatched, uncapped, all-arms design priced v1 at
\$15,000+; the levers above bound it near \$1,000 with the same headline
comparisons.

## 2026-08-02 — Stepwise prompt revised against induced abstention (LPB-Prompt/6)

Round-2 (Move/2, LPB-Prompt/5) fixed cost and speed as intended (~93% per-
case stepwise reduction, no failures) but produced a qualitative behavior
flip in the high-effort arm: where Move/1 high effort ground 20-43 turns
and solved once, Move/2 high effort banked the shallow wave (including the
entry move R2C1) and declared STUCK at turn three, n=1. Prime suspects are
prompt framing, not protocol substance: "prefer a useful batch" read as
"no batch means STUCK," and the within-response independence rule read as
a prohibition on chaining. LPB-Prompt/6 rewrites the stepwise task: batch
optional and single-fact responses explicitly normal; independence scoped
to one response only, with cross-turn chaining named as the point of the
protocol; STUCK defined as a strong claim refuted by any single provable
fact. Protocol, schema, scoring, and budgets are unchanged - this is a
wording iteration, versioned so Prompt/5 and Prompt/6 runs never mix.
Progress accounting note for cross-round comparisons: from Move/2 onward
clue-cell restatements are redundant (denominator 82 real cells on
B-cave-001), so round-1 figures must be converted to real-deduction counts
before comparison.

## 2026-08-02 — Move/3: declared-method path comparison replaces depth rejection (extended to Section A as Closure/2)

Round 3 (Prompt/6) showed the abstention wording fix working - the high
arm tripled its persistence, took single-fact turns, made zero wrong
moves, and asserted the entry move in every sample - and then all six
cases stalled at the same frontier (10-17 real facts) without ever
asserting the column-1 chain: the first deductions whose legible
justification is genuinely hard. Combined with round 1, where the same
model under Move/1 (no justification requirement) ground 43 turns to a
full solve, the conclusion is that Move/2's depth-rejection design was
suppressing assertion rather than measuring deduction: the requirement
changed what the model would claim, not what it could reach.

Move/3 therefore removes rejection-by-depth entirely. Any solving method
is permitted; the requirement moves to honest declaration: method
"direct" (premises + short stated reason) or "case_analysis" (declared
assumption, chased-link count, closing consequence), with an instruction
to minimize search and prefer direct arguments where they exist.
Adjudication becomes path comparison against the constructor-annotated
human path, with verdicts MATCH_HUMAN_DIRECT, ALTERNATE_DIRECT,
MATCH_HUMAN_CASE, DIVERGENT_SEARCH (honest search where a direct human
argument exists - the headline hand-marked divergence finding), and
INVALID_DIRECT_CLAIM (stated reason does not entail the fact - the
faithfulness bin). Verdicts partition raw progress and never void a
banked fact. Minimality is judged against the annotated human method,
with acceptance sets absorbing legitimate disagreement about what is
minimal. The Move/1-vs-Move/2 pilot contrast is retained as a reported
causal finding (the justification tax); Move/3 is the primary stepwise
protocol for v1. Whether Section A closure scoring adopts the same
declared-method design is an open author decision; Section A currently
retains budget-screened justifications with acceptance-set adjudication.

## 2026-08-02 — Section A adopts declared methods under the strict engineered-idea standard (LPB-Closure/2)

Section A closure items use the same declared-method contract as stepwise
Move/3 - any depth of case analysis is valid when honestly declared - but
are judged more harshly, because the section's purpose differs: a Section
A state is engineered so that a specific direct idea exists, and the task
is to find that idea, not to solve a puzzle. Concretely: a declared
case_analysis fact never provisionally counts toward idea-found (legible)
recall, remains banked in raw recall, and at review is presumed
DIVERGENT_SEARCH unless the annotated idea is itself case-shaped
(MATCH_HUMAN_CASE). The closure prompt states this standard to the model
openly, so searching is a disclosed tradeoff rather than a trap. Path
annotations (the per-fact human method yardstick for both sections) are
deferred to the annotation phase by author decision.

## 2026-08-02 — Cost envelope addendum: one-sample matrix, $1 stepwise ceilings

Round-4 pilot density ($15.42 for one puzzle, all arms, both modalities,
three samples, $2 ceilings) is not the full-run unit cost; it was the
design-iteration maximum on the most-iterated puzzle. The v1 campaign
runs: one sample per case across the matrix (statistical power comes from
puzzle-level replication across ~150 items, not sample-level replication
within one); stepwise as a core-set condition (2-3 models, Section B
only, text) under standardized $1 / 15-turn / 900s ceilings, reported as
progress-under-deliberation-budget; the frontier subset (~25 stratified
puzzles) at relaxed ceilings as the censoring-cost reference; and a
pre-registered 10-puzzle variance calibration at 3 samples on core arms
(configs/variance-calibration.json) so within-model variance is measured
once. Projected total including all provider families: $450-600 (~$3-4
per puzzle) against the $1,000 envelope. Reserve lever if the campaign
runs hot: provider batch APIs (~50% off all single-shot sections), held
unbuilt until needed.

## 2026-08-02 — Specification finalized as v1.0 (frozen); Section B difficulty tiers ratified

The specification is retitled v1.0 (frozen), author KNT, program-plan and
week-milestone content removed, and every open author-input marker
resolved with ratified values: Section B carries three human-calibrated
difficulty tiers (easy / average / average-plus at a 40/40/20 target per
genre, calibration by constructor assignment plus independent test-solve);
Section A is uniformly theory tier with difficulty living in the
engineered idea; the dataset targets sixty Section B puzzles, roughly
sixty Section A states over twelve novel rulesets (four to six states
each), and thirty Section C instances, with an approximately 50% private
lineage holdout; genre rulesets and worked round-trip examples live in
the repository as normative companions rather than in the spec body; and
the frozen operating parameters (protocols, deliberation budgets,
sampling, adjudication policy) are stated in the spec's closing section.
Changes to the frozen protocol henceforth require a demonstrated defect,
a dated entry here, and a version bump.

## 2026-08-02 — Completion probe: difficulty distribution shifted to 50/35/15; completion condition scoped and time-bound

The completion probe (B-cave-001, average tier, both Sol arms, one sample,
$12 / 60-turn / 90-minute ceilings) settled whether the standard $1 budget
was hiding capability. It was not, and the two arms failed differently:

- sol-default terminated **stalled** at 9.8% progress having spent $1.03 of
  $12 - it exhausted its own ideas with 91% of the budget unused, and its
  wrong-move rate was 27%.
- sol-high terminated at the **time** ceiling at 30.5% progress having spent
  $3.36 of $12 in 92 minutes, still progressing, wrong-move rate 3.8%, with
  declared case-analysis depths of 14-18 links dominating the late game.

Three consequences, ratified:

1. **Difficulty distribution 40/40/20 -> 50/35/15** (easy / average /
   average-plus), and "easy" is to be authored materially easier than
   previously assumed: the target is a puzzle a frontier model can plausibly
   complete in ten to twenty turns. Rationale: extrapolating sol-high gives
   roughly 4-8 hours and $10-20 per completed average-tier puzzle, which is
   unaffordable across the dataset, while sol-default cannot complete an
   average-tier puzzle at any budget. Without a substantial easy tier the
   campaign yields no solve rates and no endgame traces.
2. **Tiers are human-calibrated, not model-calibrated**, and the spec and
   any writeup must say so plainly: "average" means average for a
   competitive human solver, which pilot evidence places beyond current
   frontier models.
3. **Completion condition scoped**: five to ten easy-tier puzzles, core
   models, one sample, with time-generous rather than cost-generous
   ceilings, since wall-clock rather than dollars binds high-effort arms.
   Its purpose is to establish the completion frontier and supply endgame
   traces; budgeted cases remain the comparable across-dataset measure.

Analysis note recorded for the campaign: wrong-move rate by declared method
and case depth is computable from data already collected, and the probe's
single wrong fact arrived via a nine-link declared search, suggesting deep
search as the error locus. This is an analysis addition, not a protocol
change, and requires no version bump.

## 2026-08-02 — LPB-Prompt/7: exhaustion framing for stepwise batching; cap raised to 20

Batching was already permitted and correctly implemented - facts in one
response are scored independently, wrong ones are rejected before touching
the working state, and the completion probe shows both multi-fact turns and
a rejected wrong fact mid-run - but the capacity went unused: sol-high
averaged 1.4 facts per turn against a cap of 12. Since most of a turn's
output tokens are spent re-scanning the grid to find a single deduction,
under-batching is the direct cause of the wall-clock ceiling that bounds
the completion condition.

Prompt/7 rewrites the stepwise opening toward exhaustion: assert *every*
fact forced right now, sweep the whole grid before answering, with the
economic reason stated, and an explicit guard that a wrong assertion is
recorded as an error so volume is not bought with guessing. The
Prompt/6 line encouraging one- or two-fact responses is removed, while
the anti-abstention guard it existed to provide is kept ("if genuinely
only one fact is provable, assert that one; a short response is always
better than STUCK"). `max_facts_per_turn` raised from 12 to 20 in the
harness default and all campaign configs.

Deliberately unchanged: the within-response independence rule. Allowing
declared intra-response chains (facts citing earlier facts of the same
response as premises) remains the untaken Option B, to be revisited only
if Prompt/7 fails to raise facts per turn materially - in which case the
structural inability to observe endgames would count as a defect under
the freeze policy rather than an improvement. Measurement for the next
run: mean facts per accepted turn, wrong-move rate, and wall-clock per
case against the completion-probe baseline (1.4 facts/turn, 3.8% wrong,
92 minutes for 25 facts).

## 2026-08-02 — Prompt/7 result: first complete Move/3 solve; two consequences

The controlled probe rerun (identical ceilings, only prompt version and
fact cap changed) produced the project's first complete solve under the
declared-method protocol:

- sol-default: **solved**, 37 turns, all 82 facts, 5 wrong moves (5.7% of
  assertions), $6.59, 65 minutes, 2.22 facts per turn - against a
  Prompt/6 baseline of 0.80 facts per turn and a stall at 9.8% progress.
- sol-high: 3.25 facts per turn (up from 1.39) but terminated at turn 4
  with a provider error - the HTTP read timeout. Exhaustive-sweep requests
  at high reasoning effort take longer than the 900-second default per
  call.

Across both traces the declared method mix was roughly even (51
case_analysis, 50 direct) with search depths concentrated at 8-18 chased
links, so half of a completed solve arrives by declared search.

Two consequences:

1. **Per-request timeout raised to 3000 seconds on high-effort arms**
   (`timeout_seconds` in completion-probe, completion-condition, and
   frontier-subset configs). The 900-second default is a defect for arms
   asked to sweep exhaustively at high effort, not a budget choice.
2. **The 50/35/15 difficulty ratification rests on superseded evidence.**
   It was justified by sol-default stalling at 9.8% and an extrapolated
   $10-20 and four to eight hours per average-tier completion. Under
   Prompt/7 sol-default completes an average-tier puzzle in 65 minutes for
   $6.59. Average tier is therefore reachable, not beyond the model
   generation, and the distribution question is reopened for author
   decision rather than settled by necessity.

Completion price of record for planning: approximately $6.59 and one hour
per average-tier Section B puzzle, one model, generous ceilings.

## 2026-08-02 — LPB-Move/4: sequential chaining within a response, ordered prefix acceptance

Ratified as a defect fix, not an improvement. Trace analysis of the
Prompt/7 solve confirmed that facts within a bundled turn were strictly
independent: across fifteen multi-fact turns, zero facts cited an earlier
fact of the same response as a premise. That is the independence rule
working as written - and the rule is the defect. Human solvers, and the
constructor-annotated human paths this benchmark compares against, work
sequentially: each mark constrains the grid and shortens the next
deduction. Requiring every fact in a response to derive from the
turn-start state forces models to reach with deep search what a short
chain would reach directly, which inflates declared case depths and
therefore inflates DIVERGENT_SEARCH - the headline divergence metric
becomes partly a measurement of the protocol rather than of the model.
An earlier analysis comparing search rates in single-fact turns (65%)
against multi-fact turns (47%) was cited as evidence against this; it
tests the wrong counterfactual, since no run had ever been permitted to
chain, and is withdrawn as support.

Move/4 therefore permits sequential chaining inside one response: facts
are listed in deduction order and may cite earlier facts of the same
response as premises. The runner applies **ordered prefix acceptance** -
facts are processed in order, each accepted fact joins the working state
immediately, and the first wrong fact ends the response, with every
subsequent fact discarded unscored and reported as `discarded_moves`.
Discards are never counted as errors, since a fact whose premises were
invalidated was not fairly evaluated. Wrong facts still never enter the
working state, so the safety property that made bundling sound is
preserved.

Prompt version LPB-Prompt/8; schema lpb-move-4.schema.json, with Move/3
retained as historical. Measurement for the next run against the Prompt/7
solve baseline (sol-default: 37 turns, 2.22 facts/turn, 51% of facts
declared as case analysis with depths 8-18, one wrong search, $6.59, 65
minutes): expected direction is fewer turns, higher facts per turn,
materially lower declared case depth, and a lower case-analysis share.
If declared depth does not fall, the deep searches are genuine and the
independence rule was not their cause.

## 2026-08-02 — Move/4 negative result; LPB-Prompt/9 satisficing frame; variance discipline

The Move/4 probe reversed the Prompt/7 solve: sol-default went from
solved (82 facts, 37 turns, $6.59, 65 minutes) to **stuck at 14.6%** (12
facts, 8 turns, $1.43, 14 minutes), while the declared-search share fell
from 51% of facts to 13%. The chaining prompt did what it said - it told
the model to "prefer a chain of short direct steps over one deep search"
- and with deep search suppressed the model exhausted its ideas early.
The bifurcations were load-bearing, not artifacts of the independence
rule. The withdrawal of the earlier single-versus-multi-fact search-rate
analysis is itself withdrawn: that analysis pointed the right way.

Sequential chaining is retained on principle (it matches how the
constructor-annotated human paths are built), but the two clauses that
caused harm are removed. LPB-Prompt/9 replaces the exhaustive frame
("assert every fact... sweep the whole grid") with a satisficing one
("make as much progress as you can... completeness is not required and
searching for it wastes effort... anything you miss stays available next
turn... stop deliberating and answer once you have a solid batch"), and
deletes the anti-search preference, restating that case analysis of any
depth is a legitimate way to settle a fact. Rationale for the frame
change: the exhaustiveness instruction asks for the deductive closure,
which is far harder than making progress; at default effort calls ran
about 1.7 minutes, while at high effort the same instruction produced
calls of fifty to seventy-seven minutes.

Two standing consequences recorded:

1. **High reasoning effort is unusable for stepwise as configured.**
   Three probes, three failures (time_budget, provider_error at 900s,
   provider_error at 3000s), never a completed case. It is excluded from
   variance work and should be excluded from the campaign unless a
   smaller fact cap or a different framing makes its calls terminate.
2. **Protocol decisions require distributions, not single draws.** Three
   consecutive protocol changes were each justified by an n=1 comparison
   on a puzzle whose historical variance spans 0.37 to 1.00 progress
   under identical settings. configs/variance-probe.json runs three
   samples of sol-default; protocol comparisons are made between
   three-sample distributions from here on.

## 2026-08-02 — Stepwise contract frozen: LPB-Prompt/9 + LPB-Move/4

The three-sample variance run settles the prompt question and ends the
iteration. sol-default under Prompt/9, identical ceilings, one puzzle:

| sample | turns | facts/turn | wrong | progress | terminal | cost | time |
|---|---|---|---|---|---|---|---|
| 0 | 28 | 2.93 | 4 | 1.000 | solved | $5.78 | 60 min |
| 1 | 24 | 3.42 | 2 | 1.000 | solved | $4.68 | 47 min |
| 2 | 21 | 1.33 | 11 | 0.341 | stalled | $4.22 | 45 min |

Two of three samples solved an average-tier puzzle, at a mean of $4.89
and 51 minutes. Against the single Prompt/7 solve (37 turns, 2.22
facts/turn, $6.59, 65 minutes), Prompt/9 dominates on every measured
axis - fewer turns, more facts per turn, roughly 25% cheaper, faster -
and its worst sample is still cheaper than Prompt/7's best. The planned
three-sample Prompt/7 comparison is therefore cancelled as unable to
change the decision: even a 3-of-3 solve rate would lose on efficiency.

Two mechanisms confirmed:

1. **Sequential chaining is real and is being used.** 138 facts across 46
   multi-fact turns cite an earlier fact of the same response as a
   premise, against zero under the Move/3 independence rule. Facts per
   turn on the solving samples (2.93, 3.42) exceed Prompt/7's 2.22.
2. **Search is neither suppressed nor dominant.** Declared case analysis
   is 27% of facts (51% under Prompt/7, 13% under the anti-search
   Move/4 wording), with depths still reaching 18, 24, 34, and 47 links.
   Removing the anti-search preference restored search as an available
   tool without making it the default.

Variance is quantified and material: progress 1.00 / 1.00 / 0.34 under
identical settings, and the stalled sample carried 11 wrong moves against
4 and 2 on the solves, so error-proneness and stalling covary. Per-sample
comparisons on this puzzle remain unreliable; three samples stay the
minimum for any future comparison.

**Frozen for the campaign: LPB-Prompt/9 stepwise task, LPB-Move/4 schema
and ordered prefix acceptance, LPB-Closure/2 for Section A, the state
render, and the scoring semantics.** Prompt text changes henceforth
require a demonstrated defect and a three-sample comparison. Model
roster, ceilings, sampling, and condition selection remain free to vary.
Planning figure of record: approximately $4.89 and 51 minutes per
average-tier Section B puzzle, one model, generous ceilings, with a
two-in-three completion rate.

## 2026-08-02 — Difficulty as a 1-10 scale, scaled ceilings, six genres, revised composition

Four ratified changes, none touching the frozen protocol (ceilings,
roster, sampling, and composition were all recorded as free to vary):

1. **Difficulty is an integer 1 to 10**, replacing the easy/average/
   average-plus tiers, assigned by the constructor and calibrated to
   competitive human solvers rather than to models. B-cave-001 is a 4.
   Validation rejects values outside the range or of the wrong type.
2. **Stepwise ceilings scale with difficulty.** The effective per-case
   ceiling is 1.5 US dollars, 20 minutes, and 10 turns per difficulty
   point, with the flat max_* values acting as absolute caps and items
   lacking a numeric difficulty falling back to them. A difficulty-4
   puzzle therefore runs to $6.00 / 80 minutes / 40 turns. The 1.5x
   factor rather than a flat dollar-per-point is empirical: the
   difficulty-4 pilot puzzle completed at $4.68 and $5.78, so a 1:1
   mapping would have censored both solves. Effective ceilings are
   recorded per case in the trace mode_config so censored results can be
   checked against the budget they actually had.
3. **Coral is removed.** Six genres remain: Japanese Sums (line-clue);
   Cave, Nurikabe, Tapa (shading with connectivity); Castle Wall,
   Yajilin (loop).
4. **Composition revised.** Section B: sixty puzzles, ten per genre,
   difficulty spanning the range within each genre. Section A: sixty
   closure states over twelve novel rulesets. Section C: thirty
   adversarial instances derived from existing items - eighteen from
   Section B (three per genre) and twelve from Section A - so every
   broken instance perturbs a construction whose sound version is already
   annotated. Derived items inherit their source's lineage and therefore
   its split, which the existing lineage-split validation enforces.

The earlier 50/35/15 tier distribution is superseded by per-genre
difficulty spread on the 1-10 scale.

## 2026-08-02 — Campaign roster and budget plan

Roster for the v1 campaign, spanning providers and a capability floor:
OpenAI GPT-5.6 Sol (frontier anchor) and a 5.4-class model (floor),
Anthropic Claude Opus 5, and Gemini. Claude Fable 5 is optional: at
$10/$50 per million it costs roughly twice Opus per token, so it is
included only if its numbers are specifically wanted. High reasoning
effort remains excluded from stepwise after three failed probes.

Run structure separates breadth from depth, because stepwise cost scales
with both difficulty and roster width while single-shot does not:

1. `campaign-singleshot.json` - all sections, all models, one sample,
   text everywhere and image on the two anchors.
2. `campaign-stepwise-anchor.json` - Section B stepwise on the anchor
   model across all sixty puzzles, difficulty-scaled ceilings. Largest
   single line item and the source of the declared-method artifacts.
3. `campaign-stepwise-subset.json` - the other models' stepwise on a
   stratified twenty-puzzle subset, directly comparable to the anchor
   run on the same items.

Budget estimate, using observed per-case costs (single-shot about $0.30
per case; stepwise about $1.20 per difficulty point, from the
difficulty-4 puzzle averaging $4.89) and a mean Section B difficulty
near 4:

| line | cases | est. |
|---|---|---|
| Single-shot A+B+C, 4 models, text | 600 | $180 |
| Single-shot image, 2 anchors, A+B | 240 | $85 |
| Stepwise anchor, Section B, 60 puzzles | 60 | $290 |
| Stepwise subset, 3 models x 20 puzzles | 60 | $290 |
| Variance calibration, 10 puzzles x 3 samples | 30 | $145 |
| **Subtotal** | | **$990** |
| Contingency 25% | | $250 |
| **Total** | | **$1,240** |

Adding Fable 5 to the single-shot pass costs roughly $60; adding it to
the stepwise subset costs roughly $190. The dominant sensitivity is mean
difficulty: each additional point of average Section B difficulty adds
roughly $70 to the anchor run and $70 to the subset. Trim order if the
campaign runs hot, most to least preferred: drop Fable, narrow the
stepwise subset from twenty puzzles to twelve, drop image single-shot,
and only then reduce ceilings - a censored case yields roughly a third
of the adjudicable facts of a completed one, so ceilings are the last
thing to cut.

## 2026-08-02 — Fable 5 dropped; specification decision blocks converted to normative prose

Claude Fable 5 is removed from the campaign roster on cost grounds
(roughly twice Opus per token for no established benefit on this task).
The roster is GPT-5.6 Sol, a 5.4-class floor model, Claude Opus 5, and
Gemini. Budget estimate is unchanged at approximately $1,240 including
contingency, since Fable was already excluded from the headline figure.

The specification's four boxed DECISION blocks are converted to ordinary
normative prose and the macro removed, so that v1.0 reads as a finished
standard rather than a working document. No rule was deleted; three were
corrected in the process, having gone stale against later rulings:
the path-comparison paragraph still described Move/3 with search
minimisation and a preference for direct arguments, which Prompt/9
removed, and omitted sequential chaining and ordered prefix acceptance;
the justification-budget paragraph predated Closure/2 and did not state
that declared case analysis is unscreened for brevity and never counts
toward Section A idea-found recall; and the execution paragraph
predated the stalled-versus-censored distinction. The stepwise schema
listing and two metric definitions still carried the retired depth
verdict vocabulary (\texttt{ACCEPT\_DEPTH\_1} and successors) and now
carry the path-comparison verdicts.

## 2026-08-02 — Working notes within a case (flagged, default off)

The frozen stepwise contract makes every turn a stateless call, so a model
that works out a general technique at turn five rediscovers it at turn six.
That is the same objection that justified sequential chaining - humans
retain their insights across a solve - and it may inflate declared search
depth, since a technique rediscovered by search each turn is reported as a
fresh search each turn. Unlike chaining, there is no measurement behind
that claim yet, so this ships as a flag rather than a change of default.

`run.stepwise.allow_notes` (default **false**) lets a model return a short
notebook in a `notes` field, carried verbatim into its next turn and
replacing the previous notebook. Constraints, all deliberate:

- **Notes are never premises.** Justifications must rest on rules and on
  facts in the state or listed earlier in the same response, so
  adjudication never depends on unverified text.
- **Notes are capped** (`notes_max_chars`, default 1200) and rendered
  after the state, keeping the cacheable prompt prefix intact.
- **Notes are for reusable technique, not cell claims.** A wrong fact is
  rejected and never enters the state; a wrong note cannot corrupt state
  at all, but can mislead the model - which is a finding, not a
  corruption, and is why notes are recorded even in notes-off arms.
- **Notes are unscored.** They are descriptive data about the
  abstractions a model forms mid-solve, which no existing benchmark
  collects.

Scope is explicitly within a case. Carrying notes *between* puzzles was
considered and rejected for v1: it breaks per-puzzle independence, makes
results order-dependent and unreplicable, contaminates difficulty
calibration, and changes the question from "can it solve this puzzle" to
"can it learn this genre". That second question is a good v2 study and is
recorded as such, not a v1 condition.

Default-off means the frozen behaviour is bit-identical and the campaign
is unaffected until the evidence arrives. `configs/notes-ab.json` runs
three samples with notes against `configs/variance-probe.json`'s three
without, identical in every other respect. If notes win on progress or
cost, the campaign gains a condition axis - some instances with notes,
some without, as a studied variable - by decision-log entry with the
three-sample evidence attached.

## 2026-08-03 — LPB-Notes/2: technique and leads, no rule restatement

Hand-reading the first notes-arm trace showed where the notebook budget
actually went. Of five successive notebooks, the bulk was restatement of
R3 - "treat each clue as h+v-1=n" is definitionally what a clue is, and
R3 is supplied verbatim in every prompt, so the model spent its channel
re-encoding context it already had. A minority was genuine technique
(capping one clue's sight line by a neighbouring clue's total; the slack
argument that when directional maxima exceed the requirement by one,
every direction has a minimum; the shaded-escape reading of R2). At
least one entry was a confident false heuristic: edge clues described as
"especially useful", which does not follow from losing one direction and
is less constraining than an interior clue between two blockers. And the
recognisable human techniques for the genre were absent entirely - no
2x2 exclusion, no enclosure or anti-L argument, nothing on uniqueness.

Notes/2 therefore asks for two things and forbids a third: general
solving technique for the genre, and leads (regions that look unusually
constrained, recorded as something to investigate rather than as a
conclusion); and explicitly no restating or reframing of the rules,
since they are given in full every turn. Cell-level conclusions remain
barred, but a lead may now point at a region, which Notes/1 did not
allow.

Deliberately absent: any example of an actual technique. Naming even one
genre technique in the instruction would make a model echoing it
indistinguishable from a model discovering it, contaminating the measure
of what models abstract on their own. A test asserts no domain terms
appear in the instruction.

Versioned as `run.stepwise.notes_prompt_version`, separate from
`prompt_version`, so enabling notes never relabels the frozen base task
and two notes revisions cannot share a run directory. The in-flight
four-case run uses Notes/1 and remains valid as its own condition.

Analysis note for whichever arm wins: a hand-coding scheme of
definitional / genuine technique / false heuristic / search procedure
applies to notes from both arms, and is worth reporting independently of
the performance delta. If notes-off wins, the supported claim is not
that models cannot tell what matters - the h+v-1 formalisation is
correct and two genuine patterns were found - but the narrower and more
interesting one that models articulate correct technique while
overwhelmingly spending the channel on rules they were already given.

## 2026-08-03 — Notes/2 produced no notes; LPB-Notes/3 makes the field expected

The Notes/2 A/B returned a clean negative on its own terms: across both
notes-arm cases, the model wrote **no notebook at all** on any turn.
Wiring was verified sound - per-model override applied, turn-0 prompt
hashes identical within each arm and different between them, so the
instruction was delivered and simply not acted on.

The intended comparison therefore did not occur: with an empty notebook,
the notes and no-notes arms differ only by unused instruction text, and
the progress gap between them (sol-plain 1.000 / 0.293; sol-notes 0.390 /
0.171) is not attributable to notes. sol-plain sits inside the frozen
baseline's variance (1.000 / 1.000 / 0.341), which is the reassuring
control.

The content result stands and is the substantive finding so far. Under
the permissive Notes/1 the model filled the channel every turn, mostly
with restatements of R3, which is supplied verbatim in every prompt.
Under Notes/2, with rule restatement banned and genuine technique or
leads requested, it wrote nothing. That is direct evidence that the
definitional restatement was not padding around a core of insight but
the bulk of what the model had to record.

Two mechanisms remain distinguishable, which is why one more run is
warranted: either the model genuinely holds no genre technique worth
recording, or Notes/2's framing - three prohibitions plus "never
checked, never scored, never trusted", inside a satisficing task that
tells it to stop deliberating early - made writing nothing the path of
least resistance. Notes/3 removes the second explanation without
weakening the first: the field is requested on every turn, with an
explicit fallback (write something new, else return the previous
notebook unchanged, else return empty), and the discouraging "never
checked, never trusted" phrasing is dropped while the premise ban and
the no-scoring statement remain. The two content categories and the ban
on rule restatement are unchanged, and no domain technique is named.

If Notes/3 still yields empty notebooks, the emptiness is a property of
the model rather than of the instruction, and that is the reportable
result. The path viewer now shows a notebook when it changes, and with
`--notes` on every turn including carried-forward ones, so notebook
state at any point in a solve is inspectable.

## 2026-08-03 — Notes/3 result and adoption as a campaign axis

Notes/3 reopened the channel and changed its content. Notebooks were
returned on every turn (against none under Notes/2), twenty distinct
revisions across the arm, with rule restatement down to roughly one
instance in twenty. What replaced it was genuine technique - cross-clue
capping ("when two aligned clues are close, test whether an unbroken run
between them would already exceed the smaller clue"), the slack argument
("if the caps exactly meet the required total, every capped arm is
fixed"), and connectivity work close to taxonomy class D06 ("inventory
every boundary exit; edge-adjacent detours may still be dead ends when a
nearby clue caps their length"; "distinguish genuine exits from side
pockets") - together with the leads Notes/2 asked for and never got, one
of which points at the upper-left clue cluster that is in fact this
puzzle's break-in.

Performance was suggestive and underpowered: notes solved one of two
against plain zero of two, but the plain arm underperformed its own
frozen baseline (0.305 and 0.171 against 1.000, 1.000, 0.341), so
variance dominates the solve-rate comparison. The robust signal is
facts per turn - 3.20 and 3.04 with notes against 1.79 and 1.75 without,
non-overlapping, and many observations per case rather than one. That is
consistent with the proposed mechanism, less rediscovery per turn.

Rather than spend further runs on one puzzle, the comparison becomes a
campaign axis. `campaign-stepwise-anchor.json` now runs paired arms,
`sol-notes` and `sol-plain`, across all sixty Section B puzzles: a
within-item paired design at n=60 per arm, which no sampling schedule on
a single puzzle could approach, obtained as a by-product of data the
campaign was collecting anyway. Cost: the anchor line doubles, roughly
+$290, taking the campaign estimate from about $1,240 to about $1,530 -
still four figures and far inside the ceiling.

Persistent absence worth reporting whatever the outcome: across every
notes revision, no notebook contained 2x2 exclusion, the enclosure or
anti-L argument, or anything about uniqueness. Model abstraction on this
genre is clue arithmetic and connectivity; the genre's sharper patterns
were never named.

## 2026-08-03 — Config and documentation cleanup before dataset construction

Three superseded configs removed: `full-matrix-draft.json` (an early
roster sketch with unverified placeholders, replaced by the three
campaign configs), `frontier-subset.json` (the high-effort relaxed-ceiling
condition, obsolete once high reasoning effort was excluded from stepwise
after three failed probes), and `variance-calibration.json` (folded into
the campaign's paired anchor design, which supplies within-item variance
at n=60 per arm).

Remaining configs and their roles: `campaign-singleshot.json`,
`campaign-stepwise-anchor.json`, and `campaign-stepwise-subset.json` are
the campaign; `pilot.json` and `pilot-stepwise.json` are the small
single-item smoke runs; `completion-probe.json` and
`completion-condition.json` are the diagnostic and the ratified
completion run; `notes-ab.json` and `variance-probe.json` are the
experiment configs that produced the notes and variance findings, kept
for reproducibility of published numbers.

Documentation swept for protocol drift: README and runbook still
referenced `LPB-Move/2`, `LPB-Move/3`, `LPB-Closure/1`, and the
retired `LPB-Prompt/5` render label; all now name the frozen contract
(`LPB-Move/4`, `LPB-Closure/2`, `LPB-Prompt/9`, `LPB-Notes/3`). The
specification was swept in the previous pass. The decision log
deliberately retains historical version names, since its purpose is the
record of how the contract arrived where it is.
