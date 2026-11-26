This repository is the Decision engine of the Gnomon Platform: a Python package, `dsd_engine`, that stores decision-support documents (DSDs) and records a person's answers as plain-text FactLattice files. The remainder of this document uses the FactLattice format.

<!-- gnomon-platform-lts:start -->
## [GP-PLATFORM] The Gnomon Platform

- kind: platform
- goal: The Gnomon Platform makes it easy to lead an outstanding AI team that remembers, collaborates with you and produces extraordinary results.
- scope: four fundamental problems that come up when one person leads a team of AI agents
- provides-wrappers: value-added wrappers around native AI services
- provides-mcp: a range of MCP services
- provides-web-interface: a web interface for managing agent interactions and multiple projects (workspaces), each with their own agent profiles and capabilities
- problem-memory: an agent starts each session without what the team learned before, and even when a memory store exists it may answer without consulting it
- solution-memory-storage: specs, decisions and each agent's memory live as plain-text FactLattice files that factlattice-engine can query
- model-independence: the memory layer is independent of any model or vendor: FactLattice files are plain text, factlattice-engine runs no model inference, and it serves the graph over MCP, an open protocol, to any MCP client that can launch a local stdio server (measured: Claude Code and OpenAI Codex CLI); an agent built on another model can read and write the same knowledge graph
- harness-scope: only the Gnomon engine harness is tied to one agent today (Claude Code, on macOS); Codex support and Windows and Linux support are planned work in the harness, not limits of the memory layer
- solution-memory-rendering: each agent's definition is rendered at launch with its memory inlined, and a failed expansion is shown loudly
- problem-ambiguity: given an unclear spec, or too little context, an agent may guess silently
- solution-ambiguity-document: the agent puts the choice to the pilot as a decision document, with options, tradeoffs and a recommendation
- solution-ambiguity-answer: the pilot's answer is recorded; delivering it back to the agent is the host's job, through the engine's `on_answered` hook; Gnomon, as a host, delivers it as a notice, and the standalone Decision engine delivers nothing itself
- problem-agent-behaviour: a confident report can rest on a check that never ran
- solution-agent-behaviour-record: the harness records every action it takes with its source
- solution-agent-behaviour-status: status is reported from evidence about the live object
- solution-agent-behaviour-review: every change is reviewed by someone who did not write it
- problem-synthesis: what a decision needs is scattered across many documents
- solution-synthesis: decisions, specs and the links between them form one graph that factlattice-engine can follow, so an agent can gather what bears on a choice
- design-principles: https://github.com/740Dave/gnomon/blob/main/docs/design-principles.md
- design-principles-covers: pillars of outstanding teams (among them compelling purpose, psychological safety, complementary strengths between the human and the agents) and the principles of the pilot's experience
- source: README.md between the gnomon-platform-opening markers, "Why Gnomon Exists"

### [GP-GNOMON-ENGINE] Gnomon engine

- part-of: [GP-PLATFORM]
- repository: https://github.com/740Dave/gnomon
- role: the heart of the platform
- required: for the full experience of the platform
- provides: the harness that runs the team, and the web dashboard the pilot uses to lead it
- status: draft release
- includes-decisions: the Gnomon engine ships its own decision-support documents (gnomon/dsd/), with withdraw, replace and a web interface; the standalone Decision engine covers creating, reading, listing and answering DSDs, and has no withdraw or replace and no UI
- source: README.md between the gnomon-platform-opening markers, "The projects that make up the Gnomon Platform", Gnomon engine row
- source-status: README.md of https://github.com/740Dave/gnomon ("Draft. This README is being written for the first public release.") and the header of its docs/design-principles.md (status: draft)

### [GP-FACTLATTICE-ENGINE] factlattice-engine

- part-of: [GP-PLATFORM]
- repository: https://github.com/740Dave/factlattice
- service-name: `lts-engine`
- role: the team's memory and shared knowledge
- provides: a memory graph agents can query, traverse and update over MCP
- storage: plain-text FactLattice (`.lts`) files that people can read, diff and version
- use-in-definitions: agent definitions embed factlattice-engine queries for essential knowledge
- use-by-agents: agents query anything else when they need it, and can update their own or the team's shared memory graph
- write-visibility: the next query sees the change
- model-independence: no model inference in the engine; any agent, of any model or vendor, whose MCP client can launch a local stdio server can use the same graph (measured: Claude Code and OpenAI Codex CLI); a client limited to remote MCP servers over HTTP needs a bridge; the files themselves need no engine at all to read
- measured-other-client: on 2026-10-28 the maintainers ran OpenAI Codex CLI 0.164.0 (a GPT-6 model) against its own factlattice-engine MCP server process, with the same code and registry, and so the same graph, as a Claude Code session; Codex fetched a node with all its properties, traversed its edges, and wrote a new node through the typed writer, and the Claude Code session then read back exactly what Codex wrote (Codex needs the server's tools approved in its configuration)
- os: POSIX; the MCP server, `call` command line and typed writers import `fcntl`, so not Windows; the optional always-on embedder uses launchd (macOS only); the repository records testing on macOS only
- status: draft release
- readme-status: FactLattice 1.0 — DRAFT; notation and four engine layers implemented and tested
- source: README.md between the gnomon-platform-opening markers, "The projects that make up the Gnomon Platform", factlattice-engine row
- source-status: README.md of https://github.com/740Dave/factlattice, "Status"
- source-service-name: README.md of https://github.com/740Dave/factlattice, engine description

### [GP-DECISION-ENGINE] Decision engine

- part-of: [GP-PLATFORM]
- repository: https://github.com/740Dave/decision-engine
- provides: decision-support documents (DSDs) and the decisions-made graph
- role: a single, consistent way for multiple agents to ask the pilot for decisions
- storage: every decision stored persistently in FactLattice files that factlattice-engine can query
- status: available; not on PyPI: install with `pip install "dsd-engine @ git+https://github.com/740Dave/decision-engine"` (the distribution is `dsd-engine`, the import name `dsd_engine`, the repository `decision-engine`)
- source: README.md between the gnomon-platform-opening markers, "The projects that make up the Gnomon Platform", Decision engine row
- source-status: README.md of https://github.com/740Dave/decision-engine, "Install" (install from a clone or the repository URL; not on PyPI)

### [GP-GNOMON-PLUGINS] Gnomon plugins

- part-of: [GP-PLATFORM]
- repository: https://github.com/740Dave/gnomon-plugins
- kinds: platform-wide plugins and workspace-specific plugins
- role: a library of optional, platform-wide capability enhancements
- workspace-plugins: typically developed by users to meet a particular project's needs
- status: early: the repository holds one plug-in (backup); further plug-ins (print-verbs) are planned
- source: README.md between the gnomon-platform-opening markers, "The projects that make up the Gnomon Platform", Gnomon plugins row
- source-status: README.md of https://github.com/740Dave/gnomon-plugins, "This repository" (lists "backup" as available now and "print-verbs" as planned next)

### Which parts of the Gnomon Platform to use: a decision matrix [GP-ADOPTION-MATRIX]

- part-of: [GP-PLATFORM]
- kind: decision-matrix
- question: which projects of the Gnomon Platform does a given need call for
- rule: read the rows in order; use the first row whose need matches; the status column says whether the project can be used today
- row-1-need: only a structured way for agents to ask a human for decisions, and a record of the answers, without the rest of the platform
- row-1-use: [GP-DECISION-ENGINE]; it writes plain FactLattice files, and [GP-FACTLATTICE-ENGINE] is optional, for querying them; [GP-GNOMON-ENGINE] also includes this capability, if the whole engine is wanted
- row-1-status: available; not on PyPI: install with `pip install "dsd-engine @ git+https://github.com/740Dave/decision-engine"`; to query the answers with factlattice-engine, install `"dsd-engine[engine] @ git+https://github.com/740Dave/decision-engine"`, whose extra installs FactLattice from GitHub at a pinned commit
- row-2-need: only a memory graph agents can query, traverse and write, kept as plain-text files
- row-2-use: [GP-FACTLATTICE-ENGINE] alone, as a Python library, a command line, or an MCP server registered in an MCP client; no other platform project is needed
- row-2-status: draft release
- row-3-need: to lead a team of Claude Code agents on one Mac, with shared memory, decision documents and a web dashboard
- row-3-use: [GP-GNOMON-ENGINE] with [GP-FACTLATTICE-ENGINE]; decision documents are built into [GP-GNOMON-ENGINE]
- row-3-status: Gnomon engine draft release; factlattice-engine draft release
- row-4-need: optional extras such as printing, PDF handling or attention lights
- row-4-use: [GP-GNOMON-PLUGINS], plugins for [GP-GNOMON-ENGINE]
- row-4-status: early: one plug-in (backup) is available; others are planned
- row-5-need: an agent or model other than Claude Code, for example OpenAI Codex
- row-5-use: for memory, [GP-FACTLATTICE-ENGINE] today: any MCP client that can launch a local stdio server can query, traverse and write the same graph, with no dependency on Claude Code (see its measured-other-client line); to run the team in a harness, [GP-GNOMON-ENGINE] supports Claude Code only today
- row-5-status: factlattice-engine: usable from MCP clients that launch local stdio servers, two measured (draft release); Gnomon engine: Claude Code only, Codex support stated as in progress in its README
- row-6-need: an operating system other than macOS
- row-6-use: [GP-FACTLATTICE-ENGINE] is POSIX: its MCP server, `call` command line and typed writers import the POSIX-only `fcntl` module, so they cannot run on Windows; its optional always-on embedder uses launchd, which is macOS only; the repository records no testing outside macOS; [GP-GNOMON-ENGINE] requires macOS
- row-6-status: Gnomon engine: macOS only, Windows and Linux support stated as planned in its README; factlattice-engine: not Windows, other POSIX systems untested
- source: the status and role lines of the project nodes above; README.md of https://github.com/740Dave/gnomon, Requirements; README.md of https://github.com/740Dave/decision-engine, This repository; factlattice/authoring/edit.py of https://github.com/740Dave/factlattice (the fcntl import)
<!-- gnomon-platform-lts:end -->

## [DE-REPO] Decision engine repository

- part-of: [GP-PLATFORM]
- status: available as of this release (draft release, version 0.1.0). Install `pip install "dsd-engine @ git+https://github.com/740Dave/decision-engine"`; not on PyPI
- readme-state: available as of this release (draft release, version 0.1.0). Install `pip install "dsd-engine @ git+https://github.com/740Dave/decision-engine"`; not on PyPI
- version: 0.1.0 (pyproject.toml)
- purpose: the part of the Gnomon Platform that turns an agent's question into a decision-support document and records the pilot's answer
- source: README.md of https://github.com/740Dave/decision-engine, "This repository"
- planned-standalone-interface: planned, not built; answers come in through the command line or the Python API today
- planned-gnomon-integration: planned: Gnomon's Decisions tab will switch to this engine once it is public and installed; until then it runs Gnomon's own copy
- delivery: the engine records an answer and delivers it to no one; a host that wants to be told passes an `on_answered` function to the Python API (dsd_engine/api.py, DsdEngine docstring and the end of `answer`)

### [DE-NAMES] Names and install

- part-of: [DE-REPO]
- repository-name: decision-engine
- distribution-name: dsd-engine
- import-name: dsd_engine
- command: `dsd-engine`, or `python -m dsd_engine`
- pypi: not published; the PyPI project named `decision-engine` is an unrelated project, so `pip install decision-engine` installs the wrong thing
- install: `pip install "dsd-engine @ git+https://github.com/740Dave/decision-engine"`, or `pip install` from a clone
- python: 3.11 or newer (pyproject.toml requires-python); the suite, run against the installed package without FactLattice, passes on 3.11.11, 3.12.13, 3.13.13 and 3.14.6; 3.10 and older are untested
- os: POSIX only; the engine takes file locks with `fcntl` (dsd_engine/store.py, api.py, inbox.py), so creating and answering fail at run time on Windows; the suite was run on macOS only
- dependencies: none beyond the standard library
- licence: MIT (LICENSE)
- source: pyproject.toml; README.md, "Install"

### [DE-API] The Python API

- part-of: [DE-REPO]
- entry-point: `DsdEngine(root)` in dsd_engine/api.py
- calls: `create(instance_id, markdown)`, `list(status=None)`, `read(dsd_id)`, `answer(dsd_id, answers, ...)`
- refusal: a refused call raises `DsdRefused` with a message safe to show a person, and writes nothing
- answers-input: `{decision id: {"selected": [option labels], "comment": text}}`; `selected` may be a bare string; any other field is refused
- api-version: `dsd_engine.API_VERSION` is "1"
- api-version-covers: only what tests/test_api_version.py pins: the signatures of the `DsdEngine` constructor, `create`, `list`, `read` and `answer`; the channel names; the `recorded-via` values; the result keys of `answer()` and `read()`
- api-version-does-not-cover: the result keys of `create()` and `list()`, the DSD markdown format, the answer-file layout, the command line
- time: the `clock` argument gives epoch seconds; `decided-in-session` is a UTC date unless `tz` is given
- source: dsd_engine/api.py; tests/test_api_version.py

### [DE-CLI] The command line

- part-of: [DE-REPO]
- commands: `validate FILE` (no store needed); `create --root R --from-id ID FILE`; `list --root R [--status S]`; `show --root R DSD_ID`; `answer --root R DSD_ID FILE.json`; `answers --root R [DSD_ID]`
- options: `--json` prints JSON; `--answers-dir D` keeps the answer files in D instead of `<root>/answers`
- exit-codes: 0 ok; 1 refused or failed, the reason on stderr; 2 usage error
- answer-json: `{"D1": {"selected": ["Label"], "comment": "text"}}`, one entry per decision
- by-option: `answer --by` is refused ("answered_by is not recorded yet"), exit code 1; the answer format has no place for it in this version
- documents: the command line passes no allowed document roots, so a document listed in a DSD is recorded as refused, with a warning
- typed-writer: the command line never uses the typed writer
- source: dsd_engine/cli.py

### [DE-DSD-FORMAT] The input format of a DSD

- part-of: [DE-REPO]
- shape: markdown; each decision is a level-3 heading starting `D<n>`, usually `### D1 · question`; a level-2 heading names a theme
- decision-lines: `**What this is:**`, `**Why it matters:**`, an options table headed exactly `| Option | Tradeoffs |` with a `|---|---|` row, `**My recommendation:**` (optional), `**Your call:** ____`, `**Comments:**` (optional)
- context-guard: a DSD is refused when no `D<n>` decision is found, or any decision lacks a non-empty `What this is` or `Why it matters`; the guard checks presence, not meaning
- options-guard: a decision whose table parses to no option is refused when it is filed
- recommendation: the `My recommendation` line, else the option whose first cell is bold; shown as a mark, never selected for the person
- answerable: a decision without a `**Your call:**` line cannot be answered
- multi-tag: `[multi]` on a heading is parsed, but one selection per decision is all that is collected
- documents: an optional `**Documents:** a.md; ~/b/c.pdf` line, before the first decision or inside one
- example: tests/fixtures/sample_dsd.md
- source: dsd_engine/model.py; README.md, "The DSD format"

### [DE-ANSWER-RULES] How an answer is accepted

- part-of: [DE-REPO]
- coverage: every decision that has a `**Your call:**` line must be answered
- selection: exactly one option label per decision, character for character as written in the options table, or `Neither / None — explain`, which requires a comment
- comment: optional otherwise; stored as sent in the record, and as one line in the answer file, with each run of line breaks shown as ` ¶ `
- first-answer-wins: a second answer to the same DSD is refused, with exit code 1 on the command line; the first stays
- no-change: the engine has no operation to withdraw a DSD, replace it, or change an answer
- gate: the optional `answer_gate` function must return exactly `True` for an answer to be written; the engine builds none and has no setting that requires one
- source: dsd_engine/model.py (answer_is_complete, enforce_single_select, label_is_option); dsd_engine/roundtrip.py (form_failures); dsd_engine/api.py (answer)

### [DE-ANSWER-FILES] Where the answers go and what they look like

- part-of: [DE-REPO]
- layout: filed DSDs are `<root>/<sender>/dsd/<dsd id>.json`; answers are one file per answered DSD, `<root>/answers/<dsd id>.lts`
- dsd-id: `dsd-` and a lower-case hexadecimal number built from the millisecond clock
- nodes: one root node `DEC-DSD-<HEX>` per answered DSD and one node `DEC-DSD-<HEX>-D<n>` per answered decision; the root id prefix, domain, product and scope come from `DsdSettings`
- root-properties: dsd-id, instance-id, answered-count, answered-decisions, status, source-path, decided-in-session, recorded-via
- decision-properties: part-of, dsd-id, decision-ref, chosen, comment, agreed-with-recommendation, decided-in-session, question, theme, and, with answer fields on (the default), option-position-chosen, option-count, recommended-position, has-comment, seconds-from-sent-to-answered, answered-at
- readable-without-engine: yes; the files are plain text, and the plain writer needs only the standard library
- recorded-via-values: cli-ungated, cli-gated, library-ungated, library-gated, web-presence-check
- recorded-via-meaning: cli or library names the entry point; gated means an `answer_gate` was supplied and passed; web-presence-check is written only by an engine built with channel "web" whose gate passed, and is a channel label, not proof that a person answered
- recorded-via-reader: a file with no recorded-via reads as "unknown (recorded before the field existed)"; a value outside the list reads as "unrecognised"
- format-promise: the layout is not covered by `API_VERSION`
- source: dsd_engine/persist.py; dsd_engine/writer.py; dsd_engine/roots.py; README.md, "Answers"

### [DE-FACTLATTICE-ENGINE-EXTRA] The optional factlattice-engine dependency

- part-of: [DE-REPO]
- factlattice-engine: optional; the answer files are readable and writable without it
- factlattice-engine-adds: a typed answer writer, installed with `"dsd-engine[engine] @ git+https://github.com/740Dave/decision-engine"` (the extra installs FactLattice from GitHub at the pinned commit), used only when a Python caller passes `prefer_typed=True` and `factlattice` is importable; otherwise the plain writer is used and a warning is printed once on stderr; querying and traversal of the answer files is FactLattice's own function
- limit-engine-extra: the name `factlattice` on PyPI is a 0.0.0 name-reservation placeholder with no code, reserved by the maintainers on 2026-11-26, so a plain requirement would install an empty placeholder; the `engine` extra therefore names FactLattice's public repository at one exact commit (no tags exist, never a branch); when either package is published to PyPI the reference moves to a version pin, and that change is the trigger to revisit; installing the extra needs network access and `git`
- engine-extra-reference: `factlattice @ git+https://github.com/740Dave/factlattice.git@a0bea8b6f0f0698321afb5b6d2a808ec3a345f22`
- engine-extra-check: tests/test_engine_extra.py installs the extra in a clean venv and fails if the imported engine is the placeholder or missing; it is skipped, with a reason, when the network or git is unavailable
- source: pyproject.toml, optional-dependencies; dsd_engine/writer.py (make_decision_writer); README.md, "The engine extra"

### [DE-LIMITS] Limits

- part-of: [DE-REPO]
- posix-only: see DE-NAMES
- no-withdraw-or-replace: see DE-ANSWER-RULES
- single-selection: one option per decision
- concurrency: the only multi-process test is tests/test_race.py, six processes answering one DSD at once; other concurrent uses are untested; the locks are advisory
- web-presence-check: a channel label, not proof of a person
- by-not-recorded: `answered_by` (Python) and `--by` (command line) are refused, not accepted and dropped: "answered_by is not recorded yet"
- tested-on: macOS
- source: README.md, "Limits"
