"""FILE PURPOSE: package identity and public version boundary.

This tiny module marks ``src/puzzle_cot`` as the importable harness package and
owns the package version recorded in every run manifest. That version is part of
the scientific provenance of a run: changing scoring, serialization, provider
translation, or validation behavior should be accompanied by a version review
so two materially different harnesses are not presented as interchangeable.

Most functionality remains in focused sibling modules rather than being
re-exported here. Keeping the package root deliberately small avoids hidden
imports, provider initialization, or filesystem work when a consumer merely
asks for the version. Future public API exports may be added here, but this file
must stay free of evaluation side effects.
"""

__version__ = "1.8.0"
