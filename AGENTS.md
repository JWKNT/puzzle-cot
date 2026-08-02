# Repository guidance for human and AI contributors

<!--
FILE PURPOSE AND MAINTENANCE CONTRACT

This is the durable instruction file for any future contributor working in this
repository, including Codex, Claude, other coding agents, and human maintainers.
Its most important job is to preserve the project's unusually reader-oriented
commentary style. The harness is research infrastructure: a reader must be able
to audit not only what a function does, but why the mechanism exists, which
benchmark claim it protects, and where human judgment intentionally enters.

These instructions apply to the whole repository. They are deliberately more
specific than normal style guidance so that a future automated edit does not
"clean up" the long comments as redundant. The block comments are part of the
research artifact and its audit trail, not disposable decoration.
-->

## Required heavy block-commenting methodology

Every maintained file must carry a prominent summary block near its beginning. Preserve and update that block whenever behavior changes.

The block should explain, in prose:

1. **Purpose:** why the file exists and which part of the benchmark or harness it owns.
2. **Mechanism:** the important data flow, stages, or abstractions implemented here.
3. **Inputs and outputs:** the records, files, environment values, or calls that cross the boundary.
4. **Invariants:** properties that must remain true for scientific validity, reproducibility, safety, or interoperability.
5. **Extension points and non-goals:** where new providers, schemas, verifiers, metrics, or puzzle families belong, and what this file intentionally does not decide.

Use long, conceptual block comments rather than narrating obvious individual statements. Section-level block comments are expected in mechanism-heavy files such as `clients.py`, `runner.py`, `scoring.py`, and `validation.py` so an interested reader can understand each stage without reverse-engineering control flow.

File-format conventions:

- Python: a substantial module docstring beginning with `FILE PURPOSE`.
- TOML, YAML, Makefiles, shell-like files, and ignore files: a leading comment block containing `FILE PURPOSE`.
- Markdown: a leading HTML comment containing `FILE PURPOSE` so rendered prose remains clean.
- JSON Schema: use the standard `$comment` keyword with a detailed explanation.
- Ordinary JSON under this repository's control: use a top-level `_comment` field. Dataset envelopes may use `{"_comment": ..., "items": [...]}`; the loader must continue to accept legacy bare item arrays.
- JSONL fixtures: use leading `#` comment lines; the harness reader intentionally skips them.
- Generated files, binary files, caches, and exact legal-license text are exempt. Document their role in the nearest maintained parent file instead of modifying their bytes.

Do not shorten an existing summary block merely to reduce line count. If a change invalidates a comment, update the explanation in the same patch. New maintained file types must either adopt a valid native comment/metadata convention or be explicitly covered by an exemption here.

## Verification

Run `make ci` after changes. The test suite includes a commentary-presence audit for maintained files. That audit is a minimum gate, not a substitute for checking whether the comments still tell the truth.

