"""DSD parser/model + context guard + form gates + write-back.
"""

from dsd_engine import (
    DecisionAnswer,
    NEITHER_NONE_LABEL,
    answer_is_complete,
    enforce_single_select,
    parse_dsd,
    validate_dsd,
)


SAMPLE = """\
## Theme Deployment

### D1 · Ship the release now?
**What this is:** whether to cut the 2.4 release tonight.
**Why it matters:** the customer demo is tomorrow.

| Option | Tradeoffs |
|---|---|
| **Ship tonight** | fast, some risk |
| Wait for QA | safe, slower |

**My recommendation:** Wait for QA
**Your call:** ____

## Theme Storage

### D2 · Which datastore? [multi]
**What this is:** the datastore for the new service.
**Why it matters:** it is expensive to change later.

| Option | Tradeoffs |
|---|---|
| Postgres | mature, heavier |
| **SQLite** | simple, light |

**Your call:** ____
**Comments:** initial thoughts

### D3 ⛔ · Rollback plan?
**What this is:** the rollback procedure if the deploy fails.
**Why it matters:** downtime hits the demo.

| Option | Tradeoffs |
|---|---|
| Blue/green | instant, costly |
| Snapshot restore | slow, cheap |

**Your call:** ____
"""


def test_parses_all_decisions_with_themes_and_markers():
    doc = parse_dsd(SAMPLE)
    assert doc.ok
    ids = [d.id for d in doc.decisions]
    assert ids == ["D1", "D2", "D3"]
    d1, d2, d3 = doc.decisions
    assert d1.question == "Ship the release now?"
    # the theme is the full level-2 heading text ("## Theme <label>") — matches
    # the original grammar, which captures everything after the `## `.
    assert d1.theme == "Theme Deployment"
    assert d2.theme == "Theme Storage"
    # [multi] parsed but the tag is stripped from the question text.
    assert d2.multi is True
    assert "[multi]" not in d2.question
    # ⛔ blocker glyph captured, does not break the D<n> parse.
    assert d3.marker == "⛔"
    assert d3.question == "Rollback plan?"


def test_required_context_captured():
    doc = parse_dsd(SAMPLE)
    d1 = doc.decisions[0]
    assert d1.what_this_is == "whether to cut the 2.4 release tonight."
    assert d1.why_it_matters == "the customer demo is tomorrow."


def test_option_table_first_wins_and_bold_row_is_recommended():
    doc = parse_dsd(SAMPLE)
    d2 = doc.decisions[1]
    assert [o.label for o in d2.options] == ["Postgres", "SQLite"]
    assert d2.option_by_label("SQLite").recommended_row is True
    assert d2.option_by_label("Postgres").recommended_row is False


def test_context_guard_wraps_labeltail_variants():
    # em-dash and full-stop label forms both parse (the terminator alternation).
    md = (
        "### D1 · Q?\n"
        "**What this is** — an em-dash label.\n"
        "**Why it matters.** a full-stop label.\n"
        "| Option | Tradeoffs |\n|---|---|\n| A | x |\n"
        "**Your call:** ____\n"
    )
    doc = parse_dsd(md)
    assert doc.decisions[0].what_this_is == "an em-dash label."
    assert doc.decisions[0].why_it_matters == "a full-stop label."


# -- recommendation precedence; a badge, not a pre-selection
#    by design) ----------------------------------------

def test_recommendation_reco_line_beats_bold_row():
    doc = parse_dsd(SAMPLE)
    d1 = doc.decisions[0]
    # reco line names "Wait for QA"; the bolded row is "Ship tonight" — reco wins.
    assert d1.recommendation_source == "reco-line"
    assert d1.option_by_id(d1.recommended_id).label == "Wait for QA"


def test_recommendation_falls_back_to_bold_row():
    doc = parse_dsd(SAMPLE)
    d2 = doc.decisions[1]           # no reco line; bold row SQLite
    assert d2.recommendation_source == "bold-row"
    assert d2.option_by_id(d2.recommended_id).label == "SQLite"


def test_recommendation_none_when_no_reco_and_no_bold():
    doc = parse_dsd(SAMPLE)
    d3 = doc.decisions[2]           # neither a reco line nor a bolded row
    assert d3.recommendation_source == "none"
    assert d3.recommended_id is None
    assert "no recommendation" in d3.notes


# -- context guard --------------------------

def test_context_guard_passes_complete_dsd():
    v = validate_dsd(parse_dsd(SAMPLE))
    assert v.ok
    assert v.n_decisions == 3


def test_context_guard_refuses_missing_what_this_is():
    md = (
        "### D1 · Q?\n"
        "**Why it matters:** stakes only, no what-this-is.\n"
        "| Option | Tradeoffs |\n|---|---|\n| A | x |\n"
        "**Your call:** ____\n"
    )
    v = validate_dsd(parse_dsd(md))
    assert v.ok is False
    assert v.missing[0]["field"] == "what_this_is"
    assert "D1" in v.message


def test_context_guard_refuses_label_with_no_prose():
    # A label present but BLANK (no prose after it) counts as missing.
    md = (
        "### D1 · Q?\n"
        "**What this is:** a real gloss.\n"
        "**Why it matters:**\n"
        "| Option | Tradeoffs |\n|---|---|\n| A | x |\n"
        "**Your call:** ____\n"
    )
    v = validate_dsd(parse_dsd(md))
    assert v.ok is False
    assert {m["field"] for m in v.missing} == {"why_it_matters"}


def test_context_guard_refuses_non_dsd():
    v = validate_dsd(parse_dsd("just some prose, no decisions"))
    assert v.ok is False
    assert v.parse_error


# -- form gates ------------------------------------

def test_single_select_gate_refuses_multiple_labels():
    doc = parse_dsd(SAMPLE)
    d2 = doc.decisions[1]          # even though [multi], v1 is single-select
    ok, why = enforce_single_select(d2, DecisionAnswer(labels=["Postgres", "SQLite"]))
    assert ok is False
    assert "single-select" in why


def test_single_select_gate_allows_one_label():
    doc = parse_dsd(SAMPLE)
    ok, _ = enforce_single_select(doc.decisions[1], DecisionAnswer(labels=["SQLite"]))
    assert ok is True


def test_completeness_gate_refuses_empty_answer():
    ok, why = answer_is_complete(DecisionAnswer(labels=[], comment=""))
    assert ok is False
    assert "no option" in why


def test_escape_hatch_requires_comment():
    ok, why = answer_is_complete(DecisionAnswer(labels=[NEITHER_NONE_LABEL], comment=""))
    assert ok is False
    assert "comment" in why
    ok2, _ = answer_is_complete(
        DecisionAnswer(labels=[NEITHER_NONE_LABEL], comment="none of these fit because…"))
    assert ok2 is True


# -- write-back ----------------------

def test_write_back_writes_slot_and_preserves_other_lines():
    doc = parse_dsd(SAMPLE)
    answers = {"D1": DecisionAnswer(labels=["Wait for QA"], comment="")}
    out = doc.render_answers(answers, mark_answered=False)
    assert "**Your call:** Wait for QA" in out
    # D2/D3 slots untouched (still the authored placeholder).
    assert out.count("**Your call:** ____") == 2
    # every non-slot line preserved byte-for-byte.
    assert "| **Ship tonight** | fast, some risk |" in out


def test_write_back_replaces_existing_comment_line_not_duplicated():
    doc = parse_dsd(SAMPLE)
    answers = {"D2": DecisionAnswer(labels=["SQLite"], comment="lean, good enough")}
    out = doc.render_answers(answers, mark_answered=False)
    assert "**Comments:** lean, good enough" in out
    assert out.count("**Comments:**") == 1          # replaced, not appended
    assert "initial thoughts" not in out


def test_write_back_inserts_comment_when_none_authored():
    doc = parse_dsd(SAMPLE)
    answers = {"D1": DecisionAnswer(labels=["Wait for QA"], comment="ship monday")}
    out = doc.render_answers(answers, mark_answered=False)
    lines = out.split("\n")
    i = lines.index("**Your call:** Wait for QA")
    assert lines[i + 1] == "**Comments:** ship monday"


def test_write_back_unanswered_left_as_authored_and_marker_added():
    doc = parse_dsd(SAMPLE)
    out = doc.render_answers({}, mark_answered=True, now=0)
    assert out.startswith("<!-- dsd-status: answered ")
    assert out.count("**Your call:** ____") == 3     # nothing answered
