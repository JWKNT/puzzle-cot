"""FILE PURPOSE: render traces as human-readable solve paths for the CLI.

Adjudication and understanding both start with reading what a model actually
did, in order, and raw trace JSON is hostile to that. This module turns one
trace into plaintext: a header, a colored summary line, then every deduction
in assertion order - turn by turn for stepwise runs, with each fact's outcome
tag (accepted / wrong / neutral / redundant), declared method, assumption and
chased-link count for declared search, wrapped justification, and premises.
An optional grid view overlays deduced facts on the item's authored grid
(shaded '#', deduced-unshaded 'o', clue digits kept, undetermined '.'),
either as a final snapshot or after every turn, because constructors read
positions, not coordinate lists.

Presentation rules: ANSI color and bold are used only when explicitly enabled
by the caller (the CLI enables them for TTY stdout and honors NO_COLOR via
progress._supports_color), long lines wrap with hanging indents to the given
width, and every element renders identically as plain text when color is off,
so piped output stays clean. Boundaries: read-only display layer; computes
nothing normative; tolerates every historical trace format (Move/1 traces
simply have no justifications to show); scoring semantics live in scoring.py.
Plaintext on stdout is the documented exception to the JSON-on-stdout
convention because the path view IS the requested artifact.
"""

from __future__ import annotations

import textwrap
from typing import Any

TAG_COLORS = {"accepted": "32", "wrong": "1;31", "neutral": "33", "redundant": "2", "asserted": "0"}
# Grid glyphs. Deduced-unshaded is "o" rather than a middle dot because a
# middle dot is visually indistinguishable from the authored "." at terminal
# font sizes, which made deduced-unshaded cells effectively invisible; "o"
# also matches the open-cell convention solvers use on paper. Colors apply
# only when the caller enables them; the glyphs alone carry the meaning.
GLYPH_SHADED = "#"
GLYPH_UNSHADED = "o"
GLYPH_UNKNOWN = "."
CELL_COLORS = {GLYPH_SHADED: "1;37;40", GLYPH_UNSHADED: "1;32", GLYPH_UNKNOWN: "2"}
GRID_LEGEND = f"{GLYPH_SHADED} shaded   {GLYPH_UNSHADED} unshaded   {GLYPH_UNKNOWN} undetermined   digits = clues"
TERMINAL_COLORS = {"solved": "1;32", "stuck": "1;33", "stalled": "33", "cost_budget": "36",
                   "time_budget": "36", "turn_budget": "36", "provider_error": "31", "format_error": "31"}


class Painter:
    """Tiny ANSI helper; a no-op when color is disabled."""

    def __init__(self, enabled: bool):
        self.enabled = enabled

    def paint(self, code: str, text: str) -> str:
        return f"\x1b[{code}m{text}\x1b[0m" if self.enabled and code != "0" else text

    def bold(self, text: str) -> str:
        return self.paint("1", text)

    def dim(self, text: str) -> str:
        return self.paint("2", text)


def _wrap(text: str, width: int, first_indent: str, hang: str) -> list[str]:
    if width <= 0:
        return [first_indent + text]
    wrapped = textwrap.wrap(text, width=width, initial_indent=first_indent,
                            subsequent_indent=hang, break_long_words=False, break_on_hyphens=False)
    return wrapped or [first_indent]


def _fact_lines(fact: dict[str, Any], tag: str, paint: Painter, width: int) -> list[str]:
    target = fact.get("target", "?")
    relation = fact.get("relation", "?")
    value = fact.get("value")
    head = f"{target} {relation}" + (f" {value}" if value is not None else "")
    method = fact.get("method")
    tag_text = paint.paint(TAG_COLORS.get(tag, "0"), f"[{tag}]")
    method_text = ""
    if method == "case_analysis":
        method_text = "   " + paint.paint("35", "(case_analysis)")
    elif method:
        method_text = "   " + paint.dim(f"({method})")
    lines = [f"  {tag_text} {paint.bold(head)}{method_text}"]
    if method == "case_analysis":
        depth = fact.get("case_depth", "?")
        detail = f"assume: {fact.get('assumption', '?')}   chased links: {depth}"
        lines.append("        " + paint.paint("35", detail))
    justification = fact.get("justification")
    if justification:
        lines.extend(paint.dim(line) for line in _wrap(f"why: {justification}", width, "        ", "             "))
    premises = fact.get("premises")
    if premises:
        lines.extend(paint.dim(line) for line in _wrap("from: " + ", ".join(premises), width, "        ", "              "))
    return lines


def _outcome_tag(key: str, turn: dict[str, Any]) -> str:
    for tag in ("accepted", "wrong", "neutral", "redundant"):
        if key in set(turn.get(tag, [])):
            return tag
    return "asserted"


def _fact_key(fact: dict[str, Any]) -> str:
    value = fact.get("value")
    return f"{fact.get('target')}|{fact.get('relation')}|{'null' if value is None else value}"


def colorize_grid(grid: str, paint: Painter) -> str:
    """Color a rendered grid per character; a no-op when color is disabled.

    Shared by the trace path view and the dataset puzzle view so a cell looks
    the same wherever it appears. Coloring happens after layout, so column
    alignment is always computed on uncolored text.
    """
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


def build_grid(item_state: dict[str, Any], facts: dict[str, str]) -> str:
    """Overlay deduced cell states on the authored ascii grid.

    ``facts`` maps 'RxCy' -> 'SHADED'/'UNSHADED'. Shaded renders '#',
    deduced-unshaded GLYPH_UNSHADED, authored clue digits stay as themselves, and
    untouched cells keep GLYPH_UNKNOWN so open territory stays visible. A clue
    cell is unshaded by rule, so an UNSHADED fact there adds nothing and the
    digit is preserved.
    """
    rows = []
    for row_index, line in enumerate(item_state["display"]["ascii_grid"].split("\n"), 1):
        cells = line.split()
        rendered = []
        for col_index, cell in enumerate(cells, 1):
            state = facts.get(f"R{row_index}C{col_index}")
            if state == "SHADED":
                rendered.append(GLYPH_SHADED)
            elif state == "UNSHADED" and cell == GLYPH_UNKNOWN:
                rendered.append(GLYPH_UNSHADED)
            else:
                rendered.append(cell)
        rows.append(" ".join(rendered))
    return "\n".join(rows)


def _grid_block(
    state: dict[str, Any], cell_states: dict[str, str], paint: Painter, *, legend: bool = True
) -> list[str]:
    """Indented, colored grid rows, optionally followed by the glyph legend.

    Per-turn grids omit the legend to avoid repeating it on every turn; the
    final position carries it so a pasted excerpt is self-documenting.
    """
    lines = ["    " + colorize_grid(row, paint) for row in build_grid(state, cell_states).split("\n")]
    if legend:
        lines.append(paint.dim("    " + GRID_LEGEND))
    return lines


def format_case_path(
    trace: dict[str, Any],
    *,
    item: dict[str, Any] | None = None,
    color: bool = False,
    width: int = 100,
    grid: str = "none",
    show_notes: bool = False,
) -> str:
    """Build the full path view. ``grid`` is 'none', 'final', or 'turns'
    (grid views require ``item`` for the authored display)."""
    paint = Painter(color)
    lines: list[str] = []
    header = (
        f"{trace.get('item_id', '?')}  |  {trace.get('model_id', '?')}"
        f"  |  {trace.get('modality', '?')}  |  sample {trace.get('sample', '?')}"
        f"  |  mode {trace.get('mode', 'single_shot')}"
    )
    lines.append(paint.bold(header))
    lines.append(paint.dim("-" * min(len(header), width)))
    parsed = trace.get("parsed_response") or {}
    if trace.get("status") != "ok":
        lines.append(paint.paint("31", f"status: {trace.get('status')}") +
                     f"  {trace.get('error', trace.get('format_error', ''))}")
        return "\n".join(lines)

    cell_states: dict[str, str] = {}
    previous_notes: str | None = None
    if trace.get("mode") == "stepwise":
        summary = parsed if parsed.get("format") == "LPB-Stepwise/1" else {}
        terminal = str(summary.get("terminal", "?"))
        cost = trace.get("estimated_cost_usd")
        lines.append(
            "terminal: " + paint.paint(TERMINAL_COLORS.get(terminal, "0"), terminal)
            + f"   progress: {summary.get('progress', '?')}   solved: {summary.get('solved', '?')}"
            + f"   wrong: {summary.get('wrong_moves', '?')}   cost: ${cost if cost is not None else '?'}"
        )
        for turn in trace.get("turns", []):
            number = turn.get("turn", "?")
            lines.append("")
            turn_head = paint.paint("1;36", f"T{number:>02}")
            status = turn.get("status")
            if status != "ok":
                lines.append(f"{turn_head}: " + paint.paint("31", f"<{status}>") +
                             f" {turn.get('error', turn.get('format_error', ''))}")
                continue
            move = turn.get("move") or {}
            if move.get("status") == "STUCK":
                lines.append(f"{turn_head}: " + paint.paint("1;33", "STUCK claimed") +
                             paint.dim(" (no provable fact asserted)"))
                continue
            facts = move.get("facts", [])
            if not facts:
                lines.append(f"{turn_head}: " + paint.dim("(no facts)"))
                continue
            lines.append(f"{turn_head}:")
            for fact in facts:
                tag = _outcome_tag(_fact_key(fact), turn)
                lines.extend(_fact_lines(fact, tag, paint, width))
                if tag == "accepted" and fact.get("relation") in {"SHADED", "UNSHADED"}:
                    cell_states[str(fact.get("target"))] = str(fact.get("relation"))
            # Notes are shown when they change; --notes also shows an
            # unchanged notebook, so the state of the notebook at any given
            # turn is visible rather than only its revisions.
            current_notes = turn.get("notes")
            if current_notes:
                changed = current_notes != previous_notes
                if changed or show_notes:
                    label = "notes" if changed else "notes (unchanged)"
                    lines.extend(
                        paint.dim(line)
                        for line in _wrap(f"{label}: {current_notes}", width, "    ", "           ")
                    )
                previous_notes = current_notes
            elif show_notes and previous_notes:
                lines.append(paint.dim("    notes (unchanged, none returned this turn)"))
            if grid == "turns" and item is not None:
                lines.append("")
                lines.extend(_grid_block(item["state"], cell_states, paint, legend=False))
        if grid in {"final", "turns"} and item is not None:
            lines.append("")
            lines.append(paint.bold("final position:"))
            lines.extend(_grid_block(item["state"], cell_states, paint))
        return "\n".join(lines)

    fmt = parsed.get("format", "?")
    lines.append(f"response: {fmt}   cost: ${trace.get('estimated_cost_usd')}")
    lines.append("")
    if fmt.startswith("LPB-Closure"):
        if parsed.get("status") == "NO_PROVABLE_FACTS":
            lines.append(paint.paint("1;33", "NO_PROVABLE_FACTS claimed"))
        for fact in parsed.get("facts", []):
            lines.extend(_fact_lines(fact, "asserted", paint, width))
    elif fmt.startswith("LPB-Solution"):
        lines.append(f"status: {parsed.get('status')}   facts asserted: {len(parsed.get('facts', []))}")
        for fact in parsed.get("facts", []):
            if fact.get("relation") in {"SHADED", "UNSHADED"}:
                cell_states[str(fact.get("target"))] = str(fact.get("relation"))
            value = fact.get("value")
            lines.append("  " + paint.bold(f"{fact.get('target')} {fact.get('relation')}" +
                                           (f" {value}" if value is not None else "")))
        if grid in {"final", "turns"} and item is not None:
            lines.append("")
            lines.append(paint.bold("asserted position:"))
            lines.extend(_grid_block(item["state"], cell_states, paint))
    elif fmt.startswith("LPB-Diagnosis"):
        certificate = parsed.get("certificate", {})
        lines.append("label: " + paint.bold(str(parsed.get("label"))))
        lines.append(f"  summary: {certificate.get('summary', '')}")
        if certificate.get("rule_refs"):
            lines.append(paint.dim(f"  rules: {', '.join(certificate['rule_refs'])}"))
        if certificate.get("fact_refs"):
            lines.append(paint.dim(f"  facts: {', '.join(certificate['fact_refs'])}"))
    else:
        lines.append("(unrecognized response format; raw parsed response follows)")
        lines.append(str(parsed))
    return "\n".join(lines)


def case_summaries(traces: list[dict[str, Any]], *, color: bool = False) -> list[str]:
    """One line per case for --list: enough to pick a case id."""
    paint = Painter(color)
    rows = []
    for trace in traces:
        parsed = trace.get("parsed_response") or {}
        extra = ""
        if trace.get("mode") == "stepwise" and parsed.get("format") == "LPB-Stepwise/1":
            terminal = str(parsed.get("terminal"))
            extra = ("  term=" + paint.paint(TERMINAL_COLORS.get(terminal, "0"), terminal)
                     + f"  prog={parsed.get('progress')}")
        status = str(trace.get("status", "?"))
        status_text = paint.paint("31", status) if status != "ok" else status
        rows.append(
            f"{trace.get('case_id', '?')[:12]}  {trace.get('item_id', '?'):<20}"
            f"  {trace.get('model_id', '?'):<12} {trace.get('modality', '?'):<5}"
            f" s{trace.get('sample', '?')}  {status_text}{extra}"
        )
    return rows
