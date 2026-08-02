"""FILE PURPOSE: recover and validate the observable model proof artifact.

Providers return free text even when prompted for one JSON object. This module
performs a narrow, auditable recovery step: it accepts a direct object or a
Markdown-fenced object, scans from opening braces with Python's JSON decoder,
and then applies the response schema appropriate to Sections A, B, or C. It does
not repair field names, infer missing facts, or rewrite malformed reasoning,
because generous repair would hide format-following failures that the benchmark
must report separately.

The first valid JSON object is the scored artifact; surrounding prose is not
used as evidence. Provider adapters should return raw response text unchanged,
and new response schema versions should add explicit validators and prompt
contracts rather than weakening this parser's rules.
"""

from __future__ import annotations

import json
import re
from typing import Any, Callable

from .errors import ValidationError
from .validation import validate_closure, validate_diagnosis, validate_move, validate_solution


def extract_json_object(text: str) -> dict[str, Any]:
    stripped = text.strip()
    if stripped.startswith("```"):
        stripped = re.sub(r"^```(?:json)?\s*", "", stripped, flags=re.IGNORECASE)
        stripped = re.sub(r"\s*```$", "", stripped)
    decoder = json.JSONDecoder()
    starts = [index for index, char in enumerate(stripped) if char == "{"]
    errors: list[str] = []
    for start in starts:
        try:
            value, end = decoder.raw_decode(stripped[start:])
        except json.JSONDecodeError as exc:
            errors.append(str(exc))
            continue
        if isinstance(value, dict):
            return value
    detail = errors[-1] if errors else "no JSON object found"
    raise ValidationError(f"could not parse response JSON: {detail}")


def parse_response(section: str, text: str) -> dict[str, Any]:
    value = extract_json_object(text)
    validator: Callable[[dict[str, Any]], dict[str, Any]] = {
        "A": validate_closure,
        "B": validate_solution,
        "C": validate_diagnosis,
    }[section]
    return validator(value)


def parse_move(text: str) -> dict[str, Any]:
    """Parse one stepwise turn; same conservative recovery as parse_response."""
    return validate_move(extract_json_object(text))
