"""FILE PURPOSE: safe starting envelopes for benchmark item construction.

The ``new-item`` command uses this module to create structurally complete
Section A, B, or C records before a constructor supplies puzzle content. The
templates intentionally contain conspicuous replacement values and the smallest
valid LPB state, allowing the ordinary validator and renderer to run immediately
while making unfinished author input easy to spot in review.

Templates are not puzzle generators and must never be treated as released
benchmark data. They encode current schema defaults, output formats, modality
axes, split vocabulary, and the default exact-fact Section B verifier. When a
schema version changes, update these skeletons, their CLI tests, examples, and
reader documentation together so newly constructed items do not begin from an
obsolete contract.
"""

from __future__ import annotations

from typing import Any


def item_template(section: str, item_id: str, puzzle_id: str) -> dict[str, Any]:
    state = {
        "format": "LPB-State/1",
        "puzzle_id": puzzle_id,
        "state_id": item_id,
        "family": "replace-me",
        "ruleset_id": "replace-me-v1",
        "size": {"rows": 1, "cols": 1},
        "legend": {".": "unknown"},
        "rules": [{"id": "R1", "text": "Replace with the complete, self-contained rule."}],
        "givens": [],
        "state_facts": [],
        "display": {"ascii_grid": ".", "annotations": []},
    }
    if section == "A":
        gold: dict[str, Any] = {
            "closure": {"format": "LPB-Closure/2", "status": "NO_PROVABLE_FACTS", "facts": []},
            "solution_facts": [],
        }
    elif section == "B":
        gold = {
            "solution": {"format": "LPB-Solution/1", "status": "SOLVED", "facts": []},
            "verifier": "exact-facts/1",
        }
    elif section == "C":
        gold = {
            "diagnosis": {
                "format": "LPB-Diagnosis/1",
                "label": "SOLVABLE",
                "certificate": {"rule_refs": [], "fact_refs": [], "witnesses": [], "summary": "Replace me."},
            }
        }
    else:
        raise ValueError("section must be A, B, or C")
    return {
        "format": "LPB-Item/1",
        "item_id": item_id,
        "section": section,
        "lineage_id": puzzle_id,
        "split": "dev",
        "modalities": ["text", "image"],
        "state": state,
        "gold": gold,
        "tags": {"difficulty": "replace-me", "taxonomy": []},
    }
