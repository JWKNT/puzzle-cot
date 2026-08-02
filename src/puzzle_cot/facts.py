"""FILE PURPOSE: normalize the benchmark's atomic unit of reasoning.

Every Section A closure assertion and Section B solution placement eventually
becomes an ``AtomicFact``: a typed target, relation, and optional value. This
module gives those records a canonical key for set membership and a deliberately
conservative contradiction relation used by automatic Bin-2 and solution-error
checks. Conservative matters here: an unknown relation should become human
review work, not an automatic hallucination merely because the checker failed
to understand it.

Built-in relations cover cell values, shading, loop edges, and inside/outside
states. Namespaced ``x-...`` relations are accepted as extension points, but a
new relation that has a logical opposite must also update ``OPPOSITES`` and
receive tests before automatic contradiction scoring can rely on it. Coordinate
regular expressions document canonical vocabulary; family-specific target
validation remains with the corresponding ruleset parser/verifier.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from .errors import ValidationError

CELL_RE = re.compile(r"^R([1-9]\d*)C([1-9]\d*)$")
EDGE_RE = re.compile(r"^E\(R([1-9]\d*)C([1-9]\d*),R([1-9]\d*)C([1-9]\d*)\)$")
ALLOWED_RELATIONS = {"=", "!=", "SHADED", "UNSHADED", "ON", "OFF", "IN", "OUT"}
OPPOSITES = {
    "SHADED": "UNSHADED",
    "UNSHADED": "SHADED",
    "ON": "OFF",
    "OFF": "ON",
    "IN": "OUT",
    "OUT": "IN",
}


@dataclass(frozen=True, slots=True)
class AtomicFact:
    target: str
    relation: str
    value: Any = None

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> "AtomicFact":
        if not isinstance(value, dict):
            raise ValidationError("fact must be an object")
        target = value.get("target")
        relation = value.get("relation")
        if not isinstance(target, str) or not target:
            raise ValidationError("fact.target must be a nonempty string")
        if relation not in ALLOWED_RELATIONS and not (
            isinstance(relation, str) and relation.startswith("x-")
        ):
            raise ValidationError(f"unsupported relation {relation!r}")
        return cls(target=target, relation=relation, value=value.get("value"))

    def key(self) -> str:
        from .io import canonical_json

        return f"{self.target}|{self.relation}|{canonical_json(self.value)}"

    def subject_key(self) -> str:
        return self.target

    def as_dict(self) -> dict[str, Any]:
        return {"target": self.target, "relation": self.relation, "value": self.value}

    def state_string(self) -> str:
        """Render the fact in the human convention used by givens/state_facts.

        Value relations read ``R1C1 = 2``; predicate relations read
        ``R1C1 SHADED``. The stepwise runner appends accepted moves to the
        working state's ESTABLISHED FACTS in this form, so it must remain
        deterministic and match constructor authoring style.
        """
        if self.relation in {"=", "!="}:
            return f"{self.target} {self.relation} {self.value}"
        return f"{self.target} {self.relation}"

    def contradicts(self, other: "AtomicFact") -> bool:
        if self.target != other.target:
            return False
        if OPPOSITES.get(self.relation) == other.relation:
            return True
        if self.relation == other.relation == "=" and self.value != other.value:
            return True
        if self.relation == "!=" and other.relation == "=" and self.value == other.value:
            return True
        if self.relation == "=" and other.relation == "!=" and self.value == other.value:
            return True
        return False


def fact_key(value: dict[str, Any]) -> str:
    return AtomicFact.from_dict(value).key()
