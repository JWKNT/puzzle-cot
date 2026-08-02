"""FILE PURPOSE: render authored dataset items for terminal inspection.

Where pathview.py shows what a model did with a puzzle, this module shows the
puzzle itself: the authored state as a model receives it, the constructor's
gold solution, or both side by side, plus a metadata header (section, family,
ruleset, split, difficulty tier, taxonomy tags, provenance) and optional rule
text. Constructors verify by looking at positions, and a transcription error
caught by eye before a run is worth more than any downstream metric.

Section handling follows the gold shapes: Section B solutions come from
``gold.solution.facts``; Section A shows the annotated deductive closure
overlaid on the state (the engineered idea's yield) with the underlying
``gold.solution_facts`` available as the full-solution view; Section C shows
the diagnosis label and certificate, since a broken instance has no single
solution grid to draw.

Grid semantics are shared with pathview.build_grid rather than reimplemented,
so a cell renders identically whether it came from a model trace or from
gold: '#' shaded, '\u00b7' deduced or solved unshaded, authored clue digits
preserved, '.' untouched. Color is opt-in and applied per character after
layout, so plain output is byte-identical to the colored version minus escape
codes, and side-by-side alignment is computed on the uncolored text. This is a
read-only display layer: it validates nothing, changes nothing, and computes
no metric.
"""

from __future__ import annotations

from typing import Any

from .pathview import Painter, build_grid

CELL_COLORS = {"#": "1;30;47", "\u00b7": "32", ".": "2"}


def _colorize_grid(grid: str, paint: Painter) -> str:
    if not paint.enabled:
        return grid
    out = []
    for character in grid:
        if character in CELL_COLORS:
            out.append(paint.paint(CELL_COLORS[character], character))
        elif character.isdigit():
            out.append(paint.paint("1;36", character))
        else:
            out.append(character)
    return "".join(out)


def _facts_to_cells(facts: list[dict[str, Any]]) -> dict[str, str]:
    cells: dict[str, str] = {}
    for fact in facts:
        relation = fact.get("relation")
        if relation in {"SHADED", "UNSHADED"}:
            cells[str(fact.get("target"))] = str(relation)
    return cells


def _gold_cells(item: dict[str, Any], view: str) -> tuple[dict[str, str], str]:
    """Return (cell states, label) for the requested gold view."""
    gold = item.get("gold", {})
    section = item.get("section")
    if section == "B":
        return _facts_to_cells(gold.get("solution", {}).get("facts", [])), "solution"
    if section == "A":
        if view == "full":
            return _facts_to_cells(gold.get("solution_facts", [])), "underlying solution"
        return _facts_to_cells(gold.get("closure", {}).get("facts", [])), "annotated closure"
    return {}, "diagnosis"


def _side_by_side(left: str, right: str, left_title: str, right_title: str, gap: str = "     ") -> list[str]:
    left_lines = left.split("\n")
    right_lines = right.split("\n")
    width = max((len(line) for line in left_lines), default=0)
    lines = [f"{left_title.ljust(width)}{gap}{right_title}"]
    for index in range(max(len(left_lines), len(right_lines))):
        left_row = left_lines[index] if index < len(left_lines) else ""
        right_row = right_lines[index] if index < len(right_lines) else ""
        lines.append(f"{left_row.ljust(width)}{gap}{right_row}")
    return lines


def format_item(
    item: dict[str, Any],
    *,
    view: str = "puzzle",
    color: bool = False,
    rules: bool = False,
) -> str:
    """Render one item. ``view`` is 'puzzle', 'solution', 'both', or 'full'
    ('full' shows Section A's underlying solution instead of its closure)."""
    paint = Painter(color)
    state = item["state"]
    tags = item.get("tags", {})
    lines = [
        paint.bold(f"{item['item_id']}   section {item.get('section')}   {state.get('family')}"),
        paint.dim(
            f"ruleset {state.get('ruleset_id')}   {state['size']['rows']}x{state['size']['cols']}"
            f"   split {item.get('split')}   lineage {item.get('lineage_id')}"
        ),
    ]
    descriptors = []
    if tags.get("difficulty"):
        descriptors.append(f"difficulty {tags['difficulty']}")
    if tags.get("taxonomy"):
        descriptors.append("taxonomy " + ", ".join(tags["taxonomy"]))
    if tags.get("provenance"):
        descriptors.append(str(tags["provenance"]))
    if descriptors:
        lines.append(paint.dim("   ".join(descriptors)))
    lines.append(
        paint.dim(
            f"givens {len(state.get('givens', []))}   established {len(state.get('state_facts', []))}"
        )
    )
    if rules:
        lines.append("")
        lines.append(paint.bold("rules"))
        for rule in state.get("rules", []):
            lines.append(f"  {rule['id']}: {rule['text']}")
        lines.append("")
        lines.append(paint.bold("legend"))
        for symbol, meaning in sorted(state.get("legend", {}).items()):
            lines.append(f"  {symbol}: {meaning}")
    lines.append("")

    established = _facts_to_cells(
        [
            {"target": fact.split()[0], "relation": fact.split()[1]}
            for fact in state.get("state_facts", [])
            if len(fact.split()) >= 2 and fact.split()[1] in {"SHADED", "UNSHADED"}
        ]
    )
    puzzle_grid = build_grid(state, established)

    if view == "puzzle":
        lines.append(_colorize_grid(puzzle_grid, paint))
        return "\n".join(lines)

    if item.get("section") == "C":
        diagnosis = item.get("gold", {}).get("diagnosis", {})
        certificate = diagnosis.get("certificate", {})
        lines.append(_colorize_grid(puzzle_grid, paint))
        lines.append("")
        lines.append(paint.bold("gold diagnosis: ") + str(diagnosis.get("label")))
        if certificate.get("summary"):
            lines.append(f"  {certificate['summary']}")
        return "\n".join(lines)

    cells, label = _gold_cells(item, "full" if view == "full" else "closure")
    if not cells:
        lines.append(_colorize_grid(puzzle_grid, paint))
        lines.append("")
        lines.append(paint.dim(f"(no {label} cells recorded for this item)"))
        return "\n".join(lines)
    gold_grid = build_grid(state, cells)

    if view == "both":
        for row in _side_by_side(puzzle_grid, gold_grid, "puzzle", label):
            lines.append(_colorize_grid(row, paint))
        return "\n".join(lines)

    lines.append(paint.bold(label))
    lines.append(_colorize_grid(gold_grid, paint))
    return "\n".join(lines)


def item_summaries(items: list[dict[str, Any]], *, color: bool = False) -> list[str]:
    """One line per dataset item, enough to pick an item id."""
    paint = Painter(color)
    rows = []
    for item in sorted(items, key=lambda row: str(row.get("item_id"))):
        state = item["state"]
        tags = item.get("tags", {})
        rows.append(
            f"{str(item.get('item_id')):<24} {str(item.get('section')):<2}"
            f" {str(state.get('family')):<10} {state['size']['rows']}x{state['size']['cols']:<3}"
            f" {str(item.get('split')):<8} {paint.dim(str(tags.get('difficulty', '')))}"
        )
    return rows
