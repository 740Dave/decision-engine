"""`recorded-via`: every answer names the path it took into the store; a gate is a neutral seam."""

import os

import pytest

from dsd_engine import DsdEngine, DsdRefused, PlainLtsDecisionWriter, mint_dsd_nodes, parse_dsd
from dsd_engine.answers_reader import read_root, read_roots
from dsd_engine.persist import _mint_nodes
from dsd_engine.persist import RECORDED_VIA_UNKNOWN, RECORDED_VIA_VALUES, describe_recorded_via
from fixture_nodes import DSD_ID, HEX_LOWER, HEX_UPPER, SAMPLE_PATH, fixture_answers, fixture_nodes, legacy_fixture_nodes

SAMPLE = open(SAMPLE_PATH, encoding="utf-8").read()
ANS = {"D1": {"selected": ["Ship now"]}, "D2": {"selected": ["Beta"]}}


def _eng(tmp_path, **kw):
    return DsdEngine(str(tmp_path), **kw)


def _file(tmp_path, d):
    return os.path.join(str(tmp_path), "answers", d + ".lts")


def _stored(tmp_path, d):
    return read_root(os.path.join(str(tmp_path), "answers"), d)["recorded-via"]


def test_the_five_values_are_exactly_these():
    assert RECORDED_VIA_VALUES == ("web-presence-check", "cli-gated", "cli-ungated", "library-gated", "library-ungated")


@pytest.mark.parametrize("channel,use_gate,via,expect", [
    ("library", False, None, "library-ungated"),
    ("library", True, None, "library-gated"),
    ("cli", False, None, "cli-ungated"),
    ("cli", True, None, "cli-gated"),
    ("web", True, "web-presence-check", "web-presence-check"),
    ("web", True, None, "web-presence-check"),
])
def test_each_value_is_written_on_the_root_and_read_back(tmp_path, channel, use_gate, via, expect):
    e = _eng(tmp_path, channel=channel)
    d = e.create("agent-one", SAMPLE)["dsd_id"]
    res = e.answer(d, ANS, answer_gate=(lambda ctx: True) if use_gate else None, recorded_via=via)
    assert res["recorded_via"] == expect
    assert _stored(tmp_path, d) == expect
    assert e.read(d)["recorded_via"] == expect


def test_the_default_entry_point_is_the_library(tmp_path):
    e = _eng(tmp_path)
    d = e.create("agent-one", SAMPLE)["dsd_id"]
    assert e.answer(d, ANS)["recorded_via"] == "library-ungated"


def test_a_bad_channel_is_refused_at_construction(tmp_path):
    for bad in ("", None, "Library", "webb", "web-presence-check"):
        with pytest.raises(ValueError):
            _eng(tmp_path, channel=bad)


@pytest.mark.parametrize("verdict", [False, None, 0, "", "yes", 1, [True]])
def test_a_gate_that_does_not_return_true_refuses_and_nothing_is_written(tmp_path, verdict):
    e = _eng(tmp_path)
    d = e.create("agent-one", SAMPLE)["dsd_id"]
    with pytest.raises(DsdRefused):
        e.answer(d, ANS, answer_gate=lambda ctx: verdict)
    assert not os.path.exists(os.path.join(str(tmp_path), "answers"))        # no answer file, no directory
    assert e.read(d)["status"] == "pending-human-review"                      # still pending
    assert [n for n in os.listdir(os.path.join(str(tmp_path), "agent-one", "dsd")) if not n.endswith(".json")] == []


def test_a_gate_that_raises_refuses_and_nothing_is_written(tmp_path):
    e = _eng(tmp_path)
    d = e.create("agent-one", SAMPLE)["dsd_id"]

    def boom(ctx):
        raise RuntimeError("gate offline")

    with pytest.raises(DsdRefused) as ei:
        e.answer(d, ANS, answer_gate=boom)
    assert "gate offline" in str(ei.value) and not os.path.exists(os.path.join(str(tmp_path), "answers"))
    assert e.read(d)["status"] == "pending-human-review"


def test_the_gate_is_called_once_before_anything_is_written_with_the_answer_context(tmp_path):
    e = _eng(tmp_path, channel="cli")
    d = e.create("agent-one", SAMPLE)["dsd_id"]
    seen = []

    def gate(ctx):
        seen.append((dict(ctx), os.path.exists(os.path.join(str(tmp_path), "answers"))))
        return True

    e.answer(d, {"D1": {"selected": ["Ship now"], "comment": "c"}, "D2": {"selected": ["Beta"]}}, answer_gate=gate)
    assert len(seen) == 1
    ctx, answers_existed = seen[0]
    assert answers_existed is False                           # nothing had been written when the gate ran
    assert ctx["dsd_id"] == d and ctx["instance_id"] == "agent-one" and ctx["channel"] == "cli"
    assert ctx["decisions"]["D1"] == {"selected": ["Ship now"], "comment": "c"}


@pytest.mark.parametrize("bad", ["cli-gated", "library-ungated", "forged", "", "WEB-PRESENCE-CHECK"])
def test_only_web_presence_check_may_be_passed(tmp_path, bad):
    e = _eng(tmp_path)
    d = e.create("agent-one", SAMPLE)["dsd_id"]
    with pytest.raises(DsdRefused):
        e.answer(d, ANS, answer_gate=lambda ctx: True, recorded_via=bad)
    assert not os.path.exists(os.path.join(str(tmp_path), "answers"))


def test_web_presence_check_without_a_gate_is_refused(tmp_path):
    e = _eng(tmp_path)
    d = e.create("agent-one", SAMPLE)["dsd_id"]
    with pytest.raises(DsdRefused):
        e.answer(d, ANS, recorded_via="web-presence-check")
    assert not os.path.exists(os.path.join(str(tmp_path), "answers"))


def test_web_presence_check_with_a_failing_gate_is_refused(tmp_path):
    e = _eng(tmp_path)
    d = e.create("agent-one", SAMPLE)["dsd_id"]
    with pytest.raises(DsdRefused):
        e.answer(d, ANS, answer_gate=lambda ctx: False, recorded_via="web-presence-check")
    assert not os.path.exists(os.path.join(str(tmp_path), "answers"))


def test_mint_refuses_a_value_outside_the_five():
    doc = parse_dsd(SAMPLE)
    for bad in ("cli", "web", "", "library-GATED"):
        with pytest.raises(ValueError):
            mint_dsd_nodes(DSD_ID, "agent-one", doc.decisions, fixture_answers(), recorded_via=bad)


# -- readers -----------------------------------------------------------------------------------------------------

def test_an_absent_field_reads_as_unknown_never_as_proven(tmp_path):
    """An answer written before the field existed (no recorded-via at all) is reported as UNKNOWN."""
    e = _eng(tmp_path)
    d = e.create("agent-one", SAMPLE)["dsd_id"]
    # an old-style answer: minted without the property, then the record flipped to answered
    rec = e._inbox.read_direct(d)
    nodes = _mint_nodes(d, "agent-one", parse_dsd(SAMPLE).decisions, fixture_answers(), decided_on="2026-01-02")
    PlainLtsDecisionWriter(os.path.join(str(tmp_path), "answers", "dsd-answers.lts"))._mint(nodes, require_root_field=False)
    e._inbox.mark_answered(d, nodes[0].node_id, answer_summary="old", answered_epoch=1767312600.0, written_markdown=rec.markdown)
    assert "recorded-via" not in read_root(os.path.join(str(tmp_path), "answers"), d)
    got = e.read(d)["recorded_via"]
    assert got is None                                                       # the spec's null, not a label
    label = describe_recorded_via(got)                                       # the human-readable reader helper
    assert label == RECORDED_VIA_UNKNOWN and label not in RECORDED_VIA_VALUES
    assert "unknown" in label and "before the field existed" in label


def test_describe_recorded_via():
    assert describe_recorded_via(None) == RECORDED_VIA_UNKNOWN
    assert describe_recorded_via("") == RECORDED_VIA_UNKNOWN and describe_recorded_via("  ") == RECORDED_VIA_UNKNOWN
    for v in RECORDED_VIA_VALUES:
        assert describe_recorded_via(v) == v
    assert describe_recorded_via("trusted-by-me") == "unrecognised: trusted-by-me"       # an unknown value is not trusted


def test_read_roots_lists_every_answered_dsd_with_its_property(tmp_path):
    e = _eng(tmp_path)
    ids = []
    for gate in (None, lambda ctx: True):
        d = e.create("agent-one", SAMPLE)["dsd_id"]
        e.answer(d, ANS, answer_gate=gate)
        ids.append(d)
    roots = read_roots(os.path.join(str(tmp_path), "answers"))
    assert sorted(roots) == sorted(ids)
    assert sorted(r["recorded-via"] for r in roots.values()) == ["library-gated", "library-ungated"]


# -- golden variant WITH the field -------------------------------------------------------------------------------

GOLDEN_WITH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "golden_recorded_via.lts")


def _nodes_with(via):
    return mint_dsd_nodes(DSD_ID, "agent-one", parse_dsd(SAMPLE).decisions, fixture_answers(), source_path="sample_dsd.md",
                          decided_on="2026-01-02", recorded_via=via,
                          answer_fields={"sent_epoch": 1767312000.0, "answered_epoch": 1767312600.0})


def test_golden_with_the_field(tmp_path):
    shard = PlainLtsDecisionWriter(str(tmp_path / "a" / "dsd-answers.lts")).mint(_nodes_with("library-ungated"))
    # The golden file holds the fixture id as two placeholders, so no record-id-shaped literal sits in the repository; the
    # comparison is still byte for byte, after the placeholders are replaced by the run-time id.
    golden = open(GOLDEN_WITH, encoding="utf-8").read()
    assert "@@HEX_UPPER@@" in golden and "@@HEX_LOWER@@" in golden            # the template really carries both placeholders
    golden = golden.replace("@@HEX_UPPER@@", HEX_UPPER).replace("@@HEX_LOWER@@", HEX_LOWER)
    assert open(shard, encoding="utf-8").read() == golden


def test_the_field_is_the_only_difference_from_the_flag_off_output(tmp_path):
    with_field = PlainLtsDecisionWriter(str(tmp_path / "a" / "dsd-answers.lts")).mint(_nodes_with("cli-gated"))
    without = PlainLtsDecisionWriter(str(tmp_path / "b" / "dsd-answers.lts"))._mint(legacy_fixture_nodes(), require_root_field=False)
    a = open(with_field, encoding="utf-8").read().split("\n")
    b = open(without, encoding="utf-8").read().split("\n")
    assert [ln for ln in a if not ln.startswith("- recorded-via: ")] == b           # flag-OFF output is untouched
    assert sum(ln.startswith("- recorded-via: ") for ln in a) == 1
