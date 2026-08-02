"""FILE PURPOSE: derive paired text and image views from one canonical state.

Presentation modality is an experimental axis, so text and image prompts must
not drift into different puzzle facts. ``render_state_text`` first normalizes an
LPB state, emits a human-readable view, and embeds the complete canonical JSON
between explicit markers. ``parse_state_text`` reconstructs that object for the
mandatory lossless round-trip test. ``render_state_png`` draws the same readable
portion in a fixed-width style for vision-capable models; its exact bytes are
hashed into each trace.

The PNG renderer is intentionally plain rather than genre-clever. Richer loop,
region, or clue graphics belong in versioned family renderers, but they must
still consume the normalized state and pass fact-equivalence tests against the
text view. Never place technique labels, intended deductions, difficulty, or
future solver candidates in either view. Rendering failures are infrastructure
failures, not model failures.
"""

from __future__ import annotations

import base64
import io
import re
from pathlib import Path
from typing import Any

from .io import canonical_json
from .validation import normalize_state

STATE_BEGIN = "<LPB-STATE-JSON>"
STATE_END = "</LPB-STATE-JSON>"


def render_state_text(raw_state: dict[str, Any], *, include_state_json: bool = True) -> str:
    """Render a deterministic text view of LPB-State/1.

    Section order puts ESTABLISHED FACTS last: every earlier section (task,
    metadata, rules, legend, givens, grid) is stable across stepwise turns,
    so provider prompt caching can reuse the entire prefix while only the
    banked-facts tail changes - the dominant input-cost lever for stepwise
    runs. With ``include_state_json=True`` (default) the canonical JSON block is
    appended between explicit markers; this form is lossless and is what
    round-trip validation consumes. Model-visible prompts must instead use
    ``include_state_json=False`` so the text and image modalities present
    exactly the same information: the PNG renderer draws only the readable
    portion, and shipping the JSON to text-modality models would hand them a
    structured duplicate the image condition lacks, confounding the modality
    comparison.
    """
    state = normalize_state(raw_state)
    rules = "\n".join(f"  {rule['id']}: {rule['text']}" for rule in state["rules"])
    givens = "\n".join(f"  - {fact}" for fact in state["givens"]) or "  (none)"
    established = "\n".join(f"  - {fact}" for fact in state["state_facts"]) or "  (none)"
    legend = "\n".join(f"  {symbol}: {meaning}" for symbol, meaning in sorted(state["legend"].items()))
    readable = (
        f"FORMAT: LPB-State/1\n"
        f"PUZZLE: {state['puzzle_id']}\n"
        f"STATE: {state['state_id']}\n"
        f"FAMILY: {state['family']}\n"
        f"RULESET: {state['ruleset_id']}\n"
        f"SIZE: {state['size']['rows']}x{state['size']['cols']}\n\n"
        f"RULES\n{rules}\n\n"
        f"LEGEND\n{legend}\n\n"
        f"GIVENS\n{givens}\n\n"
        f"GRID\n{state['display']['ascii_grid']}\n\n"
        f"ESTABLISHED FACTS\n{established}"
    )
    if not include_state_json:
        return readable
    return f"{readable}\n\n{STATE_BEGIN}\n{canonical_json(state)}\n{STATE_END}"


def parse_state_text(text: str) -> dict[str, Any]:
    pattern = re.escape(STATE_BEGIN) + r"\s*(\{.*?\})\s*" + re.escape(STATE_END)
    match = re.search(pattern, text, flags=re.DOTALL)
    if not match:
        raise ValueError("text does not contain an LPB state JSON block")
    import json

    return normalize_state(json.loads(match.group(1)))


def render_state_png(raw_state: dict[str, Any], path: str | Path, *, scale: int = 2) -> Path:
    """Create the fixed text/image modality from the same normalized state."""
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError as exc:  # pragma: no cover - environment-dependent
        raise RuntimeError("image rendering requires Pillow: pip install 'puzzle-cot[image]'") from exc

    text = render_state_text(raw_state, include_state_json=False)
    font_size = 14 * scale
    try:
        font = ImageFont.truetype("DejaVuSansMono.ttf", font_size)
        bold = ImageFont.truetype("DejaVuSansMono-Bold.ttf", font_size)
    except OSError:
        font = ImageFont.load_default()
        bold = font
    lines = text.splitlines()
    probe = Image.new("RGB", (10, 10), "white")
    draw = ImageDraw.Draw(probe)
    line_height = max(font_size + 6 * scale, int(draw.textbbox((0, 0), "Ag", font=font)[3] + 6 * scale))
    width = max(int(draw.textlength(line or " ", font=font)) for line in lines) + 48 * scale
    height = line_height * len(lines) + 48 * scale
    image = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(image)
    y = 24 * scale
    headings = {"RULES", "LEGEND", "GIVENS", "ESTABLISHED FACTS", "GRID"}
    for line in lines:
        draw.text((24 * scale, y), line, fill="black", font=bold if line in headings else font)
        y += line_height
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    image.save(target, format="PNG", optimize=True)
    return target


def png_data_url(path: str | Path) -> str:
    encoded = base64.b64encode(Path(path).read_bytes()).decode("ascii")
    return f"data:image/png;base64,{encoded}"
