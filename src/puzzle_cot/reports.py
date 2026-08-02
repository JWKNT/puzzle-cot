"""FILE PURPOSE: plaintext cost and outcome reports from scored runs.

The campaign runs under a dollar envelope, and the recurring operator
question is "where did the money go" broken down by model, modality, and
section - which metrics.json answers only per reporting group. This module
aggregates item-scores rows into a compact table: cases, failures, total
estimated cost, mean cost per case, output tokens, and mean latency per
(model, modality, section), plus a grand total. Rows with null cost are
counted and flagged rather than silently treated as zero, so a missing
pricing block is visible instead of flattering. Read-only over run
artifacts; plaintext on stdout under the same documented exception as the
path viewer.
"""

from __future__ import annotations

from typing import Any


def cost_table(rows: list[dict[str, Any]]) -> str:
    groups: dict[tuple[str, str, str], dict[str, float]] = {}
    unknown_cost = 0
    for row in rows:
        key = (str(row.get("model_id")), str(row.get("modality")), str(row.get("section")))
        bucket = groups.setdefault(key, {"cases": 0, "failures": 0, "cost": 0.0,
                                          "output_tokens": 0.0, "latency": 0.0})
        bucket["cases"] += 1
        bucket["failures"] += 1 if row.get("format_failure") else 0
        cost = row.get("estimated_cost_usd")
        if cost is None:
            unknown_cost += 1
        else:
            bucket["cost"] += float(cost)
        usage = row.get("usage") or {}
        bucket["output_tokens"] += float(usage.get("output_tokens", 0) or 0)
        bucket["latency"] += float(row.get("latency_seconds", 0) or 0)
    header = f"{'model':<14}{'modality':<9}{'sec':<4}{'cases':>6}{'fail':>5}{'cost$':>9}{'$/case':>8}{'out-tok':>10}{'s/case':>8}"
    lines = [header, "-" * len(header)]
    total_cost = 0.0
    total_cases = 0
    for key in sorted(groups):
        bucket = groups[key]
        cases = int(bucket["cases"])
        total_cases += cases
        total_cost += bucket["cost"]
        lines.append(
            f"{key[0]:<14}{key[1]:<9}{key[2]:<4}{cases:>6}{int(bucket['failures']):>5}"
            f"{bucket['cost']:>9.2f}{bucket['cost'] / cases:>8.2f}"
            f"{int(bucket['output_tokens']):>10}{bucket['latency'] / cases:>8.0f}"
        )
    lines.append("-" * len(header))
    lines.append(f"{'TOTAL':<27}{total_cases:>6}{'':>5}{total_cost:>9.2f}")
    if unknown_cost:
        lines.append(f"note: {unknown_cost} case(s) had no pricing block; their cost is NOT included above")
    return "\n".join(lines)
