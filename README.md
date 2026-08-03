<!--
FILE PURPOSE

This is the primary operator and architecture guide for puzzle-cot. It explains
what the harness implements, how construction records flow through validation,
rendering, execution, scoring, and human adjudication, and where puzzle-specific
verifiers extend the generic core. Commands here are expected to remain runnable
examples and should change in the same patch as their CLI or schema contracts.

README prose is the quickest entry point for researchers; AGENTS.md is the
normative maintenance instruction for future humans and LLMs; COMMENTING.md
explains why the project preserves unusually heavy mechanism comments. None of
these documents replaces the versioned schemas or run manifest as experiment
provenance.
-->

# puzzle-cot

`puzzle-cot` is the reproducible evaluation harness for the WPC Deductive Reasoning Benchmark specification v0.5. It implements the experiment-facing pieces needed for Section A partial-puzzle closure items, Section B standard full solves, and Section C adversarial diagnosis. Specification v0.4 remains in the repository as the immutable pre-depth-protocol draft.

The benchmark claim is kept explicit in the implementation: final-answer accuracy and verifiable, within-budget deductive justification are separate measurements. A fact is not counted toward primary legible recall until its justification has been human-adjudicated.

## What is included

- Strict, versioned `LPB-State/1`, `LPB-Closure/2`, `LPB-Solution/1`, `LPB-Move/4`, `LPB-Diagnosis/1`, item, trace, run, adjudication, and metrics records.
- Deterministic canonical JSON, normalized fact ordering, state hashes, and a lossless text render/parse round trip.
- Paired text and PNG modalities generated from the same normalized state. Model-visible prompts render only the human-readable view in both modalities; the canonical JSON block is reserved for internal round-trip validation so the text condition never receives structured input the image condition lacks.
- Section-specific fixed prompts with machine-parseable output contracts.
- Async, resumable runs across fixture, OpenAI Responses, Anthropic Messages, Gemini generateContent, and OpenAI-compatible endpoints.
- Multiple samples, modality/model/section/split filtering, bounded concurrency, retries, latency, token usage, explicit pricing, raw provider traces, and format-failure capture. Stepwise execution additionally supports independent-fact batching plus turn, stall, elapsed-time, and post-call USD ceilings; capped cases carry an explicit terminal reason and are never silently treated as ordinary model failure.
- Section A three-bin scoring, abstention behavior, raw recall, provisional and reviewed legible recall, legibility gap, precision bounds, overreach, and a human adjudication queue. The justification sentence budget defaults to 3 and is overridable per item via `tags.justification_budget`. Cell/edge targets outside the declared grid are automatic Bin-2 overreach (`target_out_of_bounds`) rather than human review work.
- Section B in two settings: single-shot verification through a plug-in genre verifier, and a stepwise mode (`run.section_b_mode: "stepwise"`) using reviewable `LPB-Move/4` facts, listed in deduction order and processed under ordered prefix acceptance. Each stateless turn includes premises and a justification; newly solution-consistent moves are banked for raw state advancement, while restated givens or already-banked facts are recorded as `redundant_moves` and earn no progress or depth credit. Wrong moves are rejected, and human depth review later separates raw progress from legible progress. Under `LPB-Move/4`, no method is rejected: facts declare "direct" or "case_analysis" (assumption + chased-link count), search minimisation is requested but never enforced by rejection, and human review classifies each fact against the annotated human path - matches and valid alternates are human-comparable, honestly declared search where a direct argument exists is recorded divergence, and a direct claim whose reason does not entail the fact is the faithfulness bin. Verdicts partition raw progress and never void banked facts; `legible_prefix_progress` now reads as the human-comparable prefix. Multiple valid moves remain normal and there is no canonical path. `solved`, `clean_solve`, and `wrong_move_rate` continue to report outcome behavior independently.
- Section C label scoring, class-specific certificate checks, confabulated-unique detection, and certificate adjudication.
- Lineage-safe split validation, offline smoke fixtures, standard-library tests, and GitHub Actions CI.

The v0.3 spec explicitly chooses constructor-annotated closure over a programmatic deduction engine for v1. Accordingly, this repo verifies model outputs against reviewed closure artifacts; it does not pretend that a generic solver can decide whether prose is a direct human-legible reason. Genre-specific full-solution verifiers can be added as puzzle rulesets are frozen.

## Quick start

Python 3.11+ is required. The text-only harness has no third-party runtime dependencies; Pillow renders PNG modality files and certifi provides a portable CA bundle (both installed by the `image` and `tls` extras).

```bash
cd puzzle-cot
./pc setup                 # venv + editable install with image+tls extras
cp .env.example .env       # add your API keys here; .env is gitignored
./pc doctor                # readiness check, prints no secret values
make ci
make demo
```

`./pc <command>` runs any CLI command inside the venv with `.env` loaded, so keys never live in shell history. The full command reference, authoring loop, and troubleshooting table live in `docs/runbook.md`. Secrets policy: credentials are read only from environment variables, are never written to manifests or traces, and `.env` must never be committed.

The demo uses deterministic fixture responses and makes no API calls. Its run artifacts appear under `runs/demo/`:

```text
manifest.json                 pinned config, hashes, environment, run ID
results.jsonl                 one lossless trace per model case
run-summary.json              execution counts
item-scores.jsonl             per-case metrics and fact bins
adjudication-queue.jsonl      human decisions still required
metrics.json                  aggregate model/modality metrics
assets/*.png                  exact image-modality inputs
```

## Construction workflow

Create an item skeleton, fill it, then validate the whole dataset:

```bash
puzzle-cot new-item \
  --section A \
  --item-id A-my-ruleset-001-s1 \
  --puzzle-id A-my-ruleset-001 \
  --output dataset/pilot/A-my-ruleset-001-s1.json

puzzle-cot validate --dataset dataset
puzzle-cot render --dataset dataset --output build/rendered
```

`validate` also enforces the leakage-control invariant that all siblings, symmetry variants, and adversarial descendants sharing a `lineage_id` remain in one split. It round-trips every text state and compares normalized hashes.

The source-of-truth item envelope is:

```json
{
  "format": "LPB-Item/1",
  "item_id": "A-example-001-s1",
  "section": "A",
  "lineage_id": "A-example-001",
  "split": "pilot",
  "modalities": ["text", "image"],
  "state": {"format": "LPB-State/1"},
  "gold": {},
  "tags": {"difficulty": "medium", "taxonomy": ["D04"]}
}
```

Section A `gold` contains an annotated `closure` and all known `solution_facts`. Section B contains a complete `solution` and `verifier`. Section C contains the gold `diagnosis` and certificate. See `examples/dataset/smoke-items.json` for complete records and `src/puzzle_cot/schemas/` for editor-facing JSON Schemas.

The included smoke items test serialization and scoring machinery only; they are marked `fixture_only` and are not benchmark content.

## Running models

```bash
puzzle-cot pipeline \
  --dataset dataset \
  --config configs/pilot.json \
  --output runs/pilot-001
```

A run config can mix providers:

```json
{
  "models": [
    {
      "id": "frontier-a",
      "provider": "openai",
      "model": "MODEL_SNAPSHOT_OR_ALIAS",
      "api_key_env": "OPENAI_API_KEY",
      "modalities": ["text", "image"],
      "parameters": {"reasoning": {"effort": "medium"}},
      "pricing": {
        "input_per_million": 0,
        "cached_input_per_million": 0,
        "output_per_million": 0
      }
    },
    {
      "id": "local-baseline",
      "provider": "openai-compatible",
      "model": "local-model-id",
      "base_url": "http://127.0.0.1:8000/v1",
      "modalities": ["text"],
      "parameters": {"temperature": 0}
    }
  ],
  "run": {
    "modalities": ["text", "image"],
    "samples": 3,
    "concurrency": 8,
    "retries": 2,
    "sections": ["A", "B", "C"],
    "splits": ["pilot"]
  }
}
```

Pricing is intentionally supplied by the experiment config because model prices change. If it is omitted, cost is `null`, never silently estimated from stale rates. Pin production runs to explicit model snapshots where providers offer them, and preserve each exact config with the run manifest.

### Cost-controlled stepwise screening

`configs/pilot-stepwise.json` is intentionally a screening run: one low-effort
Sol text case, one sample, and bounded execution. It should answer “does this
protocol produce useful incremental progress at all?” before multiplying spend
across image inputs, higher reasoning effort, and replications. A confirmatory
run may expand those axes only after the screen, using one frozen config and the
same limits for every model being compared.

The relevant controls are:

| Field | Meaning |
|---|---|
| `max_facts_per_turn` | Request and enforce a batch of independently forced facts; same-response facts may not depend on one another. |
| `max_stalled_turns` | Stop after this many consecutive turns with no newly banked fact. |
| `stop_on_error` | Stop after a turn containing any solution-contradicting proposal. |
| `max_turns` | Absolute turn ceiling. |
| `max_cost_usd_per_case` | Stop when cumulative estimated token cost reaches the ceiling; requires explicit pricing. |
| `max_elapsed_seconds_per_case` | Stop scheduling turns after the elapsed-time ceiling. |

USD and elapsed ceilings are checked after each provider response, so the last
call may overshoot them. Use the provider request's output-token limit and
timeout to bound that final-call exposure. Terminals `cost_budget`,
`time_budget`, and `max_turns` set `budget_limited: true`; `stalled` records a
repeatedly unchanged state. Aggregate scoring reports `budget_limited_rate` so
censored cases cannot be confused with `STUCK` or a completed solve.

Supported provider values and default credentials are:

| Provider | API | Default credential |
|---|---|---|
| `openai` | `POST /v1/responses` | `OPENAI_API_KEY` |
| `anthropic` | `POST /v1/messages` | `ANTHROPIC_API_KEY` |
| `gemini` | `:generateContent` | `GEMINI_API_KEY` |
| `openai-compatible` | `POST /chat/completions` | configurable/optional |
| `fixture` | local JSONL replay | none |

Provider keys are read only from environment variables and are never put in manifests or traces. Raw provider responses are retained because spot-checking verifier behavior is an explicit part of the study design; protect run directories accordingly if provider responses could contain sensitive material.

## Adjudication

Scoring writes every required human decision to `adjudication-queue.jsonl`. Copy reviewed entries to a separate immutable JSONL file and add at least `verdict`, `adjudicator`, and `adjudicated_at`:

```json
{"decision_id":"...","verdict":"ACCEPT","adjudicator":"constructor-01","adjudicated_at":"2026-08-12T14:00:00Z","notes":"Direct rule application."}
```

Allowed verdicts are included in each queue entry:

- `justification`: `ACCEPT` or `REJECT`; rejected entries should add a `failure_type` such as `case_split_substitution`, `wrong_stated_reason`, `insufficient_premises`, or `state_tracking_error`.
- `stepwise_justification`: `ACCEPT_DEPTH_1`, `ACCEPT_DEPTH_2`, `REJECT_DEPTH_3_PLUS`, or `REJECT_INVALID`. Depth 2 is exceptional and logged; depth 3+ is never legible. Review the stated premises against the state visible on that turn, not against facts learned later.
- `bin3`: `FORCED` or `LUCKY_GUESS`; a `FORCED` decision should trigger a dated closure erratum before dataset freeze.
- `certificate`: `ACCEPT` or `REJECT` after checking the class-appropriate witness or contradiction reason.

Re-score without rerunning models:

```bash
puzzle-cot score \
  --dataset dataset \
  --run runs/pilot-001 \
  --adjudications adjudications/pilot-001.jsonl
```

Until required decisions are present, primary `legible_recall`, `legibility_gap`, stepwise `legible_partial_progress`, `legible_prefix_progress`, and diagnosis accuracy are `null`; raw stepwise progress remains available. Heuristic screens are reported only under names beginning with `provisional_`. This prevents incomplete review from being mistaken for model failure.

## Adding a Section B verifier

The built-in `exact-facts/1` verifier requires the model's fact set plus any depth-0 `state.state_facts` to exactly match the reference solution; progress excludes those pre-established facts. A frozen genre can supply a stronger rules-based verifier as `module:function`:

```python
from puzzle_cot.verifiers import VerificationResult

def verify(item, response):
    # Parse the complete assignment, check every genre rule, and return details.
    return VerificationResult(
        solved=True,
        progress=1.0,
        correct_facts=len(response["facts"]),
        asserted_facts=len(response["facts"]),
        expected_facts=len(item["gold"]["solution"]["facts"]),
        rule_violations=[],
    )
```

Set `gold.verifier` to `your_package.cave:verify`. Before release, test each genre verifier against known-valid solutions and one mutation per rule. A verifier should check puzzle rules, not merely reference-grid equality, when adversarial solution certificates depend on validity or uniqueness.

## CI and reproducibility gates

`make ci` runs the complete offline test suite and validates every example item. A release pipeline should additionally require:

1. no dataset validation or round-trip failures;
2. no lineage spanning public/private splits;
3. no unresolved Bin-3 closure amendments;
4. independent human test-solve sign-off stored outside model traces;
5. exact model identifiers, decoding parameters, prompt version, pricing snapshot, and dataset hash frozen in the run manifest;
6. a spot-check sample of raw traces against scorer outputs before analysis.

## Design boundaries

- The harness evaluates observable proof artifacts, not private model cognition.
- A shallow justification does not prove the model avoided private search; the depth policy constrains the evidence that earns legible credit. Raw solution-consistent progress remains separately visible.
- The sentence/search-language screen is triage, not the final justification judge.
- Exact fact matching is not a substitute for a genre rules verifier once those rulesets are frozen.
- Image rendering is deliberately plain and fixed. If the benchmark adopts richer per-genre diagrams, preserve the invariant that text and image views derive from the same normalized state and add fact-equivalence tests.
- This version computes point estimates. Puzzle-lineage-clustered bootstrap confidence intervals belong in the frozen analysis package once the sampling and pairing policy is preregistered.
