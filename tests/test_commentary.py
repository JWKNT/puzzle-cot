"""FILE PURPOSE: enforce the repository's reader-first commentary contract.

Long explanatory blocks are part of this research artifact, but ordinary
formatters and future automated contributors may treat them as removable noise.
This test provides a minimum mechanical defense. It scans every maintained
source/config/schema/fixture/document file, requires the ``FILE PURPOSE`` marker
near the beginning, and applies format-aware checks to Python docstrings and JSON
metadata rather than accepting a marker hidden in executable data.

The test cannot prove that prose is accurate or sufficiently detailed. Human
review must still compare comments with behavior. Exact legal text, binary
metadata, caches, and generated outputs are intentionally exempt as specified in
AGENTS.md; their roles should be explained by the nearest maintained parent
file. Add a new suffix or filename to ``MAINTAINED`` when introducing another
human-authored format.
"""

from __future__ import annotations

import ast
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MARKER = "FILE PURPOSE"
MAINTAINED_SUFFIXES = {".py", ".toml", ".yml", ".yaml", ".md", ".json", ".jsonl"}
MAINTAINED_NAMES = {"Makefile", ".gitignore"}
EXEMPT_NAMES = {"LICENSE"}


def maintained_files() -> list[Path]:
    """Return authored files covered by the commentary policy, deterministically."""
    paths: list[Path] = []
    for path in ROOT.rglob("*"):
        if not path.is_file() or path.name in EXEMPT_NAMES:
            continue
        if any(part in {"__pycache__", ".git", ".venv", "runs"} for part in path.parts):
            continue
        if path.name in MAINTAINED_NAMES or path.suffix in MAINTAINED_SUFFIXES:
            paths.append(path)
    return sorted(paths)


class CommentaryContractTests(unittest.TestCase):
    """Check presence and native placement of every required summary block."""

    def test_every_maintained_file_has_nearby_purpose_block(self) -> None:
        missing: list[str] = []
        for path in maintained_files():
            prefix = path.read_text(encoding="utf-8")[:4000]
            if MARKER not in prefix:
                missing.append(str(path.relative_to(ROOT)))
        self.assertEqual(missing, [], f"missing heavy summary blocks: {missing}")

    def test_python_uses_module_docstrings(self) -> None:
        invalid: list[str] = []
        for path in maintained_files():
            if path.suffix != ".py":
                continue
            docstring = ast.get_docstring(ast.parse(path.read_text(encoding="utf-8"))) or ""
            if MARKER not in docstring or len(docstring) < 300:
                invalid.append(str(path.relative_to(ROOT)))
        self.assertEqual(invalid, [], f"Python module docstrings are missing or too thin: {invalid}")

    def test_json_uses_explicit_comment_metadata(self) -> None:
        invalid: list[str] = []
        for path in maintained_files():
            if path.suffix != ".json":
                continue
            value = json.loads(path.read_text(encoding="utf-8"))
            comment = value.get("$comment", value.get("_comment")) if isinstance(value, dict) else None
            rendered = json.dumps(comment, ensure_ascii=False) if comment is not None else ""
            if MARKER not in rendered or len(rendered) < 180:
                invalid.append(str(path.relative_to(ROOT)))
        self.assertEqual(invalid, [], f"JSON comment metadata is missing or too thin: {invalid}")


if __name__ == "__main__":
    unittest.main()

