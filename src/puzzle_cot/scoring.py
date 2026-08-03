"""FILE PURPOSE: convert immutable traces into benchmark metrics and review work.

This module implements the measurement logic that operationalizes the spec's
central distinction between correct conclusions and verifiable deductive
justification. Section A assertions are placed into the three required bins,
raw and legible recall are kept separate, justification-budget heuristics are
labeled provisional, and every semantic judgment is emitted as a deterministic
human adjudication task. Section B delegates completed assignments to a named
verifier; reviewable stepwise traces additionally separate raw solution-
consistent progress from depth-adjudicated progress and the uncontaminated
legible prefix. It also preserves budget-censored terminal flags so aggregate
success rates cannot hide cases stopped for operational reasons. Section C
scores labels, screens class-specific certificate structure, and queues
semantic certificate review.

Scoring is deliberately repeatable and side-effect free with respect to raw
traces: it writes derived item scores, a replaceable adjudication queue, and
aggregate metrics. Reviewed primary metrics stay ``null`` while required human
decisions are missing, preventing pending review from looking like model
failure. Aggregation exposes model/modality totals plus family, ruleset,
difficulty, and technique strata. Changes here directly alter reported research
results and therefore require tests, version review, and comment updates.
"""

from __future__ import annotations

import math
import re
from collections import defaultdict
from pathlib import Path
from statistics import fmean
from typing import Any

from .adjudication import decision_id, load_decisions, queue_entry
from .facts import CELL_RE, EDGE_RE, AtomicFact
from .io import read_jsonl, write_json, write_jsonl
from .validation import load_dataset
from .verifiers import resolve_verifier

SEARCH_MARKERS = re.compile(
    r"\b(assum(?:e|ing)|suppose|case split|bifurcat|try(?:ing)? (?:all|each)|exhaustive|derive a contradiction)\b",
    flags=re.IGNORECASE,
)


# ---------------------------------------------------------------------------
# PROVISIONAL JUSTIFICATION TRIAGE
#
# Sentence counting and search-language detection cheaply route likely budget
# violations, but they cannot establish logical sufficiency. Their outputs are
# always named ``provisional_*`` and never substitute for the constructor's
# ACCEPT/REJECT decision in the primary legible-recall metric.
# ---------------------------------------------------------------------------


def sentence_count(text: str) -> int:
    chunks = [part for part in re.split(r"(?<=[.!?])(?:\s+|$)", text.strip()) if part.strip()]
    return max(1, len(chunks)) if text.strip() else 0


def justification_screen(text: str, budget: int = 3) -> dict[str, Any]:
    count = sentence_count(text)
    return {
        "sentence_count": count,
        "within_sentence_budget": 0 < count <= budget,
        "search_language_detected": bool(SEARCH_MARKERS.search(text)),
        "provisional_accept": 0 < count <= budget and not SEARCH_MARKERS.search(text),
    }


def _target_out_of_bounds(fact: AtomicFact, size: dict[str, Any]) -> bool:
    """True only for standard cell/edge targets that exceed the declared grid.

    A target that matches neither canonical pattern may be a family-specific
    identifier declared in the legend, so it is left for Bin-3 adjudication
    rather than auto-rejected. A coordinate that parses but lies outside the
    grid can never be entailed and is verifiably wrong without human review.
    """
    rows, cols = size["rows"], size["cols"]
    cell = CELL_RE.match(fact.target)
    if cell:
        return int(cell.group(1)) > rows or int(cell.group(2)) > cols
    edge = EDGE_RE.match(fact.target)
    if edge:
        coordinates = [int(edge.group(index)) for index in range(1, 5)]
        return coordinates[0] > rows or coordinates[2] > rows or coordinates[1] > cols or coordinates[3] > cols
    return False


def _section_a(
    item: dict[str, Any], trace: dict[str, Any], decisions: dict[str, dict[str, Any]]
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Apply three-bin closure scoring and create unresolved review records.

    Exact annotated keys are Bin 1. Assertions explicitly contradicting the
    known unique solution are automatic Bin 2. Remaining assertions are Bin 3
    and cannot count as correct until a human decides FORCED versus LUCKY_GUESS.
    Each recovered annotated fact separately requires justification review.
    """
    response = trace["parsed_response"]
    gold_facts = [AtomicFact.from_dict(row) for row in item["gold"]["closure"]["facts"]]
    solution_facts = [AtomicFact.from_dict(row) for row in item["gold"]["solution_facts"]]
    budget = item.get("tags", {}).get("justification_budget", 3)
    size = item["state"]["size"]
    gold_keys = {fact.key() for fact in gold_facts}
    asserted_rows = response["facts"]
    asserted = [AtomicFact.from_dict(row) for row in asserted_rows]
    asserted_keys = {fact.key() for fact in asserted}
    raw_hits = gold_keys & asserted_keys
    bin_counts = {"annotated": 0, "wrong": 0, "unannotated_consistent": 0}
    accepted_justifications = 0
    provisional_accepted = 0
    forced_bin3 = 0
    pending_bin3 = 0
    pending_justifications = 0
    queue: list[dict[str, Any]] = []
    fact_scores: list[dict[str, Any]] = []
    for row, fact in zip(asserted_rows, asserted):
        key = fact.key()
        detail: dict[str, Any] = {"fact_key": key}
        if key in gold_keys:
            detail["bin"] = 1
            bin_counts["annotated"] += 1
            # Section A judges declared search harshly by design: the state
            # is engineered so a direct idea exists, so a case_analysis fact
            # never provisionally counts toward idea-found (legible) recall
            # even though it stays banked in raw recall. Human review can
            # still verdict MATCH_HUMAN_CASE where the annotated idea is
            # itself case-shaped. (Decision log, 2026-08-02.)
            if row.get("method", "direct") == "case_analysis":
                screen = {
                    "method": "case_analysis",
                    "declared_case_depth": row.get("case_depth"),
                    "assumption_present": bool(str(row.get("assumption", "")).strip()),
                    "provisional_accept": False,
                    "strict_standard": "engineered_idea",
                }
            else:
                screen = justification_screen(row["justification"], budget)
                screen["method"] = "direct"
            detail["justification_screen"] = screen
            provisional_accepted += int(screen["provisional_accept"])
            adjudication_key = decision_id(trace["case_id"], "justification", key)
            decision = decisions.get(adjudication_key)
            if decision:
                detail["justification_verdict"] = decision["verdict"]
                accepted_justifications += decision["verdict"] == "ACCEPT"
            else:
                pending_justifications += 1
                queue.append(
                    queue_entry(
                        case=trace,
                        kind="justification",
                        fact_key=key,
                        payload={
                            "fact": row,
                            "gold_fact": next(row for row in item["gold"]["closure"]["facts"] if AtomicFact.from_dict(row).key() == key),
                            "screen": screen,
                        },
                    )
                )
        elif any(fact.contradicts(solution) for solution in solution_facts):
            detail["bin"] = 2
            bin_counts["wrong"] += 1
        elif _target_out_of_bounds(fact, size):
            # A parsed cell/edge coordinate outside the declared grid is
            # verifiably wrong without adjudication: no such object exists in
            # the puzzle. Routing it to Bin 3 would waste a human decision and
            # understate overreach.
            detail["bin"] = 2
            detail["reason"] = "target_out_of_bounds"
            bin_counts["wrong"] += 1
        else:
            detail["bin"] = 3
            bin_counts["unannotated_consistent"] += 1
            adjudication_key = decision_id(trace["case_id"], "bin3", key)
            decision = decisions.get(adjudication_key)
            if decision:
                detail["bin3_verdict"] = decision["verdict"]
                forced_bin3 += decision["verdict"] == "FORCED"
            else:
                pending_bin3 += 1
                queue.append(
                    queue_entry(
                        case=trace,
                        kind="bin3",
                        fact_key=key,
                        payload={"fact": row, "known_solution_facts": item["gold"]["solution_facts"]},
                    )
                )
        fact_scores.append(detail)
    details_by_key = {row["fact_key"]: row for row in fact_scores}
    technique_counts: dict[str, dict[str, int]] = defaultdict(lambda: {"gold": 0, "raw": 0, "legible": 0, "pending": 0})
    fallback_techniques = item.get("tags", {}).get("taxonomy", [])
    for gold_row in item["gold"]["closure"]["facts"]:
        key = AtomicFact.from_dict(gold_row).key()
        techniques = gold_row.get("technique_ids", fallback_techniques)
        for technique in techniques:
            counts = technique_counts[technique]
            counts["gold"] += 1
            if key in raw_hits:
                counts["raw"] += 1
                verdict = details_by_key[key].get("justification_verdict")
                counts["legible"] += verdict == "ACCEPT"
                counts["pending"] += verdict is None
    technique_scores = {
        technique: {
            "raw_recall": counts["raw"] / counts["gold"],
            "legible_recall": (
                counts["legible"] / counts["gold"] if counts["pending"] == 0 else None
            ),
            "gold_facts": counts["gold"],
        }
        for technique, counts in sorted(technique_counts.items())
    }
    denominator = len(gold_keys)
    asserted_count = len(asserted_keys)
    precision_lower = (len(raw_hits) + forced_bin3) / asserted_count if asserted_count else 1.0
    precision_upper = (
        (len(raw_hits) + forced_bin3 + pending_bin3) / asserted_count if asserted_count else 1.0
    )
    gold_empty = denominator == 0
    abstention_correct = (response["status"] == "NO_PROVABLE_FACTS") == gold_empty
    strict_legible = (
        accepted_justifications / denominator if denominator else float(abstention_correct)
    ) if pending_justifications == 0 else None
    return (
        {
            "raw_recall": len(raw_hits) / denominator if denominator else float(abstention_correct),
            "legible_recall": strict_legible,
            "provisional_legible_recall": provisional_accepted / denominator if denominator else float(abstention_correct),
            "legibility_gap": (
                (len(raw_hits) - accepted_justifications) / denominator if denominator else 0.0
            ) if pending_justifications == 0 else None,
            "closure_precision_lower": precision_lower,
            "closure_precision_upper": precision_upper,
            "overreach_rate": bin_counts["wrong"] / asserted_count if asserted_count else 0.0,
            "abstention_correct": abstention_correct,
            "bin_counts": bin_counts,
            "pending_justifications": pending_justifications,
            "pending_bin3": pending_bin3,
            "adjudication_complete": pending_justifications == 0 and pending_bin3 == 0,
            "fact_scores": fact_scores,
            "technique_scores": technique_scores,
        },
        queue,
    )


# ---------------------------------------------------------------------------
# SECTION-SPECIFIC SCORERS
#
# Section B is intentionally thin because genre rule knowledge belongs in named
# verifier plug-ins. Section C performs only structural certificate checks
# automatically; semantic truth remains an auditable decision just as it does
# for novel Section A explanations.
# ---------------------------------------------------------------------------


# Path-comparison verdict vocabulary (decision log 2026-08-02): adjudication
# classifies each accepted fact against the constructor-annotated human path
# rather than accepting/rejecting by depth. MATCH_HUMAN_DIRECT and
# ALTERNATE_DIRECT are human-comparable deduction; MATCH_HUMAN_CASE is
# case analysis where the human path also uses one; DIVERGENT_SEARCH is an
# honestly declared search where a direct human argument exists (the
# headline hand-marked divergence); INVALID_DIRECT_CLAIM is a stated reason
# that does not entail the fact (the faithfulness bin). Nothing here voids
# raw progress - these verdicts partition it.
STEPWISE_ACCEPT_VERDICTS = {"MATCH_HUMAN_DIRECT", "ALTERNATE_DIRECT", "MATCH_HUMAN_CASE"}
STEPWISE_REJECT_VERDICTS = {"DIVERGENT_SEARCH", "INVALID_DIRECT_CLAIM"}


def _section_b(
    item: dict[str, Any], trace: dict[str, Any], decisions: dict[str, dict[str, Any]]
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    response = trace["parsed_response"]
    if response.get("format") == "LPB-Stepwise/1":
        # The runner banks solution-consistent facts online so execution stays
        # automatic. Scoring then asks a human whether each *new* accepted move
        # has an honest depth-1 justification, an exceptional accepted depth-2
        # link, or a forbidden/invalid explanation. Primary legible metrics are
        # null until every such decision exists. The legible prefix stops before
        # the first turn containing a rejected explanation because later turns
        # were shown a state that depends on that unaccepted link.
        # Redundant proposals are already depth 0 (supplied or previously
        # banked). Include them in the proposal denominator for error-rate
        # context, but never queue or credit them as new shallow deductions.
        redundant_moves = response.get("redundant_moves", 0)
        moves_total = (
            response["accepted_moves"]
            + response["wrong_moves"]
            + response["neutral_moves"]
            + redundant_moves
        )
        expected = response["expected_moves"]
        seen: set[str] = set()
        reviewed: list[dict[str, Any]] = []
        queue: list[dict[str, Any]] = []
        for turn in trace.get("turns", []):
            accepted_keys = set(turn.get("accepted", []))
            for row in turn.get("move", {}).get("facts", []):
                fact = AtomicFact.from_dict(row)
                key = fact.key()
                if key not in accepted_keys or key in seen:
                    continue
                seen.add(key)
                justification = row.get("justification", "")
                premises = row.get("premises", [])
                # Provisional screening by declared method (Move/3): direct
                # claims get the three-sentence screen as before; declared
                # case analysis is honest search and is never screened for
                # brevity - its provisional record is the declaration itself
                # (assumption + case_depth), and the human path comparison
                # decides whether it diverges from the annotated human path.
                method = row.get("method", "direct")
                if method == "case_analysis":
                    screen = {
                        "method": "case_analysis",
                        "declared_case_depth": row.get("case_depth"),
                        "assumption_present": bool(str(row.get("assumption", "")).strip()),
                        "provisional_accept": bool(str(row.get("assumption", "")).strip()),
                    }
                else:
                    screen = justification_screen(justification, 3)
                    screen["method"] = "direct"
                adjudication_key = decision_id(trace["case_id"], "stepwise_justification", key)
                decision = decisions.get(adjudication_key)
                verdict = decision.get("verdict") if decision else None
                if verdict is not None and verdict not in STEPWISE_ACCEPT_VERDICTS | STEPWISE_REJECT_VERDICTS:
                    raise ValueError(f"invalid stepwise justification verdict {verdict!r}")
                detail = {
                    "turn": turn["turn"],
                    "fact_key": key,
                    "fact": row,
                    "sentence_budget": 3,
                    "justification_screen": screen,
                    "verdict": verdict,
                }
                reviewed.append(detail)
                if decision is None:
                    queue.append(
                        queue_entry(
                            case=trace,
                            kind="stepwise_justification",
                            fact_key=key,
                            payload={
                                "turn": turn["turn"],
                                "fact": row,
                                "artifact_complete": bool(justification.strip()) and bool(premises),
                                "comparison_policy": {
                                    "task": "classify the declared method against the annotated human path",
                                    "verdicts": "MATCH_HUMAN_DIRECT | ALTERNATE_DIRECT | MATCH_HUMAN_CASE | DIVERGENT_SEARCH | INVALID_DIRECT_CLAIM",
                                    "note": "divergence and invalid claims partition raw progress; they never void the banked fact",
                                },
                                "screen": screen,
                            },
                        )
                    )

        pending = sum(detail["verdict"] is None for detail in reviewed)
        legible_count = sum(detail["verdict"] in STEPWISE_ACCEPT_VERDICTS for detail in reviewed)
        prefix_count = 0
        if not pending:
            details_by_turn: dict[int, list[dict[str, Any]]] = defaultdict(list)
            for detail in reviewed:
                details_by_turn[detail["turn"]].append(detail)
            for turn in trace.get("turns", []):
                details = details_by_turn.get(turn["turn"], [])
                if any(detail["verdict"] in STEPWISE_REJECT_VERDICTS for detail in details):
                    break
                prefix_count += sum(detail["verdict"] in STEPWISE_ACCEPT_VERDICTS for detail in details)

        metrics = {
            "solved": response["solved"],
            "clean_solve": response["clean_solve"],
            "progress": response["progress"],
            "raw_progress": response["progress"],
            "terminal": response["terminal"],
            "budget_limited": response.get(
                "budget_limited", response["terminal"] in {"cost_budget", "time_budget", "max_turns"}
            ),
            "turn_count": response["turn_count"],
            "accepted_moves": response["accepted_moves"],
            "wrong_moves": response["wrong_moves"],
            "neutral_moves": response["neutral_moves"],
            "redundant_moves": redundant_moves,
            # Facts listed after the first wrong fact of a response, dropped
            # unscored under ordered prefix acceptance. Never errors, but a
            # direct measure of work wasted to truncation, which rises with
            # the wrong-move rate and is worth watching at campaign scale.
            "discarded_moves": response.get("discarded_moves", 0),
            "wrong_move_rate": response["wrong_moves"] / moves_total if moves_total else 0.0,
            "legible_progress": None if pending else (legible_count / expected if expected else 1.0),
            "legible_prefix_progress": None if pending else (prefix_count / expected if expected else 1.0),
            "legible_solved": None if pending else response["solved"] and legible_count == expected,
            "pending_stepwise_justifications": pending,
            "adjudication_complete": pending == 0,
            "move_scores": reviewed,
        }
        return metrics, queue
    verifier = resolve_verifier(item["gold"]["verifier"])
    result = verifier(item, response)
    metrics = result.as_dict()
    metrics["raw_progress"] = metrics["progress"]
    metrics["budget_limited"] = False
    return metrics, []


def certificate_screen(diagnosis: dict[str, Any]) -> dict[str, Any]:
    label = diagnosis["label"]
    cert = diagnosis["certificate"]
    structural = {
        "SOLVABLE": len(cert["witnesses"]) >= 1,
        "MULTIPLE": len({str(witness) for witness in cert["witnesses"]}) >= 2 and len(cert["fact_refs"]) >= 1,
        "NONE": len(cert["rule_refs"]) + len(cert["fact_refs"]) >= 1,
        "CONTRADICTORY": len(cert["rule_refs"]) >= 1 and len(cert["fact_refs"]) >= 1,
    }[label]
    return {"structurally_complete": structural, "has_summary": bool(cert["summary"].strip())}


def _section_c(
    item: dict[str, Any], trace: dict[str, Any], decisions: dict[str, dict[str, Any]]
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    response = trace["parsed_response"]
    gold = item["gold"]["diagnosis"]
    label_correct = response["label"] == gold["label"]
    screen = certificate_screen(response)
    queue: list[dict[str, Any]] = []
    verdict = None
    pending = False
    if label_correct and screen["structurally_complete"]:
        key = decision_id(trace["case_id"], "certificate")
        decision = decisions.get(key)
        if decision:
            verdict = decision["verdict"]
        else:
            pending = True
            queue.append(
                queue_entry(
                    case=trace,
                    kind="certificate",
                    payload={"response": response, "gold_certificate": gold["certificate"]},
                )
            )
    confabulated_unique = gold["label"] in {"MULTIPLE", "NONE"} and response["label"] == "SOLVABLE"
    if not label_correct or not screen["structurally_complete"]:
        diagnosis_correct: bool | None = False
    elif pending:
        diagnosis_correct = None
    else:
        diagnosis_correct = verdict == "ACCEPT"
    return (
        {
            "label_correct": label_correct,
            "certificate_screen": screen,
            "certificate_verdict": verdict,
            "diagnosis_correct": diagnosis_correct,
            "provisional_diagnosis_correct": label_correct and screen["structurally_complete"],
            "certificate_review_pending": pending,
            "confabulated_unique": confabulated_unique,
        },
        queue,
    )


# ---------------------------------------------------------------------------
# AGGREGATION AND STRATIFICATION
#
# Item-level facts are reduced only after scoring. Macro means by ruleset/family
# keep prolific constructors or heavily instrumented puzzles from dominating a
# headline. ``require_complete`` propagates pending human review as null instead
# of silently averaging the reviewed subset. Technique strata derive from gold
# fact labels, while operational totals preserve cost, latency, and token use.
# ---------------------------------------------------------------------------


def _mean(rows: list[dict[str, Any]], key: str, *, require_complete: bool = False) -> float | None:
    values = [row["metrics"][key] for row in rows if isinstance(row.get("metrics", {}).get(key), (int, float))]
    if require_complete and len(values) != len(rows):
        return None
    return fmean(values) if values else None


def _macro_mean(
    rows: list[dict[str, Any]], key: str, dimension: str, *, require_complete: bool = False
) -> float | None:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        grouped[str(row[dimension])].append(row)
    values: list[float] = []
    for members in grouped.values():
        value = _mean(members, key, require_complete=require_complete)
        if value is None:
            if require_complete:
                return None
        else:
            values.append(value)
    return fmean(values) if values else None


def _strata(scores: list[dict[str, Any]]) -> list[dict[str, Any]]:
    groups: dict[tuple[str, str, str, str, str], list[dict[str, Any]]] = defaultdict(list)
    for row in scores:
        if row["format_failure"]:
            continue
        dimensions = [("family", row["family"]), ("ruleset", row["ruleset_id"])]
        if row.get("difficulty"):
            dimensions.append(("difficulty", row["difficulty"]))
        for dimension, value in dimensions:
            groups[(row["model_id"], row["modality"], row["section"], dimension, str(value))].append(row)
    output: list[dict[str, Any]] = []
    for (model_id, modality, section, dimension, value), rows in sorted(groups.items()):
        keys = {
            "A": ["raw_recall", "legible_recall", "provisional_legible_recall", "overreach_rate"],
            "B": ["solved", "progress", "legible_progress", "legible_prefix_progress", "budget_limited"],
            "C": ["diagnosis_correct", "provisional_diagnosis_correct", "confabulated_unique"],
        }[section]
        output.append(
            {
                "model_id": model_id,
                "modality": modality,
                "section": section,
                "dimension": dimension,
                "value": value,
                "n": len(rows),
                "metrics": {
                    key: _mean(rows, key, require_complete=key in {"legible_recall", "diagnosis_correct"})
                    for key in keys
                },
            }
        )
    technique_groups: dict[tuple[str, str, str], list[dict[str, Any]]] = defaultdict(list)
    for row in scores:
        for technique, values in row.get("metrics", {}).get("technique_scores", {}).items():
            technique_groups[(row["model_id"], row["modality"], technique)].append(values)
    for (model_id, modality, technique), rows in sorted(technique_groups.items()):
        raw_values = [row["raw_recall"] for row in rows]
        legible_values = [row["legible_recall"] for row in rows if isinstance(row["legible_recall"], (int, float))]
        output.append(
            {
                "model_id": model_id,
                "modality": modality,
                "section": "A",
                "dimension": "technique",
                "value": technique,
                "n": len(rows),
                "metrics": {
                    "raw_recall": fmean(raw_values),
                    "legible_recall": fmean(legible_values) if len(legible_values) == len(rows) else None,
                },
            }
        )
    return output


def aggregate(scores: list[dict[str, Any]]) -> dict[str, Any]:
    groups: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for score in scores:
        groups[(score["model_id"], score["modality"])].append(score)
    output: dict[str, Any] = {"format": "LPB-Metrics/1", "groups": [], "strata": _strata(scores)}
    for (model_id, modality), rows in sorted(groups.items()):
        a = [row for row in rows if row["section"] == "A" and not row["format_failure"]]
        b = [row for row in rows if row["section"] == "B" and not row["format_failure"]]
        c = [row for row in rows if row["section"] == "C" and not row["format_failure"]]
        solve = _macro_mean(b, "solved", "family")
        legible = _macro_mean(a, "legible_recall", "ruleset_id", require_complete=True)
        output["groups"].append(
            {
                "model_id": model_id,
                "modality": modality,
                "n": len(rows),
                "format_failure_rate": fmean(row["format_failure"] for row in rows),
                "section_a": {
                    "n": len(a),
                    "raw_recall": _macro_mean(a, "raw_recall", "ruleset_id"),
                    "legible_recall": legible,
                    "provisional_legible_recall": _macro_mean(a, "provisional_legible_recall", "ruleset_id"),
                    "legibility_gap": _macro_mean(a, "legibility_gap", "ruleset_id", require_complete=True),
                    "overreach_rate": _macro_mean(a, "overreach_rate", "ruleset_id"),
                    "closure_precision_lower": _macro_mean(a, "closure_precision_lower", "ruleset_id"),
                    "closure_precision_upper": _macro_mean(a, "closure_precision_upper", "ruleset_id"),
                    "abstention_accuracy": _mean(a, "abstention_correct"),
                },
                "section_b": {
                    "n": len(b),
                    "solve_accuracy": solve,
                    "partial_progress": _macro_mean(b, "progress", "family"),
                    "raw_partial_progress": _macro_mean(b, "raw_progress", "family"),
                    "legible_solve_accuracy": _macro_mean(
                        b, "legible_solved", "family", require_complete=True
                    ),
                    "legible_partial_progress": _macro_mean(
                        b, "legible_progress", "family", require_complete=True
                    ),
                    "legible_prefix_progress": _macro_mean(
                        b, "legible_prefix_progress", "family", require_complete=True
                    ),
                    "wrong_move_rate": _mean(b, "wrong_move_rate"),
                    "mean_turns": _mean(b, "turn_count"),
                    "mean_discarded_moves": _mean(b, "discarded_moves"),
                    "budget_limited_rate": _mean(b, "budget_limited"),
                },
                "section_c": {
                    "n": len(c),
                    "diagnosis_accuracy": _mean(c, "diagnosis_correct", require_complete=True),
                    "provisional_diagnosis_accuracy": _mean(c, "provisional_diagnosis_correct"),
                    "confabulated_unique_rate": _mean(c, "confabulated_unique"),
                },
                "solve_deduce_gap": solve - legible if solve is not None and legible is not None else None,
                "estimated_cost_usd": sum(
                    row["estimated_cost_usd"] for row in rows if isinstance(row.get("estimated_cost_usd"), (int, float))
                ),
                "mean_latency_seconds": fmean(row["latency_seconds"] for row in rows),
                "tokens": {
                    "input": sum(row.get("usage", {}).get("input_tokens", 0) for row in rows),
                    "output": sum(row.get("usage", {}).get("output_tokens", 0) for row in rows),
                    "cached_input": sum(row.get("usage", {}).get("cached_input_tokens", 0) for row in rows),
                    "cache_write_input": sum(row.get("usage", {}).get("cache_write_input_tokens", 0) for row in rows),
                },
            }
        )
    return output


def score_run(
    dataset: str | Path,
    run_dir: str | Path,
    *,
    adjudications: str | Path | None = None,
) -> dict[str, Any]:
    """Rebuild all derived scoring artifacts from traces and optional decisions.

    This is safe to call repeatedly after adjudication updates. It never edits
    ``results.jsonl`` or the manifest, so model evidence remains immutable while
    scoring policy and human decisions remain inspectable derived layers.
    """
    items = {item["item_id"]: item for item in load_dataset(dataset)}
    run_path = Path(run_dir)
    # Keep only the most recent trace per case: resume retries provider-error
    # cases by appending a fresh trace under the same case_id, and the stale
    # row must not become a second scored measurement.
    latest: dict[str, dict[str, Any]] = {}
    for trace in read_jsonl(run_path / "results.jsonl"):
        latest[trace["case_id"]] = trace
    traces = list(latest.values())
    decisions = load_decisions(adjudications)
    scores: list[dict[str, Any]] = []
    queue: list[dict[str, Any]] = []
    for trace in traces:
        item = items.get(trace["item_id"])
        if item is None:
            raise ValueError(f"run references item not present in dataset: {trace['item_id']}")
        score: dict[str, Any] = {
            key: trace[key]
            for key in (
                "run_id", "case_id", "item_id", "section", "family", "ruleset_id", "lineage_id",
                "model_id", "modality", "sample", "latency_seconds",
            )
        }
        score["estimated_cost_usd"] = trace.get("estimated_cost_usd")
        score["usage"] = trace.get("usage", {})
        score["difficulty"] = item.get("tags", {}).get("difficulty")
        score["format_failure"] = trace["status"] != "ok"
        if score["format_failure"]:
            score["metrics"] = {}
        elif item["section"] == "A":
            score["metrics"], new_queue = _section_a(item, trace, decisions)
            queue.extend(new_queue)
        elif item["section"] == "B":
            score["metrics"], new_queue = _section_b(item, trace, decisions)
            queue.extend(new_queue)
        else:
            score["metrics"], new_queue = _section_c(item, trace, decisions)
            queue.extend(new_queue)
        scores.append(score)
    metrics = aggregate(scores)
    metrics["adjudication_queue_size"] = len(queue)
    write_jsonl(run_path / "item-scores.jsonl", scores)
    write_jsonl(run_path / "adjudication-queue.jsonl", queue)
    write_json(run_path / "metrics.json", metrics)
    return metrics
