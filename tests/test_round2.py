"""Fix round 2: recorded-via cannot be omitted below the engine, the channel rules, the typed-fallback warning, and
the order (form, then gate, then lock and write)."""

import os
import sys

import pytest

import dsd_engine
from dsd_engine.roundtrip import DsdRoundTrip
from dsd_engine import DsdEngine, DsdRefused, LtsFileDecisionWriter, PlainLtsDecisionWriter, mint_dsd_nodes, parse_dsd
from dsd_engine import writer as W
from dsd_engine.persist import DsdMintRefused, DsdNode, check_recorded_via
from fixture_nodes import DSD_ID, SAMPLE_PATH, fixture_answers, fixture_nodes, legacy_fixture_nodes
from snap import tree

SAMPLE = open(SAMPLE_PATH, encoding="utf-8").read()
ANS = {"D1": {"selected": ["Ship now"]}, "D2": {"selected": ["Beta"]}}


# -- F-3: below the engine, recorded-via is neither omittable nor free text ---------------------------------------

def test_mint_dsd_nodes_requires_recorded_via():
    with pytest.raises(TypeError):
        mint_dsd_nodes(DSD_ID, "agent-one", parse_dsd(SAMPLE).decisions, fixture_answers())


def test_the_roundtrip_requires_recorded_via():
    rt = DsdRoundTrip(dsd_engine.FakeDecisionWriter())
    pres = rt.present("agent-one", SAMPLE, dsd_id=DSD_ID)
    answers = fixture_answers()
    with pytest.raises(TypeError):
        rt.answer(pres.presented, answers)
    with pytest.raises(TypeError):
        rt.run("agent-one", SAMPLE, answers, dsd_id=DSD_ID)


def test_the_field_less_builder_is_private_and_not_exported():
    assert not hasattr(dsd_engine, "_mint_nodes") and "_mint_nodes" not in dsd_engine.__all__
    assert not hasattr(DsdEngine, "_mint_nodes")
    from dsd_engine import persist
    assert persist._mint_nodes.__name__.startswith("_")


@pytest.mark.parametrize("make", [
    lambda tmp: PlainLtsDecisionWriter(str(tmp / "a" / "dsd-answers.lts")),
    lambda tmp: LtsFileDecisionWriter(str(tmp / "b" / "dsd-answers.lts")),
])
def test_the_writers_refuse_a_root_without_recorded_via_and_free_text(tmp_path, make):
    w = make(tmp_path)
    with pytest.raises(DsdMintRefused):
        w.mint(legacy_fixture_nodes())                                           # no field on the root
    bad = fixture_nodes()
    bad[0].properties["recorded-via"] = "a person, verified by hand"
    with pytest.raises(DsdMintRefused):
        w.mint(bad)                                                              # free text
    on_child = fixture_nodes()
    on_child[1].properties["recorded-via"] = "cli-ungated"
    with pytest.raises(DsdMintRefused):
        w.mint(on_child)                                                         # belongs on the root only
    assert not os.path.exists(str(tmp_path / "a" / (DSD_ID + ".lts"))) and not os.path.exists(str(tmp_path / "b" / "dsd-answers.lts"))
    w.mint(fixture_nodes())                                                      # control: the valid set is accepted


def test_the_typed_writer_refuses_too():
    from conftest import factlattice_or_loud_skip
    factlattice_or_loud_skip()
    import tempfile
    from dsd_engine import TypedLtsDecisionWriter
    d = tempfile.mkdtemp()
    with pytest.raises(DsdMintRefused):
        TypedLtsDecisionWriter(os.path.join(d, "dsd-answers.lts")).mint(legacy_fixture_nodes())
    bad = fixture_nodes()
    bad[0].properties["recorded-via"] = "free text"
    with pytest.raises(DsdMintRefused):
        TypedLtsDecisionWriter(os.path.join(d, "dsd-answers.lts")).mint(bad)
    assert os.listdir(d) == []


def test_check_recorded_via_can_be_relaxed_only_explicitly():
    check_recorded_via(legacy_fixture_nodes(), require_on_root=False)
    with pytest.raises(DsdMintRefused):
        check_recorded_via(legacy_fixture_nodes())


# -- F-5: web-presence-check needs the web channel AND a gate that passed ------------------------------------------

@pytest.mark.parametrize("channel", ["cli", "library"])
def test_a_non_web_engine_cannot_claim_web_presence_check(tmp_path, channel):
    e = DsdEngine(str(tmp_path), channel=channel)
    d = e.create("agent-one", SAMPLE)["dsd_id"]
    before = tree(str(tmp_path))
    with pytest.raises(DsdRefused):
        e.answer(d, ANS, answer_gate=lambda ctx: True, recorded_via="web-presence-check")
    assert tree(str(tmp_path)) == before


def test_the_web_channel_needs_a_gate_that_passes(tmp_path):
    e = DsdEngine(str(tmp_path), channel="web")
    d = e.create("agent-one", SAMPLE)["dsd_id"]
    before = tree(str(tmp_path))
    for kw in ({}, {"answer_gate": lambda ctx: False}, {"answer_gate": lambda ctx: None}):
        with pytest.raises(DsdRefused):
            e.answer(d, ANS, **kw)
    with pytest.raises(DsdRefused):
        e.answer(d, ANS, answer_gate=lambda ctx: True, recorded_via="cli-gated")      # only the one value may be named
    assert tree(str(tmp_path)) == before
    assert e.answer(d, ANS, answer_gate=lambda ctx: True)["recorded_via"] == "web-presence-check"


# -- F-6: the typed fallback is never silent ------------------------------------------------------------------------

def test_the_typed_fallback_warns_once_on_stderr(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(W, "factlattice_available", lambda: False)
    monkeypatch.setattr(W, "_TYPED_FALLBACK_WARNED", False)
    w1 = W.make_decision_writer(str(tmp_path / "a" / "x.lts"), prefer_typed=True)
    w2 = W.make_decision_writer(str(tmp_path / "b" / "x.lts"), prefer_typed=True)
    err = capsys.readouterr().err
    assert isinstance(w1, W.PlainLtsDecisionWriter) and isinstance(w2, W.PlainLtsDecisionWriter)
    assert err.count("typed writer was requested") == 1 and "plain-text writer" in err         # once, and it says what happened


def test_no_warning_when_the_typed_writer_was_not_asked_for(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(W, "factlattice_available", lambda: False)
    monkeypatch.setattr(W, "_TYPED_FALLBACK_WARNED", False)
    W.make_decision_writer(str(tmp_path / "a" / "x.lts"))
    assert capsys.readouterr().err == ""


def test_an_engine_asked_for_typed_without_the_engine_says_so(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(W, "factlattice_available", lambda: False)
    monkeypatch.setattr(W, "_TYPED_FALLBACK_WARNED", False)
    e = DsdEngine(str(tmp_path), prefer_typed=True)
    d = e.create("agent-one", SAMPLE)["dsd_id"]
    e.answer(d, ANS)
    assert "typed writer was requested" in capsys.readouterr().err


# -- F-9: the form is validated before the gate is called ------------------------------------------------------------

@pytest.mark.parametrize("answers", [
    {"D1": {"selected": ["Nope"]}, "D2": {"selected": ["Beta"]}},                       # not an option
    {"D1": {"selected": ["Ship now"]}},                                                   # D2 missing
    {"D1": {"comment": "just talking"}, "D2": {"selected": ["Beta"]}},                    # comment, no selection
    {"D1": {"selected": ["Ship now", "Wait a week"]}, "D2": {"selected": ["Beta"]}},      # two selections
    {"D9": {"selected": ["x"]}},                                                          # unknown decision
])
def test_the_gate_is_not_called_for_an_answer_the_form_refuses(tmp_path, answers):
    e = DsdEngine(str(tmp_path))
    d = e.create("agent-one", SAMPLE)["dsd_id"]
    calls = []
    with pytest.raises(DsdRefused):
        e.answer(d, answers, answer_gate=lambda ctx: calls.append(1) or True)
    assert calls == []                                          # a one-time token inside a gate is not spent on a refused form


def test_the_gate_is_called_exactly_once_for_a_valid_form(tmp_path):
    e = DsdEngine(str(tmp_path))
    d = e.create("agent-one", SAMPLE)["dsd_id"]
    calls = []
    e.answer(d, ANS, answer_gate=lambda ctx: calls.append(1) or True)
    assert calls == [1]


# -- F-2: the file must hold THIS caller's answer before ok -----------------------------------------------------------

def test_an_answer_file_already_holding_a_different_answer_is_not_overwritten_and_not_reported_ok(tmp_path):
    """Someone (a crashed caller, a writer outside the engine) already minted a different answer for this DSD but never
    flipped the record. The record is still pending; a new caller must be refused, not told ok."""
    e = DsdEngine(str(tmp_path))
    d = e.create("agent-one", SAMPLE)["dsd_id"]
    other = mint_dsd_nodes(d, "agent-one", parse_dsd(SAMPLE).decisions,
                           {"D1": dsd_engine.DecisionAnswer(labels=["Wait a week"], comment="other"),
                            "D2": dsd_engine.DecisionAnswer(labels=["Alpha"])},
                           decided_on="2026-01-02", recorded_via="library-ungated")
    shard = PlainLtsDecisionWriter(str(tmp_path / "answers" / "dsd-answers.lts")).mint(other)
    before = open(shard, "rb").read()
    with pytest.raises(DsdRefused) as ei:
        e.answer(d, ANS)
    assert "already has an answer stored" in str(ei.value)
    assert open(shard, "rb").read() == before and e.read(d)["status"] == "pending-human-review"


def test_no_answer_lock_file_is_left_after_a_refusal_before_the_lock_or_after_a_success(tmp_path):
    e = DsdEngine(str(tmp_path))
    d = e.create("agent-one", SAMPLE)["dsd_id"]
    with pytest.raises(DsdRefused):
        e.answer(d, {"D1": {"selected": ["Nope"]}, "D2": {"selected": ["Beta"]}})
    assert not [n for n in os.listdir(str(tmp_path)) if n.endswith(".lock") and n.startswith(".answer-")]
    e.answer(d, ANS)
    assert not [n for n in os.listdir(str(tmp_path)) if n.startswith(".answer-")]        # removed on success
