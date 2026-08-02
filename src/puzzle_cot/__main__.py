"""FILE PURPOSE: ``python -m puzzle_cot`` executable bridge.

This module contains no benchmark logic. It turns Python's module-execution
protocol into the same command-line entry point installed as ``puzzle-cot`` by
``pyproject.toml``. Keeping both routes on one ``cli.main`` function guarantees
that editable-source use, packaged use, CI, and user documentation exercise the
same parser, validation, error formatting, and exit-code behavior.

Do not add command implementations here. New commands belong in ``cli.py``;
provider, scoring, and dataset behavior belong in their domain modules. This
file should remain a transparent adapter whose only output is the CLI's exit
status.
"""

from .cli import main

raise SystemExit(main())
