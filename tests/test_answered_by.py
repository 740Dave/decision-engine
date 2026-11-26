"""`answered_by` / `--by` is not recorded anywhere, so it is REFUSED rather than accepted and dropped silently.

The answer format is unchanged: nothing about a successful answer differs from before."""

import json
import os

import pytest

from dsd_engine import DsdEngine, DsdRefused
from dsd_engine.cli import main

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.join(HERE, "fixtures", "sample_dsd.md")
ANS = {"D1": {"selected": ["Ship now"]}, "D2": {"selected": ["Beta"]}}


def _filed(tmp_path, capsys):
    root = str(tmp_path / "s")
    assert main(["create", SAMPLE, "--root", root, "--from-id", "agent-one", "--json"]) == 0
    dsd = json.loads(capsys.readouterr().out)["dsd_id"]
    af = tmp_path / "a.json"
    af.write_text(json.dumps(ANS))
    return root, dsd, str(af)


def test_the_cli_refuses_by_with_a_clear_message_and_writes_nothing(tmp_path, capsys):
    root, dsd, af = _filed(tmp_path, capsys)
    assert main(["answer", dsd, af, "--root", root, "--by", "someone"]) == 1
    err = capsys.readouterr().err
    assert err.startswith("refused: ") and "answered_by is not recorded yet" in err
    assert not os.path.exists(os.path.join(root, "answers")), "a refused answer must write nothing"
    # control: the DSD is still pending, and the same answer without --by is accepted
    assert main(["list", "--root", root, "--status", "pending"]) == 0
    assert dsd in capsys.readouterr().out
    assert main(["answer", dsd, af, "--root", root]) == 0


def test_the_api_refuses_answered_by_and_writes_nothing(tmp_path):
    e = DsdEngine(str(tmp_path))
    d = e.create("agent-one", open(SAMPLE, encoding="utf-8").read())["dsd_id"]
    with pytest.raises(DsdRefused, match="answered_by is not recorded yet"):
        e.answer(d, ANS, answered_by="someone")
    assert not os.path.exists(os.path.join(str(tmp_path), "answers"))
    assert e.read(d)["status"] == "pending-human-review"          # control: still pending
    assert e.answer(d, ANS)["ok"] is True                          # control: no answered_by is accepted


def test_the_api_signature_is_unchanged():
    import inspect

    assert "answered_by" in inspect.signature(DsdEngine.answer).parameters
