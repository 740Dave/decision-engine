"""A refused `create` writes nothing: no file, no folder, no store entry (the README's "nothing is written" claim)."""

import os

import pytest

from dsd_engine import DsdEngine, DsdRefused
from dsd_engine.cli import main

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = open(os.path.join(HERE, "fixtures", "sample_dsd.md"), encoding="utf-8").read()

# the context guard: a decision with no "Why it matters"
NO_WHY = SAMPLE.replace("**Why it matters:** Shipping early gets feedback but locks the interface.\n", "", 1)
# the zero-options guard: the options table has a header that is not exactly `| Option | Tradeoffs |`
NO_OPTIONS = SAMPLE.replace("| Option | Tradeoffs |", "| Choice | What happens |")


def _everything_under(root):
    out = []
    for d, dirs, files in os.walk(root):
        out += [os.path.join(d, n) for n in dirs + files]
    return out


def test_the_fixtures_really_differ_from_the_good_sample():
    assert NO_WHY != SAMPLE and NO_OPTIONS != SAMPLE            # control: the replacements took effect


@pytest.mark.parametrize("bad, why", [(NO_WHY, "context guard"), (NO_OPTIONS, "zero-options guard")])
def test_a_refused_create_writes_nothing_into_a_new_root(tmp_path, bad, why):
    root = tmp_path / "store"
    with pytest.raises(DsdRefused):
        DsdEngine(str(root)).create("agent-one", bad)
    assert not root.exists(), f"{why}: the refused create made the store folder"


@pytest.mark.parametrize("bad, why", [(NO_WHY, "context guard"), (NO_OPTIONS, "zero-options guard")])
def test_a_refused_create_writes_nothing_into_an_existing_store(tmp_path, bad, why):
    e = DsdEngine(str(tmp_path / "store"))
    ok = e.create("agent-one", SAMPLE)                           # control: a good DSD is filed
    before = sorted(_everything_under(str(tmp_path / "store")))
    assert any(p.endswith(ok["dsd_id"] + ".json") for p in before)
    with pytest.raises(DsdRefused):
        e.create("agent-two", bad)
    assert sorted(_everything_under(str(tmp_path / "store"))) == before, f"{why}: the store changed"
    assert [r["dsd_id"] for r in e.list()] == [ok["dsd_id"]]


@pytest.mark.parametrize("bad", [NO_WHY, NO_OPTIONS])
def test_the_command_line_create_writes_nothing_when_refused(tmp_path, bad, capsys):
    f = tmp_path / "bad.md"
    f.write_text(bad, encoding="utf-8")
    root = tmp_path / "store"
    assert main(["create", str(f), "--root", str(root), "--from-id", "agent-one"]) == 1
    assert capsys.readouterr().err.startswith("refused: ")
    assert not root.exists()


@pytest.mark.parametrize("bad, expect", [(NO_WHY, "lack the required context"), (NO_OPTIONS, "parsed zero options")])
def test_a_refusal_message_has_one_prefix_and_names_the_right_guard(tmp_path, bad, expect):
    with pytest.raises(DsdRefused) as ei:
        DsdEngine(str(tmp_path / "s")).create("agent-one", bad)
    m = ei.value.message
    assert expect in m and "context guard refused" not in m
