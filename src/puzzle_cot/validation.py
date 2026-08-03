"""FILE PURPOSE: enforce authoring contracts before an item reaches a model.

This module is the semantic gate for benchmark datasets. It validates the core
LPB state envelope, normalizes only fields whose ordering is declared
non-semantic, checks the three section-specific gold formats, and loads either
individual items or directory trees. Cross-item checks live here as well,
especially unique item IDs and the leakage-control rule that one authored
lineage may never cross public/private/pilot/dev splits.

Validation is intentionally explicit Python rather than a dependency on JSON
Schema alone. The shipped schemas improve editors and interoperability, while
these checks can express normalization, duplicate detection, section-dependent
requirements, and corpus-wide invariants. A validator must never fill missing
rules, infer intended facts, or silently repair author content. New schema
versions should receive new validation paths so old released meanings remain
stable and reproducible.
"""

from __future__ import annotations

import copy
import re
from pathlib import Path
from typing import Any

from .errors import ValidationError
from .facts import AtomicFact
from .io import read_json

ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]*$")
# Taxonomy vocabulary (docs/taxonomy.md): classes D01-D12, the sanctioned
# D-OTHER label, and lowercase dotted genre idioms (e.g. cave.count-cap).
# Validating the pattern here stops a typo'd label from silently becoming
# its own reporting stratum; the semantic definitions stay in the document.
TAXONOMY_CLASS_RE = re.compile(r"^(D(0[1-9]|1[0-2])|D-OTHER)$")
TAXONOMY_IDIOM_RE = re.compile(r"^[a-z][a-z0-9-]*\.[a-z][a-z0-9-]*$")


def _validate_taxonomy_labels(labels: Any, where: str) -> None:
    if not isinstance(labels, list) or not all(isinstance(label, str) for label in labels):
        raise ValidationError(f"{where} must be a list of strings")
    for label in labels:
        if not (TAXONOMY_CLASS_RE.fullmatch(label) or TAXONOMY_IDIOM_RE.fullmatch(label)):
            raise ValidationError(
                f"{where} contains {label!r}, which is neither a taxonomy class "
                f"(D01-D12, D-OTHER) nor a genre idiom (family.name); see docs/taxonomy.md"
            )


# ---------------------------------------------------------------------------
# LOW-LEVEL CONTRACT HELPERS
#
# These helpers keep error wording and primitive expectations consistent across
# nested records. They are deliberately strict and side-effect free. Their job
# is to identify the exact author-controlled location that is malformed before
# normalization or section routing makes the original problem harder to see.
# ---------------------------------------------------------------------------


def _require_object(value: Any, where: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ValidationError(f"{where} must be an object")
    return value


def _require_keys(value: dict[str, Any], keys: set[str], where: str) -> None:
    missing = sorted(keys - value.keys())
    if missing:
        raise ValidationError(f"{where} missing required keys: {', '.join(missing)}")


def _validate_id(value: Any, where: str) -> None:
    if not isinstance(value, str) or not ID_RE.fullmatch(value):
        raise ValidationError(f"{where} must match {ID_RE.pattern}")


def normalize_state(raw: dict[str, Any]) -> dict[str, Any]:
    """Validate LPB-State/1 and return a canonical-order defensive copy.

    Only rules, givens, and established facts are reordered. Display text and
    family extensions remain author-controlled because changing them could
    change the model-visible stimulus.
    """
    state = copy.deepcopy(_require_object(raw, "state"))
    _require_keys(
        state,
        {"format", "puzzle_id", "state_id", "family", "ruleset_id", "size", "legend", "rules", "givens", "state_facts", "display"},
        "state",
    )
    if state["format"] != "LPB-State/1":
        raise ValidationError("state.format must be LPB-State/1")
    for key in ("puzzle_id", "state_id", "ruleset_id"):
        _validate_id(state[key], f"state.{key}")
    if not isinstance(state["family"], str) or not state["family"]:
        raise ValidationError("state.family must be a nonempty string")
    size = _require_object(state["size"], "state.size")
    if not all(isinstance(size.get(key), int) and size[key] > 0 for key in ("rows", "cols")):
        raise ValidationError("state.size rows and cols must be positive integers")
    if not isinstance(state["legend"], dict) or not all(
        isinstance(k, str) and isinstance(v, str) for k, v in state["legend"].items()
    ):
        raise ValidationError("state.legend must map strings to strings")
    if not isinstance(state["rules"], list) or not state["rules"]:
        raise ValidationError("state.rules must be a nonempty list")
    rule_ids: set[str] = set()
    for index, rule in enumerate(state["rules"]):
        _require_keys(_require_object(rule, f"state.rules[{index}]"), {"id", "text"}, f"state.rules[{index}]")
        _validate_id(rule["id"], f"state.rules[{index}].id")
        if rule["id"] in rule_ids:
            raise ValidationError(f"duplicate rule id {rule['id']}")
        if not isinstance(rule["text"], str) or not rule["text"].strip():
            raise ValidationError(f"state.rules[{index}].text must be nonempty")
        rule_ids.add(rule["id"])
    state["rules"] = sorted(state["rules"], key=lambda row: row["id"])
    for key in ("givens", "state_facts"):
        if not isinstance(state[key], list) or not all(isinstance(row, str) and row for row in state[key]):
            raise ValidationError(f"state.{key} must be a list of nonempty canonical fact strings")
        if len(state[key]) != len(set(state[key])):
            raise ValidationError(f"state.{key} contains duplicates")
        state[key] = sorted(state[key])
    display = _require_object(state["display"], "state.display")
    _require_keys(display, {"ascii_grid", "annotations"}, "state.display")
    if not isinstance(display["ascii_grid"], str) or not display["ascii_grid"]:
        raise ValidationError("state.display.ascii_grid must be nonempty")
    if not isinstance(display["annotations"], list):
        raise ValidationError("state.display.annotations must be a list")
    return state


# ---------------------------------------------------------------------------
# MODEL/GOLD ARTIFACT VALIDATORS
#
# These functions are shared by gold dataset validation and model-response
# parsing. Reusing one contract prevents a gold artifact from containing a shape
# the evaluated model could never legally return. Semantic correctness is not
# decided here: closure membership, solution validity, and certificate quality
# are scoring/adjudication concerns.
# ---------------------------------------------------------------------------


def validate_closure(value: dict[str, Any], *, allow_metadata: bool = True) -> dict[str, Any]:
    obj = _require_object(value, "closure")
    _require_keys(obj, {"format", "status", "facts"}, "closure")
    if obj["format"] != "LPB-Closure/2":
        raise ValidationError("closure.format must be LPB-Closure/2")
    if obj["status"] not in {"DEDUCED", "NO_PROVABLE_FACTS"}:
        raise ValidationError("closure.status must be DEDUCED or NO_PROVABLE_FACTS")
    if not isinstance(obj["facts"], list):
        raise ValidationError("closure.facts must be a list")
    seen: set[str] = set()
    for index, fact in enumerate(obj["facts"]):
        atomic = AtomicFact.from_dict(fact)
        if atomic.key() in seen:
            raise ValidationError(f"closure.facts[{index}] duplicates an earlier fact")
        seen.add(atomic.key())
        if not isinstance(fact.get("justification"), str) or not fact["justification"].strip():
            raise ValidationError(f"closure.facts[{index}].justification must be nonempty")
        method = fact.get("method", "direct")
        if method not in {"direct", "case_analysis"}:
            raise ValidationError(f"closure.facts[{index}].method must be direct or case_analysis")
        fact["method"] = method
        if method == "case_analysis":
            assumption = fact.get("assumption")
            if not isinstance(assumption, str) or not assumption.strip():
                raise ValidationError(f"closure.facts[{index}].assumption is required for case_analysis")
            depth = fact.get("case_depth")
            if isinstance(depth, bool) or not isinstance(depth, int) or depth < 1:
                raise ValidationError(f"closure.facts[{index}].case_depth must be a positive integer")
    if obj["status"] == "DEDUCED" and not obj["facts"]:
        raise ValidationError("DEDUCED closure must contain at least one fact")
    if obj["status"] == "NO_PROVABLE_FACTS" and obj["facts"]:
        raise ValidationError("NO_PROVABLE_FACTS closure cannot contain facts")
    return obj


def validate_move(value: dict[str, Any]) -> dict[str, Any]:
    """Validate one reviewable stepwise LPB-Move/4 turn response.

    Move/4 permits any solving method but requires honest declaration, and
    allows sequential chaining inside one response: facts are given in
    deduction order and may cite earlier facts of the same response as
    premises, with the runner applying ordered prefix acceptance so the
    first wrong fact discards the remainder.
    every fact carries method "direct" (premises plus a short stated
    reason) or "case_analysis" (a declared assumption set and the number
    of inference links chased inside a case, with search minimization
    requested but never enforced by rejection). Premises, justifications,
    and declarations are observable proof artifacts, not trusted claims
    about private cognition. Structural validation keeps them present and
    well-typed; human path-comparison adjudication decides whether the
    declared method matches, validly departs from, or diverges from the
    annotated human path - divergence is a recorded finding, not a
    rejected assertion.
    """
    obj = _require_object(value, "move")
    _require_keys(obj, {"format", "status", "facts"}, "move")
    if obj["format"] != "LPB-Move/4":
        raise ValidationError("move.format must be LPB-Move/4")
    if obj["status"] not in {"MOVES", "STUCK"}:
        raise ValidationError("move.status must be MOVES or STUCK")
    if not isinstance(obj["facts"], list):
        raise ValidationError("move.facts must be a list")
    seen: set[str] = set()
    for index, fact in enumerate(obj["facts"]):
        atomic = AtomicFact.from_dict(fact)
        if atomic.key() in seen:
            raise ValidationError(f"move.facts[{index}] duplicates an earlier fact")
        seen.add(atomic.key())
        premises = fact.get("premises")
        if not isinstance(premises, list) or not premises:
            raise ValidationError(f"move.facts[{index}].premises must be a nonempty list")
        if any(not isinstance(premise, str) or not premise.strip() for premise in premises):
            raise ValidationError(f"move.facts[{index}].premises entries must be nonempty strings")
        justification = fact.get("justification")
        if not isinstance(justification, str) or not justification.strip():
            raise ValidationError(f"move.facts[{index}].justification must be nonempty")
        method = fact.get("method", "direct")
        if method not in {"direct", "case_analysis"}:
            raise ValidationError(f"move.facts[{index}].method must be direct or case_analysis")
        fact["method"] = method
        if method == "case_analysis":
            assumption = fact.get("assumption")
            if not isinstance(assumption, str) or not assumption.strip():
                raise ValidationError(f"move.facts[{index}].assumption is required for case_analysis")
            depth = fact.get("case_depth")
            if isinstance(depth, bool) or not isinstance(depth, int) or depth < 1:
                raise ValidationError(f"move.facts[{index}].case_depth must be a positive integer")
    if obj["status"] == "MOVES" and not obj["facts"]:
        raise ValidationError("MOVES response must contain at least one fact")
    notes = obj.get("notes")
    if notes is not None and not isinstance(notes, str):
        raise ValidationError("move.notes must be a string when present")
    if obj["status"] == "STUCK" and obj["facts"]:
        raise ValidationError("STUCK response cannot contain facts")
    return obj


def validate_solution(value: dict[str, Any]) -> dict[str, Any]:
    obj = _require_object(value, "solution")
    _require_keys(obj, {"format", "status", "facts"}, "solution")
    if obj["format"] != "LPB-Solution/1":
        raise ValidationError("solution.format must be LPB-Solution/1")
    if obj["status"] not in {"SOLVED", "PARTIAL", "UNSOLVED"}:
        raise ValidationError("solution.status must be SOLVED, PARTIAL, or UNSOLVED")
    if not isinstance(obj["facts"], list):
        raise ValidationError("solution.facts must be a list")
    for fact in obj["facts"]:
        AtomicFact.from_dict(fact)
    return obj


def validate_diagnosis(value: dict[str, Any]) -> dict[str, Any]:
    obj = _require_object(value, "diagnosis")
    _require_keys(obj, {"format", "label", "certificate"}, "diagnosis")
    if obj["format"] != "LPB-Diagnosis/1":
        raise ValidationError("diagnosis.format must be LPB-Diagnosis/1")
    if obj["label"] not in {"SOLVABLE", "MULTIPLE", "NONE", "CONTRADICTORY"}:
        raise ValidationError("invalid diagnosis label")
    cert = _require_object(obj["certificate"], "diagnosis.certificate")
    _require_keys(cert, {"rule_refs", "fact_refs", "witnesses", "summary"}, "diagnosis.certificate")
    for key in ("rule_refs", "fact_refs", "witnesses"):
        if not isinstance(cert[key], list):
            raise ValidationError(f"diagnosis.certificate.{key} must be a list")
    if not isinstance(cert["summary"], str) or not cert["summary"].strip():
        raise ValidationError("diagnosis.certificate.summary must be nonempty")
    return obj


def validate_item(raw: dict[str, Any], source: str = "item") -> dict[str, Any]:
    """Validate one section-aware LPB-Item/1 envelope.

    Section A requires annotated closure plus the constructor-known solution,
    Section B requires a complete solution and verifier name, and Section C
    requires a gold diagnosis. Unknown metadata remains allowed so taxonomy,
    provenance, and family extensions can evolve without weakening core fields.
    """
    item = copy.deepcopy(_require_object(raw, source))
    _require_keys(item, {"format", "item_id", "section", "lineage_id", "split", "state", "gold"}, source)
    if item["format"] != "LPB-Item/1":
        raise ValidationError(f"{source}.format must be LPB-Item/1")
    _validate_id(item["item_id"], f"{source}.item_id")
    _validate_id(item["lineage_id"], f"{source}.lineage_id")
    if item["section"] not in {"A", "B", "C"}:
        raise ValidationError(f"{source}.section must be A, B, or C")
    if item["split"] not in {"public", "private", "pilot", "dev"}:
        raise ValidationError(f"{source}.split is invalid")
    item["state"] = normalize_state(item["state"])
    if item["state"]["state_id"] != item["item_id"]:
        raise ValidationError(f"{source}: item_id must equal state.state_id")
    gold = _require_object(item["gold"], f"{source}.gold")
    if item["section"] == "A":
        _require_keys(gold, {"closure", "solution_facts"}, f"{source}.gold")
        validate_closure(gold["closure"])
        if not isinstance(gold["solution_facts"], list):
            raise ValidationError(f"{source}.gold.solution_facts must be a list")
        for fact in gold["solution_facts"]:
            AtomicFact.from_dict(fact)
    elif item["section"] == "B":
        _require_keys(gold, {"solution", "verifier"}, f"{source}.gold")
        validate_solution(gold["solution"])
        if not isinstance(gold["verifier"], str):
            raise ValidationError(f"{source}.gold.verifier must be a string")
    else:
        _require_keys(gold, {"diagnosis"}, f"{source}.gold")
        validate_diagnosis(gold["diagnosis"])
    tags = item.setdefault("tags", {})
    if not isinstance(tags, dict):
        raise ValidationError(f"{source}.tags must be an object")
    if "difficulty" in tags:
        difficulty = tags["difficulty"]
        # Difficulty is an integer 1-10 assigned by the constructor and
        # calibrated to competitive human solvers, not to models. It drives
        # stratified reporting and, when a run scales them, per-case
        # deliberation ceilings, so a stray string or out-of-range value
        # would silently distort budgets as well as tables.
        if isinstance(difficulty, bool) or not isinstance(difficulty, int) or not 1 <= difficulty <= 10:
            raise ValidationError(
                f"{source}.tags.difficulty must be an integer from 1 to 10 (human-calibrated); "
                f"got {difficulty!r}"
            )
    if "taxonomy" in tags:
        _validate_taxonomy_labels(tags["taxonomy"], f"{source}.tags.taxonomy")
    if "break_in" in tags:
        # The designated break-in concept is withdrawn (decisions.md,
        # 2026-08-02): entry deductions receive no pre-annotation, the
        # stepwise screen applies one uniform budget, and depth is a human
        # adjudication outcome. Rejecting the tag outright prevents the
        # withdrawn concept from silently surviving in older items.
        raise ValidationError(
            f"{source}.tags.break_in: the designated break-in concept was"
            " withdrawn on 2026-08-02 (see docs/decisions.md); remove this tag"
        )
    if item["section"] == "A":
        for index, fact in enumerate(item["gold"]["closure"]["facts"]):
            if "technique_ids" in fact:
                _validate_taxonomy_labels(fact["technique_ids"], f"{source}.gold.closure.facts[{index}].technique_ids")
    return item


def load_dataset(path: str | Path) -> list[dict[str, Any]]:
    """Load a file/tree and enforce corpus-wide identity and split invariants.

    Both legacy bare arrays and documented ``{"_comment": ..., "items": [...]}``
    envelopes are accepted. Directory traversal is deterministic, which keeps
    dataset hashes stable across machines.
    """
    root = Path(path)
    paths = [root] if root.is_file() else sorted(root.rglob("*.json"))
    paths = [p for p in paths if not any(part.startswith(".") for part in p.relative_to(root if root.is_dir() else root.parent).parts)]
    items: list[dict[str, Any]] = []
    ids: set[str] = set()
    lineage_splits: dict[str, str] = {}
    for source in paths:
        raw = read_json(source)
        if isinstance(raw, dict) and isinstance(raw.get("items"), list):
            candidates = raw["items"]
        else:
            candidates = raw if isinstance(raw, list) else [raw]
        for index, candidate in enumerate(candidates):
            item = validate_item(candidate, f"{source}[{index}]")
            if item["item_id"] in ids:
                raise ValidationError(f"duplicate item_id {item['item_id']}")
            ids.add(item["item_id"])
            previous = lineage_splits.setdefault(item["lineage_id"], item["split"])
            if previous != item["split"]:
                raise ValidationError(
                    f"lineage {item['lineage_id']} crosses splits: {previous} and {item['split']}"
                )
            items.append(item)
    if not items:
        raise ValidationError(f"no dataset JSON items found under {root}")
    return items
