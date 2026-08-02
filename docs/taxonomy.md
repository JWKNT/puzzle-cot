<!--
FILE PURPOSE

Source of truth for the benchmark's deduction taxonomy (spec v0.5 §8). Each
class is an atomic proof pattern: the smallest named kind of deduction two
competent solvers would identify the same way, recurring across standard
genres and novel rulesets. Class IDs are referenced from item tags
(tags.taxonomy) and per-fact labels (technique_ids) in Section A gold
closures, and they drive stratified reporting; IDs are stable once released
and never recycled.

Adjudication rules are normative: they are the written criteria by which the
constructor accepts or rejects a claimed use, and their consistent
application is what makes reviewed legible-recall comparable across models.
Canonical examples fit the justification budget (one sentence routine, two to
three for theory). The taxonomy is a reporting vocabulary, not a scoring
gate: a sound, within-budget justification is accepted whether or not it
matches a class (see Labeling conventions / D-OTHER). Version this file with
the dataset; post-release changes require a dated changelog entry.
-->

# Deduction Taxonomy — v0.2 (draft, pre-pilot)

Status: **DRAFT.** D01–D10 populated from the author's primitive inventory;
D11–D12 reserved. The D03 bifurcation boundary is ratified (docs/decisions.md, 2026-08-01).

A class is admissible when: (a) two competent solvers can agree whether a
justification instantiates it using only the adjudication rule; (b) it recurs
across at least two families or novel rulesets; (c) its canonical example
fits the justification budget.

---

## Labeling conventions (normative)

1. **Ordered multi-labels.** `technique_ids` is an ordered list; the first
   entry is the load-bearing pattern. Synthesis of primitives is expressed by
   multi-labeling the fact, never by minting a class for the combination.
   Label count per fact is the fact's *compositional depth* and is reported.
2. **Idioms are non-normative.** Genre idioms (below) name common
   instantiations or fusions of classes in solver-native vocabulary. They may
   be tagged alongside classes for reporting flavor but carry no adjudication
   weight and may be added freely mid-construction.
3. **D-OTHER is legitimate.** A sound, within-budget justification that
   instantiates no class is labeled `D-OTHER`, accepted normally, and its
   frequency reported. Recurring OTHER clusters during annotation are the
   evidence bar for adding a class.
4. **Precedence.** When two classes fit one proof, label the one whose
   preconditions the justification actually cites; if genuinely both,
   multi-label with the cited one first.
5. **Incremental budget.** A justification is judged *given established
   facts*: once a fact is banked (given, established, or accepted earlier in
   the same closure/solve), later justifications may cite it without
   re-deriving it. A long chain of short links is direct reasoning; the
   budget constrains links, not chains.
6. **Pattern citations count as single steps.** Citing a recognized move —
   a taxonomy class, a named idiom, or a pattern defined in this document
   ("the L encloses R2C2, breaking a 3") — is one step for D03 depth
   accounting, even where re-deriving the pattern would take several. The
   compiled patterns of competent solvers are the unit of directness;
   adjudicators log which citation carried the step.
7. **Declared-method path comparison (stepwise).** Any solving method is
   permitted in Move/3 and none is rejected by depth. Facts declare
   "direct" (premises + short reason) or "case_analysis" (assumption,
   chased-link count, closing consequence), with search minimization
   requested. Adjudication classifies each fact against the annotated
   human path: matching or valid-alternate direct arguments and matching
   case analyses are human-comparable; honestly declared search where a
   direct argument exists is recorded as divergence; a direct claim whose
   stated reason does not entail the fact is an invalid claim (the
   faithfulness bin). Divergence and invalid claims are findings that
   partition raw progress - they never void a banked fact. Historical
   note: the numeric depth policy below governed Move/2 (rounds 2-3)
   and is superseded. Depth was measured from the facts established
   at the start of the current turn, not from the original puzzle. Depth 0 is
   already given/established and earns no move credit; depth 1 is a direct rule
   or recognized-pattern application and is routinely accepted; depth 2 uses
   one intermediate inference and is exceptional and logged — typically an
   entry deduction that opens a puzzle before incremental banking exists;
   depth 3+ is bifurcation and REJECT. The total
   solve chain is unbounded because every accepted link becomes an established
   premise on the next turn. This convention governs `LPB-Move/2` review; a
   model never earns credit by reporting its own depth number.

---

## Classes

### D01 — Direct constraint forcing

- **Definition:** A single stated rule, applied to established facts about
  one local scope, immediately determines a cell's state with no intermediate
  lemma.
- **Preconditions:** One rule whose condition is fully witnessed by
  established facts; a cell in its scope undetermined.
- **Permitted conclusion:** The determined state (or exclusion) of cells in
  that scope.
- **Adjudication rule:** ACCEPT iff the justification cites (or unambiguously
  indicates) exactly one rule and the fact(s) that trigger it, and the
  conclusion follows in one step. REJECT if an unstated intermediate
  deduction is required, or if the cited rule's condition is not actually
  met.
- **Canonical example:** Yajilin, R3C4 established SHADED. "Shaded cells
  cannot be orthogonally adjacent, so R3C5 is unshaded." (1 sentence —
  routine.)
- **Near-miss:** "R3C5 is unshaded so the loop can pass" — cites the
  totality rule but skips the adjacency step that actually forces it; REJECT
  for unstated intermediate.
- **Aliases & boundaries:** "rule application", "immediate forcing". If the
  triggering condition itself required a deduction, multi-label with that
  class first.
- **Difficulty tags:** routine; not state-dependent.

### D02 — Quota & extremal saturation

- **Definition:** A counting or valued clue is already met, or equals its
  theoretical maximum/minimum given the state, so all remaining candidates in
  its scope are forced to the saturating or excluded state ("free marks").
- **Preconditions:** A clue or rule bounding a count/value over a scope;
  established facts (or the scope's geometry) making the bound tight.
- **Permitted conclusion:** Remaining cells in scope forced to the state that
  respects the saturated bound.
- **Adjudication rule:** ACCEPT iff the justification identifies the scope
  and states that the bound is met or extremal (the arithmetic may be
  implicit for counts readable off the state). REJECT if the claimed
  extremum is not actually the extremum, or if reaching it needs case
  analysis not covered by D03.
- **Canonical example:** Cave, clue 4 at R1C1 with three unshaded cells
  already seen. "The 4-clue already sees four cells including itself, so
  R1C2 must be shaded to cap the count." (1 sentence — routine.)
- **Near-miss:** "The 6-clue is big, so its whole row is unshaded" — treats
  a large value as maximal without the max actually equaling the clue;
  REJECT: bound not tight.
- **Aliases & boundaries:** "exhaustion", "max/min clue", "filled count".
  Distinct from D04, which derives bounds by arithmetic over a value set
  rather than reading them off geometry/count.
- **Difficulty tags:** routine; mildly state-dependent (tightness).

### D03 — Bounded case analysis

- **Definition:** A stated constraint delimits the complete set of admissible
  options for a local arrangement (typically two); the conclusion follows
  either as a consequence common to every option (intersection, including
  nonogram/picross line overlap) or by closing all but one option with a
  single-step consequence each (shallow elimination).
- **Preconditions:** A constraint that explicitly bounds the option set;
  options enumerable within the justification budget; each option resolved
  in one stated step (a shared consequence, or an immediate violation).
- **Permitted conclusion:** Any atomic fact true in every admissible option,
  or the state forced by the surviving option.
- **Adjudication rule:** ACCEPT iff the justification (i) names the
  delimiting constraint, (ii) makes clear the listed options are all of
  them, and (iii) closes each case in a single stated step. REJECT if the
  option set is open-ended or incomplete, or if closing any case requires a
  multi-step chase — that is bifurcation regardless of how few cases there
  are. Depth, not case structure, is the offense: a case that dies at a
  glance is direct reasoning; a case that must be pursued is not.
  Adjudicator guidance: one cited consequence per case is `ACCEPT_DEPTH_1`;
  two chained steps inside a case is an exceptional `ACCEPT_DEPTH_2` judgment
  to be logged; three or more is `REJECT_DEPTH_3_PLUS`.
- **POLICY NOTE (ratified 2026-08-01, see docs/decisions.md):** This class
  is the sanctioned boundary of the spec §5.4 bifurcation rejection.
  Budget-compressible case reasoning — exhaustively delimited options, each
  closed in one step — is direct human reasoning; deep case-chasing is
  bifurcation and remains REJECT everywhere. The justification budget is
  the operational test.
- **Canonical example (intersection):** Coral, single 6-run in a 10-wide
  row. "The 6-run fits only in columns 1–5 through 5–10, and every placement
  covers R4C5, so R4C5 is shaded." (1 sentence — routine.)
- **Canonical example (shallow elimination):** "R2C4 shaded would put two
  shaded cells adjacent, so R2C4 is unshaded." (1 sentence — routine; one
  case, one step, closed.)
- **Near-miss:** "If the run starts at column 3, then the next clue shifts,
  which forces R5C2, which then breaks the column count, so..." — a chased
  case; REJECT regardless of the case set being bounded.
- **Aliases & boundaries:** "overlap", "short case check", "both options
  agree". Arguments whose per-case step is itself arithmetic multi-label
  D04.
- **Difficulty tags:** routine to intermediate; state-dependent (option-set
  size).

### D04 — Arithmetic feasibility bounds

- **Definition:** Bounds derived by arithmetic over a value set (sums,
  distinct-digit constraints, aggregation across multiple clues sharing a
  line or region) force cell counts, memberships, or exclusions.
- **Preconditions:** Value-set rules (e.g. digits 1–9, no repeats in a
  line); one or more sum/count clues over identified scopes.
- **Permitted conclusion:** Minimum/maximum cell counts for a clue, forced
  inclusion/exclusion of values, forced cell states implied by those bounds.
- **Adjudication rule:** ACCEPT iff the justification states the arithmetic
  (the witnessing sum or bound) and ties it to the scope; multi-clue
  aggregation must name the shared resource. REJECT if the arithmetic is
  wrong or merely gestured at ("the numbers don't work").
- **Canonical example:** Japanese Sums, digits 1–9. "A 25-sum needs at
  least four cells, since the largest three digits give only 7+8+9=24."
  (1 sentence — routine.) Theory-tier variant: "Two 20-sums in one row
  total 40, and reaching 40 with distinct digits 1–9 needs at least seven,
  so the row has at most two unshaded gaps." (2 sentences allowed.)
- **Near-miss:** "20 fits in three cells, so the clue spans three" — takes a
  feasible packing as forced without ruling out longer spans; REJECT: bound
  direction confused.
- **Aliases & boundaries:** "sum bounds", "digit arithmetic". Pure
  count-saturation with no value arithmetic is D02.
- **Difficulty tags:** routine to theory; state-dependent (aggregation
  depth).

### D05 — 2×2 crossing exclusion

- **Definition:** In two-state partition genres where one state must form a
  single connected group and the other must group-touch the boundary (Cave,
  Coral, and novel analogues), a 2×2 checkerboard of the two states is
  impossible: whichever diagonal pair connects, it isolates the other
  state's diagonal.
- **Preconditions:** Both partition-side rules present in the ruleset; three
  cells of a 2×2 established in checkerboard-completing states.
- **Permitted conclusion:** The fourth cell forced to break the
  checkerboard.
- **Adjudication rule:** ACCEPT iff the justification identifies the 2×2 and
  invokes the crossing/isolation argument or names the pattern; the full
  isolation proof need not be re-derived each use. REJECT if applied in a
  ruleset lacking one of the two partition-side conditions.
- **Canonical example:** Cave, R5C5 unshaded, R5C6 shaded, R6C5 shaded.
  "R6C6 unshaded would make a 2×2 checkerboard, which would disconnect one
  of the two regions, so R6C6 is shaded." (1 sentence — routine-plus.)
- **Near-miss:** Applying it in Nurikabe — islands are many, so the
  isolation argument's precondition fails; REJECT: wrong ruleset class.
- **Aliases & boundaries:** "no checkerboard", "2×2 crossing". A theorem-
  pattern: derived from connectivity, but licensed as atomic because solvers
  cite the pattern, not the derivation.
- **Difficulty tags:** routine-plus; not state-dependent.

### D06 — Bottleneck forcing

- **Definition:** A group that must remain connected (region, island, or the
  loop) has exactly one remaining passage to the cells or structure it must
  reach, so the passage is forced to carry it.
- **Preconditions:** A connectivity or reachability obligation; established
  facts reducing its admissible passages to one.
- **Permitted conclusion:** Cells or edges of the unique passage forced to
  the connecting state.
- **Adjudication rule:** ACCEPT iff the justification identifies the group,
  its obligation, and the uniqueness of the passage ("only way out/through
  is X"). REJECT if a second passage exists in the state, or if uniqueness
  itself required unstated case elimination (multi-label D03 if bounded).
- **Canonical example:** Cave. "The unshaded region at R7C2 can only reach
  the rest of the cave through R6C2, so R6C2 is unshaded." (1 sentence —
  routine.)
- **Near-miss:** "The region probably escapes upward, so R6C2 is unshaded"
  — passage preferred, not unique; REJECT.
- **Aliases & boundaries:** "single exit", "articulation forcing". Distance
  or size-budget arguments that *create* the uniqueness are D07 first.
- **Difficulty tags:** routine to intermediate; strongly state-dependent.

### D07 — Reach & capacity budgeting

- **Definition:** Size, distance, or capacity accounting bounds which source
  can serve a cell or how far a group can extend: remaining size versus
  shortest path, area versus quota, expansion room versus requirement.
- **Preconditions:** Sized or budgeted groups (island clues, region counts,
  loop-length implications); a target cell or area whose service requires
  spending that budget.
- **Permitted conclusion:** Exclusion of sources that cannot reach/afford
  the target; forced extension of the only affordable source (then multi-
  label D10 or D06 as applicable).
- **Adjudication rule:** ACCEPT iff the justification states the budget and
  the cost that violates or exactly meets it ("the 3-island is two cells
  away and has one cell left"). REJECT if the accounting is wrong or the
  budget is asserted without figures the state supports.
- **Canonical example:** Nurikabe. "Only the 4-island can reach R2C7 —
  every other island would exceed its size getting there — so R2C7's
  unshaded cell must come from the 4-island." (1 sentence, theory-adjacent;
  2–3 allowed when the accounting needs stating.)
- **Near-miss:** "The 2-island is closest, so it takes the cell" — proximity
  is not exclusivity; REJECT: other sources not ruled out by budget.
- **Aliases & boundaries:** "size budget", "reach analysis". Pure pigeonhole
  with candidates excluded by rule rather than budget is D10.
- **Difficulty tags:** intermediate to theory; strongly state-dependent.

### D08 — Boundary parity

- **Definition:** A closed loop crosses the boundary of any cell region an
  even number of times; equivalently, inside/outside status flips at each
  crossing. Odd forced-crossing counts are contradictions; the last crossing
  of an even set can be forced; inside/outside states (Castle Wall colors)
  follow from crossing counts.
- **Preconditions:** A single-closed-loop rule; a delimited region with some
  boundary segments determined.
- **Permitted conclusion:** Forced presence/absence of a crossing on a
  boundary segment; inside/outside state of cells.
- **Adjudication rule:** ACCEPT iff the justification names the region and
  applies the even-crossing (or in/out flip) principle to determined
  crossings; the principle may be cited, not re-proved. REJECT if the region
  is not actually delimited by determined segments plus grid edge, or the
  crossing count is miscounted.
- **Canonical example:** Yajilin. "The loop already crosses this region's
  boundary three times and only the segment at E(R4C6,R4C7) remains open,
  so the loop must cross there to make the count even." (1 sentence —
  theory-adjacent.)
- **Near-miss:** Counting a boundary segment that is undetermined as a
  non-crossing; REJECT: region not closed.
- **Aliases & boundaries:** "even crossings", "in/out parity", "Jordan
  argument". Castle Wall black/white clue placement interacts here via D01
  (color states in/out directly).
- **Difficulty tags:** theory; strongly state-dependent.

### D09 — Premature closure exclusion

- **Definition:** In single-loop genres, a connection that would close a
  loop while cells or clue obligations that must be on the loop remain
  outside it is forbidden; the closing edge is excluded.
- **Preconditions:** Single-loop rule plus a totality/obligation rule
  (cells or clue structure that must be visited); a candidate edge whose
  addition closes a circuit excluding some obligation.
- **Permitted conclusion:** The closing edge OFF (or the forced alternative
  continuation).
- **Adjudication rule:** ACCEPT iff the justification identifies the would-
  be closed circuit and at least one obligation left outside it. REJECT if
  everything obligatory is in fact inside the would-be loop (then closing is
  legal), or if "premature" is asserted without an excluded obligation.
- **Canonical example:** Yajilin. "Connecting E(R2C3,R3C3) would close a
  small loop that excludes the unshaded cells at rows 5–9, so that segment
  is off." (1 sentence — routine-plus.)
- **Near-miss:** Excluding the final closing edge of the completed solution
  as "premature"; REJECT: no obligation remains outside.
- **Aliases & boundaries:** "no small loops", "early closure". Structurally
  a loop-connectivity instance, licensed as atomic by universal solver
  usage; deep versions that need region accounting multi-label D08 or D06.
- **Difficulty tags:** routine-plus; state-dependent.

### D10 — Sole-supplier forcing

- **Definition:** A constraint requires at least one cell of state X within
  a scope, and exactly one candidate cell in that scope can legally be X, so
  it is forced (pigeonhole with a singleton candidate set).
- **Preconditions:** An at-least-one requirement over an identified scope;
  all other cells in scope excluded from X by established facts or rules.
- **Permitted conclusion:** The unique candidate forced to X.
- **Adjudication rule:** ACCEPT iff the justification names the requirement,
  the scope, and why the other candidates are excluded (a class citation or
  established facts). REJECT if a second legal candidate exists, or if the
  exclusions themselves are the real content and go unstated (multi-label
  the excluding class first).
- **Canonical example:** Nurikabe, a 2×2 with three cells established
  shaded. "Every 2×2 needs an unshaded cell and the other three here are
  shaded, so R6C4 is unshaded." (1 sentence — routine.)
- **Near-miss:** "R6C4 is the natural cell for the island" — candidacy
  preferred, alternatives not excluded; REJECT.
- **Aliases & boundaries:** "only candidate", "pigeonhole". When exclusion
  of rivals comes from budgets, label D07 first (the Nurikabe 2×2-supplier
  idiom is D07+D10).
- **Difficulty tags:** routine; state-dependent via the exclusions.

### D11 — [reserved]
### D12 — [reserved]

---

## Genre idiom layer (non-normative, extend freely)

| Idiom | Composition | Note |
|---|---|---|
| `nonogram.line-overlap` | D03 | All placements of a run share cells. |
| `coral.ascending-clues` | (ruleset nuance) | Coral clues list run lengths in ascending order, not order of appearance; affects the admissible-option set D03 reasons over, not the deduction type. |
| `nurikabe.2x2-supplier` | D07 + D10 | The author's #3: reach budgeting excludes rivals, pigeonhole forces the survivor. |
| `yajilin.adjacent-visit` | D01 + D01 | The author's #6: adjacency exclusion, then totality forces the visit. |
| `js.sum-span` | D04 | Min/max cell spans from digit arithmetic. |
| `cave.count-cap` | D02 | Shading to cap a met sight clue. |
| `[AUTHOR: add during construction]` | | |

---

## Coverage checklist

| Class | Families / rulesets exercising it | Section A items | Section B tags |
|---|---|---|---|
| D01 | all | | |
| D02 | all (sight, counts, sums) | | |
| D03 | Coral, Japanese Sums, novel line-clue rulesets | | |
| D04 | Japanese Sums, novel arithmetic rulesets | | |
| D05 | Cave, Coral | | |
| D06 | Cave, Nurikabe, Tapa, loop genres | | |
| D07 | Nurikabe, Tapa, Cave | | |
| D08 | Yajilin, Castle Wall | | |
| D09 | Yajilin, Castle Wall | | |
| D10 | Nurikabe, Tapa, all quota rulesets | | |

---

## Changelog

- v0.2 (2026-08-01): D01–D10 populated from the author's primitive
  inventory; author's #3 split into D07+D10 (idiom retained), #6 recast as
  idiom over D01, #4/#9 unified into D03 (bounded case analysis, depth-based boundary, ratified — see docs/decisions.md), #8 merged with quota exhaustion into
  D02; labeling conventions and idiom layer added.
- v0.1 (2026-08-01): initial stub structure.
