<!--
FILE PURPOSE

Operator runbook: the practical command reference for setting up the
environment, managing secrets, authoring items, and running evaluations.
README.md explains the architecture and research contracts; this document is
the "what do I type" companion and should stay copy-pasteable. Update it in
the same patch as any CLI, wrapper, or secrets-handling change.
-->

# Runbook

## One-time setup

```bash
./pc setup                      # creates .venv, installs puzzle-cot with image+tls extras
cp .env.example .env            # then edit .env and paste your API keys
./pc doctor                     # confirms venv, keys, and TLS are ready (prints no secret values)
```

`./pc` is the only command you need after that — it loads `.env` and runs the
CLI inside the venv, so no `source .venv/bin/activate` and no `export` lines
in your shell history. `.env` is gitignored; never commit it. CI and
`make ci` never touch `.env` and never make billable calls.

If you prefer a plain activated shell instead of the wrapper:

```bash
source .venv/bin/activate
set -a; . ./.env; set +a
puzzle-cot <command>
```

## Authoring loop (per puzzle)

```bash
# 1. skeleton
./pc new-item --section B --item-id B-cave-002-full --puzzle-id B-cave-002 \
  --output dataset/pilot/B-cave-002-full.json
# 2. fill state (legend, rules, givens, ascii_grid, size, family, ruleset_id)
#    and set split to "pilot" (the skeleton defaults to "dev")

# 3. record the solved grid (spaced cells, '#' = shaded) and generate gold facts
$EDITOR solutions/B-cave-002.solution.txt
python3 tools/solution_from_grid.py --rows 10 --cols 10 \
  < solutions/B-cave-002.solution.txt
#    paste the printed array into gold.solution.facts

# 4. tag the intended solve path with taxonomy classes (docs/taxonomy.md)
#    in tags.taxonomy (validation rejects unknown labels). There is no
#    break-in annotation: entry deductions are identified at adjudication
#    time, never pre-designated (decision log 2026-08-02)

# 5. check everything
./pc validate --dataset dataset
./pc render --dataset dataset --output build/rendered   # eyeball prompt.txt + state.png
```

Reminders that bite: `item_id` must equal `state.state_id`; a lineage's items
must share one split; the solution txt is spaced form only.

## Running evaluations

```bash
./pc pipeline --dataset dataset --config configs/pilot.json          --output runs/pilot-001
./pc pipeline --dataset dataset --config configs/pilot-stepwise.json --output runs/pilot-stepwise-screen-001
```

The included stepwise config is a one-case, text-only cost screen. Do not begin
with the full effort × modality × replication grid. Inspect its terminal,
progress, turns, and cost first; expand one axis at a time only if the screen
produces useful evidence. In particular, add image modality only after the text
protocol works, and compare higher reasoning effort only if default/low effort
leaves a research-relevant ambiguity.

Different configs need different output directories (the manifest guard
enforces it). Resume semantics: rerunning the same command into the same
directory retries provider-error cases only; ok and format-error traces are
model evidence and are never re-executed. Costs come from the `pricing`
blocks in the config; re-check provider list prices before any run whose
costs will be reported.

Stepwise safety controls live under `run.stepwise`: `max_facts_per_turn`,
`max_stalled_turns`, `stop_on_error`, `max_turns`,
`max_cost_usd_per_case`, and `max_elapsed_seconds_per_case`. Cost and time caps
are post-call ceilings and may overshoot by one response; pair them with a model
`max_output_tokens` parameter and `timeout_seconds`. Budget terminals are
censored observations and must be reported separately, not relabeled as
`STUCK`.

Reading a run, in order:

```text
runs/<name>/metrics.json              headline per-model/modality numbers
runs/<name>/item-scores.jsonl         per-case verifier detail
runs/<name>/results.jsonl             raw traces (read a few; this is where intuition comes from)
runs/<name>/adjudication-queue.jsonl  human decisions required (Section A/C and stepwise B)
```

To read what a model actually did, in order and in plain language:

```bash
./pc path --run runs/<name>              # list cases
./pc path --run runs/<name> --case ab12  # full solve path: turns, facts,
#                                          outcomes, declared methods,
#                                          assumptions, justifications
```

The path view is plaintext on stdout by design (the documented exception to
JSON-on-stdout) and is the recommended first stop before adjudicating a case.

### Looking at puzzles

```bash
./pc visualize --dataset dataset                          # list items
./pc visualize --dataset dataset --item B-cave-001         # the authored puzzle
./pc visualize --dataset dataset --item B-cave-001 --solution
./pc visualize --dataset dataset --item B-cave-001 --both --rules
```

Renders the item as a model receives it, the constructor gold, or both side
by side, with a metadata header (section, family, ruleset, split, difficulty,
taxonomy, provenance). Grid glyphs match the path viewer: `#` shaded, `·`
unshaded, clue digits preserved, `.` untouched; clue digits are cyan and
shading is highlighted on a TTY (`--no-color` or NO_COLOR disables).
`--rules` appends rule text and legend. Section A `--solution` shows the
annotated closure (the engineered idea's yield); `--full-solution` shows the
underlying solution instead. Section C shows the gold diagnosis label and
certificate, since a broken instance has no single solution grid. Use it to
eye-check transcription before spending API budget on an item.
On a TTY it colors outcome tags (green accepted, red wrong), bolds fact
heads, highlights declared case_analysis in magenta, and wraps
justifications; NO_COLOR or --no-color disables color, and piped output is
always plain. Add --dataset <dir> with --grid final (or --grid turns) to
overlay deduced facts on the authored grid: # shaded, · deduced unshaded,
clue digits kept, untouched cells stay ".". --width sets the wrap column.

Two more report/review tools:

```bash
./pc costs --run runs/<n>          # cost/outcome table per model x modality x section
./pc adjudicate --run runs/<n> --decisions adjudications/<n>.jsonl
```

`adjudicate` walks undecided queue entries interactively (verdicts offered
verbatim from each entry, s skips, q quits losing nothing already answered)
and appends load_decisions-compatible rows; re-score with --adjudications
to apply. Sessions are resumable: decided entries are skipped automatically.

## Adjudication loop (Section A / stepwise B / C runs)

```bash
# review queue entries, copy decided ones with verdicts into a decisions file,
# then re-score without re-running models:
./pc score --dataset dataset --run runs/<name> \
  --adjudications adjudications/<name>.jsonl
```

Verdict vocabulary and workflow: README.md "Adjudication". Primary metrics
stay null until required decisions exist; `provisional_*` metrics are the
automatic screens.

## Troubleshooting

| Symptom | Cause / fix |
|---|---|
| `command not found: puzzle-cot` | Use `./pc <command>`, or run `./pc setup`. |
| `CERTIFICATE_VERIFY_FAILED` | Run `./pc setup` (installs certifi; the client prefers its bundle). Corporate proxy: set `SSL_CERT_FILE` in `.env`. |
| `required API key environment variable is not set` | `.env` missing or key blank; `./pc doctor` shows which. |
| `HTTP 401` | Key rejected: wrong value, stray whitespace, or key lacks API access. |
| `HTTP 400/404` mentioning the model | Model ID wrong or not enabled for your account; check the provider model docs. |
| All cases fail with ~3s latency | Provider errors after retry backoff — read the `error` field of the first line of `results.jsonl`. |
| No spinner during a run | Progress renders only when stderr is a TTY; piped/CI output is intentionally silent. `NO_COLOR=1` keeps the line but drops color. |
| `error: The read operation timed out` aborts the run | Fixed in harness >=0.1.2: socket timeouts are per-case provider errors, retried and resumable. Default read timeout is 900s; set `timeout_seconds` per model in the config for slower/faster arms. |
| `HTTP 429` on many cases | Rate limits. Harness >=0.1.3 waits them out (Retry-After when given, else 15s doubling to 120s, `run.rate_limit_retries` budget, default 4). Also effective: lower `concurrency`, run heavy arms in separate invocations, or simply rerun the same command into the same directory — resume retries only the failed cases. Check your provider tier TPM limits. |
| Rerun executes 0 cases | Everything already has an ok/format-error trace; use a fresh `--output` if you truly want a re-measurement. |
| `output directory belongs to a different run` | Config or dataset changed; use a new `--output` directory. |

## Cost discipline for full runs (decision log 2026-08-02)

Budget envelope: ~$1,000 for the v1 evaluation; never approach $5,000. The
policy that keeps it there: stepwise is text-only by default (image-stepwise
is an exploratory subsample at most); the broad matrix runs on mid-tier
models with frontier arms at reduced `samples` (per-model override) and the
high-effort condition confined to `configs/frontier-subset.json` on a
stratified item subset; every stepwise config sets `max_turns`,
`max_facts_per_turn`, `max_stalled_turns`, `max_cost_usd_per_case`, and
`max_elapsed_seconds_per_case`; and the LPB-Prompt/5 render keeps the
prompt prefix stable so provider caching absorbs most per-turn input cost.
Before any reported run, verify model IDs and pricing against the provider
pages and fill them into the config - `estimated_cost_usd` is only as
honest as the pricing block.

## Adjudication sampling (decision log 2026-08-02)

Raw metrics are automatic for every case. Human review is pre-registered
and stratified: Section A fully adjudicated for a core set of at most four
models (text); stepwise Move/2 depth review covers sample 0, text, per
puzzle for the core set; Section C certificates for the core set; Bin-3
closure decisions always processed for all models. Reviewed and unreviewed
strata must be labeled in any reported table. Entry deductions are identified during review. Stepwise review uses Move/3 path-comparison verdicts (MATCH_HUMAN_DIRECT / ALTERNATE_DIRECT / MATCH_HUMAN_CASE / DIVERGENT_SEARCH / INVALID_DIRECT_CLAIM); divergence is a recorded finding, never a voided fact. There is no break-in
pre-annotation.

## Difficulty tiers and the completion condition (decision log 2026-08-02)

Section B puzzles carry `tags.difficulty` of `easy`, `average`, or
`average-plus`, targeted at a 50/35/15 distribution per genre. Tiers are
calibrated to competitive human solvers, not to models: pilot evidence
places the average tier beyond current frontier models at any affordable
budget, so the easy tier is where solve rates and endgame traces come from.
Author easy items to be completable by a frontier model in roughly ten to
twenty stepwise turns.

Two stepwise conditions run per campaign:

```bash
# comparable across-dataset measure: $1 / 15 turns / 15 min per case
./pc pipeline --dataset dataset --config configs/pilot-stepwise.json --output runs/<n>-budgeted

# completion condition: easy-tier subset only, time-generous ceilings
./pc pipeline --dataset dataset-easy --config configs/completion-condition.json --output runs/<n>-completion
```

Reading terminals: `solved` is a completion; `stalled` means the model
exhausted its own ideas with budget remaining (a capability wall);
`cost_budget` / `time_budget` / `turn_budget` are censoring and must be
reported as such, never as stuck-claims. The distinction is what makes
budgeted progress interpretable, so quote it alongside any progress figure.
