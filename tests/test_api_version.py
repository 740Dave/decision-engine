"""`dsd_engine.API_VERSION` and the renamed `web-presence-check` value."""

import inspect
import os

import pytest

import dsd_engine
from dsd_engine import DsdEngine, DsdRefused
from dsd_engine.api import CHANNELS
from dsd_engine.persist import RECORDED_VIA_VALUES, describe_recorded_via

SAMPLE = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "sample_dsd.md"), encoding="utf-8").read()
ANS = {"D1": {"selected": ["Ship now"]}, "D2": {"selected": ["Beta"]}}


# -- API_VERSION --------------------------------------------------------------------------------------------------------

def _contract():
    """What API_VERSION promises through this pin: the constructor and method signatures of DsdEngine, the channels and the
    recorded-via values. The result keys of answer() and read() are pinned separately below; those of create() and list() are not."""
    def params(fn):
        return [(p.name, p.kind.name, "required" if p.default is inspect.Parameter.empty else "optional")
                for p in inspect.signature(fn).parameters.values() if p.name != "self"]
    return {
        "constructor": params(DsdEngine.__init__),
        "create": params(DsdEngine.create), "list": params(DsdEngine.list), "read": params(DsdEngine.read),
        "answer": params(DsdEngine.answer),
        "channels": list(CHANNELS), "recorded_via": list(RECORDED_VIA_VALUES),
    }


PINNED = {
    "constructor": [("root", "POSITIONAL_OR_KEYWORD", "required"), ("settings", "KEYWORD_ONLY", "optional"),
                    ("clock", "KEYWORD_ONLY", "optional"), ("is_registered", "KEYWORD_ONLY", "optional"),
                    ("doc_roots", "KEYWORD_ONLY", "optional"), ("on_answered", "KEYWORD_ONLY", "optional"),
                    ("prefer_typed", "KEYWORD_ONLY", "optional"), ("answer_fields", "KEYWORD_ONLY", "optional"),
                    ("tz", "KEYWORD_ONLY", "optional"), ("answers_dir", "KEYWORD_ONLY", "optional"),
                    ("channel", "KEYWORD_ONLY", "optional"), ("source_path", "KEYWORD_ONLY", "optional")],
    "create": [("instance_id", "POSITIONAL_OR_KEYWORD", "required"), ("markdown", "POSITIONAL_OR_KEYWORD", "required")],
    "list": [("status", "POSITIONAL_OR_KEYWORD", "optional")],
    "read": [("dsd_id", "POSITIONAL_OR_KEYWORD", "required")],
    "answer": [("dsd_id", "POSITIONAL_OR_KEYWORD", "required"), ("answers", "POSITIONAL_OR_KEYWORD", "required"),
               ("answered_by", "KEYWORD_ONLY", "optional"), ("answer_fields", "KEYWORD_ONLY", "optional"),
               ("submit_evidence", "KEYWORD_ONLY", "optional"), ("answer_gate", "KEYWORD_ONLY", "optional"),
               ("recorded_via", "KEYWORD_ONLY", "optional"), ("source_path", "KEYWORD_ONLY", "optional")],
    "channels": ["cli", "library", "web"],
    "recorded_via": ["web-presence-check", "cli-gated", "cli-ungated", "library-gated", "library-ungated"],
}


def test_the_api_version_is_a_public_string_constant():
    assert dsd_engine.API_VERSION == "1" and isinstance(dsd_engine.API_VERSION, str)
    assert dsd_engine.api.API_VERSION is dsd_engine.API_VERSION and "API_VERSION" in dsd_engine.__all__


def test_the_contract_is_pinned_to_the_version():
    """If this fails you changed the contract: bump API_VERSION in api.py, then update PINNED and the version pin below.
    It must not be 'fixed' by editing PINNED alone."""
    assert _contract() == PINNED
    assert (dsd_engine.API_VERSION, _contract() == PINNED) == ("1", True)


def test_the_pin_can_fail():
    changed = dict(_contract(), channels=_contract()["channels"] + ["extra"])
    assert changed != PINNED


def test_the_result_keys_of_answer_are_part_of_the_contract(tmp_path):
    e = DsdEngine(str(tmp_path))
    d = e.create("agent-one", SAMPLE)["dsd_id"]
    r = e.answer(d, ANS)
    assert sorted(r) == sorted(["ok", "recovered", "dsd_id", "root_node_id", "recorded_via", "minted", "answer_file", "message"])
    assert sorted(e.read(d)) == sorted(["dsd_id", "instance_id", "status", "created_epoch", "answered_epoch", "root_node_id",
                                        "markdown", "decisions", "answers", "recorded_via"])


# -- web-presence-check, and the old string is never proven ---------------------------------------------------------------

OLD = "web-presence-proof"


def test_the_old_value_is_gone_from_the_closed_list():
    assert OLD not in RECORDED_VIA_VALUES and "web-presence-check" in RECORDED_VIA_VALUES


def test_a_reader_treats_the_old_string_as_unrecognised_never_as_proven():
    assert describe_recorded_via(OLD) == f"unrecognised: {OLD}"
    assert describe_recorded_via(OLD) not in RECORDED_VIA_VALUES


def test_an_answer_file_carrying_the_old_string_reads_back_raw_and_describes_as_unrecognised(tmp_path):
    e = DsdEngine(str(tmp_path))
    d = e.create("agent-one", SAMPLE)["dsd_id"]
    e.answer(d, ANS)
    shard = tmp_path / "answers" / f"{d}.lts"
    shard.write_text(shard.read_text(encoding="utf-8").replace("- recorded-via: library-ungated", f"- recorded-via: {OLD}"), encoding="utf-8")
    got = e.read(d)["recorded_via"]
    assert got == OLD and describe_recorded_via(got).startswith("unrecognised:")


def test_the_engine_and_the_writers_refuse_the_old_string(tmp_path):
    from dsd_engine import PlainLtsDecisionWriter, mint_dsd_nodes, parse_dsd
    from dsd_engine.persist import DsdMintRefused
    from fixture_nodes import DSD_ID, fixture_answers, fixture_nodes
    with pytest.raises(ValueError):
        mint_dsd_nodes(DSD_ID, "agent-one", parse_dsd(SAMPLE).decisions, fixture_answers(), recorded_via=OLD)
    nodes = fixture_nodes()
    nodes[0].properties["recorded-via"] = OLD
    with pytest.raises(DsdMintRefused):
        PlainLtsDecisionWriter(str(tmp_path / "w" / "dsd-answers.lts")).mint(nodes)
    web = DsdEngine(str(tmp_path / "s"), channel="web")
    d = web.create("agent-one", SAMPLE)["dsd_id"]
    with pytest.raises(DsdRefused):
        web.answer(d, ANS, answer_gate=lambda ctx: True, recorded_via=OLD)
    assert web.answer(d, ANS, answer_gate=lambda ctx: True, recorded_via="web-presence-check")["recorded_via"] == "web-presence-check"
