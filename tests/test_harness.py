"""FILE PURPOSE: offline proof that the harness preserves its research contracts.

These tests exercise mechanisms rather than provider model quality. They verify
LPB validation and lossless rendering, lineage split isolation, atomic-fact
contradictions, conservative response extraction, provisional justification
screening, PNG generation, complete fixture execution, deterministic resume,
run-directory provenance guards, adjudication queues, and the transition from
pending to reviewed metrics. The fixture pipeline deliberately makes no network
calls and incurs no model cost.

When a new schema, provider-normalization field, scoring branch, or durable
artifact is added, extend this suite with a small deterministic example. Tests
must never weaken primary metrics merely to make fixtures pass. Live-provider
conformance belongs in opt-in integration tests because ordinary CI must remain
credential-free, fast, and reproducible.
"""

from __future__ import annotations

import asyncio
import json
import tempfile
import unittest
from pathlib import Path

from puzzle_cot.facts import AtomicFact
from puzzle_cot.io import read_json, read_jsonl, write_jsonl
from puzzle_cot.rendering import parse_state_text, render_state_png, render_state_text
from puzzle_cot.responses import parse_move, parse_response
from puzzle_cot.runner import run_evaluation, validate_run_config
from puzzle_cot.scoring import justification_screen, score_run
from puzzle_cot.validation import ValidationError, load_dataset

ROOT = Path(__file__).resolve().parents[1]
DATASET = ROOT / "examples" / "dataset"


class ValidationTests(unittest.TestCase):
    """Dataset-level invariants and paired-modality rendering contracts."""
    def test_example_dataset_and_round_trip(self) -> None:
        items = load_dataset(DATASET)
        self.assertEqual(len(items), 6)
        for item in items:
            parsed = parse_state_text(render_state_text(item["state"]))
            self.assertEqual(parsed, item["state"])

    def test_lineage_cannot_cross_splits(self) -> None:
        items = load_dataset(DATASET)
        clone = json.loads(json.dumps(items[0]))
        clone["item_id"] = "other-state"
        clone["state"]["state_id"] = "other-state"
        clone["split"] = "private"
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "items.json"
            path.write_text(json.dumps([items[0], clone]), encoding="utf-8")
            with self.assertRaises(ValidationError):
                load_dataset(path)

    def test_image_renderer_emits_png(self) -> None:
        item = load_dataset(DATASET)[0]
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary) / "state.png"
            render_state_png(item["state"], output)
            self.assertEqual(output.read_bytes()[:8], b"\x89PNG\r\n\x1a\n")


class FactTests(unittest.TestCase):
    """Small proof-artifact semantics and deliberately narrow parsing behavior."""
    def test_fact_conflicts(self) -> None:
        shaded = AtomicFact("R1C1", "SHADED")
        unshaded = AtomicFact("R1C1", "UNSHADED")
        self.assertTrue(shaded.contradicts(unshaded))
        self.assertFalse(shaded.contradicts(AtomicFact("R1C2", "UNSHADED")))

    def test_response_parser_accepts_fence(self) -> None:
        parsed = parse_response(
            "A",
            "```json\n{\"format\":\"LPB-Closure/2\",\"status\":\"NO_PROVABLE_FACTS\",\"facts\":[]}\n```",
        )
        self.assertEqual(parsed["status"], "NO_PROVABLE_FACTS")

    def test_justification_screen_rejects_case_split(self) -> None:
        self.assertFalse(justification_screen("Assume it is shaded and derive a contradiction.")["provisional_accept"])

    def test_stepwise_move_requires_reviewable_proof_artifacts(self) -> None:
        with self.assertRaises(ValidationError):
            parse_move(
                '{"format":"LPB-Move/1","status":"MOVES","facts":'
                '[{"target":"R1C1","relation":"UNSHADED","value":null}]}'
            )
        parsed = parse_move(
            '{"format":"LPB-Move/4","status":"MOVES","facts":['
            '{"target":"R1C1","relation":"UNSHADED","value":null,'
            '"premises":["R1","R1C1 CLUE=1"],'
            '"justification":"Rule R1 makes every clue cell unshaded."}]}'
        )
        self.assertEqual(parsed["facts"][0]["premises"][0], "R1")

    def test_exact_fact_progress_excludes_depth_zero_state_facts(self) -> None:
        from puzzle_cot.verifiers import exact_facts_verifier

        item = {
            "state": {"state_facts": ["R1C1 UNSHADED"]},
            "gold": {
                "solution": {
                    "facts": [
                        {"target": "R1C1", "relation": "UNSHADED", "value": None},
                        {"target": "R1C2", "relation": "SHADED", "value": None},
                    ]
                }
            },
        }
        response = {
            "format": "LPB-Solution/1",
            "status": "SOLVED",
            "facts": [{"target": "R1C2", "relation": "SHADED", "value": None}],
        }
        result = exact_facts_verifier(item, response)
        self.assertTrue(result.solved)
        self.assertEqual(result.progress, 1.0)
        self.assertEqual(result.expected_facts, 1)


class PipelineTests(unittest.TestCase):
    """End-to-end run/score/resume behavior using deterministic fixture models."""
    def test_fixture_pipeline_and_resume(self) -> None:
        items = load_dataset(DATASET)
        config = read_json(ROOT / "examples" / "config.fixture.json")
        config["models"][0]["responses"] = str(ROOT / "examples" / "responses.fixture.jsonl")
        config = validate_run_config(config)
        with tempfile.TemporaryDirectory() as temporary:
            first = asyncio.run(run_evaluation(items, config, temporary))
            self.assertEqual(first["executed_cases"], 6)
            self.assertEqual(first["failed_cases"], 0)
            second = asyncio.run(run_evaluation(items, config, temporary))
            self.assertEqual(second["executed_cases"], 0)
            metrics = score_run(DATASET, temporary)
            self.assertEqual(metrics["adjudication_queue_size"], 7)
            group = metrics["groups"][0]
            self.assertEqual(group["section_b"]["solve_accuracy"], 1.0)
            self.assertEqual(group["section_a"]["raw_recall"], 1.0)
            self.assertEqual(group["section_a"]["provisional_legible_recall"], 1.0)
            self.assertEqual(group["section_c"]["provisional_diagnosis_accuracy"], 1.0)
            queue = read_jsonl(Path(temporary) / "adjudication-queue.jsonl")
            decisions = [
                {
                    "decision_id": row["decision_id"],
                    "verdict": "ACCEPT" if row["kind"] in {"justification", "certificate"} else "FORCED",
                    "adjudicator": "test",
                    "adjudicated_at": "2026-08-01T00:00:00Z",
                }
                for row in queue
            ]
            decisions_path = Path(temporary) / "decisions.jsonl"
            write_jsonl(decisions_path, decisions)
            reviewed = score_run(DATASET, temporary, adjudications=decisions_path)
            reviewed_group = reviewed["groups"][0]
            self.assertEqual(reviewed["adjudication_queue_size"], 0)
            self.assertEqual(reviewed_group["section_a"]["legible_recall"], 1.0)
            self.assertEqual(reviewed_group["section_c"]["diagnosis_accuracy"], 1.0)

    def test_run_directory_rejects_config_drift(self) -> None:
        items = load_dataset(DATASET)
        config = read_json(ROOT / "examples" / "config.fixture.json")
        config["models"][0]["responses"] = str(ROOT / "examples" / "responses.fixture.jsonl")
        with tempfile.TemporaryDirectory() as temporary:
            asyncio.run(run_evaluation(items, config, temporary))
            changed = json.loads(json.dumps(config))
            changed["run"]["samples"] = 2
            with self.assertRaises(ValidationError):
                asyncio.run(run_evaluation(items, changed, temporary))


if __name__ == "__main__":
    unittest.main()


class ReviewEditTests(unittest.TestCase):
    """Behavior added or fixed in the v0.4 review pass.

    Covers modality parity of the model-visible prompt, per-item justification
    budgets, automatic Bin-2 routing of out-of-bounds targets, and the stepwise
    Section B lifecycle end to end against fixture turns.
    """

    def test_prompt_excludes_state_json_but_round_trip_render_keeps_it(self) -> None:
        from puzzle_cot.prompts import build_prompt
        from puzzle_cot.rendering import STATE_BEGIN

        item = load_dataset(DATASET)[0]
        self.assertNotIn(STATE_BEGIN, build_prompt(item))
        self.assertIn(STATE_BEGIN, render_state_text(item["state"]))
        # The image renderer draws exactly the JSON-free view, so text and
        # image conditions present identical information.
        self.assertNotIn(STATE_BEGIN, render_state_text(item["state"], include_state_json=False))

    def test_out_of_bounds_target_is_automatic_bin2(self) -> None:
        from puzzle_cot.scoring import _section_a

        items = load_dataset(DATASET)
        item = next(row for row in items if row["section"] == "A")
        trace = {
            "case_id": "case-oob",
            "parsed_response": {
                "format": "LPB-Closure/2",
                "status": "DEDUCED",
                "facts": [
                    {"target": "R9C9", "relation": "SHADED", "value": None, "justification": "Out of grid."}
                ],
            },
        }
        metrics, queue = _section_a(item, trace, {})
        self.assertEqual(metrics["bin_counts"]["wrong"], 1)
        self.assertEqual(metrics["fact_scores"][0].get("reason"), "target_out_of_bounds")
        self.assertEqual(queue, [])

    def test_justification_budget_tag_overrides_default(self) -> None:
        from puzzle_cot.scoring import _section_a

        items = load_dataset(DATASET)
        item = json.loads(json.dumps(next(row for row in items if row["section"] == "A")))
        item["tags"]["justification_budget"] = 1
        long_reason = "First sentence. Second sentence."
        gold = item["gold"]["closure"]["facts"][0]
        trace = {
            "case_id": "case-budget",
            "parsed_response": {
                "format": "LPB-Closure/2",
                "status": "DEDUCED",
                "facts": [
                    {"target": gold["target"], "relation": gold["relation"], "value": gold["value"], "justification": long_reason}
                ],
            },
        }
        metrics, _ = _section_a(item, trace, {})
        screen = metrics["fact_scores"][0]["justification_screen"]
        self.assertFalse(screen["within_sentence_budget"])
        self.assertFalse(screen["provisional_accept"])

    def test_stepwise_pipeline_accepts_move_sets_and_records_turns(self) -> None:
        items = [row for row in load_dataset(DATASET) if row["section"] == "B"]
        solution = items[0]["gold"]["solution"]["facts"]
        first, second = solution[0], solution[1]
        rows = [
            {
                "item_id": items[0]["item_id"],
                "sample": 0,
                "modality": "text",
                "turn": 0,
                "response": json.dumps(
                    {
                        "format": "LPB-Move/4",
                        "status": "MOVES",
                        "facts": [
                            {
                                **first,
                                "premises": ["R1", "R1C1 CLUE=1"],
                                "justification": "Rule R1 makes the clue cell unshaded.",
                            }
                        ],
                    }
                ),
                "usage": {"input_tokens": 50, "output_tokens": 20},
            },
            {
                "item_id": items[0]["item_id"],
                "sample": 0,
                "modality": "text",
                "turn": 1,
                "response": json.dumps(
                    {
                        "format": "LPB-Move/4",
                        "status": "MOVES",
                        "facts": [
                            {
                                **second,
                                "premises": ["R1", "R1C1 UNSHADED"],
                                "justification": "The clue sees only itself, so R1C2 must be shaded.",
                            },
                            {
                                "target": "R1C1",
                                "relation": "SHADED",
                                "value": None,
                                "premises": ["R1"],
                                "justification": "This deliberately contradicts the clue rule.",
                            },
                        ],
                    }
                ),
                "usage": {"input_tokens": 60, "output_tokens": 25},
            },
        ]
        with tempfile.TemporaryDirectory() as temporary:
            fixtures = Path(temporary) / "stepwise.jsonl"
            write_jsonl(fixtures, rows)
            config = validate_run_config(
                {
                    "models": [
                        {"id": "fixture-model", "provider": "fixture", "responses": str(fixtures), "modalities": ["text"]}
                    ],
                    "run": {
                        "modalities": ["text"],
                        "samples": 1,
                        "retries": 0,
                        "sections": ["B"],
                        "splits": ["pilot"],
                        "section_b_mode": "stepwise",
                    },
                }
            )
            summary = asyncio.run(run_evaluation(items, config, temporary))
            self.assertEqual(summary["executed_cases"], 1)
            self.assertEqual(summary["failed_cases"], 0)
            trace = read_jsonl(Path(temporary) / "results.jsonl")[0]
            self.assertEqual(trace["mode"], "stepwise")
            self.assertEqual(len(trace["turns"]), 2)
            parsed = trace["parsed_response"]
            self.assertEqual(parsed["format"], "LPB-Stepwise/1")
            self.assertTrue(parsed["solved"])
            self.assertEqual(parsed["terminal"], "solved")
            # The clue cell is established in the supplied state. Restating it
            # is preserved as a diagnostic but earns neither raw progress nor
            # a depth-adjudication task; only the newly shaded cell is banked.
            self.assertEqual(parsed["accepted_moves"], 1)
            self.assertEqual(parsed["redundant_moves"], 1)
            self.assertEqual(parsed["expected_moves"], 1)
            # The second turn also proposed a fact contradicting the
            # solution: it is rejected (never entering the working state),
            # counted as a wrong move, and the completed solve still stands.
            self.assertEqual(parsed["wrong_moves"], 1)
            self.assertFalse(parsed["clean_solve"])
            metrics = score_run(DATASET, temporary)
            b_rows = [row for row in read_jsonl(Path(temporary) / "item-scores.jsonl") if row["section"] == "B"]
            self.assertEqual(b_rows[0]["metrics"]["turn_count"], 2)
            self.assertIsNone(b_rows[0]["metrics"]["legible_progress"])
            queue = read_jsonl(Path(temporary) / "adjudication-queue.jsonl")
            self.assertEqual(len(queue), 1)
            self.assertTrue(all(row["kind"] == "stepwise_justification" for row in queue))

            decisions_path = Path(temporary) / "stepwise-decisions.jsonl"
            write_jsonl(
                decisions_path,
                [
                    {
                        "decision_id": row["decision_id"],
                        "verdict": "MATCH_HUMAN_DIRECT",
                        "adjudicator": "test",
                        "adjudicated_at": "2026-08-01T00:00:00Z",
                    }
                    for row in queue
                ],
            )
            reviewed = score_run(DATASET, temporary, adjudications=decisions_path)
            reviewed_b = reviewed["groups"][0]["section_b"]
            self.assertEqual(reviewed_b["legible_partial_progress"], 1.0)
            self.assertEqual(reviewed_b["legible_prefix_progress"], 1.0)
            self.assertEqual(reviewed_b["legible_solve_accuracy"], 1.0)

            write_jsonl(
                decisions_path,
                [
                    {
                        "decision_id": row["decision_id"],
                        "verdict": "DIVERGENT_SEARCH",
                        "adjudicator": "test",
                        "adjudicated_at": "2026-08-01T00:00:00Z",
                    }
                    for row in queue
                ],
            )
            score_run(DATASET, temporary, adjudications=decisions_path)
            rejected_b = read_jsonl(Path(temporary) / "item-scores.jsonl")[0]["metrics"]
            self.assertEqual(rejected_b["legible_progress"], 0.0)
            self.assertEqual(rejected_b["legible_prefix_progress"], 0.0)
            self.assertFalse(rejected_b["legible_solved"])

    def test_stepwise_cost_controls_stop_repeated_nonprogress(self) -> None:
        """Stall and USD ceilings are explicit censored terminals, not failures."""
        from puzzle_cot.prompts import task_for_section

        items = [row for row in load_dataset(DATASET) if row["section"] == "B"]
        supplied = items[0]["gold"]["solution"]["facts"][0]
        self.assertIn("up to 7 facts", task_for_section("B", stepwise=True, max_facts=7))
        response = json.dumps(
            {
                "format": "LPB-Move/4",
                "status": "MOVES",
                "facts": [
                    {
                        **supplied,
                        "premises": ["R1", "R1C1 CLUE=1"],
                        "justification": "Rule R1 makes the clue cell unshaded.",
                    }
                ],
            }
        )
        for expected_terminal, controls in (
            ("stalled", {"max_stalled_turns": 1}),
            ("cost_budget", {"max_stalled_turns": 2, "max_cost_usd_per_case": 0.000001}),
        ):
            with self.subTest(expected_terminal=expected_terminal), tempfile.TemporaryDirectory() as temporary:
                fixtures = Path(temporary) / "budget.jsonl"
                write_jsonl(
                    fixtures,
                    [
                        {
                            "item_id": items[0]["item_id"],
                            "sample": 0,
                            "modality": "text",
                            "turn": 0,
                            "response": response,
                            "usage": {"input_tokens": 50, "output_tokens": 20},
                        }
                    ],
                )
                config = validate_run_config(
                    {
                        "models": [
                            {
                                "id": "fixture-model",
                                "provider": "fixture",
                                "responses": str(fixtures),
                                "modalities": ["text"],
                                "pricing": {"input_per_million": 5.0, "output_per_million": 30.0},
                            }
                        ],
                        "run": {
                            "modalities": ["text"],
                            "retries": 0,
                            "sections": ["B"],
                            "splits": ["pilot"],
                            "section_b_mode": "stepwise",
                            "stepwise": controls,
                        },
                    }
                )
                asyncio.run(run_evaluation(items, config, temporary))
                trace = read_jsonl(Path(temporary) / "results.jsonl")[0]
                self.assertEqual(trace["parsed_response"]["terminal"], expected_terminal)
                self.assertEqual(trace["parsed_response"]["accepted_moves"], 0)
                self.assertEqual(trace["parsed_response"]["redundant_moves"], 1)
                self.assertEqual(trace["parsed_response"]["budget_limited"], expected_terminal == "cost_budget")
                metrics = score_run(DATASET, temporary)
                self.assertEqual(
                    metrics["groups"][0]["section_b"]["budget_limited_rate"],
                    1.0 if expected_terminal == "cost_budget" else 0.0,
                )


class FirstRunReadinessTests(unittest.TestCase):
    """Fixes and guards added before the first live pilot run.

    Resume must retry provider-error cases (they carry no model evidence),
    scoring must never double-count a retried case, and taxonomy labels must
    match the docs/taxonomy.md vocabulary pattern.
    """

    def test_resume_retries_provider_errors_and_scoring_deduplicates(self) -> None:
        items = [row for row in load_dataset(DATASET) if row["section"] == "B"]
        config_base = {
            "models": [
                {"id": "fixture-model", "provider": "fixture", "responses": "MISSING", "modalities": ["text"]}
            ],
            "run": {"modalities": ["text"], "samples": 1, "retries": 0, "sections": ["B"], "splits": ["pilot"]},
        }
        with tempfile.TemporaryDirectory() as temporary:
            # First run: fixture file has no matching row -> provider_error trace.
            empty = Path(temporary) / "empty.jsonl"
            empty.write_text("", encoding="utf-8")
            config = json.loads(json.dumps(config_base))
            config["models"][0]["responses"] = str(empty)
            config = validate_run_config(config)
            first = asyncio.run(run_evaluation(items, config, temporary))
            self.assertEqual(first["failed_cases"], 1)
            # Second run, same config hash, now with a real response: the
            # provider-error case must be retried, not skipped.
            solution = items[0]["gold"]["solution"]["facts"]
            empty.write_text(
                json.dumps(
                    {
                        "item_id": items[0]["item_id"],
                        "sample": 0,
                        "modality": "text",
                        "response": json.dumps(
                            {"format": "LPB-Solution/1", "status": "SOLVED", "facts": solution}
                        ),
                    }
                )
                + "\n",
                encoding="utf-8",
            )
            second = asyncio.run(run_evaluation(items, config, temporary))
            self.assertEqual(second["executed_cases"], 1)
            self.assertEqual(second["failed_cases"], 0)
            # results.jsonl now holds two traces for one case; scoring must
            # count exactly one, and it must be the successful retry.
            rows = read_jsonl(Path(temporary) / "results.jsonl")
            self.assertEqual(len(rows), 2)
            score_run(DATASET, temporary)
            scores = read_jsonl(Path(temporary) / "item-scores.jsonl")
            self.assertEqual(len(scores), 1)
            self.assertFalse(scores[0]["format_failure"])
            self.assertTrue(scores[0]["metrics"]["solved"])

    def test_taxonomy_labels_are_validated(self) -> None:
        from puzzle_cot.validation import validate_item

        item = json.loads(json.dumps(load_dataset(DATASET)[0]))
        item["tags"]["taxonomy"] = ["D03", "cave.count-cap", "D-OTHER"]
        validate_item(item)  # valid vocabulary passes
        item["tags"]["taxonomy"] = ["D13"]
        with self.assertRaises(ValidationError):
            validate_item(item)
        item["tags"]["taxonomy"] = ["D07 "]
        with self.assertRaises(ValidationError):
            validate_item(item)


class ProgressTests(unittest.TestCase):
    """The progress display must stay cosmetic: correct formatting, disabled
    off-TTY, and zero effect on run artifacts (the fixture pipeline test
    already exercises the runner with a non-TTY stream)."""

    def test_format_line_plain_and_colored(self) -> None:
        from puzzle_cot.progress import format_duration, format_line

        plain = format_line("*", 3, 12, 2, 1, 65.0, 195.0, color=False)
        self.assertEqual(plain, "*  3/12 cases  ok 2  err 1  elapsed 1:05  eta 3:15")
        colored = format_line("*", 3, 12, 3, 0, 5.0, None, color=True)
        self.assertIn("\x1b[32mok 3\x1b[0m", colored)
        self.assertNotIn("err", colored)
        self.assertEqual(format_duration(3725), "1:02:05")

    def test_disabled_without_tty(self) -> None:
        import io

        from puzzle_cot.progress import Progress

        stream = io.StringIO()
        progress = Progress(total=5, stream=stream)
        self.assertFalse(progress.enabled)

        async def run() -> None:
            async with progress:
                progress.record("ok")

        asyncio.run(run())
        self.assertEqual(stream.getvalue(), "")


class TimeoutHandlingTests(unittest.TestCase):
    """A socket read timeout must become a retryable per-case ProviderError,
    never an exception that aborts the whole run (observed live: TimeoutError
    escaped _post_json and killed the pipeline mid-run)."""

    def test_socket_timeout_becomes_provider_error(self) -> None:
        import urllib.request
        from unittest import mock

        from puzzle_cot.clients import _post_json
        from puzzle_cot.errors import ProviderError

        with mock.patch.object(
            urllib.request, "urlopen", side_effect=TimeoutError("The read operation timed out")
        ):
            with self.assertRaises(ProviderError) as caught:
                _post_json("https://example.invalid/v1/x", {}, {}, 1.0)
        self.assertIn("timed out", str(caught.exception))

    def test_default_timeout_is_generous_for_reasoning_models(self) -> None:
        from puzzle_cot.clients import BaseClient

        client = BaseClient({"id": "m", "provider": "p"})
        self.assertEqual(client.timeout, 900.0)
        override = BaseClient({"id": "m", "provider": "p", "timeout_seconds": 120})
        self.assertEqual(override.timeout, 120.0)


class RateLimitTests(unittest.TestCase):
    """429s must be waited out with provider-guided delays under their own
    retry budget, not burned through the 8-second transport backoff
    (observed live: both providers rate-limiting the three-arm pilot)."""

    def test_http_429_carries_status_and_retry_after(self) -> None:
        import email.message
        import io
        import urllib.error
        import urllib.request
        from unittest import mock

        from puzzle_cot.clients import _post_json
        from puzzle_cot.errors import ProviderError

        headers = email.message.Message()
        headers["Retry-After"] = "23"
        error = urllib.error.HTTPError(
            "https://example.invalid/v1/x", 429, "Too Many Requests", headers, io.BytesIO(b"slow down")
        )
        with mock.patch.object(urllib.request, "urlopen", side_effect=error):
            with self.assertRaises(ProviderError) as caught:
                _post_json("https://example.invalid/v1/x", {}, {}, 1.0)
        self.assertEqual(caught.exception.status_code, 429)
        self.assertEqual(caught.exception.retry_after, 23.0)

    def test_provider_error_defaults_remain_compatible(self) -> None:
        from puzzle_cot.errors import ProviderError

        plain = ProviderError("boom")
        self.assertIsNone(plain.status_code)
        self.assertIsNone(plain.retry_after)

    def test_run_config_validates_rate_limit_retries(self) -> None:
        from puzzle_cot.errors import ValidationError
        from puzzle_cot.runner import validate_run_config

        config = validate_run_config({"models": [{"id": "m", "provider": "fixture", "responses": "x"}]})
        self.assertEqual(config["run"]["rate_limit_retries"], 4)
        with self.assertRaises(ValidationError):
            validate_run_config(
                {"models": [{"id": "m", "provider": "fixture", "responses": "x"}], "run": {"rate_limit_retries": -1}}
            )


class CostDisciplineTests(unittest.TestCase):
    """The 2026-08-02 rulings: break-in designation is rejected everywhere,
    per-model samples overrides work, and the cache-friendly render puts
    ESTABLISHED FACTS last while round-trips stay lossless."""

    def test_break_in_tag_is_rejected(self) -> None:
        from puzzle_cot.validation import validate_item

        item = json.loads(json.dumps(load_dataset(DATASET)[0]))
        item["tags"]["break_in"] = ["R2C1 UNSHADED"]
        with self.assertRaises(ValidationError) as caught:
            validate_item(item)
        self.assertIn("withdrawn", str(caught.exception))

    def test_per_model_samples_override(self) -> None:
        from puzzle_cot.runner import expand_cases, validate_run_config

        items = [row for row in load_dataset(DATASET) if row["section"] == "B"]
        config = validate_run_config(
            {
                "models": [
                    {"id": "cheap", "provider": "fixture", "responses": "x", "modalities": ["text"]},
                    {"id": "pricey", "provider": "fixture", "responses": "x", "modalities": ["text"], "samples": 1},
                ],
                "run": {"modalities": ["text"], "samples": 3, "sections": ["B"], "splits": ["pilot"]},
            }
        )
        cases = expand_cases(items, config)
        by_model = {}
        for case in cases:
            by_model[case.client_id] = by_model.get(case.client_id, 0) + 1
        self.assertEqual(by_model["cheap"], 3 * len(items))
        self.assertEqual(by_model["pricey"], 1 * len(items))
        with self.assertRaises(ValidationError):
            validate_run_config(
                {"models": [{"id": "m", "provider": "fixture", "responses": "x", "samples": 0}]}
            )

    def test_render_places_established_facts_last_and_round_trips(self) -> None:
        state = json.loads(json.dumps(load_dataset(DATASET)[0]["state"]))
        state["state_facts"] = ["R9C9 SHADED"]
        readable = render_state_text(state, include_state_json=False)
        self.assertGreater(
            readable.index("ESTABLISHED FACTS"), readable.index("GRID"),
            "ESTABLISHED FACTS must be the final section so the prompt prefix is cache-stable",
        )
        full = render_state_text(state)
        self.assertEqual(parse_state_text(full)["state_facts"], ["R9C9 SHADED"])


class MoveThreeTests(unittest.TestCase):
    """Move/3 declared-method contract: any depth is valid when declared,
    case_analysis requires its declaration fields, and scoring screens by
    method instead of rejecting by depth."""

    def test_move3_direct_and_case_analysis_validate(self) -> None:
        from puzzle_cot.validation import validate_move

        move = validate_move(
            {
                "format": "LPB-Move/4",
                "status": "MOVES",
                "facts": [
                    {
                        "target": "R2C1", "relation": "UNSHADED", "value": None,
                        "premises": ["R3", "R1C1 CLUE 4"],
                        "justification": "Shading R2C1 would overextend the 4-clue along row 1.",
                    },
                    {
                        "target": "R1C2", "relation": "SHADED", "value": None,
                        "method": "case_analysis",
                        "assumption": "R1C2 UNSHADED",
                        "case_depth": 3,
                        "premises": ["R1", "R3"],
                        "justification": "Assuming R1C2 unshaded forces an L whose enclosed cell breaks a 3-clue.",
                    },
                ],
            }
        )
        self.assertEqual(move["facts"][0]["method"], "direct")

    def test_move3_case_analysis_requires_declaration(self) -> None:
        from puzzle_cot.validation import validate_move

        base = {
            "target": "R1C2", "relation": "SHADED", "value": None,
            "method": "case_analysis", "premises": ["R1"], "justification": "search",
        }
        with self.assertRaises(ValidationError):
            validate_move({"format": "LPB-Move/4", "status": "MOVES", "facts": [dict(base)]})
        with self.assertRaises(ValidationError):
            validate_move(
                {"format": "LPB-Move/4", "status": "MOVES",
                 "facts": [dict(base, assumption="R1C2 UNSHADED", case_depth=0)]}
            )

    def test_declared_search_is_screened_not_rejected(self) -> None:
        from puzzle_cot.scoring import STEPWISE_ACCEPT_VERDICTS, STEPWISE_REJECT_VERDICTS

        self.assertIn("DIVERGENT_SEARCH", STEPWISE_REJECT_VERDICTS)
        self.assertIn("MATCH_HUMAN_CASE", STEPWISE_ACCEPT_VERDICTS)
        self.assertNotIn("REJECT_DEPTH_3_PLUS", STEPWISE_ACCEPT_VERDICTS | STEPWISE_REJECT_VERDICTS)


class ClosureTwoTests(unittest.TestCase):
    """Section A declared methods: Closure/2 validates the declaration and
    scoring applies the strict engineered-idea standard to declared search."""

    def test_closure2_validates_declared_search(self) -> None:
        from puzzle_cot.validation import validate_closure

        obj = validate_closure(
            {
                "format": "LPB-Closure/2",
                "status": "DEDUCED",
                "facts": [
                    {"target": "R1C1", "relation": "SHADED", "value": None,
                     "justification": "Quota met in row 1."},
                    {"target": "R2C2", "relation": "UNSHADED", "value": None,
                     "method": "case_analysis", "assumption": "R2C2 SHADED",
                     "case_depth": 2, "justification": "Assuming shaded splits the region."},
                ],
            }
        )
        self.assertEqual(obj["facts"][0]["method"], "direct")
        with self.assertRaises(ValidationError):
            validate_closure({"format": "LPB-Closure/1", "status": "DEDUCED", "facts": []})

    def test_section_a_declared_search_never_provisionally_counts(self) -> None:
        from puzzle_cot.scoring import _section_a

        items = load_dataset(DATASET)
        item = json.loads(json.dumps(next(row for row in items if row["section"] == "A")))
        gold = item["gold"]["closure"]["facts"][0]
        trace = {
            "case_id": "case-strict",
            "parsed_response": {
                "format": "LPB-Closure/2",
                "status": "DEDUCED",
                "facts": [
                    {"target": gold["target"], "relation": gold["relation"], "value": gold["value"],
                     "method": "case_analysis", "assumption": "opposite state",
                     "case_depth": 4, "justification": "searched it"}
                ],
            },
        }
        metrics, queue = _section_a(item, trace, {})
        self.assertEqual(metrics["bin_counts"]["annotated"], 1)
        screen = metrics["fact_scores"][0]["justification_screen"]
        self.assertEqual(screen["method"], "case_analysis")
        self.assertFalse(screen["provisional_accept"])
        self.assertEqual(screen["strict_standard"], "engineered_idea")


class VerdictVocabularySyncTests(unittest.TestCase):
    """Queue records must advertise exactly the verdicts scoring will accept
    (round-4 defect: the queue still listed the retired depth vocabulary
    while scoring required the path-comparison verdicts)."""

    def test_queue_vocabulary_matches_scoring(self) -> None:
        from puzzle_cot.adjudication import queue_entry
        from puzzle_cot.scoring import STEPWISE_ACCEPT_VERDICTS, STEPWISE_REJECT_VERDICTS

        entry = queue_entry(
            case={"case_id": "c"}, kind="stepwise_justification",
            fact_key="R1C1|SHADED|null", payload={},
        )
        self.assertEqual(
            set(entry["allowed_verdicts"]),
            STEPWISE_ACCEPT_VERDICTS | STEPWISE_REJECT_VERDICTS,
        )


class PathViewTests(unittest.TestCase):
    """The path viewer must render stepwise and closure traces readably and
    tolerate historical formats without justifications."""

    def test_stepwise_path_renders_methods_and_outcomes(self) -> None:
        from puzzle_cot.pathview import format_case_path

        trace = {
            "item_id": "B-cave-001-full", "model_id": "sol-high", "modality": "text",
            "sample": 2, "mode": "stepwise", "status": "ok", "estimated_cost_usd": 1.5,
            "parsed_response": {
                "format": "LPB-Stepwise/1", "terminal": "solved", "progress": 1.0,
                "solved": True, "wrong_moves": 0,
            },
            "turns": [
                {
                    "turn": 0, "status": "ok",
                    "move": {
                        "status": "MOVES",
                        "facts": [
                            {"target": "R2C1", "relation": "UNSHADED", "value": None,
                             "method": "direct", "premises": ["R3"],
                             "justification": "Shading would overextend the 4-clue."},
                            {"target": "R1C2", "relation": "SHADED", "value": None,
                             "method": "case_analysis", "assumption": "R1C2 UNSHADED",
                             "case_depth": 3, "justification": "The L encloses a cell."},
                        ],
                    },
                    "accepted": ["R2C1|UNSHADED|null", "R1C2|SHADED|null"],
                    "wrong": [], "neutral": [], "redundant": [],
                },
                {"turn": 1, "status": "ok", "move": {"status": "STUCK", "facts": []},
                 "accepted": [], "wrong": [], "neutral": [], "redundant": []},
            ],
        }
        text = format_case_path(trace)
        self.assertIn("T00:", text)
        self.assertIn("[accepted] R2C1 UNSHADED   (direct)", text)
        self.assertIn("assume: R1C2 UNSHADED   chased links: 3", text)
        self.assertIn("why: The L encloses a cell.", text)
        self.assertIn("STUCK claimed", text)

    def test_move1_trace_without_justifications_still_renders(self) -> None:
        from puzzle_cot.pathview import format_case_path

        trace = {
            "item_id": "B", "model_id": "m", "modality": "text", "sample": 0,
            "mode": "stepwise", "status": "ok",
            "parsed_response": {"format": "LPB-Stepwise/1", "terminal": "solved",
                                "progress": 1.0, "solved": True, "wrong_moves": 0},
            "turns": [{"turn": 0, "status": "ok",
                       "move": {"status": "MOVES",
                                "facts": [{"target": "R1C1", "relation": "SHADED", "value": None}]},
                       "accepted": ["R1C1|SHADED|null"], "wrong": [], "neutral": [], "redundant": []}],
        }
        self.assertIn("[accepted] R1C1 SHADED", format_case_path(trace))


class QualityOfLifeTests(unittest.TestCase):
    """Color stays off when disabled, grids overlay correctly, cost tables
    aggregate and flag missing pricing, and adjudication sessions produce
    load_decisions-compatible rows without writing anything themselves."""

    def test_path_plain_output_has_no_ansi(self) -> None:
        from puzzle_cot.pathview import format_case_path

        trace = {
            "item_id": "B", "model_id": "m", "modality": "text", "sample": 0,
            "mode": "stepwise", "status": "ok", "estimated_cost_usd": 0.5,
            "parsed_response": {"format": "LPB-Stepwise/1", "terminal": "stuck",
                                "progress": 0.1, "solved": False, "wrong_moves": 0},
            "turns": [{"turn": 0, "status": "ok",
                       "move": {"status": "MOVES", "facts": [
                           {"target": "R1C1", "relation": "SHADED", "value": None,
                            "method": "case_analysis", "assumption": "R1C1 UNSHADED",
                            "case_depth": 2, "justification": "Assuming unshaded splits the region badly.",
                            "premises": ["R1"]}]},
                       "accepted": ["R1C1|SHADED|null"], "wrong": [], "neutral": [], "redundant": []}],
        }
        plain = format_case_path(trace, color=False, width=60)
        self.assertNotIn("\x1b[", plain)
        self.assertIn("(case_analysis)", plain)
        self.assertIn("chased links: 2", plain)
        colored = format_case_path(trace, color=True, width=60)
        self.assertIn("\x1b[", colored)

    def test_grid_overlay(self) -> None:
        from puzzle_cot.pathview import build_grid

        state = {"display": {"ascii_grid": "2 . .\n. . .\n. . 1"}}
        grid = build_grid(state, {"R1C2": "SHADED", "R2C1": "UNSHADED"})
        self.assertEqual(grid.split("\n")[0], "2 # .")
        self.assertEqual(grid.split("\n")[1], "o . .")
        self.assertEqual(grid.split("\n")[2], ". . 1")

    def test_cost_table_flags_missing_pricing(self) -> None:
        from puzzle_cot.reports import cost_table

        rows = [
            {"model_id": "m", "modality": "text", "section": "B", "format_failure": False,
             "estimated_cost_usd": 1.25, "usage": {"output_tokens": 100}, "latency_seconds": 10},
            {"model_id": "m", "modality": "text", "section": "B", "format_failure": True,
             "estimated_cost_usd": None, "usage": {"output_tokens": 50}, "latency_seconds": 5},
        ]
        table = cost_table(rows)
        self.assertIn("1.25", table)
        self.assertIn("no pricing block", table)
        self.assertIn("TOTAL", table)

    def test_adjudication_session_scripted(self) -> None:
        from puzzle_cot.adjudication import load_decisions
        from puzzle_cot.review import run_session

        entries = [
            {"decision_id": "d1", "kind": "stepwise_justification", "case_id": "c1",
             "fact_key": "R1C1|SHADED|null", "item_id": "B", "model_id": "m",
             "modality": "text", "sample": 0,
             "allowed_verdicts": ["MATCH_HUMAN_DIRECT", "DIVERGENT_SEARCH"],
             "payload": {"fact": {"justification": "reason"}}},
            {"decision_id": "d2", "kind": "stepwise_justification", "case_id": "c1",
             "fact_key": "R1C2|SHADED|null", "item_id": "B", "model_id": "m",
             "modality": "text", "sample": 0,
             "allowed_verdicts": ["MATCH_HUMAN_DIRECT", "DIVERGENT_SEARCH"],
             "payload": {"fact": {}}},
        ]
        answers = iter(["2", "searched where D05 applies", "q"])
        output: list[str] = []
        decisions = run_session(entries, {}, lambda _prompt: next(answers), output.append)
        self.assertEqual(len(decisions), 1)
        self.assertEqual(decisions[0]["verdict"], "DIVERGENT_SEARCH")
        self.assertEqual(decisions[0]["decision_id"], "d1")
        self.assertIn("note", decisions[0])
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "d.jsonl"
            write_jsonl(path, decisions)
            loaded = load_decisions(path)
            self.assertIn("d1", loaded)

    def test_session_skips_already_decided(self) -> None:
        from puzzle_cot.review import run_session

        entries = [{"decision_id": "d1", "allowed_verdicts": ["MATCH_HUMAN_DIRECT"],
                    "payload": {"fact": {}}, "kind": "stepwise_justification",
                    "case_id": "c", "fact_key": "k", "item_id": "B", "model_id": "m",
                    "modality": "text", "sample": 0}]
        output: list[str] = []
        decisions = run_session(entries, {"d1": {"verdict": "MATCH_HUMAN_DIRECT"}},
                                lambda _p: "q", output.append)
        self.assertEqual(decisions, [])
        self.assertIn("0 undecided", output[0])


class PuzzleViewTests(unittest.TestCase):
    """The dataset viewer must render authored puzzles and gold solutions
    without color leakage, keep side-by-side columns aligned, and handle
    every section's gold shape."""

    def test_puzzle_and_solution_views(self) -> None:
        from puzzle_cot.puzzleview import format_item

        item = next(row for row in load_dataset(DATASET) if row["section"] == "B")
        puzzle = format_item(item, view="puzzle", color=False)
        self.assertIn(item["item_id"], puzzle)
        self.assertNotIn("\x1b[", puzzle)

        solution = format_item(item, view="solution", color=False)
        self.assertIn("solution", solution)
        # Gold carries at least one shaded cell, so the overlay must differ
        # from the authored view and must render a shaded glyph.
        self.assertIn("#", solution)
        self.assertNotEqual(puzzle, solution)

        colored = format_item(item, view="solution", color=True)
        self.assertIn("\x1b[", colored)

    def test_side_by_side_alignment(self) -> None:
        """Column alignment is computed on uncolored text, so ragged left
        rows must still put the right column at a single column index."""
        from puzzle_cot.puzzleview import _side_by_side

        # A distinctive gap makes the column boundary unambiguous: a
        # whitespace gap is indistinguishable from left-column padding, so
        # asserting on exact rows is both stricter and clearer than
        # searching for the separator.
        ragged = _side_by_side("a\nlonger", "1\n2", "puzzle", "solution", gap="|")
        self.assertEqual(ragged[1], "a     |1")
        self.assertEqual(ragged[2], "longer|2")
        self.assertEqual(ragged[0], "puzzle|solution")

        even = _side_by_side("ab\ncd", "12\n34", "L", "R", gap="  ")
        self.assertEqual(even[1], "ab  12")
        self.assertEqual(even[2], "cd  34")
        self.assertEqual({len(row) for row in even[1:]}, {6})

    def test_both_view_renders_both_columns(self) -> None:
        from puzzle_cot.puzzleview import format_item

        item = next(row for row in load_dataset(DATASET) if row["section"] == "B")
        both = format_item(item, view="both", color=False)
        self.assertIn("puzzle", both)
        self.assertIn("solution", both)

    def test_rules_flag_and_item_summaries(self) -> None:
        from puzzle_cot.puzzleview import format_item, item_summaries

        items = load_dataset(DATASET)
        item = items[0]
        with_rules = format_item(item, view="puzzle", rules=True, color=False)
        self.assertIn("rules", with_rules)
        self.assertIn(item["state"]["rules"][0]["id"], with_rules)
        rows = item_summaries(items, color=False)
        self.assertEqual(len(rows), len(items))
        self.assertIn(str(items[0]["item_id"]), "\n".join(rows))

    def test_section_a_closure_and_section_c_diagnosis(self) -> None:
        from puzzle_cot.puzzleview import format_item

        items = load_dataset(DATASET)
        section_a = next((row for row in items if row["section"] == "A"), None)
        if section_a is not None:
            self.assertIn("closure", format_item(section_a, view="solution", color=False))
            self.assertIn("underlying", format_item(section_a, view="full", color=False))
        section_c = next((row for row in items if row["section"] == "C"), None)
        if section_c is not None:
            self.assertIn("gold diagnosis", format_item(section_c, view="solution", color=False))


class GridGlyphTests(unittest.TestCase):
    """Deduced-unshaded cells must be visually distinct from undetermined
    ones (a middle dot was indistinguishable from '.' at terminal font
    sizes), and both viewers must share one glyph vocabulary."""

    def test_unshaded_glyph_differs_from_unknown(self) -> None:
        from puzzle_cot.pathview import GLYPH_SHADED, GLYPH_UNKNOWN, GLYPH_UNSHADED

        self.assertNotEqual(GLYPH_UNSHADED, GLYPH_UNKNOWN)
        self.assertNotEqual(GLYPH_UNSHADED, GLYPH_SHADED)
        self.assertEqual(len({GLYPH_SHADED, GLYPH_UNSHADED, GLYPH_UNKNOWN}), 3)

    def test_both_viewers_use_the_same_glyphs(self) -> None:
        from puzzle_cot import pathview, puzzleview
        from puzzle_cot.pathview import GLYPH_UNSHADED

        self.assertIs(puzzleview.colorize_grid, pathview.colorize_grid)
        state = {"display": {"ascii_grid": "1 .\n. ."}}
        grid = pathview.build_grid(state, {"R2C1": "UNSHADED", "R2C2": "SHADED"})
        self.assertEqual(grid.split("\n")[1], f"{GLYPH_UNSHADED} #")

    def test_final_position_block_carries_legend(self) -> None:
        from puzzle_cot.pathview import GRID_LEGEND, Painter, _grid_block

        state = {"display": {"ascii_grid": "1 .\n. ."}}
        with_legend = _grid_block(state, {"R2C2": "SHADED"}, Painter(False))
        self.assertTrue(with_legend[-1].strip().startswith("#"))
        self.assertIn("unshaded", with_legend[-1])
        without = _grid_block(state, {"R2C2": "SHADED"}, Painter(False), legend=False)
        self.assertEqual(len(without), 2)
        self.assertNotIn(GRID_LEGEND, "\n".join(without))


class BatchingPromptTests(unittest.TestCase):
    """Prompt/7 asks for exhaustive sweeps while keeping the anti-abstention
    guard and the guess guard, and the fact cap defaults to 20 everywhere."""

    def test_stepwise_task_requests_exhaustion_with_guards(self) -> None:
        from puzzle_cot.prompts import task_for_section

        task = task_for_section("B", stepwise=True, max_facts=20)
        self.assertIn("up to 20 facts", task)
        self.assertIn("recorded as an error", task)
        self.assertIn("STUCK", task)
        # Prompt/9 is satisficing, not exhaustive: the completeness demand
        # drove 50-77 minute calls at high effort, and the anti-search
        # preference suppressed the deep searches that produced the only
        # solve. Both must stay out.
        self.assertNotIn("Sweep the whole grid", task)
        self.assertNotIn("prefer a chain of short direct steps", task)
        self.assertIn("completeness is not required", task)

    def test_fact_cap_default_is_twenty(self) -> None:
        from puzzle_cot.runner import validate_run_config

        config = validate_run_config(
            {
                "models": [{"id": "m", "provider": "fixture", "responses": "x"}],
                "run": {"section_b_mode": "stepwise"},
            }
        )
        self.assertEqual(config["run"]["stepwise"]["max_facts_per_turn"], 20)
        self.assertEqual(config["run"]["prompt_version"], "LPB-Prompt/9")


class SequentialChainingTests(unittest.TestCase):
    """Move/4: facts are processed in order so a chain can build within one
    response, and the first wrong fact discards the remainder unscored
    rather than counting them as errors."""

    def test_prompt_requests_ordered_chaining(self) -> None:
        from puzzle_cot.prompts import task_for_section

        task = task_for_section("B", stepwise=True, max_facts=20)
        self.assertIn("LPB-Move/4", task)
        self.assertIn("in the order you deduce them", task)
        self.assertIn("discarded unscored", task)
        self.assertNotIn("without using another fact from the same response", task)
        self.assertIn("any depth of hypothetical search is permitted", task)

    def test_wrong_fact_discards_the_remainder(self) -> None:
        items = [row for row in load_dataset(DATASET) if row["section"] == "B"]
        solution = items[0]["gold"]["solution"]["facts"]
        good, later = solution[0], solution[1]
        wrong = dict(later)
        wrong["relation"] = "SHADED" if later["relation"] == "UNSHADED" else "UNSHADED"
        rows = [
            {
                "item_id": items[0]["item_id"], "sample": 0, "modality": "text", "turn": 0,
                "response": json.dumps({
                    "format": "LPB-Move/4", "status": "MOVES",
                    "facts": [
                        dict(good, method="direct", premises=["R1"], justification="first."),
                        dict(wrong, method="direct", premises=["R1"], justification="wrong one."),
                        dict(later, method="direct", premises=["R1"], justification="never reached."),
                    ],
                }),
                "usage": {"input_tokens": 10, "output_tokens": 10},
            }
        ]
        with tempfile.TemporaryDirectory() as temporary:
            fixtures = Path(temporary) / "chain.jsonl"
            write_jsonl(fixtures, rows)
            config = validate_run_config({
                "models": [{"id": "fixture-model", "provider": "fixture",
                            "responses": str(fixtures), "modalities": ["text"]}],
                "run": {"modalities": ["text"], "samples": 1, "retries": 0,
                        "sections": ["B"], "splits": ["pilot"], "section_b_mode": "stepwise"},
            })
            asyncio.run(run_evaluation(items, config, temporary))
            trace = read_jsonl(Path(temporary) / "results.jsonl")[0]
            parsed = trace["parsed_response"]
            turn = trace["turns"][0]
            good_key = f"{good['target']}|{good['relation']}|null"
            wrong_key = f"{wrong['target']}|{wrong['relation']}|null"
            later_key = f"{later['target']}|{later['relation']}|null"
            # The first fact is processed normally - accepted when it is a
            # new solution placement, redundant when the fixture already has
            # it established - so assert only that it was scored, not which
            # bin it landed in. The invariant under test is the halt.
            self.assertIn(good_key, turn["accepted"] + turn["redundant"])
            self.assertIn(wrong_key, turn["wrong"])
            self.assertEqual(turn["discarded"], [later_key])
            self.assertEqual(parsed["wrong_moves"], 1)
            self.assertEqual(parsed["discarded_moves"], 1)


class DifficultyScalingTests(unittest.TestCase):
    """Difficulty is an integer 1-10 and, when scale factors are set, drives
    per-case stepwise ceilings with the flat max_* values as absolute caps."""

    def test_difficulty_must_be_one_to_ten_integer(self) -> None:
        from puzzle_cot.validation import validate_item

        item = json.loads(json.dumps(load_dataset(DATASET)[0]))
        item["tags"]["difficulty"] = 7
        validate_item(item)
        for bad in ("average", 0, 11, 4.5, True):
            item["tags"]["difficulty"] = bad
            with self.assertRaises(ValidationError):
                validate_item(item)

    def test_ceilings_scale_with_difficulty_and_respect_caps(self) -> None:
        from puzzle_cot.runner import _case_ceilings

        config = {
            "max_cost_usd_per_case": 12.0,
            "max_elapsed_seconds_per_case": 5400,
            "max_turns": 60,
            "cost_usd_per_difficulty": 1.5,
            "seconds_per_difficulty": 1200,
            "turns_per_difficulty": 10,
        }
        four = _case_ceilings({"tags": {"difficulty": 4}}, config)
        self.assertEqual(four["cost"], 6.0)
        self.assertEqual(four["seconds"], 4800)
        self.assertEqual(four["turns"], 40)
        # A difficulty-10 item would scale past the flat caps, which bind.
        ten = _case_ceilings({"tags": {"difficulty": 10}}, config)
        self.assertEqual(ten["cost"], 12.0)
        self.assertEqual(ten["seconds"], 5400)
        self.assertEqual(ten["turns"], 60)
        # No difficulty: flat ceilings unchanged.
        none = _case_ceilings({"tags": {}}, config)
        self.assertEqual(none["cost"], 12.0)
        self.assertEqual(none["turns"], 60)

    def test_scaling_is_opt_in(self) -> None:
        from puzzle_cot.runner import _case_ceilings

        config = {
            "max_cost_usd_per_case": 1.0, "max_elapsed_seconds_per_case": 900,
            "max_turns": 15, "cost_usd_per_difficulty": None,
            "seconds_per_difficulty": None, "turns_per_difficulty": None,
        }
        flat = _case_ceilings({"tags": {"difficulty": 9}}, config)
        self.assertEqual(flat["cost"], 1.0)
        self.assertEqual(flat["turns"], 15)


class WorkingNotesTests(unittest.TestCase):
    """Notes are off by default (frozen behaviour unchanged), appear in the
    prompt only when enabled, and are validated as an optional string."""

    def test_notes_absent_from_prompt_by_default(self) -> None:
        from puzzle_cot.prompts import build_prompt, task_for_section

        item = next(row for row in load_dataset(DATASET) if row["section"] == "B")
        plain = build_prompt(item, stepwise=True, max_facts=20)
        self.assertNotIn("notes", plain.lower().split("input state")[0])
        self.assertNotIn("YOUR NOTES", plain)
        self.assertNotIn("notebook", task_for_section("B", stepwise=True))

    def test_notes_instruction_and_carry_when_enabled(self) -> None:
        from puzzle_cot.prompts import build_prompt

        item = next(row for row in load_dataset(DATASET) if row["section"] == "B")
        enabled = build_prompt(item, stepwise=True, max_facts=20, notes_chars=1200,
                               notes="2x2 checkerboards are impossible here.")
        self.assertIn("notebook", enabled)
        self.assertIn("under 1200 characters", enabled)
        self.assertIn("YOUR NOTES", enabled)
        self.assertIn("2x2 checkerboards", enabled)
        self.assertIn("never be cited as a premise", enabled)
        # Notes/2 asks for technique and leads and bans rule restatement.
        self.assertIn("Do not restate or reframe the rules", enabled)
        self.assertIn("leads", enabled)
        # Notes/3 makes the field expected rather than optional, with an
        # explicit fallback, after Notes/2 produced no notes at all.
        self.assertIn("on every turn", enabled)
        self.assertIn("unchanged when you do not", enabled)
        # No domain technique may appear in the instruction itself, or a
        # model echoing it would be indistinguishable from one discovering it.
        for leak in ("checkerboard", "connectivity", "parity", "uniqueness", "enclos"):
            self.assertNotIn(leak, enabled.split("INPUT STATE")[0].lower())

    def test_config_defaults_notes_off_and_validates(self) -> None:
        from puzzle_cot.runner import validate_run_config

        config = validate_run_config({
            "models": [{"id": "m", "provider": "fixture", "responses": "x"}],
            "run": {"section_b_mode": "stepwise"},
        })
        self.assertFalse(config["run"]["stepwise"]["allow_notes"])
        self.assertEqual(config["run"]["stepwise"]["notes_max_chars"], 1200)
        with self.assertRaises(ValidationError):
            validate_run_config({
                "models": [{"id": "m", "provider": "fixture", "responses": "x"}],
                "run": {"section_b_mode": "stepwise", "stepwise": {"allow_notes": "yes"}},
            })

    def test_move_notes_field_is_optional_and_typed(self) -> None:
        from puzzle_cot.validation import validate_move

        base = {"format": "LPB-Move/4", "status": "MOVES", "facts": [
            {"target": "R1C1", "relation": "SHADED", "value": None,
             "premises": ["R1"], "justification": "because."}]}
        self.assertIsNone(validate_move(dict(base)).get("notes"))
        self.assertEqual(validate_move(dict(base, notes="keep going"))["notes"], "keep going")
        with self.assertRaises(ValidationError):
            validate_move(dict(base, notes=["a", "b"]))


class PerModelNotesOverrideTests(unittest.TestCase):
    """One run can carry a notes arm and a no-notes arm of the same model."""

    def test_model_level_allow_notes_validates(self) -> None:
        from puzzle_cot.runner import validate_run_config

        config = validate_run_config({
            "models": [
                {"id": "a", "provider": "fixture", "responses": "x", "allow_notes": True},
                {"id": "b", "provider": "fixture", "responses": "x", "allow_notes": False},
            ],
            "run": {"section_b_mode": "stepwise"},
        })
        self.assertTrue(config["models"][0]["allow_notes"])
        self.assertFalse(config["run"]["stepwise"]["allow_notes"])
        with self.assertRaises(ValidationError):
            validate_run_config({
                "models": [{"id": "a", "provider": "fixture", "responses": "x", "allow_notes": "yes"}],
                "run": {"section_b_mode": "stepwise"},
            })


class NotesDisplayTests(unittest.TestCase):
    """The path viewer shows a notebook when it changes, and with show_notes
    also shows it on turns where it was carried unchanged."""

    def _trace(self) -> dict:
        def turn(number: int, notes: str | None) -> dict:
            row = {"turn": number, "status": "ok",
                   "move": {"status": "MOVES", "facts": [
                       {"target": f"R1C{number + 1}", "relation": "SHADED", "value": None,
                        "method": "direct", "premises": ["R1"], "justification": "because."}]},
                   "accepted": [f"R1C{number + 1}|SHADED|null"],
                   "wrong": [], "neutral": [], "redundant": [], "discarded": []}
            if notes is not None:
                row["notes"] = notes
            return row

        return {
            "item_id": "B", "model_id": "m", "modality": "text", "sample": 0,
            "mode": "stepwise", "status": "ok", "estimated_cost_usd": 1.0,
            "parsed_response": {"format": "LPB-Stepwise/1", "terminal": "stalled",
                                "progress": 0.1, "solved": False, "wrong_moves": 0},
            "turns": [turn(0, "first idea"), turn(1, "first idea"), turn(2, "second idea")],
        }

    def test_notes_shown_on_change_only_by_default(self) -> None:
        from puzzle_cot.pathview import format_case_path

        text = format_case_path(self._trace(), color=False, width=200)
        self.assertEqual(text.count("notes: first idea"), 1)
        self.assertIn("notes: second idea", text)
        self.assertNotIn("unchanged", text)

    def test_show_notes_marks_unchanged_turns(self) -> None:
        from puzzle_cot.pathview import format_case_path

        text = format_case_path(self._trace(), color=False, width=200, show_notes=True)
        self.assertIn("notes (unchanged): first idea", text)
        self.assertIn("notes: second idea", text)
