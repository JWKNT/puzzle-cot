"""FILE PURPOSE: turn a frozen dataset/config pair into resumable raw traces.

This is the execution engine of the harness. It validates run configuration,
expands every eligible item across models, modalities, and samples, randomizes
presentation order with a pinned seed, and executes cases concurrently with
bounded retries. Before any call, it creates or verifies a run manifest whose
dataset/config/prompt hashes prevent incompatible results from being appended to
the same directory. Deterministic case IDs make completed calls resumable and
include the execution mode so stepwise and single-shot traces never collide.

Two execution lifecycles exist. Single-shot sends one stimulus per case and
records one response. Stepwise (Section B only, ``run.section_b_mode``) is a
bounded loop of stateless single-turn calls: each turn re-renders the working
state with previously accepted moves appended, requires LPB-Move/4 declared-method
proof artifacts (premises and justification, plus assumption and case_depth
for declared search) and
justifications, scores proposed moves against the unique solution (accepted /
wrong / neutral), and records every turn in the trace. Solution-consistent facts
are banked online for automated execution; scoring later separates raw progress
from human-reviewed depth-compliant progress and the uncontaminated legible
prefix. Configurable batching and turn/stall/time/cost limits bound exploratory
spend; each limit is frozen in the manifest, and budget terminals remain
explicit censored outcomes instead of being rewritten as logical failure. The
whole interaction remains reproducible without conversation history.
Latency is measured from semaphore acquisition, not task creation, so queue
wait under bounded concurrency is never attributed to the provider. The runner
does not assign benchmark scores; retaining provider and format failures
separately lets scoring evolve without repeating expensive calls. New execution
features must preserve append durability, secret isolation, modality
equivalence, deterministic identities, and immutable run provenance.
"""

from __future__ import annotations

import asyncio
import copy
import platform
import random
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import __version__
from .clients import BaseClient, make_client
from .errors import ProviderError, ValidationError
from .facts import AtomicFact
from .io import append_jsonl, read_json, read_jsonl, sha256_file, sha256_value, write_json
from .pricing import estimate_cost
from .progress import Progress
from .prompts import build_prompt, task_for_section
from .rendering import render_state_png
from .responses import parse_move, parse_response


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass(frozen=True, slots=True)
class Case:
    """One irreducible model/item/modality/sample evaluation unit."""
    item: dict[str, Any]
    client_id: str
    modality: str
    sample: int
    mode: str = "single_shot"

    def case_id(self, prompt_version: str) -> str:
        return sha256_value(
            {
                "item": self.item,
                "client_id": self.client_id,
                "modality": self.modality,
                "sample": self.sample,
                "prompt_version": prompt_version,
                "mode": self.mode,
            }
        )[:24]


def validate_run_config(config: dict[str, Any]) -> dict[str, Any]:
    """Validate and fill only declared, reproducible execution defaults."""
    if not isinstance(config, dict) or not isinstance(config.get("models"), list) or not config["models"]:
        raise ValidationError("run config must contain a nonempty models list")
    ids: set[str] = set()
    for model in config["models"]:
        if not isinstance(model, dict) or not isinstance(model.get("id"), str) or not model["id"]:
            raise ValidationError("each model config needs a nonempty id")
        if model["id"] in ids:
            raise ValidationError(f"duplicate model id {model['id']}")
        ids.add(model["id"])
        if "samples" in model and (isinstance(model["samples"], bool) or not isinstance(model["samples"], int) or model["samples"] < 1):
            raise ValidationError(f"models[{model['id']!r}].samples must be a positive integer")
        if "allow_notes" in model and not isinstance(model["allow_notes"], bool):
            raise ValidationError(f"models[{model['id']!r}].allow_notes must be a boolean")
        if not isinstance(model.get("provider"), str):
            raise ValidationError(f"model {model['id']} needs provider")
    run = config.setdefault("run", {})
    modalities = run.setdefault("modalities", ["text"])
    if not isinstance(modalities, list) or not modalities or not set(modalities) <= {"text", "image"}:
        raise ValidationError("run.modalities must be a nonempty subset of text,image")
    for key, default in (("samples", 1), ("concurrency", 4), ("retries", 2)):
        value = run.setdefault(key, default)
        if not isinstance(value, int) or value < (0 if key == "retries" else 1):
            raise ValidationError(f"run.{key} must be a valid integer")
    rate_limit_retries = run.setdefault("rate_limit_retries", 4)
    if not isinstance(rate_limit_retries, int) or rate_limit_retries < 0:
        raise ValidationError("run.rate_limit_retries must be a non-negative integer")
    run.setdefault("prompt_version", "LPB-Prompt/9")
    mode = run.setdefault("section_b_mode", "single_shot")
    if mode not in {"single_shot", "stepwise"}:
        raise ValidationError("run.section_b_mode must be single_shot or stepwise")
    stepwise = run.setdefault("stepwise", {})
    if not isinstance(stepwise, dict):
        raise ValidationError("run.stepwise must be an object")
    max_turns = stepwise.setdefault("max_turns", 20)
    if not isinstance(max_turns, int) or max_turns < 1:
        raise ValidationError("run.stepwise.max_turns must be a positive integer")
    max_facts = stepwise.setdefault("max_facts_per_turn", 20)
    if not isinstance(max_facts, int) or max_facts < 1:
        raise ValidationError("run.stepwise.max_facts_per_turn must be a positive integer")
    max_stalled = stepwise.setdefault("max_stalled_turns", 2)
    if not isinstance(max_stalled, int) or max_stalled < 1:
        raise ValidationError("run.stepwise.max_stalled_turns must be a positive integer")
    stop_on_error = stepwise.setdefault("stop_on_error", False)
    if not isinstance(stop_on_error, bool):
        raise ValidationError("run.stepwise.stop_on_error must be a boolean")
    for key in ("max_cost_usd_per_case", "max_elapsed_seconds_per_case"):
        value = stepwise.setdefault(key, None)
        if value is not None and (
            isinstance(value, bool) or not isinstance(value, (int, float)) or value <= 0
        ):
            raise ValidationError(f"run.stepwise.{key} must be null or a positive number")
    if stepwise["max_cost_usd_per_case"] is not None:
        for model in config["models"]:
            pricing = model.get("pricing")
            if not isinstance(pricing, dict) or not all(
                isinstance(pricing.get(key), (int, float))
                for key in ("input_per_million", "output_per_million")
            ):
                raise ValidationError(
                    "run.stepwise.max_cost_usd_per_case requires input/output pricing for every model"
                )
    # Difficulty-scaled ceilings. Puzzles carry an integer difficulty of 1-10
    # (constructor-assigned, human-calibrated), and a fixed per-case ceiling
    # is wrong at both ends: it wastes budget on trivial puzzles and censors
    # hard ones before they can finish. When a scale factor is set, the
    # effective ceiling for a case is difficulty x factor, and the flat
    # max_* values act as absolute caps. Empirical anchor: a difficulty-4
    # Cave completed twice at $4.68 and $5.78, so 1.5 dollars per difficulty
    # point clears its most expensive solve with margin.
    for key, default in (
        ("cost_usd_per_difficulty", None),
        ("seconds_per_difficulty", None),
        ("turns_per_difficulty", None),
    ):
        value = stepwise.setdefault(key, default)
        if value is not None and (
            isinstance(value, bool) or not isinstance(value, (int, float)) or value <= 0
        ):
            raise ValidationError(f"run.stepwise.{key} must be null or a positive number")
    if stepwise["cost_usd_per_difficulty"] is not None:
        for model in config["models"]:
            pricing = model.get("pricing")
            if not isinstance(pricing, dict) or not all(
                isinstance(pricing.get(key), (int, float))
                for key in ("input_per_million", "output_per_million")
            ):
                raise ValidationError(
                    "run.stepwise.cost_usd_per_difficulty requires input/output pricing for every model"
                )
    # Working notes (default off, so frozen behaviour is bit-identical).
    # When enabled, a model may return a short notebook of general technique
    # that is carried verbatim into its next turn. Notes are unverified,
    # unscored, and never valid as premises, so nothing downstream depends on
    # them; they exist to spare a model rediscovering the same technique each
    # turn, and to record what abstractions it forms mid-solve. The character
    # cap keeps them from growing into a per-turn cost of their own.
    allow_notes = stepwise.setdefault("allow_notes", False)
    if not isinstance(allow_notes, bool):
        raise ValidationError("run.stepwise.allow_notes must be a boolean")
    notes_chars = stepwise.setdefault("notes_max_chars", 1200)
    # Versioned separately from prompt_version so that enabling notes never
    # relabels the frozen base task: a notes-off run stays LPB-Prompt/9 while
    # notes runs are distinguishable, and the label enters the config hash so
    # two notes revisions can never share a run directory.
    notes_version = stepwise.setdefault("notes_prompt_version", "LPB-Notes/3")
    if not isinstance(notes_version, str) or not notes_version:
        raise ValidationError("run.stepwise.notes_prompt_version must be a nonempty string")
    if isinstance(notes_chars, bool) or not isinstance(notes_chars, int) or notes_chars < 1:
        raise ValidationError("run.stepwise.notes_max_chars must be a positive integer")
    seed = run.setdefault("seed", 0)
    if not isinstance(seed, int):
        raise ValidationError("run.seed must be an integer")
    return config


def expand_cases(items: list[dict[str, Any]], config: dict[str, Any]) -> list[Case]:
    """Create the Cartesian experiment design after capability/split filtering."""
    run = config["run"]
    section_filter = set(run.get("sections", ["A", "B", "C"]))
    split_filter = set(run.get("splits", ["pilot", "dev", "public", "private"]))
    cases: list[Case] = []
    for item in items:
        if item["section"] not in section_filter or item["split"] not in split_filter:
            continue
        supported = set(item.get("modalities", ["text", "image"]))
        for model in config["models"]:
            model_modalities = set(model.get("modalities", ["text", "image"]))
            for modality in run["modalities"]:
                if modality not in supported or modality not in model_modalities:
                    continue
                # Per-model sample override: expensive arms (frontier high
                # effort) run fewer samples than the run default, which is the
                # stratified-subset cost policy expressed in config rather
                # than by splitting configs per arm.
                model_samples = model.get("samples", run["samples"])
                for sample in range(model_samples):
                    mode = run["section_b_mode"] if item["section"] == "B" else "single_shot"
                    cases.append(Case(item=item, client_id=model["id"], modality=modality, sample=sample, mode=mode))
    return cases


def _case_ceilings(item: dict[str, Any], stepwise_config: dict[str, Any]) -> dict[str, Any]:
    """Resolve this case's ceilings from item difficulty.

    Returns the effective cost, elapsed, and turn ceilings. A scale
    factor produces difficulty x factor; the flat max_* values remain
    absolute caps, so a scaled ceiling never exceeds them. Items without
    a numeric difficulty fall back to the flat values unchanged.
    """
    difficulty = item.get("tags", {}).get("difficulty")
    scaled: dict[str, Any] = {
        "cost": stepwise_config["max_cost_usd_per_case"],
        "seconds": stepwise_config["max_elapsed_seconds_per_case"],
        "turns": stepwise_config["max_turns"],
    }
    if not isinstance(difficulty, int) or isinstance(difficulty, bool):
        return scaled
    cost_factor = stepwise_config.get("cost_usd_per_difficulty")
    if cost_factor is not None:
        value = difficulty * cost_factor
        scaled["cost"] = value if scaled["cost"] is None else min(value, scaled["cost"])
    seconds_factor = stepwise_config.get("seconds_per_difficulty")
    if seconds_factor is not None:
        value = difficulty * seconds_factor
        scaled["seconds"] = value if scaled["seconds"] is None else min(value, scaled["seconds"])
    turns_factor = stepwise_config.get("turns_per_difficulty")
    if turns_factor is not None:
        scaled["turns"] = min(int(difficulty * turns_factor), scaled["turns"])
    return scaled


async def run_evaluation(
    items: list[dict[str, Any]], config: dict[str, Any], output: str | Path, *, resume: bool = True
) -> dict[str, Any]:
    """Execute pending cases and return a compact operational summary.

    A preexisting output directory is reusable only when all provenance hashes
    match. ``--no-resume`` deliberately requires a fresh directory rather than
    overwriting traces, keeping destructive ambiguity out of the runner.
    """
    config = validate_run_config(config)
    output_dir = Path(output)
    output_dir.mkdir(parents=True, exist_ok=True)
    results_path = output_dir / "results.jsonl"
    assets_dir = output_dir / "assets"
    prompt_version = config["run"]["prompt_version"]
    cases = expand_cases(items, config)
    clients: dict[str, BaseClient] = {model["id"]: make_client(model) for model in config["models"]}
    model_configs = {model["id"]: model for model in config["models"]}
    random.Random(config["run"]["seed"]).shuffle(cases)
    existing_rows = read_jsonl(results_path) if results_path.exists() else []
    # -----------------------------------------------------------------------
    # RESUME SEMANTICS
    #
    # A case is complete when its most recent trace is anything other than a
    # provider error: ok and format_error traces are model evidence and are
    # never re-executed, while provider errors (missing credentials, network
    # failures, rate-limit exhaustion) represent no model behavior at all and
    # are retried on resume. Scoring keeps only the last trace per case_id,
    # so a retried case's stale provider-error row is inert history in the
    # append-only log rather than a duplicate measurement.
    # -----------------------------------------------------------------------
    last_status: dict[str, str] = {}
    for row in existing_rows:
        last_status[row["case_id"]] = row["status"]
    existing = (
        {case_id for case_id, status in last_status.items() if status != "provider_error"}
        if resume
        else set()
    )
    pending = [case for case in cases if case.case_id(prompt_version) not in existing]
    # -----------------------------------------------------------------------
    # RUN FREEZE AND RESUME GUARD
    #
    # The manifest is written before provider calls and acts as the directory's
    # ownership record. Existing traces are trusted only when their manifest has
    # the same dataset, config, and prompt identities. This prevents a common
    # eval failure mode: silently mixing partial runs after editing an item or a
    # decoding parameter.
    # -----------------------------------------------------------------------
    manifest = {
        "format": "LPB-Run/1",
        "harness_version": __version__,
        "created_at": utc_now(),
        "python": sys.version,
        "platform": platform.platform(),
        "dataset_hash": sha256_value(items),
        "config_hash": sha256_value(config),
        "prompt_version": prompt_version,
        "case_count": len(cases),
        "config": config,
    }
    manifest["run_id"] = sha256_value({key: value for key, value in manifest.items() if key != "created_at"})[:16]
    manifest_path = output_dir / "manifest.json"
    if manifest_path.exists():
        previous = read_json(manifest_path)
        for key in ("dataset_hash", "config_hash", "prompt_version"):
            if previous.get(key) != manifest.get(key):
                raise ValidationError(
                    f"output directory belongs to a different run ({key} mismatch); choose a new --output directory"
                )
        manifest = previous
    elif results_path.exists():
        raise ValidationError("results.jsonl exists without a manifest; choose a new --output directory")
    else:
        write_json(manifest_path, manifest)
    if results_path.exists() and not resume:
        raise ValidationError("--no-resume requires a new output directory")
    semaphore = asyncio.Semaphore(config["run"]["concurrency"])

    # -----------------------------------------------------------------------
    # SINGLE-CASE LIFECYCLE
    #
    # Rendering happens before the provider call; network work is semaphore-
    # bounded; retries preserve the same case identity; and every outcome is
    # represented as a trace, including provider and format errors. The raw text
    # is recorded before shared parsing so later parser improvements never erase
    # evidence of what the model actually emitted.
    # -----------------------------------------------------------------------
    async def execute(case: Case) -> dict[str, Any]:
        case_id = case.case_id(prompt_version)
        client = clients[case.client_id]
        record: dict[str, Any] = {
            "format": "LPB-Trace/1",
            "run_id": manifest["run_id"],
            "case_id": case_id,
            "item_id": case.item["item_id"],
            "section": case.item["section"],
            "family": case.item["state"]["family"],
            "ruleset_id": case.item["state"]["ruleset_id"],
            "lineage_id": case.item["lineage_id"],
            "split": case.item["split"],
            "model_id": case.client_id,
            "provider": client.provider,
            "provider_model": client.model,
            "modality": case.modality,
            "sample": case.sample,
            "mode": case.mode,
            "state_hash": sha256_value(case.item["state"]),
            "started_at": utc_now(),
        }
        async with semaphore:
            start = time.perf_counter()
            if case.mode == "stepwise":
                await _execute_stepwise(case, case_id, client, record)
            else:
                await _execute_single_shot(case, case_id, client, record)
            record["latency_seconds"] = time.perf_counter() - start
        record["finished_at"] = utc_now()
        return record

    async def _call_with_retries(
        client: BaseClient, prompt: str, image_path: Path | None, context: dict[str, Any]
    ) -> tuple[Any, str | None, int]:
        """Bounded-retry provider call shared by both execution modes.

        Two independent retry budgets: ordinary transport failures get the
        short exponential backoff under run.retries, while rate-limit
        responses (429, and the 503/529 overload family) get their own
        run.rate_limit_retries budget with provider-guided waits - the
        Retry-After header when present, else 15s doubling, capped at 120s.
        Sleeping happens while holding the concurrency semaphore, which is
        deliberate: a rate-limited slot throttling itself is exactly the
        pressure reduction the provider asked for.
        """
        error: str | None = None
        attempts = 0
        transport_attempt = 0
        rate_attempt = 0
        while True:
            attempts += 1
            try:
                result = await client.generate(prompt, image_path=image_path, context=context)
                return result, None, attempts
            except ProviderError as exc:
                error = str(exc)
                if getattr(exc, "status_code", None) in {429, 503, 529}:
                    if rate_attempt >= config["run"]["rate_limit_retries"]:
                        return None, error, attempts
                    guided = getattr(exc, "retry_after", None)
                    delay = guided if guided is not None else 15 * (2 ** rate_attempt)
                    rate_attempt += 1
                    await asyncio.sleep(min(120.0, max(1.0, float(delay))))
                else:
                    if transport_attempt >= config["run"]["retries"]:
                        return None, error, attempts
                    await asyncio.sleep(min(8, 2 ** transport_attempt))
                    transport_attempt += 1

    async def _execute_single_shot(case: Case, case_id: str, client: BaseClient, record: dict[str, Any]) -> None:
        image_path: Path | None = None
        if case.modality == "image":
            image_path = assets_dir / f"{case.item['item_id']}.png"
            if not image_path.exists():
                render_state_png(case.item["state"], image_path)
            prompt = task_for_section(case.item["section"])
        else:
            prompt = build_prompt(case.item)
        context = {
            "item_id": case.item["item_id"],
            "section": case.item["section"],
            "sample": case.sample,
            "modality": case.modality,
        }
        result, error, attempts = await _call_with_retries(client, prompt, image_path, context)
        record.update(prompt_hash=sha256_value(prompt), prompt_text=prompt, attempts=attempts)
        if result is None:
            record.update(status="provider_error", error=error)
            return
        if image_path is not None:
            record["image_path"] = str(image_path.relative_to(output_dir))
            record["image_sha256"] = sha256_file(image_path)
        record.update(
            status="ok",
            provider_request_id=result.provider_request_id,
            response_text=result.text,
            usage=result.usage.as_dict(),
            estimated_cost_usd=estimate_cost(result.usage, model_configs[case.client_id].get("pricing")),
            provider_response=result.raw,
        )
        try:
            record["parsed_response"] = parse_response(case.item["section"], result.text)
        except ValidationError as exc:
            record["status"] = "format_error"
            record["format_error"] = str(exc)

    # -----------------------------------------------------------------------
    # STEPWISE SECTION B LIFECYCLE
    #
    # The specification's stepwise setting scores against the currently
    # available move set, not a canonical path. Each turn is a fresh,
    # stateless single-turn call: the working state is re-rendered with all
    # previously accepted moves appended to ESTABLISHED FACTS, which keeps
    # every turn reproducible from the trace alone. LPB-Move/4 makes each
    # proposed fact carry premises and a justification, but the runner does not
    # trust a model to self-certify depth. A move is accepted for *raw state
    # advancement* when it matches a fact of the unique solution, rejected as
    # wrong when it contradicts one, and recorded as neutral otherwise.
    # Scoring queues the semantic depth decisions and can truncate the legible
    # prefix before the first rejected link without rerunning the provider.
    # Neutral facts are not appended, so the working state never contains an
    # unverified assertion. Termination reasons are recorded explicitly; a
    # format failure after a successful first turn keeps status ``ok`` so the
    # partial solve remains scoreable, while a first-turn failure is a
    # format/provider error exactly as in single-shot mode. Batching requires
    # every fact to stand on the turn-start state, and the runner enforces the
    # configured count. Stall and budget terminals stop scheduling calls
    # without claiming that the model returned STUCK.
    # -----------------------------------------------------------------------

    async def _execute_stepwise(case: Case, case_id: str, client: BaseClient, record: dict[str, Any]) -> None:
        item = case.item
        stepwise_config = config["run"]["stepwise"]
        case_started = time.perf_counter()
        working = copy.deepcopy(item["state"])
        solution = {
            AtomicFact.from_dict(row).key(): AtomicFact.from_dict(row)
            for row in item["gold"]["solution"]["facts"]
        }
        preplaced = set(working["givens"]) | set(working["state_facts"])
        remaining = {key for key, fact in solution.items() if fact.state_string() not in preplaced}
        accepted: set[str] = set()
        wrong = 0
        neutral = 0
        discarded = 0
        # Working notebook carried turn to turn when enabled; None keeps the
        # notes section out of the prompt entirely so frozen runs are byte-identical.
        # Per-model override lets one run carry a notes arm and a no-notes arm
        # of the same underlying model, so the comparison is matched on every
        # other axis and lands in one metrics grouping.
        allow_notes = model_configs[case.client_id].get("allow_notes", stepwise_config["allow_notes"])
        notes_chars = stepwise_config["notes_max_chars"] if allow_notes else None
        notes: str | None = None
        # A model may restate a clue-cell consequence, supplied state fact, or
        # a move accepted on an earlier turn. Those proposals are useful
        # diagnostics, but they are depth 0 at the current turn: they must not
        # mutate the state again, enter the justification queue, or count as
        # newly accepted progress.
        redundant = 0
        turns: list[dict[str, Any]] = []
        usage_totals: dict[str, int] = {}
        cost_total = 0.0
        cost_known = True
        stalled_turns = 0
        terminal = "max_turns"
        # Persist every stopping/batching control in the trace. Budget-limited
        # runs are censored observations, not silent model failures; the
        # terminal reason and mode_config make that distinction auditable.
        ceilings = _case_ceilings(item, stepwise_config)
        record.update(
            status="ok",
            mode_config=dict(stepwise_config, effective_ceilings=ceilings, effective_allow_notes=allow_notes, difficulty=item.get("tags", {}).get("difficulty")),
        )
        for turn_index in range(ceilings["turns"]):
            image_path: Path | None = None
            if case.modality == "image":
                image_path = assets_dir / f"{item['item_id']}.{case_id}.t{turn_index}.png"
                if not image_path.exists():
                    render_state_png(working, image_path)
                prompt = task_for_section(
                    "B",
                    stepwise=True,
                    max_facts=stepwise_config["max_facts_per_turn"],
                    notes_chars=notes_chars,
                )
                if notes_chars and notes:
                    prompt += f"\n\nYOUR NOTES (unverified, carried from your previous turn)\n{notes}"
            else:
                prompt = build_prompt(
                    item,
                    stepwise=True,
                    state=working,
                    max_facts=stepwise_config["max_facts_per_turn"],
                    notes_chars=notes_chars,
                    notes=notes,
                )
            context = {
                "item_id": item["item_id"],
                "section": "B",
                "sample": case.sample,
                "modality": case.modality,
                "turn": turn_index,
            }
            result, error, attempts = await _call_with_retries(client, prompt, image_path, context)
            turn: dict[str, Any] = {"turn": turn_index, "prompt_hash": sha256_value(prompt), "attempts": attempts}
            if image_path is not None:
                turn["image_path"] = str(image_path.relative_to(output_dir))
                turn["image_sha256"] = sha256_file(image_path)
            if result is None:
                turn.update(status="provider_error", error=error)
                turns.append(turn)
                if not turns[:-1]:
                    record.update(status="provider_error", error=error)
                terminal = "provider_error"
                break
            turn.update(
                status="ok",
                provider_request_id=result.provider_request_id,
                response_text=result.text,
                usage=result.usage.as_dict(),
            )
            for key, value in result.usage.as_dict().items():
                usage_totals[key] = usage_totals.get(key, 0) + value
            turn_cost = estimate_cost(result.usage, model_configs[case.client_id].get("pricing"))
            if turn_cost is None:
                cost_known = False
            else:
                cost_total += turn_cost
            try:
                move = parse_move(result.text)
            except ValidationError as exc:
                turn.update(status="format_error", format_error=str(exc))
                turns.append(turn)
                if not turns[:-1]:
                    record.update(status="format_error", format_error=str(exc))
                terminal = "format_error"
                break
            if len(move["facts"]) > stepwise_config["max_facts_per_turn"]:
                message = (
                    f"move contains {len(move['facts'])} facts; configured maximum is "
                    f"{stepwise_config['max_facts_per_turn']}"
                )
                turn.update(status="format_error", format_error=message, move=move)
                turns.append(turn)
                if not turns[:-1]:
                    record.update(status="format_error", format_error=message)
                terminal = "format_error"
                break
            turn_accepted: list[str] = []
            turn_wrong: list[str] = []
            turn_neutral: list[str] = []
            turn_redundant: list[str] = []
            # ORDERED PREFIX ACCEPTANCE (LPB-Move/4)
            #
            # Facts within a response may cite earlier facts of the same
            # response as premises, so they are processed in the order given
            # and each accepted fact joins the working state immediately -
            # the sequential structure human solvers use, where each mark
            # constrains the grid and shortens the next deduction. The
            # safety consequence is that a wrong fact invalidates the
            # premises of everything after it, so the first wrong fact ends
            # acceptance for the response: it is recorded as wrong and all
            # remaining facts are discarded unscored rather than banked.
            # Discarded facts are reported separately and never counted as
            # errors, since the model was not given a fair chance at them.
            discarded_here: list[str] = []
            halted = False
            for row in move["facts"]:
                fact = AtomicFact.from_dict(row)
                key = fact.key()
                if halted:
                    discarded_here.append(key)
                    continue
                if key in solution:
                    if key in remaining and key not in accepted:
                        accepted.add(key)
                        working["state_facts"] = sorted(set(working["state_facts"]) | {fact.state_string()})
                        turn_accepted.append(key)
                    else:
                        redundant += 1
                        turn_redundant.append(key)
                elif any(fact.contradicts(gold) for gold in solution.values()):
                    wrong += 1
                    turn_wrong.append(key)
                    halted = True
                else:
                    neutral += 1
                    turn_neutral.append(key)
            discarded += len(discarded_here)
            # Notes are recorded on every turn for analysis even when the run
            # does not feed them forward, so a notes-off arm still shows what a
            # model would have written. Carrying forward is gated and capped.
            turn_notes = move.get("notes")
            if isinstance(turn_notes, str) and turn_notes.strip():
                turn["notes"] = turn_notes[: stepwise_config["notes_max_chars"]]
                if notes_chars:
                    notes = turn["notes"]
            turn.update(
                move=move,
                accepted=turn_accepted,
                wrong=turn_wrong,
                neutral=turn_neutral,
                redundant=turn_redundant,
                discarded=discarded_here,
            )
            stalled_turns = 0 if turn_accepted else stalled_turns + 1
            turn["consecutive_stalled_turns"] = stalled_turns
            turn["cumulative_estimated_cost_usd"] = cost_total if cost_known else None
            turn["cumulative_elapsed_seconds"] = time.perf_counter() - case_started
            turns.append(turn)
            if move["status"] == "STUCK":
                terminal = "stuck"
                break
            if remaining <= accepted:
                terminal = "solved"
                break
            if stepwise_config["stop_on_error"] and turn_wrong:
                terminal = "stopped_on_error"
                break
            cost_budget = ceilings["cost"]
            if cost_budget is not None and cost_known and cost_total >= cost_budget:
                terminal = "cost_budget"
                break
            elapsed_budget = ceilings["seconds"]
            if elapsed_budget is not None and time.perf_counter() - case_started >= elapsed_budget:
                terminal = "time_budget"
                break
            if stalled_turns >= stepwise_config["max_stalled_turns"]:
                terminal = "stalled"
                break
        # "solved" is completion of the unique solution; wrong proposals are
        # rejected before touching the working state, so they cannot corrupt
        # the final grid and are reported separately (clean_solve is the
        # zero-wrong-move variant, wrong_move_rate the per-move error signal).
        solved = remaining <= accepted
        progress = (len(accepted & remaining) / len(remaining)) if remaining else 1.0
        record.update(
            usage=usage_totals,
            estimated_cost_usd=cost_total if cost_known else None,
            turns=turns,
        )
        if record["status"] == "ok":
            record["parsed_response"] = {
                "format": "LPB-Stepwise/1",
                "move_format": "LPB-Move/4",
                "solved": solved,
                "progress": progress,
                "terminal": terminal,
                "turn_count": len(turns),
                "clean_solve": solved and wrong == 0,
                "accepted_moves": len(accepted),
                "wrong_moves": wrong,
                "neutral_moves": neutral,
                "redundant_moves": redundant,
                "discarded_moves": discarded,
                "expected_moves": len(remaining),
                "consecutive_stalled_turns": stalled_turns,
                "budget_limited": terminal in {"cost_budget", "time_budget", "max_turns"},
            }

    # Completed coroutines are appended by this one event-loop consumer. That
    # serialization makes each JSONL write durable without cross-task locking,
    # while execution itself remains concurrent.
    tasks = [asyncio.create_task(execute(case)) for case in pending]
    completed = 0
    failures = 0
    # The progress display is stderr-only cosmetics (see progress.py): it
    # reads case outcomes as they complete and never touches traces, so run
    # artifacts are byte-identical with or without a TTY attached.
    async with Progress(total=len(pending)) as progress:
        for future in asyncio.as_completed(tasks):
            record = await future
            append_jsonl(results_path, record)
            completed += 1
            failures += record["status"] != "ok"
            progress.record(record["status"])
    summary = {
        "run_id": manifest["run_id"],
        "total_cases": len(cases),
        "resumed_cases": len(existing),
        "executed_cases": completed,
        "failed_cases": failures,
        "results": str(results_path),
    }
    write_json(output_dir / "run-summary.json", summary)
    return summary
