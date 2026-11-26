"""First answer wins. Uses only the long-standing API (create, answer, read, answer_gate), so the same file also
runs against an older copy of the package to show it failing there."""

import os

import pytest

from dsd_engine import DsdEngine, DsdRefused
from dsd_engine.answers_reader import read_answers, read_root

SAMPLE = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "sample_dsd.md"), encoding="utf-8").read()


def _stored_d1(tmp_path, dsd_id):
    nodes = {n["props"].get("decision-ref"): n["props"] for n in read_answers(os.path.join(str(tmp_path), "answers"), dsd_id)["nodes"]}
    return nodes["D1"]["comment"], read_root(os.path.join(str(tmp_path), "answers"), dsd_id)["recorded-via"]


def test_a_caller_whose_gate_lets_another_answer_in_first_is_refused_not_told_ok(tmp_path):
    """The reviewer's deterministic repro: while caller B is inside its gate, caller A answers. B must be refused."""
    a = DsdEngine(str(tmp_path), channel="cli")
    b = DsdEngine(str(tmp_path), channel="library")
    d = a.create("agent-one", SAMPLE)["dsd_id"]

    def gate(ctx):
        a.answer(d, {"D1": {"selected": ["Ship now"], "comment": "from-A"}, "D2": {"selected": ["Beta"]}})
        return True

    with pytest.raises(DsdRefused) as ei:
        b.answer(d, {"D1": {"selected": ["Wait a week"], "comment": "from-B"}, "D2": {"selected": ["Alpha"]}}, answer_gate=gate)
    assert "already answered" in str(ei.value) or "first answer" in str(ei.value)
    assert _stored_d1(tmp_path, d) == ("from-A", "cli-ungated")                 # A's answer stands, untouched
    assert a.read(d)["recorded_via"] == "cli-ungated"


def test_the_second_sequential_caller_is_refused(tmp_path):
    e = DsdEngine(str(tmp_path))
    d = e.create("agent-one", SAMPLE)["dsd_id"]
    e.answer(d, {"D1": {"selected": ["Ship now"], "comment": "first"}, "D2": {"selected": ["Beta"]}})
    with pytest.raises(DsdRefused):
        e.answer(d, {"D1": {"selected": ["Wait a week"], "comment": "second"}, "D2": {"selected": ["Alpha"]}})
    assert _stored_d1(tmp_path, d)[0] == "first"
