<!--
FILE PURPOSE

This document is the human-facing explanation of the repository's heavy block-
commenting policy. AGENTS.md supplies imperative instructions to future coding
agents; this file explains the rationale to researchers and reviewers. Keeping
both audiences covered makes the convention resilient across tools that do or
do not automatically ingest AGENTS.md.
-->

# Why this repository uses unusually heavy block comments

`puzzle-cot` is not merely application code. It is part of a benchmark whose central claim depends on distinctions that ordinary software often collapses: answer correctness versus deductive justification, automatic checks versus human adjudication, and provisional screens versus publication-grade metrics. A compact implementation can be operationally correct while still being difficult to audit scientifically.

For that reason, each maintained file starts with a substantial explanation of its role, mechanism, boundaries, and invariants. Large mechanism files also contain section-level blocks around important stages. These blocks are intended to let an interested reader understand the architecture before reading individual statements, and to give future language-model contributors enough context to make changes without accidentally weakening the benchmark design.

The comments should answer questions such as:

- What research decision caused this mechanism to exist?
- What data comes in, and what durable artifact comes out?
- Which behavior is automatic, provisional, or human-reviewed?
- What would silently invalidate comparisons across models or modalities?
- Where should a new provider, puzzle verifier, schema version, or metric be added?
- What is deliberately not implemented here?

The desired style is conceptual and explanatory. Avoid line-by-line paraphrases such as “increment the counter” or “open the file.” Long comments should describe the system around the code, not compete with the code for syntax-level detail.

`AGENTS.md` is the normative maintenance contract. `tests/test_commentary.py` provides a basic automated guard that every maintained file still carries its summary marker. Reviewers must still verify semantic accuracy: a stale long comment is more dangerous than a missing short one because readers are likely to trust it.

