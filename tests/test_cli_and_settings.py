import json
import os

import pytest

from dsd_engine import DsdSettings, DsdSettingsError, load_settings
from dsd_engine.cli import main

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.join(HERE, "fixtures", "sample_dsd.md")


def test_validate_ok_and_refused(tmp_path, capsys):
    assert main(["validate", SAMPLE]) == 0
    assert capsys.readouterr().out.startswith("OK")
    bad = tmp_path / "bad.md"
    bad.write_text("### D1 · Q?\n| Option | Tradeoffs |\n|---|---|\n| A | x |\n| B | y |\n**Your call:** ____\n")
    assert main(["validate", str(bad)]) == 1
    assert capsys.readouterr().out.startswith("REFUSED")


def test_usage_error_is_rc_2():
    assert main(["no-such-command"]) == 2
    assert main(["list"]) == 2                                   # --root is required


def test_cli_cycle_show_list_answers(tmp_path, capsys):
    root = str(tmp_path / "s")
    assert main(["create", SAMPLE, "--root", root, "--from-id", "agent-one", "--json"]) == 0
    dsd = json.loads(capsys.readouterr().out)["dsd_id"]
    af = tmp_path / "a.json"
    af.write_text(json.dumps({"D1": {"selected": ["Ship now"], "comment": "yes"}, "D2": {"selected": ["Alpha"]}}))
    assert main(["answer", dsd, str(af), "--root", root]) == 0
    capsys.readouterr()
    assert main(["list", "--root", root, "--status", "answered"]) == 0
    assert dsd in capsys.readouterr().out
    assert main(["show", dsd, "--root", root]) == 0
    out = capsys.readouterr().out
    assert "selected: Ship now" in out and "comment: yes" in out
    assert main(["answers", "--root", root, "--json"]) == 0
    rows = json.loads(capsys.readouterr().out)["answers"]
    assert sorted(r["chosen"] for r in rows) == ["Alpha", "Ship now"] and {r["dsd_id"] for r in rows} == {dsd}


def test_answers_on_a_missing_corpus_is_a_loud_error_not_an_empty_list(tmp_path, capsys):
    assert main(["answers", "--root", str(tmp_path / "nowhere")]) == 1
    assert "does not exist" in capsys.readouterr().err


def test_answer_with_bad_json_is_refused(tmp_path, capsys):
    root = str(tmp_path / "s")
    assert main(["create", SAMPLE, "--root", root, "--from-id", "agent-one", "--json"]) == 0
    dsd = json.loads(capsys.readouterr().out)["dsd_id"]
    f = tmp_path / "bad.json"
    f.write_text("{not json")
    assert main(["answer", dsd, str(f), "--root", root]) == 1
    assert "not valid JSON" in capsys.readouterr().err


def test_settings_validation_and_file_loading(tmp_path):
    assert DsdSettings().corpus_id == "dsd-answers"
    with pytest.raises(DsdSettingsError):
        DsdSettings(corpus_id="Bad Id!")
    assert load_settings(str(tmp_path / "absent.json")) == DsdSettings()           # absent = neutral default
    p = tmp_path / "s.json"
    p.write_text(json.dumps({"corpus_id": "acme-answers", "domain": "ACME", "product": "Acme"}))
    assert load_settings(str(p)).domain == "ACME"
    p.write_text("[1]")
    with pytest.raises(DsdSettingsError):
        load_settings(str(p))                                                      # present but unusable = fail closed
    p.write_text(json.dumps({"corpus_idd": "x"}))
    with pytest.raises(DsdSettingsError):
        load_settings(str(p))


def test_cli_records_cli_ungated_and_shows_it(tmp_path, capsys):
    root = str(tmp_path / "s")
    assert main(["create", SAMPLE, "--root", root, "--from-id", "agent-one", "--json"]) == 0
    dsd = json.loads(capsys.readouterr().out)["dsd_id"]
    af = tmp_path / "a.json"
    af.write_text(json.dumps({"D1": {"selected": ["Ship now"]}, "D2": {"selected": ["Alpha"]}}))
    assert main(["answer", dsd, str(af), "--root", root, "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["recorded_via"] == "cli-ungated"
    assert main(["show", dsd, "--root", root]) == 0
    assert "recorded via: cli-ungated" in capsys.readouterr().out
    assert main(["answers", "--root", root, "--json"]) == 0
    assert {r["recorded_via"] for r in json.loads(capsys.readouterr().out)["answers"]} == {"cli-ungated"}


def test_the_cli_has_no_way_to_claim_a_gated_or_presence_check_path(tmp_path, capsys):
    """The CLI sets cli-* only: there is no option to pass a gate or a recorded-via value."""
    from dsd_engine.cli import build_parser

    help_text = build_parser().format_help() + "".join(
        sp.format_help() for sp in build_parser()._subparsers._group_actions[0].choices.values())
    assert "--recorded-via" not in help_text and "--answer-gate" not in help_text


def test_validate_refusal_has_one_refused_prefix_and_usage_names_the_command(tmp_path, capsys):
    bad = tmp_path / "bad.md"
    bad.write_text("### D1 · Q?\n| Option | Tradeoffs |\n|---|---|\n| A | x |\n**Your call:** ____\n")
    assert main(["validate", str(bad)]) == 1
    out = capsys.readouterr().out
    assert out.startswith("REFUSED") and "REFUSED: REFUSED" not in out
    from dsd_engine.cli import build_parser
    assert build_parser().prog == "dsd-engine"
