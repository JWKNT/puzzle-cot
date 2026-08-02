#!/usr/bin/env python3
"""FILE PURPOSE

Convert a solved ascii grid into LPB-Solution/1 facts so gold shading is
never typed cell by cell. Stdin: one line per row, whitespace-separated,
'#' = SHADED, anything else (clue digits, '.') = UNSHADED. Output: the JSON
facts array to paste into gold.solution.facts.

Example: python3 tools/solution_from_grid.py --rows 10 --cols 10 < solved.txt
"""

from __future__ import annotations

import argparse
import json
import sys


def main() -> int:
    parser = argparse.ArgumentParser(description="ascii solution grid -> LPB-Solution/1 facts")
    parser.add_argument("--rows", type=int, required=True)
    parser.add_argument("--cols", type=int, required=True)
    args = parser.parse_args()
    lines = [line.split() for line in sys.stdin.read().strip().splitlines() if line.strip()]
    if len(lines) != args.rows:
        raise SystemExit(f"expected {args.rows} rows, got {len(lines)}")
    facts = []
    for row_index, cells in enumerate(lines, 1):
        if len(cells) != args.cols:
            raise SystemExit(f"row {row_index}: expected {args.cols} cells, got {len(cells)}")
        for col_index, cell in enumerate(cells, 1):
            relation = "SHADED" if cell == "#" else "UNSHADED"
            facts.append({"target": f"R{row_index}C{col_index}", "relation": relation, "value": None})
    json.dump(facts, sys.stdout, indent=2)
    print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
