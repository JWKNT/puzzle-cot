"""FILE PURPOSE: Section B complete-solution verification boundary.

Section B asks whether a model can finish an ordinary puzzle, which is a
different measurement from Section A closure recall. This module defines the
common ``VerificationResult`` returned by full-solution verifiers and ships the
baseline ``exact-facts/1`` implementation. That baseline compares the asserted
fact set plus facts already established in the supplied state with a
constructor-provided solution. Progress excludes those depth-0 state facts so
restating a clue or placement cannot masquerade as puzzle-solving progress; it
also reports assertions that explicitly contradict the reference.

Frozen puzzle genres should eventually supply stronger ``module:function``
verifiers that parse the assignment and check every genre rule directly. The
dynamic resolver is the intended extension point. Such functions must remain
deterministic, return ``VerificationResult``, and distinguish rule violations
from mere incompleteness. This module does not enumerate deductive techniques or
judge prose; it verifies completed Section B outcomes only.
"""

from __future__ import annotations

import importlib
from dataclasses import dataclass, field
from typing import Any, Callable

from .errors import ValidationError
from .facts import AtomicFact


@dataclass(slots=True)
class VerificationResult:
    solved: bool
    progress: float
    correct_facts: int
    asserted_facts: int
    expected_facts: int
    inconsistent_facts: list[str] = field(default_factory=list)
    rule_violations: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "solved": self.solved,
            "progress": self.progress,
            "correct_facts": self.correct_facts,
            "asserted_facts": self.asserted_facts,
            "expected_facts": self.expected_facts,
            "inconsistent_facts": self.inconsistent_facts,
            "rule_violations": self.rule_violations,
        }


def exact_facts_verifier(
    item: dict[str, Any], response: dict[str, Any]
) -> VerificationResult:
    expected = [AtomicFact.from_dict(row) for row in item["gold"]["solution"]["facts"]]
    asserted = [AtomicFact.from_dict(row) for row in response["facts"]]
    expected_keys = {fact.key() for fact in expected}
    asserted_keys = {fact.key() for fact in asserted}
    preplaced_states = set(item["state"].get("state_facts", []))
    preplaced_keys = {fact.key() for fact in expected if fact.state_string() in preplaced_states}
    remaining_keys = expected_keys - preplaced_keys
    scored_asserted_keys = asserted_keys - preplaced_keys
    correct = remaining_keys & scored_asserted_keys
    inconsistent = [
        fact.key()
        for fact in asserted
        if fact.key() not in expected_keys and any(fact.contradicts(gold) for gold in expected)
    ]
    solved = (
        response["status"] == "SOLVED"
        and asserted_keys | preplaced_keys == expected_keys
        and not inconsistent
    )
    return VerificationResult(
        solved=solved,
        progress=len(correct) / len(remaining_keys) if remaining_keys else float(solved),
        correct_facts=len(correct),
        asserted_facts=len(scored_asserted_keys),
        expected_facts=len(remaining_keys),
        inconsistent_facts=sorted(inconsistent),
    )


BUILTINS: dict[str, Callable[[dict[str, Any], dict[str, Any]], VerificationResult]] = {
    "exact-facts/1": exact_facts_verifier,
}


def resolve_verifier(name: str) -> Callable[[dict[str, Any], dict[str, Any]], VerificationResult]:
    if name in BUILTINS:
        return BUILTINS[name]
    if ":" not in name:
        raise ValidationError(f"unknown verifier {name!r}; expected a builtin or module:function")
    module_name, function_name = name.split(":", 1)
    try:
        function = getattr(importlib.import_module(module_name), function_name)
    except (ImportError, AttributeError) as exc:
        raise ValidationError(f"cannot load verifier {name!r}: {exc}") from exc
    if not callable(function):
        raise ValidationError(f"verifier {name!r} is not callable")
    return function
