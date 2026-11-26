"""DSD answer persistence — node minting + write seam: mint a stable root ``DEC-DSD-*`` node + a child
per answered decision; a FAKE writer for tests (NO real graph); the file writer
for the answer corpus.
"""

from dsd_engine import (
    DecisionAnswer,
    FakeDecisionWriter,
    LtsFileDecisionWriter,
    parse_dsd,
    root_node_id,
)
from dsd_engine.persist import DsdNode
from dsd_engine.persist import mint_dsd_nodes as _mint_required


def mint_dsd_nodes(*args, **kw):
    """These tests are about the node content; the engine requires the path, so name one."""
    return _mint_required(*args, recorded_via="library-ungated", **kw)


SAMPLE = """\
### D1 · Ship it?
**What this is:** the release.
**Why it matters:** the demo.
| Option | Tradeoffs |
|---|---|
| **Yes** | fast |
| No | slow |
**Your call:** ____

### D2 · Datastore?
**What this is:** the store.
**Why it matters:** costly later.
| Option | Tradeoffs |
|---|---|
| Postgres | mature |
| SQLite | light |
**Your call:** ____
"""


def test_root_node_id_is_stable_and_grammar_legal():
    assert root_node_id("dsd-18f3a") == "DEC-DSD-18F3A"
    # deterministic from the dsd_id and matches ^[A-Z][A-Z0-9_-]*$
    import re
    rid = root_node_id("dsd-x9")
    assert rid == "DEC-DSD-X9"
    assert re.fullmatch(r"[A-Z][A-Z0-9_-]*", rid)


def test_mint_builds_root_plus_one_child_per_answered_decision():
    doc = parse_dsd(SAMPLE)
    answers = {"D1": DecisionAnswer(labels=["Yes"], comment="go")}
    nodes = mint_dsd_nodes("dsd-abc", "agent-x", doc.decisions, answers,
                           source_path="/tmp/x.md", decided_on="2026-09-23")
    ids = [n.node_id for n in nodes]
    assert ids == ["DEC-DSD-ABC", "DEC-DSD-ABC-D1"]     # D2 unanswered -> not minted
    root, child = nodes
    assert root.properties["answered-count"] == "1"
    assert root.properties["decided-in-session"] == "2026-09-23"
    assert child.properties["chosen"] == "Yes"
    assert child.properties["comment"] == "go"
    assert child.properties["part-of"] == "[DEC-DSD-ABC]"
    assert child.properties["decided-in-session"] == "2026-09-23"


def test_fake_writer_captures_and_writes_no_real_graph(tmp_path):
    doc = parse_dsd(SAMPLE)
    writer = FakeDecisionWriter()
    nodes = mint_dsd_nodes("dsd-abc", "agent-x", doc.decisions,
                           {"D1": DecisionAnswer(labels=["Yes"])})
    target = writer.mint(nodes)
    assert writer.calls == 1
    assert writer.node_ids() == ["DEC-DSD-ABC", "DEC-DSD-ABC-D1"]
    assert "fake" in target
    # No file anywhere.
    assert list(tmp_path.rglob("*")) == []


def test_node_to_lts_rejects_illegal_key():
    import pytest
    bad = DsdNode(node_id="DEC-DSD-X", title="t", properties={"Bad Key": "v"})
    with pytest.raises(ValueError):
        bad.to_lts()


def test_lts_file_writer_appends_valid_blocks_no_local_index(tmp_path):
    corpus = tmp_path / "dsd-answers.lts"
    writer = LtsFileDecisionWriter(str(corpus))
    doc = parse_dsd(SAMPLE)
    nodes = mint_dsd_nodes("dsd-abc", "agent-x", doc.decisions,
                           {"D1": DecisionAnswer(labels=["Yes"], comment="go")})
    path = writer.mint(nodes)
    assert path == str(corpus)
    text = corpus.read_text()
    assert "[DEC-DSD-ABC]" in text
    assert "[DEC-DSD-ABC-D1]" in text
    assert "- chosen: Yes" in text
    # a header was seeded for a fresh corpus
    assert "SPEC:DSD-ANSWERS" in text
    # ⛔ D2: the writer builds NO local index; the index_refresh_owed concept is gone
    assert not hasattr(writer, "index_refresh_owed")
    assert not (tmp_path / "graph_index.json").exists()


def test_lts_file_writer_appends_without_clobbering(tmp_path):
    corpus = tmp_path / "dsd-answers.lts"
    writer = LtsFileDecisionWriter(str(corpus))
    doc = parse_dsd(SAMPLE)
    writer.mint(mint_dsd_nodes("dsd-aaa", "agent-x", doc.decisions,
                               {"D1": DecisionAnswer(labels=["Yes"])}))
    writer.mint(mint_dsd_nodes("dsd-bbb", "agent-y", doc.decisions,
                               {"D2": DecisionAnswer(labels=["SQLite"])}))
    text = corpus.read_text()
    assert "[DEC-DSD-AAA]" in text and "[DEC-DSD-BBB]" in text


def test_x20_neutralise_ids_drops_brackets_and_keeps_text():
    from dsd_engine.persist import neutralise_ids
    assert neutralise_ids("Ship it ([REF-17])") == "Ship it (REF-17)"
    assert neutralise_ids("a [b] c [d]") == "a b c d"
    assert neutralise_ids("stray [ and ] here\nline2") == "stray and here line2"


def test_x20_minted_titles_carry_no_bracket_except_the_id():
    doc = parse_dsd("### D1 · Go ([REF-17])\n**What this is:** a.\n"
                    "**Why it matters:** b.\n| Option | Tradeoffs |\n|---|---|\n"
                    "| **Yes** | f |\n| No | s |\n**Your call:** ____\n")
    nodes = mint_dsd_nodes("dsd-x", "agent-[y]", doc.decisions,
                           {"D1": DecisionAnswer(labels=["Yes"])})
    for n in nodes:
        assert "[" not in n.title and "]" not in n.title
        assert f"[{n.node_id}]" in n.to_lts()


def test_x20b_collapse_lines_flattens_every_separator_keeps_text():
    from dsd_engine.persist import collapse_lines
    assert collapse_lines("a\n\nb\r\nc d e\x0bf\x85g") == "a b c d e f g"
    assert collapse_lines("  keep  inner   spaces\n") == "keep  inner   spaces"


def test_x20b_multi_paragraph_comment_question_theme_mint_single_line_values():
    doc = parse_dsd("### D1 · Go?\n**What this is:** a.\n**Why it matters:** b.\n"
                    "| Option | Tradeoffs |\n|---|---|\n| **Yes** | f |\n| No | s |\n"
                    "**Your call:** ____\n")
    dec = doc.decisions[0]
    dec.question = "Line one\nline two"
    dec.theme = "Theme A\r\nTheme B"
    nodes = mint_dsd_nodes(
        "dsd-x", "agent-x", doc.decisions,
        {"D1": DecisionAnswer(labels=["Yes"],
                              comment="Para one.\n\nPara two.\r\n- bullet end")})
    child = nodes[1]
    for k in ("comment", "question", "theme"):
        assert "\n" not in child.properties[k] and "\r" not in child.properties[k]
    # comment-fidelity: the comment folds with a VISIBLE paragraph mark (fold_comment), not a bare space
    assert child.properties["comment"] == "Para one. \u00b6 Para two. \u00b6 - bullet \u00b6 end"  # U+2028 is a line break too
    assert child.properties["question"] == "Line one line two"
    assert child.properties["theme"] == "Theme A Theme B"
