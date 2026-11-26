"""`source_path`: what the root node's `source-path` says; engine default, constructor setting, per-call override."""

import os

import pytest

from dsd_engine import DsdEngine, DsdRefused
from dsd_engine.answers_reader import read_root

SAMPLE = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "sample_dsd.md"), encoding="utf-8").read()
ANS = {"D1": {"selected": ["Ship now"]}, "D2": {"selected": ["Beta"]}}


def _stored(tmp_path, d):
    return read_root(os.path.join(str(tmp_path), "answers"), d)["source-path"]


def test_the_default_is_the_engines_own_value(tmp_path):
    e = DsdEngine(str(tmp_path))
    d = e.create("agent-one", SAMPLE)["dsd_id"]
    e.answer(d, ANS)
    assert _stored(tmp_path, d) == f"agent-one/dsd/{d}.json"


def test_the_constructor_setting_is_written_as_given(tmp_path):
    e = DsdEngine(str(tmp_path), source_path="(in-memory)")
    d = e.create("agent-one", SAMPLE)["dsd_id"]
    e.answer(d, ANS)
    assert _stored(tmp_path, d) == "(in-memory)"


def test_the_per_call_value_wins_over_the_constructor_and_over_the_default(tmp_path):
    e = DsdEngine(str(tmp_path), source_path="(in-memory)")
    d1 = e.create("agent-one", SAMPLE)["dsd_id"]
    e.answer(d1, ANS, source_path="somewhere/else.md")
    assert _stored(tmp_path, d1) == "somewhere/else.md"
    plain = DsdEngine(str(tmp_path / "p"))
    d2 = plain.create("agent-one", SAMPLE)["dsd_id"]
    plain.answer(d2, ANS, source_path="(in-memory)")
    assert _stored(tmp_path / "p", d2) == "(in-memory)"


def test_an_empty_value_is_written_as_the_in_memory_marker(tmp_path):
    e = DsdEngine(str(tmp_path), source_path="")
    d = e.create("agent-one", SAMPLE)["dsd_id"]
    e.answer(d, ANS)
    assert _stored(tmp_path, d) == "(in-memory)"


def test_bad_values_are_refused_and_nothing_is_written(tmp_path):
    with pytest.raises(ValueError):
        DsdEngine(str(tmp_path), source_path=5)
    e = DsdEngine(str(tmp_path))
    d = e.create("agent-one", SAMPLE)["dsd_id"]
    for bad in (5, ["x"], "bad \ud800"):
        with pytest.raises(DsdRefused):
            e.answer(d, ANS, source_path=bad)
    assert not os.path.exists(str(tmp_path / "answers")) and e.read(d)["status"] == "pending-human-review"


def test_a_multi_line_value_is_folded_onto_one_line(tmp_path):
    e = DsdEngine(str(tmp_path), source_path="line one\nline two")
    d = e.create("agent-one", SAMPLE)["dsd_id"]
    e.answer(d, ANS)
    assert _stored(tmp_path, d) == "line one line two"
