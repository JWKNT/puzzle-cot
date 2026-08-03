"""FILE PURPOSE: one user-facing control plane for construction and evaluation.

The CLI composes domain modules into six workflows: dataset validation,
deterministic rendering, model execution, re-scoring with optional human
decisions, the end-to-end pipeline, and item-template creation. It resolves
fixture/adjudication paths relative to the configuration file so manifests are
unambiguous, prints machine-readable summaries, and maps expected harness/input
failures to a stable nonzero exit code.

This file should remain orchestration rather than domain logic. Schema checks
belong in ``validation.py``, provider calls in ``clients.py``, execution in
``runner.py``, and metrics in ``scoring.py``. Keeping that boundary makes CLI and
library use agree. New commands must expose existing mechanisms without
bypassing validation, hashing, resume protection, or adjudication semantics.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path
from typing import Any

from .errors import HarnessError, ValidationError
from .io import canonical_json, read_json, sha256_value, write_json
from .prompts import build_prompt
from .rendering import parse_state_text, render_state_png, render_state_text
from .runner import run_evaluation, validate_run_config
from .scoring import score_run
from .templates import item_template
from .validation import load_dataset


def _config(path: str | Path) -> dict[str, Any]:
    """Load a config and make its local file references location-independent."""
    source = Path(path).resolve()
    config = read_json(source)
    if not isinstance(config, dict):
        raise ValidationError("config must be a JSON object")
    for model in config.get("models", []):
        if model.get("provider") == "fixture" and isinstance(model.get("responses"), str):
            response_path = Path(model["responses"])
            if not response_path.is_absolute():
                model["responses"] = str((source.parent / response_path).resolve())
    if isinstance(config.get("adjudications"), str):
        path_value = Path(config["adjudications"])
        if not path_value.is_absolute():
            config["adjudications"] = str((source.parent / path_value).resolve())
    return validate_run_config(config)


def command_validate(args: argparse.Namespace) -> int:
    items = load_dataset(args.dataset)
    sections = {section: 0 for section in "ABC"}
    families: set[str] = set()
    for item in items:
        sections[item["section"]] += 1
        families.add(item["state"]["family"])
        text = render_state_text(item["state"])
        parsed = parse_state_text(text)
        if sha256_value(parsed) != sha256_value(item["state"]):
            raise ValidationError(f"round-trip hash mismatch for {item['item_id']}")
    result = {
        "valid": True,
        "items": len(items),
        "sections": sections,
        "families": sorted(families),
        "dataset_hash": sha256_value(items),
        "round_trip": "passed",
    }
    print(canonical_json(result, pretty=True))
    return 0


def command_render(args: argparse.Namespace) -> int:
    items = load_dataset(args.dataset)
    selected = [item for item in items if not args.item or item["item_id"] == args.item]
    if not selected:
        raise ValidationError(f"item not found: {args.item}")
    output = Path(args.output)
    for item in selected:
        item_dir = output / item["item_id"]
        item_dir.mkdir(parents=True, exist_ok=True)
        (item_dir / "state.txt").write_text(render_state_text(item["state"]) + "\n", encoding="utf-8")
        (item_dir / "prompt.txt").write_text(build_prompt(item) + "\n", encoding="utf-8")
        render_state_png(item["state"], item_dir / "state.png")
    print(canonical_json({"rendered": len(selected), "output": str(output.resolve())}, pretty=True))
    return 0


def command_run(args: argparse.Namespace) -> int:
    items = load_dataset(args.dataset)
    config = _config(args.config)
    summary = asyncio.run(run_evaluation(items, config, args.output, resume=not args.no_resume))
    print(canonical_json(summary, pretty=True))
    return 1 if summary["failed_cases"] else 0


def command_score(args: argparse.Namespace) -> int:
    metrics = score_run(args.dataset, args.run, adjudications=args.adjudications)
    print(canonical_json(metrics, pretty=True))
    return 0


def command_path(args: argparse.Namespace) -> int:
    """Print a human-readable solve path from a run directory.

    Reads results.jsonl, keeps only the latest trace per case (matching
    scoring), and either lists cases or prints one case chosen by unique
    case-id prefix. Plaintext on stdout is intentional here: the path view
    is the artifact, so this command is the documented exception to the
    JSON-on-stdout convention.
    """
    from .io import read_jsonl
    from .pathview import case_summaries, format_case_path

    from .progress import _supports_color

    color = sys.stdout.isatty() and _supports_color(sys.stdout) and not args.no_color
    results = Path(args.run) / "results.jsonl"
    if not results.exists():
        raise ValidationError(f"no results.jsonl under {args.run}")
    latest: dict[str, dict[str, Any]] = {}
    for trace in read_jsonl(results):
        latest[trace["case_id"]] = trace
    traces = list(latest.values())
    traces.sort(key=lambda t: (t.get("item_id", ""), t.get("model_id", ""), t.get("modality", ""), t.get("sample", 0)))
    if args.list or not args.case:
        for row in case_summaries(traces, color=color):
            print(row)
        if not args.case:
            print("\nuse: puzzle-cot path --run", args.run, "--case <id-prefix>")
        return 0
    matches = [t for t in traces if t["case_id"].startswith(args.case)]
    if not matches:
        raise ValidationError(f"no case id starts with {args.case!r}")
    if len(matches) > 1:
        raise ValidationError(f"prefix {args.case!r} matches {len(matches)} cases; be more specific")
    item = None
    if args.dataset:
        wanted = matches[0].get("item_id")
        for candidate in load_dataset(args.dataset):
            if candidate["item_id"] == wanted:
                item = candidate
                break
    print(format_case_path(matches[0], item=item, color=color, width=args.width, grid=args.grid, show_notes=args.notes))
    return 0


def command_visualize(args: argparse.Namespace) -> int:
    """Render an authored item (puzzle, solution, or both) in the terminal.

    Plaintext on stdout, the same documented exception as path and costs:
    the rendering is the requested artifact.
    """
    from .progress import _supports_color
    from .puzzleview import format_item, item_summaries

    color = sys.stdout.isatty() and _supports_color(sys.stdout) and not args.no_color
    items = load_dataset(args.dataset)
    if not args.item:
        for row in item_summaries(items, color=color):
            print(row)
        print("\nuse: puzzle-cot visualize --dataset", args.dataset, "--item <item-id-prefix>")
        return 0
    matches = [item for item in items if str(item["item_id"]).startswith(args.item)]
    if not matches:
        raise ValidationError(f"no item id starts with {args.item!r}")
    if len(matches) > 1:
        raise ValidationError(f"prefix {args.item!r} matches {len(matches)} items; be more specific")
    view = "puzzle"
    if args.both:
        view = "both"
    elif args.full_solution:
        view = "full"
    elif args.solution:
        view = "solution"
    print(format_item(matches[0], view=view, color=color, rules=args.rules))
    return 0


def command_costs(args: argparse.Namespace) -> int:
    """Plaintext cost table (documented stdout exception, like path)."""
    from .io import read_jsonl
    from .reports import cost_table

    scores = Path(args.run) / "item-scores.jsonl"
    if not scores.exists():
        raise ValidationError(f"no item-scores.jsonl under {args.run}; run score first")
    print(cost_table(read_jsonl(scores)))
    return 0


def command_adjudicate(args: argparse.Namespace) -> int:
    """Interactive queue session; appends compatible decision rows."""
    from .adjudication import load_decisions
    from .io import append_jsonl, read_jsonl
    from .review import run_session

    queue_path = Path(args.run) / "adjudication-queue.jsonl"
    if not queue_path.exists():
        raise ValidationError(f"no adjudication-queue.jsonl under {args.run}; run score first")
    entries = read_jsonl(queue_path)
    if args.kind:
        entries = [entry for entry in entries if entry.get("kind") == args.kind]
    existing = load_decisions(args.decisions if Path(args.decisions).exists() else None)
    decisions = run_session(entries, existing, input, print)
    for row in decisions:
        append_jsonl(Path(args.decisions), row)
    if decisions:
        print(f"appended {len(decisions)} decision(s) to {args.decisions}")
        print(f"re-score to apply:  puzzle-cot score --dataset <dataset> --run {args.run} --adjudications {args.decisions}")
    return 0


def command_pipeline(args: argparse.Namespace) -> int:
    items = load_dataset(args.dataset)
    config = _config(args.config)
    summary = asyncio.run(run_evaluation(items, config, args.output, resume=not args.no_resume))
    metrics = score_run(args.dataset, args.output, adjudications=config.get("adjudications"))
    print(canonical_json({"run": summary, "metrics": metrics}, pretty=True))
    return 1 if summary["failed_cases"] else 0


def command_new_item(args: argparse.Namespace) -> int:
    target = Path(args.output)
    if target.exists() and not args.force:
        raise ValidationError(f"refusing to overwrite existing file: {target}; pass --force")
    write_json(target, item_template(args.section, args.item_id, args.puzzle_id))
    print(canonical_json({"created": str(target.resolve())}, pretty=True))
    return 0


def parser() -> argparse.ArgumentParser:
    """Declare the complete stable command surface in one reviewable place."""
    root = argparse.ArgumentParser(prog="puzzle-cot", description="WPC deductive-reasoning benchmark harness")
    sub = root.add_subparsers(dest="command", required=True)

    validate = sub.add_parser("validate", help="validate dataset schemas, split invariants, and round trips")
    validate.add_argument("--dataset", required=True)
    validate.set_defaults(function=command_validate)

    render = sub.add_parser("render", help="render deterministic text prompts and paired PNG inputs")
    render.add_argument("--dataset", required=True)
    render.add_argument("--output", required=True)
    render.add_argument("--item")
    render.set_defaults(function=command_render)

    run = sub.add_parser("run", help="run model cases and write resumable traces")
    run.add_argument("--dataset", required=True)
    run.add_argument("--config", required=True)
    run.add_argument("--output", required=True)
    run.add_argument("--no-resume", action="store_true")
    run.set_defaults(function=command_run)

    path = sub.add_parser("path", help="print a human-readable solve path from a run (plaintext)")
    path.add_argument("--run", required=True)
    path.add_argument("--case", help="case id prefix; omit to list cases")
    path.add_argument("--list", action="store_true", help="list cases and exit")
    path.add_argument("--dataset", help="dataset dir; enables grid views for the case item")
    path.add_argument("--grid", choices=["none", "final", "turns"], default="none",
                      help="overlay deduced facts on the authored grid")
    path.add_argument("--width", type=int, default=100, help="wrap width for justifications")
    path.add_argument("--notes", action="store_true", help="show the working notebook at every turn, not only when it changes")
    path.add_argument("--no-color", action="store_true", help="disable ANSI color even on a TTY")
    path.set_defaults(function=command_path)

    visualize = sub.add_parser("visualize", help="render an authored puzzle or its solution in the terminal")
    visualize.add_argument("--dataset", required=True)
    visualize.add_argument("--item", help="item id prefix; omit to list items")
    visualize.add_argument("--solution", action="store_true", help="show the gold solution (Section A: annotated closure)")
    visualize.add_argument("--full-solution", action="store_true", help="Section A: underlying solution instead of the closure")
    visualize.add_argument("--both", action="store_true", help="puzzle and solution side by side")
    visualize.add_argument("--rules", action="store_true", help="include rule text and legend")
    visualize.add_argument("--no-color", action="store_true", help="disable ANSI color even on a TTY")
    visualize.set_defaults(function=command_visualize)

    costs = sub.add_parser("costs", help="cost/outcome table per model/modality/section (plaintext)")
    costs.add_argument("--run", required=True)
    costs.set_defaults(function=command_costs)

    adjudicate = sub.add_parser("adjudicate", help="interactive verdict session over the review queue")
    adjudicate.add_argument("--run", required=True)
    adjudicate.add_argument("--decisions", required=True, help="decisions JSONL to append to (created if missing)")
    adjudicate.add_argument("--kind", help="only review entries of this kind")
    adjudicate.set_defaults(function=command_adjudicate)

    score = sub.add_parser("score", help="score traces and emit the human adjudication queue")
    score.add_argument("--dataset", required=True)
    score.add_argument("--run", required=True)
    score.add_argument("--adjudications")
    score.set_defaults(function=command_score)

    pipeline = sub.add_parser("pipeline", help="validate, run, and score in one command")
    pipeline.add_argument("--dataset", required=True)
    pipeline.add_argument("--config", required=True)
    pipeline.add_argument("--output", required=True)
    pipeline.add_argument("--no-resume", action="store_true")
    pipeline.set_defaults(function=command_pipeline)

    new_item = sub.add_parser("new-item", help="create a Section A, B, or C item template")
    new_item.add_argument("--section", choices=list("ABC"), required=True)
    new_item.add_argument("--item-id", required=True)
    new_item.add_argument("--puzzle-id", required=True)
    new_item.add_argument("--output", required=True)
    new_item.add_argument("--force", action="store_true")
    new_item.set_defaults(function=command_new_item)
    return root


def main(argv: list[str] | None = None) -> int:
    try:
        args = parser().parse_args(argv)
        return int(args.function(args))
    except (HarnessError, ValueError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
