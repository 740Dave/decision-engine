"""`answers_dir` keeps the answer files OUTSIDE the store root, so an existing answers directory is used in place."""

import json
import os

from dsd_engine import DsdEngine
from dsd_engine.cli import main

SAMPLE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "sample_dsd.md")
ANS = {"D1": {"selected": ["Ship now"], "comment": "ok"}, "D2": {"selected": ["Beta"]}}


def test_answers_land_in_the_given_directory_and_read_back(tmp_path):
    root, elsewhere = tmp_path / "root", tmp_path / "existing-answers"
    elsewhere.mkdir()
    (elsewhere / "dsd-0a0a0a0a0a0.lts").write_text("---\ntitle: \"x\"\n---\n# x [SPEC:X]\n")      # a pre-existing file is left alone
    before = (elsewhere / "dsd-0a0a0a0a0a0.lts").read_bytes()
    eng = DsdEngine(str(root), answers_dir=str(elsewhere))
    d = eng.create("agent-one", open(SAMPLE, encoding="utf-8").read())["dsd_id"]
    res = eng.answer(d, ANS)
    assert res["answer_file"] == str(elsewhere / f"{d}.lts")
    assert not (root / "answers").exists()                                    # nothing under the root's default location
    assert (elsewhere / "dsd-0a0a0a0a0a0.lts").read_bytes() == before
    assert eng.read(d)["answers"]["D1"] == {"selected": ["Ship now"], "comment": "ok", "comment_stored": "ok"}


def test_default_is_root_answers(tmp_path):
    assert DsdEngine(str(tmp_path)).answers_dir == str(tmp_path / "answers")


def test_cli_takes_answers_dir(tmp_path, capsys):
    root, elsewhere = str(tmp_path / "r"), str(tmp_path / "a")
    assert main(["create", SAMPLE, "--root", root, "--from-id", "agent-one", "--json"]) == 0
    d = json.loads(capsys.readouterr().out)["dsd_id"]
    f = tmp_path / "ans.json"
    f.write_text(json.dumps(ANS))
    assert main(["answer", d, str(f), "--root", root, "--answers-dir", elsewhere]) == 0
    capsys.readouterr()
    assert os.path.isfile(os.path.join(elsewhere, d + ".lts")) and not os.path.exists(os.path.join(root, "answers"))
    assert main(["answers", "--root", root, "--answers-dir", elsewhere, "--json"]) == 0
    assert len(json.loads(capsys.readouterr().out)["answers"]) == 2
