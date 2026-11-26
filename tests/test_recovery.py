"""A crash between the write of the answer file and the flip of the record, the reconcile on the next answer, stale lock
files, and roots identified by id."""

import os

import pytest

from dsd_engine import DsdEngine, DsdNode, DsdRefused, LtsFileDecisionWriter, PlainLtsDecisionWriter
from dsd_engine import inbox as INB
from dsd_engine.persist import DsdMintRefused, is_root_node
from snap import tree
from test_round2 import ANS, SAMPLE

OTHER = {"D1": {"selected": ["Wait a week"], "comment": "different"}, "D2": {"selected": ["Alpha"]}}
MINE = {"D1": {"selected": ["Ship now"], "comment": "Agreed.\n\nsecond paragraph"}, "D2": {"selected": ["Beta"]}}


def _crash_once(monkeypatch):
    """Make the NEXT record flip raise, as a crash between the write and the flip would."""
    real = INB.DsdInbox.mark_answered
    state = {"n": 0}

    def flaky(self, *a, **k):
        state["n"] += 1
        if state["n"] == 1:
            raise RuntimeError("simulated crash before the record flip")
        return real(self, *a, **k)

    monkeypatch.setattr(INB.DsdInbox, "mark_answered", flaky)


def _crashed(tmp_path, monkeypatch, answers=MINE, **kw):
    e = DsdEngine(str(tmp_path), **kw)
    d = e.create("agent-one", SAMPLE)["dsd_id"]
    _crash_once(monkeypatch)
    with pytest.raises(RuntimeError):
        e.answer(d, answers)
    shard = os.path.join(str(tmp_path), "answers", d + ".lts")
    assert os.path.isfile(shard) and e.read(d)["status"] == "pending-human-review"       # the stuck state is real
    assert os.path.exists(os.path.join(str(tmp_path), f".answer-{d}.lock"))               # and the failed call left its lock file
    return e, d, shard


def test_the_same_answer_after_a_crash_is_recovered_not_written_again(tmp_path, monkeypatch):
    e, d, shard = _crashed(tmp_path, monkeypatch)
    before = open(shard, "rb").read()
    r = e.answer(d, MINE)
    assert r["recovered"] is True and r["ok"] is True
    assert r["message"].startswith("recovered:") and "already saved" in r["message"]
    assert open(shard, "rb").read() == before                                           # nothing was written a second time
    got = e.read(d)
    assert got["status"] == "answered" and got["answers"]["D1"]["comment"] == MINE["D1"]["comment"]
    assert got["recorded_via"] == "library-ungated"                                     # the stored path, not a new claim


def test_a_recovered_result_is_not_a_fresh_ok(tmp_path, monkeypatch):
    e, d, _ = _crashed(tmp_path, monkeypatch)
    assert e.answer(d, MINE)["recovered"] is True
    e2 = DsdEngine(str(tmp_path / "fresh"))
    d2 = e2.create("agent-one", SAMPLE)["dsd_id"]
    r2 = e2.answer(d2, MINE)
    assert r2["recovered"] is False and not r2["message"].startswith("recovered")


def test_recovery_ignores_times_and_the_other_channel(tmp_path, monkeypatch):
    """The stored answer was made by a library engine; the retry comes from a cli engine at a later time: same content."""
    e, d, shard = _crashed(tmp_path, monkeypatch)
    later = DsdEngine(str(tmp_path), channel="cli", clock=lambda: 4102444800.0)
    r = later.answer(d, MINE)
    assert r["recovered"] is True and r["recorded_via"] == "library-ungated"


@pytest.mark.parametrize("changed", [
    OTHER,
    {"D1": {"selected": ["Ship now"], "comment": "Agreed."}, "D2": {"selected": ["Beta"]}},          # same choice, different comment
    {"D1": {"selected": ["Ship now"], "comment": MINE["D1"]["comment"]}, "D2": {"selected": ["Alpha"]}},   # one choice differs
])
def test_a_different_answer_after_a_crash_is_refused_and_nothing_changes(tmp_path, monkeypatch, changed):
    e, d, shard = _crashed(tmp_path, monkeypatch)
    before = tree(str(tmp_path))
    with pytest.raises(DsdRefused) as ei:
        e.answer(d, changed)
    assert "already has an answer stored" in str(ei.value)
    assert tree(str(tmp_path)) == before and e.read(d)["status"] == "pending-human-review"


def test_the_stale_lock_is_removed_by_the_next_successful_answer(tmp_path, monkeypatch):
    e, d, _ = _crashed(tmp_path, monkeypatch)
    e.answer(d, MINE)
    assert not [n for n in os.listdir(str(tmp_path)) if n.startswith(".answer-")]


def test_a_stale_lock_of_another_answered_dsd_is_swept_but_a_held_or_pending_one_is_not(tmp_path):
    import fcntl

    e = DsdEngine(str(tmp_path))
    d_old = e.create("agent-one", SAMPLE)["dsd_id"]
    d_pending = e.create("agent-one", SAMPLE)["dsd_id"]
    d_held = e.create("agent-one", SAMPLE)["dsd_id"]
    d_new = e.create("agent-one", SAMPLE)["dsd_id"]
    e.answer(d_old, ANS)
    stale, pending, held = (str(tmp_path / f".answer-{x}.lock") for x in (d_old, d_pending, d_held))
    for p in (stale, pending, held):
        open(p, "w").close()
    fd = os.open(held, os.O_RDWR)
    fcntl.flock(fd, fcntl.LOCK_EX)                           # somebody is holding this one
    try:
        e.answer(d_new, ANS)
    finally:
        os.close(fd)
    assert not os.path.exists(stale)                          # DSD answered, nobody holds it: swept
    assert os.path.exists(pending) and os.path.exists(held)   # a pending DSD's lock and a held lock are left alone


def test_a_lock_left_by_a_refused_after_lock_failure_is_removed_on_the_next_success(tmp_path, monkeypatch):
    e = DsdEngine(str(tmp_path))
    d = e.create("agent-one", SAMPLE)["dsd_id"]
    real = PlainLtsDecisionWriter._mint

    def boom(self, nodes, **k):
        raise OSError("disk went away")

    monkeypatch.setattr(PlainLtsDecisionWriter, "_mint", boom)
    with pytest.raises(OSError):
        e.answer(d, ANS)
    assert os.path.exists(str(tmp_path / f".answer-{d}.lock"))
    monkeypatch.setattr(PlainLtsDecisionWriter, "_mint", real)
    assert e.answer(d, ANS)["recovered"] is False
    assert not [n for n in os.listdir(str(tmp_path)) if n.startswith(".answer-")]


# -- P2-1: a root is identified by its node id, not by a property it happens to carry -----------------------------------

ROOT_ID = "DEC-DSD-ABC"


def _writers(tmp):
    return [PlainLtsDecisionWriter(str(tmp / "p" / "dsd-answers.lts")), LtsFileDecisionWriter(str(tmp / "l" / "dsd-answers.lts"))]


@pytest.mark.parametrize("props", [
    {"dsd-id": "dsd-abc"},                                              # no answered-count, no field
    {"dsd-id": "dsd-abc", "status": "answered"},
    {"dsd-id": "dsd-abc", "recorded-via": None},                        # the literal None
    {"dsd-id": "dsd-abc", "recorded-via": ""},
    {"dsd-id": "dsd-abc", "recorded-via": 5},
    {"dsd-id": "dsd-abc", "recorded-via": "cli-ungated "},
])
def test_a_root_without_a_valid_field_is_refused_whatever_else_it_carries(tmp_path, props):
    node = DsdNode(ROOT_ID, "DSD answers", dict(props))
    assert is_root_node(node)
    for w in _writers(tmp_path):
        with pytest.raises(DsdMintRefused):
            w.mint([node])
    assert not any("None" in open(os.path.join(dp, f), errors="replace").read() for dp, _, fs in os.walk(str(tmp_path)) for f in fs)


def test_root_detection_by_id_shape():
    root = lambda i, p=None: is_root_node(DsdNode(i, "t", p or {}))   # noqa: E731
    assert root("DEC-DSD-ABC") and root("DEC-DSD-ABC", {"foo": "bar"})
    assert root("DEC-DSD-X-D1", {"dsd-id": "dsd-x-d1"})                # a root whose slug ends like a decision id
    assert not root("DEC-DSD-ABC-D1") and not root("DEC-DSD-ABC-D1", {"dsd-id": "dsd-abc"})
    assert not root("DEC-DSD-ABC-X", {"decision-ref": "D1"}) and not root("OTHER-NODE")


def test_a_valid_root_and_children_are_still_accepted(tmp_path):
    from fixture_nodes import fixture_nodes
    for w in _writers(tmp_path):
        w.mint(fixture_nodes())
