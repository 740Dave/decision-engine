"""The engine API contract (create, list, read, answer), run once per client (in-process and CLI).

Written against the four-method client interface only (see tests/clients.py), so a second client can run it.
"""

import os

import pytest

from dsd_engine.api import DsdRefused

SENDER = "agent-one"
ANSWERS = {"D1": {"selected": ["Ship now"], "comment": "Agreed.\n\nKeep it short."},
           "D2": {"selected": ["Beta"]}}


def test_create_files_a_pending_dsd(client, sample_md):
    r = client.create(SENDER, sample_md)
    assert r["dsd_id"].startswith("dsd-") and r["instance_id"] == SENDER
    assert r["status"] == "pending-human-review" and r["n_decisions"] == 2
    rows = client.list()
    assert [x["dsd_id"] for x in rows] == [r["dsd_id"]]
    assert client.list("pending")[0]["dsd_id"] == r["dsd_id"]
    assert client.list("answered") == []


def test_create_refuses_a_dsd_missing_its_context(client):
    bad = "### D1 · Q?\n| Option | Tradeoffs |\n|---|---|\n| A | x |\n| B | y |\n**Your call:** ____\n"
    with pytest.raises(DsdRefused):
        client.create(SENDER, bad)
    assert client.list() == []                       # nothing was filed


@pytest.mark.parametrize("sender", ["../escape", "a/b", "", ".."])
def test_create_refuses_an_unsafe_sender(client, sample_md, sender):
    with pytest.raises(DsdRefused):
        client.create(sender, sample_md)


def test_read_shows_decisions_options_and_recommendation(client, sample_md):
    d = client.create(SENDER, sample_md)["dsd_id"]
    r = client.read(d)
    assert r["status"] == "pending-human-review" and r["answers"] == {}
    assert [x["id"] for x in r["decisions"]] == ["D1", "D2"]
    assert r["decisions"][0]["options"] == ["Ship now", "Wait a week"]
    assert r["decisions"][0]["recommended"] == "Ship now"
    assert r["decisions"][1]["recommended"] is None


def test_read_unknown_dsd_is_refused(client):
    with pytest.raises(DsdRefused):
        client.read("dsd-ffffffff")


def test_answer_records_and_flips_status(client, sample_md):
    d = client.create(SENDER, sample_md)["dsd_id"]
    res = client.answer(d, ANSWERS)
    assert res["ok"] and res["root_node_id"].startswith("DEC-DSD-")
    assert len(res["minted"]) == 3                   # root + one per answered decision
    assert client.list("pending") == []
    assert client.list("answered")[0]["root_node_id"] == res["root_node_id"]
    assert client.read(d)["status"] == "answered"


def test_a_selection_is_not_speech(client, sample_md):
    """The chosen option and the comment stay separate fields, in and out."""
    d = client.create(SENDER, sample_md)["dsd_id"]
    client.answer(d, ANSWERS)
    a = client.read(d)["answers"]
    assert a["D1"]["selected"] == ["Ship now"]
    assert a["D1"]["comment"] == "Agreed.\n\nKeep it short."       # exactly as submitted
    assert "Ship now" not in a["D1"]["comment"]                    # the selection never leaks into speech
    assert a["D2"]["selected"] == ["Beta"] and a["D2"]["comment"] == ""
    assert set(a["D1"]) >= {"selected", "comment"}


def test_a_comment_cannot_stand_in_for_a_selection(client, sample_md):
    d = client.create(SENDER, sample_md)["dsd_id"]
    with pytest.raises(DsdRefused):
        client.answer(d, {"D1": {"comment": "just talking"}, "D2": {"selected": ["Beta"]}})
    assert client.read(d)["status"] == "pending-human-review"      # nothing was recorded


def test_the_escape_hatch_requires_a_comment(client, sample_md):
    d = client.create(SENDER, sample_md)["dsd_id"]
    with pytest.raises(DsdRefused):
        client.answer(d, {"D1": {"selected": ["Neither / None — explain"]}, "D2": {"selected": ["Beta"]}})


@pytest.mark.parametrize("answers", [
    {"D1": {"selected": ["Ship now"]}},                                       # D2 omitted: completeness gate
    {"D1": {"selected": ["Ship now"]}, "D2": {"selected": ["Beta"]}, "D9": {"selected": ["x"]}},   # unknown decision
    {"D1": {"selected": ["Ship now", "Wait a week"]}, "D2": {"selected": ["Beta"]}},               # single-select v1
    {"D1": {"selected": ["Ship now"], "extra": 1}, "D2": {"selected": ["Beta"]}},                  # unknown field
    {},
])
def test_answer_form_gates_refuse_and_write_nothing(client, sample_md, answers):
    d = client.create(SENDER, sample_md)["dsd_id"]
    with pytest.raises(DsdRefused):
        client.answer(d, answers)
    assert client.read(d)["status"] == "pending-human-review"
    assert client.list("answered") == []


def test_an_answered_dsd_cannot_be_answered_again(client, sample_md):
    d = client.create(SENDER, sample_md)["dsd_id"]
    client.answer(d, ANSWERS)
    with pytest.raises(DsdRefused):
        client.answer(d, ANSWERS)


def test_answer_unknown_dsd_is_refused(client):
    with pytest.raises(DsdRefused):
        client.answer("dsd-ffffffff", ANSWERS)


# -- per-call answer_fields and submit-evidence ----------------------------------------------------------------

def _answer_file(client, dsd_id):
    return open(os.path.join(client.root, "answers", dsd_id + ".lts"), encoding="utf-8").read()


FIELD_KEYS = ("option-position-chosen", "option-count", "recommended-position", "has-comment",
              "seconds-from-sent-to-answered", "answered-at")


@pytest.mark.parametrize("flag,expect", [(True, True), (False, False), (None, True)])
def test_answer_fields_is_decided_per_call(client, sample_md, flag, expect):
    """True / False win for this call; None falls back to the engine's default (ON)."""
    d = client.create(SENDER, sample_md)["dsd_id"]
    client.answer(d, ANSWERS, answer_fields=flag)
    text = _answer_file(client, d)
    for k in FIELD_KEYS:
        assert (f"- {k}: " in text) is expect, k


def test_per_call_answer_fields_beats_a_constructor_default_both_ways(tmp_path, sample_md):
    from dsd_engine import DsdEngine

    off = DsdEngine(str(tmp_path / "off"), answer_fields=False)
    d = off.create(SENDER, sample_md)["dsd_id"]
    off.answer(d, ANSWERS, answer_fields=True)
    assert "- has-comment: " in open(os.path.join(str(tmp_path / "off"), "answers", d + ".lts"), encoding="utf-8").read()
    on = DsdEngine(str(tmp_path / "on"), answer_fields=True)
    d = on.create(SENDER, sample_md)["dsd_id"]
    on.answer(d, ANSWERS, answer_fields=False)
    assert "- has-comment: " not in open(os.path.join(str(tmp_path / "on"), "answers", d + ".lts"), encoding="utf-8").read()
    d2 = off.create(SENDER, sample_md)["dsd_id"]
    off.answer(d2, ANSWERS)                                  # no per-call value: the constructor's OFF stands
    assert "- has-comment: " not in open(os.path.join(str(tmp_path / "off"), "answers", d2 + ".lts"), encoding="utf-8").read()


EVIDENCE = "activity count=3; last-activity-age-s=1.5; user-agent=Mozilla/5.0 (X11; Linux) [build 9] ok"


def test_submit_evidence_lands_on_the_root_node_with_brackets_removed(client, sample_md):
    d = client.create(SENDER, sample_md)["dsd_id"]
    client.answer(d, ANSWERS, submit_evidence=EVIDENCE)
    text = _answer_file(client, d)
    assert f"- submit-evidence: {EVIDENCE.replace('[', '').replace(']', '')}\n" in text   # semicolons kept, brackets removed
    assert "[" not in text.split("- submit-evidence: ", 1)[1].split("\n", 1)[0]
    root, rest = text.split("\n## DSD answer ", 1)[0], text.split("\n## DSD answer ", 1)[1]
    assert "- submit-evidence:" in root and "- submit-evidence:" not in rest     # on the root only
    assert text.count("- submit-evidence:") == 1


def test_submit_evidence_with_an_id_shaped_token_mints_no_reference(client, sample_md):
    d = client.create(SENDER, sample_md)["dsd_id"]
    client.answer(d, ANSWERS, submit_evidence="seen via [DEC-DSD-ABC-D1] and [x]")
    line = [ln for ln in _answer_file(client, d).split("\n") if ln.startswith("- submit-evidence:")][0]
    assert line == "- submit-evidence: seen via DEC-DSD-ABC-D1 and x"


def test_no_submit_evidence_means_no_property(client, sample_md):
    d = client.create(SENDER, sample_md)["dsd_id"]
    client.answer(d, ANSWERS)
    assert "submit-evidence" not in _answer_file(client, d)


def test_submit_evidence_line_breaks_are_folded_not_dropped(client, sample_md):
    d = client.create(SENDER, sample_md)["dsd_id"]
    client.answer(d, ANSWERS, submit_evidence="first part\nsecond part")
    assert "- submit-evidence: first part second part\n" in _answer_file(client, d)


# -- how an answer was recorded ---------------------------------------------------------------------------------

PROVEN = ("web-presence-check", "cli-gated", "cli-ungated", "library-gated", "library-ungated")


def test_recorded_via_is_none_until_answered_then_names_the_entry_point(client, sample_md):
    d = client.create(SENDER, sample_md)["dsd_id"]
    assert client.read(d)["recorded_via"] is None
    res = client.answer(d, ANSWERS)
    assert res["recorded_via"] == f"{client.channel}-ungated"                 # no gate was supplied
    got = client.read(d)["recorded_via"]
    assert got == f"{client.channel}-ungated" and got in PROVEN


def test_recorded_via_is_on_the_root_node_only_and_exactly_once(client, sample_md):
    d = client.create(SENDER, sample_md)["dsd_id"]
    client.answer(d, ANSWERS)
    text = _answer_file(client, d)
    assert text.count("- recorded-via: ") == 1
    assert "- recorded-via: " in text.split("\n## DSD answer ", 1)[0]


# -- fix round 2: the form is checked in full, exactly, before anything else ------------------------------------

from snap import tree  # noqa: E402


def _refuses_and_writes_nothing(client, dsd_id, answers, **kw):
    before = tree(client.root)
    with pytest.raises(DsdRefused):
        client.answer(dsd_id, answers, **kw)
    assert tree(client.root) == before                        # no file, no directory, no lock file
    assert client.read(dsd_id)["status"] == "pending-human-review"


@pytest.mark.parametrize("label", [
    "Nope", "x" * 5000, "‮", "## x [DEC-DSD-X]",          # the reviewer's inputs
    "ship now", "SHIP NOW", " Ship now", "Ship now ", "Ship  now", "Ship\tnow", "Ship now\n",   # case and whitespace
    "Ship now.", "**Ship now**", "Wait a week | Ship now", "Ship now", "Ship nоw",    # near misses, a lookalike letter
])
def test_a_selected_label_that_is_not_exactly_an_option_is_refused(client, sample_md, label):
    d = client.create(SENDER, sample_md)["dsd_id"]
    _refuses_and_writes_nothing(client, d, {"D1": {"selected": [label]}, "D2": {"selected": ["Beta"]}})


def test_the_exact_labels_and_the_escape_hatch_are_accepted(client, sample_md):
    d = client.create(SENDER, sample_md)["dsd_id"]
    client.answer(d, {"D1": {"selected": ["Wait a week"]},
                      "D2": {"selected": ["Neither / None — explain"], "comment": "neither fits"}})
    got = client.read(d)["answers"]
    assert got["D1"]["selected"] == ["Wait a week"] and got["D2"]["selected"] == ["Neither / None — explain"]


def test_a_bad_label_in_one_decision_refuses_the_whole_answer(client, sample_md):
    d = client.create(SENDER, sample_md)["dsd_id"]
    _refuses_and_writes_nothing(client, d, {"D1": {"selected": ["Ship now"]}, "D2": {"selected": ["Gamma"]}})


# -- fix round 2 (F-7): text that cannot be encoded is refused before any file is touched ---------------------------

@pytest.mark.parametrize("answers", [
    {"D1": {"selected": ["Ship now"], "comment": "bad \ud800 text"}, "D2": {"selected": ["Beta"]}},
    {"D1": {"selected": ["Ship now"]}, "D2": {"selected": ["Be\udc80ta"]}},
])
def test_unencodable_text_is_refused_with_nothing_touched(client, sample_md, answers):
    d = client.create(SENDER, sample_md)["dsd_id"]
    _refuses_and_writes_nothing(client, d, answers)


def test_unencodable_submit_evidence_is_refused_with_nothing_touched(client, sample_md):
    if client.name == "cli":
        pytest.skip("an operating-system argument list cannot carry a lone surrogate; covered by the in-process client")
    d = client.create(SENDER, sample_md)["dsd_id"]
    _refuses_and_writes_nothing(client, d, ANSWERS, submit_evidence="evidence \ud800")
