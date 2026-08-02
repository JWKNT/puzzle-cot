"""FILE PURPOSE: interactive adjudication sessions over the review queue.

Adjudication is months of the campaign, and hand-editing decision JSONL is
error-prone in exactly the way that corrupts reviewed metrics. This module
runs a terminal session: it loads the queue, skips entries that already have
decisions, renders each remaining entry (fact, declared method, assumption
and chased links, justification, premises, and the comparison policy), offers
the entry's own allowed verdicts as numbered choices plus skip/quit, and
returns decision rows in exactly the shape load_decisions requires
(decision_id + verdict, plus note, kind, case_id, fact_key, decided_at for
provenance). The session core takes input/output as injected callables so it
is testable without a TTY and never blocks CI.

Boundaries: this module writes nothing itself - the CLI owns appending to the
decisions file - and it never invents verdicts: choices come verbatim from
each queue entry's allowed_verdicts, so the vocabulary stays synchronized
with scoring by construction. Skipped entries simply remain in the queue for
a later session; quitting mid-session loses nothing already answered.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Callable


def render_entry(entry: dict[str, Any], index: int, total: int) -> str:
    payload = entry.get("payload", {})
    fact = payload.get("fact", {})
    lines = [
        f"[{index}/{total}] {entry.get('kind')}  {entry.get('item_id')}  "
        f"{entry.get('model_id')}/{entry.get('modality')} s{entry.get('sample')}",
        f"  fact: {entry.get('fact_key')}",
    ]
    method = fact.get("method")
    if method:
        lines.append(f"  method: {method}")
    if method == "case_analysis":
        lines.append(f"  assume: {fact.get('assumption')}   chased links: {fact.get('case_depth')}")
    if fact.get("justification"):
        lines.append(f"  why: {fact['justification']}")
    if fact.get("premises"):
        lines.append(f"  from: {', '.join(fact['premises'])}")
    policy = payload.get("comparison_policy", {})
    if policy.get("task"):
        lines.append(f"  task: {policy['task']}")
    return "\n".join(lines)


def run_session(
    entries: list[dict[str, Any]],
    existing: dict[str, dict[str, Any]],
    ask: Callable[[str], str],
    emit: Callable[[str], None],
) -> list[dict[str, Any]]:
    """Walk undecided entries; return new decision rows (nothing written here)."""
    pending = [entry for entry in entries if entry["decision_id"] not in existing]
    emit(f"{len(pending)} undecided of {len(entries)} queue entries")
    decisions: list[dict[str, Any]] = []
    for index, entry in enumerate(pending, 1):
        emit("")
        emit(render_entry(entry, index, len(pending)))
        verdicts = list(entry.get("allowed_verdicts", []))
        for number, verdict in enumerate(verdicts, 1):
            emit(f"    {number}) {verdict}")
        emit("    s) skip    q) quit")
        while True:
            choice = ask("verdict> ").strip().lower()
            if choice == "q":
                emit(f"session ended: {len(decisions)} decisions made, {len(pending) - index + 1} left")
                return decisions
            if choice == "s":
                break
            if choice.isdigit() and 1 <= int(choice) <= len(verdicts):
                note = ask("note (optional)> ").strip()
                decisions.append(
                    {
                        "decision_id": entry["decision_id"],
                        "verdict": verdicts[int(choice) - 1],
                        "note": note,
                        "kind": entry.get("kind"),
                        "case_id": entry.get("case_id"),
                        "fact_key": entry.get("fact_key"),
                        "decided_at": datetime.now(timezone.utc).isoformat(),
                    }
                )
                break
            emit("    choose a listed number, s, or q")
    emit(f"session complete: {len(decisions)} decisions made")
    return decisions
