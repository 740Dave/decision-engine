# Changelog

## 0.1.0 (draft release, first public version)

The first public version of the Decision engine.

- A Python package, `dsd_engine`, and a command line, `dsd-engine` (also `python -m dsd_engine`), with the commands `validate`, `create`, `list`, `show`, `answer` and `answers`.
- The API contract, `dsd_engine.API_VERSION == "1"`: `DsdEngine` with `create`, `list`, `read` and `answer`, and `DsdRefused` for a refusal. What the version number pins is stated in `README.md` under Limits.
- `answered_by` / `--by` is refused ("answered_by is not recorded yet") instead of being accepted and dropped.
- A decision-support document (DSD) is markdown. A decision that lacks a `What this is` or a `Why it matters`, or whose options table does not parse, is refused.
- An answer is one selected option per decision, with an optional comment. The first answer to a DSD is the stored one; a later attempt is refused.
- Answers are written as plain-text FactLattice (`.lts`) files, one per answered DSD, that need no engine to read. Each records in `recorded-via` how it got in: `cli-ungated`, `cli-gated`, `library-ungated`, `library-gated` or `web-presence-check`. The last is a channel label, not proof that a person answered.
- The standard library is the only dependency. An optional typed writer is used when `factlattice` is importable and `prefer_typed=True` is passed.

Packaging: MIT licence; Python 3.11 or newer (the suite passes on 3.11, 3.12, 3.13 and 3.14, run against the installed package without FactLattice); POSIX only (the engine uses `fcntl`); not published to PyPI.

Known limits (details in `README.md`):

- The `engine` extra points at FactLattice's public repository at one exact commit, because `factlattice` on PyPI is a 0.0.0 name-reservation placeholder with no code. It needs network access and `git`. When either package is published to PyPI, the reference moves to a version pin, and that change is the trigger to revisit it.
- There is no withdraw or replace operation, and no way to change an answer.
- One selection per decision.
- Tested on macOS only; no Windows support.
- `answered_by` (`--by`) is refused with "answered_by is not recorded yet": the answer format does not record who answered.
- Only the concurrent-answer case has a multi-process test.
