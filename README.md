# The Gnomon Platform: Decision-Engine Repo

<!-- gnomon-platform-opening:start -->
**The Gnomon Platform makes it easy to lead an outstanding AI team that remembers, collaborates with you and produces extraordinary results.**

## Why Gnomon Exists

The Gnomon Platform is built to address four fundamental problems that come up when one person leads a team of AI agents. By so doing, the Gnomon Platform enables more effective collaboration between humans and AI team members. This extensible platform provides value-added wrappers around native AI services, enables a range of MCP services, and provides a web interface for managing agent interactions and multiple projects (workspaces), each with their own agent profiles and capabilities.

| Problem | What the Gnomon Platform does about it |
|---|---|
| **Memory.** An agent starts each session without what the team learned before, and even when a memory store exists it may answer without consulting it. | Specs, decisions and each agent's memory live as plain-text FactLattice files that factlattice-engine can query. Each agent's definition is rendered at launch with its memory inlined, and a failed expansion is shown loudly. |
| **Ambiguity.** Given an unclear spec, or too little context, an agent may guess silently. | The agent puts the choice to you as a decision document, with options, tradeoffs and a recommendation. Your answer is recorded; delivering it back to the agent is the host's job (Gnomon does this as a notice), and the standalone Decision engine delivers nothing itself. |
| **Agent behaviour.** A confident report can rest on a check that never ran. | The harness records every action it takes with its source, status is reported from evidence about the live object, and every change is reviewed by someone who did not write it. |
| **Synthesis.** What a decision needs is scattered across many documents. | Decisions, specs and the links between them form one graph that factlattice-engine can follow, so an agent can gather what bears on a choice. |

The Gnomon design principles ([design-principles](https://github.com/740Dave/gnomon/blob/main/docs/design-principles.md)) also describe the pillars of outstanding teams that the platform builds on (among them compelling purpose, psychological safety, and complementary strengths between the human and the agents) and the principles of the pilot's experience. If you find Gnomon useful and are curious about its approach to human-AI collaboration, that document is worth a read.

## The projects that make up the Gnomon Platform

| Project | What it does for the team | Repository |
|---|---|---|
| **Gnomon engine:** The heart of the platform, and required for the full experience | The harness that runs the team, and the web dashboard you, the pilot, use to lead it. | https://github.com/740Dave/gnomon |
| **factlattice-engine:** Gives agents a memory graph they can query, traverse and update over MCP, kept as plain-text FactLattice (`*.lts`) files that people can read, diff and version too. | The team's memory and shared knowledge. Agent definitions embed factlattice-engine queries for essential knowledge; agents query anything else when they need it, and can update their own or the team's shared memory graph; the next query sees the change. | https://github.com/740Dave/factlattice |
| **Decision engine:** decision-support documents (DSDs) and the decisions-made graph | A single, consistent way for multiple agents to ask you for decisions, with every decision you make stored persistently in FactLattice files that factlattice-engine can query. | https://github.com/740Dave/decision-engine |
| **Gnomon plugins:** Gnomon supports platform-wide plugins and workspace-specific plugins. | A library of optional, platform-wide capability enhancements. Workspace-specific plugins are typically developed by users to meet a particular project's needs. | https://github.com/740Dave/gnomon-plugins |

<!-- gnomon-platform-opening:end -->

## This repository

The Decision engine is the part of the Gnomon Platform that turns an agent's question into a decision-support document (a DSD) and records a person's answer. This repository holds the engine: a Python package, `dsd_engine`, with a command line.

**Status: draft release, version 0.1.0; available as of this release.** Install with `pip install "dsd-engine @ git+https://github.com/740Dave/decision-engine"`; it is not on PyPI. The Python API reports its contract version as `dsd_engine.API_VERSION` (`"1"`; see [Limits](#limits) for what that number does and does not cover).

What it does:

1. An agent files a DSD: a markdown document of decisions, each with its context, its options and tradeoffs, and a recommendation. The engine refuses a decision that lacks its context.
2. A person answers: one selected option per decision, and an optional comment.
3. The engine records the answer as plain-text FactLattice (`.lts`) files, one file per answered DSD. The files can be read, diffed and versioned with no engine installed. factlattice-engine can query them, but nothing here requires it.

What it does not do yet: a standalone interface for answering is planned, not built (answers come in through the command line or the Python API today). Gnomon's Decisions tab is planned to switch to this engine once it is public and installed; until then it runs Gnomon's own copy. The engine never delivers an answer to anyone: a host that wants to be told passes an `on_answered` function to the Python API.

## Install

The package is **not on PyPI**. Its distribution name is `dsd-engine` and its import name is `dsd_engine`; the repository is called `decision-engine`. A different project called `decision-engine` exists on PyPI, so do not run `pip install decision-engine`. Install from a clone or from the repository URL:

    git clone https://github.com/740Dave/decision-engine
    pip install ./decision-engine

    pip install "dsd-engine @ git+https://github.com/740Dave/decision-engine"

Requirements:

- **Python 3.11 or newer.** The test suite, run against the installed package without FactLattice, passes on Python 3.11.11, 3.12.13, 3.13.13 and 3.14.6 (macOS); Python 3.10 and older are untested.
- **A POSIX system.** The engine takes file locks with `fcntl`, which Windows does not have, so filing and answering fail at run time there. The suite has been run on macOS only; Linux is untested.
- No other package: the engine uses the standard library only.

## Quick start

The command line is `dsd-engine` (or `python -m dsd_engine`). Every command takes `--json` to print JSON. Exit codes: 0 ok, 1 refused or failed (the reason goes to stderr; `validate` prints its refusal on stdout), 2 usage error. `--root` is the engine's store directory; it is created on first use.

Check a DSD file without a store. This runs the context guard only (every decision has its `What this is` and `Why it matters`); `create` additionally refuses a decision whose options table does not parse:

    dsd-engine validate tests/fixtures/sample_dsd.md

File it, as a sender called `agent-1`:

    dsd-engine create --root ./store --from-id agent-1 tests/fixtures/sample_dsd.md
    dsd-engine list --root ./store
    dsd-engine show --root ./store <dsd id>

`create` prints the new id (`dsd-` and a lower-case hexadecimal number; it is built from the clock in milliseconds). Write the answer as a JSON file that maps each decision id to a selection and an optional comment:

    {
      "D1": {"selected": ["Ship now"], "comment": "Agreed."},
      "D2": {"selected": ["Beta"]}
    }

Record it, then read the answers back:

    dsd-engine answer --root ./store <dsd id> answer.json
    dsd-engine answers --root ./store
    dsd-engine list --root ./store --status answered

A second `answer` for the same DSD is refused (exit 1): the first answer wins.

`list --status` takes `pending`, `answered` or any other status string the stored records carry. `answers` reads the `.lts` files directly and takes an optional DSD id. `--answers-dir D` on any command that takes `--root` keeps the answer files in `D` instead of `<root>/answers`.

## The Python API

    from dsd_engine import DsdEngine, DsdRefused

    engine = DsdEngine("./store")
    filed = engine.create("agent-1", markdown_text)      # {"dsd_id", "instance_id", "path", "status", "n_decisions", "documents", "document_warnings"}
    engine.list("pending")                               # newest first
    engine.read(filed["dsd_id"])                         # the decisions and, once answered, the answers
    engine.answer(filed["dsd_id"], {"D1": {"selected": ["Ship now"]}, "D2": {"selected": ["Beta"]}})

Four calls make up the contract: `create`, `list`, `read` and `answer`. A refusal raises `DsdRefused`, with a message safe to show a person, and nothing is written. The constructor takes, among others: `clock` (epoch seconds), `tz` (the zone for the `decided-in-session` date; UTC by default), `answers_dir`, `channel`, `doc_roots`, `on_answered`, `prefer_typed` and `settings`. Its docstrings describe each one.

## The DSD format

A DSD is markdown. Each decision is a level-3 heading that starts with `D` and a number:

    # Release decisions

    ## Theme Release

    ### D1 · Ship the first release?
    **What this is:** Whether to ship the first release now.
    **Why it matters:** Shipping early gets feedback but locks the interface.
    | Option | Tradeoffs |
    |---|---|
    | **Ship now** | Fast feedback, interface locked early |
    | Wait a week | More polish, slower feedback |
    **My recommendation:** Ship now
    **Your call:** ____
    **Comments:**

- A level-2 heading names a theme for the decisions below it.
- **The context guard.** Every decision needs a non-empty `**What this is:**` and `**Why it matters:**`. A DSD where any decision lacks either is refused, and so is one with no `D<n>` decision. The guard checks that the text is there, not that it says anything.
- **Options.** The options table must start with exactly the header `| Option | Tradeoffs |` and a delimiter row. A decision whose table does not parse to at least one option is refused when it is filed.
- **Recommendation.** `**My recommendation:**` names an option. Failing that, an option whose first cell is bold is the recommendation. The recommendation is shown as a mark only: nothing is selected for the person.
- `**Your call:**` is the line the answer is written back to. A decision with no such line cannot be answered.
- `**Documents:** a.md; ~/b/c.pdf` (before the first decision, or inside a decision) lists documents to attach.
- A decision heading may carry a `[multi]` tag. It is parsed, but a `[multi]` decision still takes one selection only.

`tests/fixtures/sample_dsd.md` is a complete example.

## Answers

An answer must cover every decision that has a `**Your call:**` line, and its selection must be one of the options as written, character for character, or the always-available `Neither / None — explain`, which requires a comment. A decision takes one selection. A comment is optional otherwise. The comment is kept exactly as sent in the stored record and, in the answer file, as one line, with each run of line breaks shown as ` ¶ `.

`DsdEngine.answer` takes `{decision id: {"selected": [labels], "comment": text}}` (`selected` may also be a bare string). It also takes `answer_gate` (a function of your own that must return exactly `True` to let an answer through), `submit_evidence` (a text written on the root node, with square brackets removed and line breaks folded to spaces), `source_path` and `answer_fields`. `answered_by` is refused with "answered_by is not recorded yet" (and `--by` on the command line with it), because the answer format has no place for it in this version; the parameter stays so the signature is unchanged.

### The answer file

Each answered DSD becomes one file, `<root>/answers/<dsd id>.lts`: a front matter, one root node for the DSD, and one node per answered decision. This is the file the Quick start writes for `tests/fixtures/sample_dsd.md` and the answer JSON above, as written by the command line (the id's hexadecimal part, shown here as `<hex>` and `<HEX>`, and the times differ on every run; the properties are in the order written):

    ---
    title: "DSD Engine — DSD Answers (DEC-DSD-*)"
    id: "SPEC:DSD-ANSWERS-DSD-<HEX>"
    domain: DSD
    scope: "Minted DSD-answer nodes. One root per answered DSD + one child per answered decision. Machine-written; do not hand-edit."
    status: runtime
    ---
    # DSD Engine — DSD Answers [SPEC:DSD-ANSWERS-DSD-<HEX>]

    ## DSD answers for agent-1 (dsd-<hex>) [DEC-DSD-<HEX>]

    - dsd-id: dsd-<hex>
    - instance-id: agent-1
    - answered-count: 2
    - answered-decisions: D1, D2
    - status: answered
    - source-path: agent-1/dsd/dsd-<hex>.json
    - decided-in-session: 2026-11-26
    - recorded-via: cli-ungated

    ## DSD answer D1 — Ship the first release? pending review [DEC-DSD-<HEX>-D1]

    - part-of: [DEC-DSD-<HEX>]
    - dsd-id: dsd-<hex>
    - decision-ref: D1
    - chosen: Ship now
    - comment: Agreed.
    - agreed-with-recommendation: true
    - decided-in-session: 2026-11-26
    - question: Ship the first release? [pending review]
    - theme: Theme Release
    - option-position-chosen: 1
    - option-count: 2
    - recommended-position: 1
    - has-comment: true
    - seconds-from-sent-to-answered: 0
    - answered-at: 2026-11-26T13:26:40Z

    ## DSD answer D2 — Which name for the library? [DEC-DSD-<HEX>-D2]

    - part-of: [DEC-DSD-<HEX>]
    - dsd-id: dsd-<hex>
    - decision-ref: D2
    - chosen: Beta
    - comment: (none)
    - agreed-with-recommendation: n/a
    - decided-in-session: 2026-11-26
    - question: Which name for the library?
    - theme: Theme Naming
    - option-position-chosen: 2
    - option-count: 2
    - recommended-position: 0
    - has-comment: false
    - seconds-from-sent-to-answered: 0
    - answered-at: 2026-11-26T13:26:40Z

- The root node's id is `DEC-DSD-` and the DSD id's hexadecimal part in upper case; a decision node adds `-D<n>`.
- `chosen` is the selected label; `comment` is `(none)` when there is none. A title drops square brackets; the `question` property keeps the question as written.
- `agreed-with-recommendation` is `true`, `false`, or `n/a` when the decision has no recommendation.
- Positions count from 1; `0` means none (the escape hatch was chosen, or the decision has no recommendation). `seconds-from-sent-to-answered` is a whole number, or `unknown`. `answered-at` is a UTC instant.
- `decided-in-session` is a calendar date: UTC unless the engine was built with another `tz`.
- The scalar properties from `option-position-chosen` to `answered-at` are written when `answer_fields` is on, which is the default.
- The file's front matter and root id prefix come from `DsdSettings` (`corpus_id`, `domain`, `product`, `root_prefix`, `scope`). `load_settings(path)` reads them from a JSON file; the command line uses the defaults.
- Answer files and the answer-file layout (the `SPEC:DSD-ANSWERS-` root prefix, the `DEC-DSD-<slug>[-D<n>]` ids) are what other tools read; treat them as part of the engine's output format. The format is not covered by `API_VERSION`.

### `recorded-via`

Every answer records on its root node how it got in. The values are `cli-ungated`, `cli-gated`, `library-ungated`, `library-gated` and `web-presence-check`:

- The `cli` or `library` channel says which entry point was used; `gated` says the caller supplied an `answer_gate` and it passed; `ungated` says no gate was supplied.
- `web-presence-check` is only written by an engine built with `channel="web"` and only when its gate passes. It is a channel label recording that a check passed. **It is not proof that a person answered.** The engine builds no gate of its own and has no setting that requires one.
- A reader reports an answer file that has no `recorded-via` as `unknown (recorded before the field existed)` and a value outside the list as `unrecognised: <value>`.

## The `engine` extra

The name `factlattice` on PyPI is a 0.0.0 name-reservation placeholder with no code, reserved by the maintainers on 2026-11-26, so a plain `factlattice` requirement would install that empty placeholder and give no engine. The `engine` extra therefore points at FactLattice's public repository at one exact commit (there are no tags; it is never a branch):

    pip install "dsd-engine[engine] @ git+https://github.com/740Dave/decision-engine"

which pulls in `factlattice @ git+https://github.com/740Dave/factlattice.git@a0bea8b6f0f0698321afb5b6d2a808ec3a345f22`. It needs network access and `git`. **A limit:** when either package is published to PyPI, this reference moves to a version pin, and that change is the trigger to revisit it. The same FactLattice can be installed on its own with `pip install "factlattice @ git+https://github.com/740Dave/factlattice.git@a0bea8b6f0f0698321afb5b6d2a808ec3a345f22"`.

What the engine adds is the *typed* answer writer, which checks every write against FactLattice's parser. It is used only when a Python caller passes `prefer_typed=True` and `factlattice` is importable; if it is not, the plain-text writer is used and a warning is printed once on stderr. The command line never uses it. Both writers write the same file format, and the plain writer needs nothing but the standard library.

## Limits

- **POSIX only.** See Install.
- **No withdraw or replace.** The engine has no operation to withdraw or replace a filed DSD, and no way to change an answer: the first answer to a DSD is the stored one, and a later attempt is refused.
- **Single selection.** One selected option per decision. `[multi]` decisions are parsed but not collected.
- **Concurrency.** The one multi-process test is `tests/test_race.py`: six processes answering the same DSD at once, 30 rounds. Other concurrent uses are not tested. The locks are advisory and are taken by the engine's own writers only.
- **Attached documents.** `doc_roots` (a Python argument) lists the directories documents may come from. The command line passes none, so every document a DSD lists is recorded as refused, with a warning, when it is filed through the command line.
- **`API_VERSION` is a narrow promise.** `tests/test_api_version.py` pins the signatures of the `DsdEngine` constructor and of `create`, `list`, `read` and `answer`, the channel names, the `recorded-via` values, and the result keys of `answer()` and `read()`. The result keys of `create()` and `list()`, the DSD markdown format, the answer-file layout and the command line are not pinned.
- **Name.** See Install: the PyPI name `decision-engine` is another project's, and this package is not published to PyPI.
- **The `engine` extra** is a limit, described above.
- **Tested on macOS only.**

## Tests

    pip install ./decision-engine pytest
    cd decision-engine && python -m pytest

That runs the suite against the source tree. To test the installed package instead, run from outside the tree with `DSD_TEST_USE_INSTALLED=1` and the path of the tests, for example `cd /tmp && DSD_TEST_USE_INSTALLED=1 python -m pytest /path/to/decision-engine/tests`; the run stops with an error if `dsd_engine` is not imported from `site-packages`. Six tests skip, loudly, unless FactLattice is importable (see above), and one skips for the command-line client only (an argument list cannot carry a lone surrogate). One test, `tests/test_engine_extra.py`, installs the package with `[engine]` in a clean virtual environment and checks that the imported FactLattice is a working engine and not the empty placeholder; it needs network access and `git`, skips loudly without them, and fails instead of skipping when `DSD_REQUIRE_NETWORK_TESTS=1` is set (use that in CI).

## Licence

MIT. See `LICENSE`.
