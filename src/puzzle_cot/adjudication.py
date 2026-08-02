"""FILE PURPOSE: durable bridge between automatic scoring and human judgment.

The specification intentionally refuses to automate semantic decisions about
whether a short explanation states the direct reason a fact is forced, whether
an unannotated solution-consistent assertion is a genuine missing closure fact
or a lucky guess, and whether a stepwise Section B move stays inside the
observable depth boundary. Section C certificates also need semantic review.
This module gives each such decision a deterministic identity derived from the
case, decision kind, and fact, then builds self-contained queue records for an
adjudicator.

Decisions live in separate JSONL files so traces and model outputs remain
immutable. Re-scoring joins decisions by ``decision_id`` and can therefore be
repeated without another model call. Verdict vocabulary is intentionally closed
per decision kind. Future adjudication types should extend ``queue_entry`` and
the documented workflow rather than overloading existing verdicts; otherwise an
old decision could silently acquire new semantics.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .io import read_jsonl, sha256_value


def decision_id(case_id: str, kind: str, fact_key: str = "") -> str:
    return sha256_value({"case_id": case_id, "kind": kind, "fact_key": fact_key})[:24]


def load_decisions(path: str | Path | None) -> dict[str, dict[str, Any]]:
    if path is None:
        return {}
    source = Path(path)
    if not source.exists():
        return {}
    decisions: dict[str, dict[str, Any]] = {}
    for row in read_jsonl(source):
        if "decision_id" not in row or "verdict" not in row:
            raise ValueError(f"adjudication row needs decision_id and verdict: {row}")
        decisions[row["decision_id"]] = row
    return decisions


def queue_entry(
    *, case: dict[str, Any], kind: str, fact_key: str = "", payload: dict[str, Any]
) -> dict[str, Any]:
    return {
        "format": "LPB-Adjudication/1",
        "decision_id": decision_id(case["case_id"], kind, fact_key),
        "kind": kind,
        "case_id": case["case_id"],
        "run_id": case.get("run_id"),
        "item_id": case.get("item_id"),
        "model_id": case.get("model_id"),
        "modality": case.get("modality"),
        "sample": case.get("sample"),
        "fact_key": fact_key or None,
        "payload": payload,
        "allowed_verdicts": {
            "justification": ["ACCEPT", "REJECT"],
            "stepwise_justification": [
                # Path-comparison vocabulary (decision log 2026-08-02);
                # must stay in lockstep with scoring.STEPWISE_*_VERDICTS.
                "MATCH_HUMAN_DIRECT",
                "ALTERNATE_DIRECT",
                "MATCH_HUMAN_CASE",
                "DIVERGENT_SEARCH",
                "INVALID_DIRECT_CLAIM",
            ],
            "bin3": ["FORCED", "LUCKY_GUESS"],
            "certificate": ["ACCEPT", "REJECT"],
        }[kind],
    }
