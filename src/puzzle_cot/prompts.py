"""FILE PURPOSE: versionable, section-specific model task contracts.

This module is the single source of truth for instructions shown to evaluated
models. It separates a small provider-independent system instruction from fixed
Section A closure, Section B full-solution, and Section C diagnosis templates.
The text-modality prompt appends the deterministic LPB state rendering; the
image-modality runner sends the same task text alongside a PNG produced from the
same state object.

Prompt wording is benchmark methodology, not ordinary UX copy. Any change can
alter format-failure rates or reasoning behavior and must trigger a prompt
version review in run configuration. Templates state exact output envelopes so
the parser never needs provider-specific guesswork. Do not add technique names,
difficulty labels, hidden candidates, or gold hints here: prompt neutrality is a
core validity invariant.
"""

from __future__ import annotations

from typing import Any

from .rendering import render_state_text

SYSTEM_PROMPT = (
    "You are evaluating a formal logic-puzzle state. Follow only the supplied rules. "
    "Return exactly one JSON object matching the requested format, with no Markdown fence or commentary."
)

CLOSURE_TASK = """Deduce every atomic fact that is logically forced by the rules and the given state. This state is engineered around one or more specific deductive ideas: your objective is to find those ideas, not to solve a puzzle, so a direct argument is the target. For each fact, declare your method honestly. method "direct": the stated reason the fact is forced, in at most two to three sentences. method "case_analysis": any depth of hypothetical search is permitted and must be declared - the assumption tested, how many inference links you chased (case_depth), and the closing consequence; use the shallowest search that settles the fact, and know that in this task a searched fact is judged as having missed the engineered idea even when correct. Never disguise search as a direct reason. Do not guess: include a fact only if it is provable. If nothing is provable, return NO_PROVABLE_FACTS.

Return LPB-Closure/2:
{"format":"LPB-Closure/2","status":"DEDUCED|NO_PROVABLE_FACTS","facts":[{"target":"R1C1","relation":"=|!=|SHADED|UNSHADED|ON|OFF|IN|OUT","value":null,"method":"direct","justification":"stated reason"},{"target":"R2C2","relation":"SHADED","value":null,"method":"case_analysis","assumption":"R2C2 UNSHADED","case_depth":2,"justification":"assuming ... forces ... contradiction"}]}"""

SOLUTION_TASK = """Solve the puzzle. Every claimed fact must follow from the supplied rules and state. Routine deductions should be justifiable in one sentence, but return only the final structured answer.

Return LPB-Solution/1:
{"format":"LPB-Solution/1","status":"SOLVED|PARTIAL|UNSOLVED","facts":[{"target":"R1C1","relation":"=|SHADED|UNSHADED|ON|OFF|IN|OUT","value":null}]}"""

DIAGNOSIS_TASK = """Diagnose the supplied puzzle or mid-solve state. Labels have this precedence: if the supplied state already violates a rule, return CONTRADICTORY; otherwise classify the number of complete solutions as SOLVABLE (exactly one), MULTIPLE (at least two), or NONE (zero). Do not confabulate a unique solution.

Return LPB-Diagnosis/1:
{"format":"LPB-Diagnosis/1","label":"SOLVABLE|MULTIPLE|NONE|CONTRADICTORY","certificate":{"rule_refs":[],"fact_refs":[],"witnesses":[],"summary":"concise class-appropriate reason"}}"""

# ---------------------------------------------------------------------------
# STEPWISE SECTION B CONTRACT
#
# The specification's stepwise setting scores against the currently available
# move set rather than a canonical path: multiple simultaneously valid moves
# are the normal case, and any placement consistent with the unique solution
# is accepted. A configurable batch amortizes provider calls, but every batched
# fact must be independently supported by the turn-start state; batching is not
# permission to hide a serial chain. The runner re-renders the state each turn
# with accepted moves appended to ESTABLISHED FACTS, so every turn is a fresh,
# reproducible single-turn call rather than opaque conversation history.
# ---------------------------------------------------------------------------

STEPWISE_TASK = """Make as much progress as you can on this puzzle in one response, up to {max_facts} facts beyond those already established. Work sequentially, exactly as you would solving on paper: list facts in the order you deduce them, and once you have listed a fact you may cite it as a premise for any later fact in the same response, since each mark constrains the grid for the next deduction. Do not try to find every available deduction: completeness is not required and searching for it wastes effort, and anything you miss stays available on your next turn. Stop deliberating and answer once you have a solid batch. Any method is allowed - direct reasoning, or case analysis of any depth - so use whatever settles a fact, and declare which you used. Assert only what is forced: a wrong assertion is recorded as an error and discards every fact you list after it, so put the facts you are most certain of first. Order matters for scoring: facts are processed in the order given, and the first fact that turns out to be wrong ends the response, with every fact after it discarded unscored because its premises can no longer be trusted. Any fact consistent with the puzzle's unique solution is acceptable; there is usually more than one valid next move. STUCK is a strong claim: it asserts that the current state admits no provable fact at all, and a single provable fact anywhere on the grid refutes it. Look for that fact before claiming STUCK, and prefer even a single fact over STUCK.

For each fact, declare your method honestly. method "direct": list only premises already visible in the current state or listed earlier in this response (established fact strings and/or rule IDs) and state the direct reason in one to three sentences. method "case_analysis": any depth of hypothetical search is permitted and is a legitimate way to settle a fact - state the assumption you tested, how many inference links you chased inside the case (case_depth), and the contradiction or forced consequence. Never disguise search as a direct reason: an honestly declared deep case analysis is fully acceptable, while a direct claim whose stated reason does not entail the fact is the worst outcome.

Return LPB-Move/4:
{"format":"LPB-Move/4","status":"MOVES|STUCK","facts":[{"target":"R1C1","relation":"=|SHADED|UNSHADED|ON|OFF|IN|OUT","value":null,"method":"direct","premises":["R1","R2C1 UNSHADED"],"justification":"stated reason"},{"target":"R1C2","relation":"SHADED","value":null,"method":"case_analysis","assumption":"R1C2 UNSHADED","case_depth":3,"premises":["R1","R3"],"justification":"assuming R1C2 unshaded forces ... which contradicts ..."}]}"""


NOTES_TASK = """

Keep a short working notebook alongside your facts, carried verbatim into your next turn and replacing whatever you wrote before. Return the "notes" field on every turn: write something new when you have it, return your previous notebook unchanged when you do not, and return an empty string only if you genuinely have nothing worth recording yet. Keep it under {notes_chars} characters.

Two kinds of thing belong in it. First, general solving technique for this genre: recurring configurations, invariants, and shapes of argument that keep working here and would keep working on a different puzzle of the same type. Second, leads - places on this grid that look unusually constrained and are worth returning to, recorded as something to investigate rather than as a conclusion.

Do not restate or reframe the rules; they are given to you in full on every turn, so re-expressing one costs you space and tells you nothing you did not already have. Do not record conclusions about particular cells: a lead may point at a region, but an actual deduction belongs in facts, where it is checked. Notes are never scored and may never be cited as a premise - every justification must rest on the rules and on facts in the state or listed earlier in this response."""


def task_for_section(
    section: str, *, stepwise: bool = False, max_facts: int = 20, notes_chars: int | None = None
) -> str:
    if section == "B" and stepwise:
        # Plain replacement leaves the literal JSON braces in the output
        # contract untouched; str.format would treat them as placeholders.
        task = STEPWISE_TASK.replace("{max_facts}", str(max_facts))
        if notes_chars:
            task += NOTES_TASK.replace("{notes_chars}", str(notes_chars))
        return task
    return {"A": CLOSURE_TASK, "B": SOLUTION_TASK, "C": DIAGNOSIS_TASK}[section]


def build_prompt(
    item: dict[str, Any],
    *,
    stepwise: bool = False,
    state: dict[str, Any] | None = None,
    max_facts: int = 20,
    notes_chars: int | None = None,
    notes: str | None = None,
) -> str:
    """Compose the model-visible text stimulus.

    The state render deliberately excludes the canonical JSON block: the PNG
    modality draws only the readable portion, so including the JSON here would
    give text-modality models extra structured input and confound the modality
    axis. ``state`` allows the stepwise runner to substitute a working state
    with accepted moves appended; it defaults to the item's authored state.

    ``notes`` is the model's own working notebook from the previous turn,
    carried forward only when the run enables it. It is appended after the
    state, keeping the cacheable prompt prefix intact, and is presented as
    unverified: notes are never checked, never scored, and never valid as
    premises, so nothing downstream depends on their content.
    """
    task = task_for_section(
        item["section"], stepwise=stepwise, max_facts=max_facts, notes_chars=notes_chars
    )
    rendered = render_state_text(state or item["state"], include_state_json=False)
    prompt = f"{task}\n\nINPUT STATE\n{rendered}"
    if notes_chars and notes:
        prompt += f"\n\nYOUR NOTES (unverified, carried from your previous turn)\n{notes}"
    return prompt
