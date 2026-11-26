"""lts-engine is OPTIONAL: nothing may need it to write or read; when it is present, it reads our files cleanly."""

import ast
import json
import os
import subprocess
import sys

import pytest

from clients import CliClient
from conftest import factlattice_or_loud_skip

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.join(os.path.dirname(HERE), "dsd_engine")
# Keys the lts engine adds when it reads a node back; they are not properties we wrote.
ENGINE_MINTED_KEYS = frozenset({"normative_effective"})
ANSWERS = {"D1": {"selected": ["Ship now"], "comment": "Agreed.\n\nKeep it [short]."}, "D2": {"selected": ["Beta"]}}


# -- no engine ---------------------------------------------------------------------------------------------------

def _top_level_imports(source):
    """Module names imported at MODULE level (function-level lazy imports are not startup dependencies)."""
    names = set()
    for node in ast.parse(source).body:
        if isinstance(node, ast.Import):
            names.update(a.name.split(".")[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            names.add(node.module.split(".")[0])
    return names


def test_the_import_scanner_can_see_an_engine_import():
    """Positive control: the scanner flags a top-level factlattice import and ignores a lazy one."""
    assert "factlattice" in _top_level_imports("import factlattice\n")
    assert "factlattice_engine" in _top_level_imports("from factlattice_engine.authoring import add_node\n")
    assert "factlattice" not in _top_level_imports("def f():\n    import factlattice\n")


def _all_imports(source):
    names = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            names.update(a.name.split(".")[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            names.add(node.module.split(".")[0])
    return names


def test_no_package_module_imports_the_engine_at_module_level():
    files = [f for f in os.listdir(PKG) if f.endswith(".py")]
    assert len(files) >= 15                               # the scan really covered the package
    bad = {f: sorted(_top_level_imports(open(os.path.join(PKG, f), encoding="utf-8").read()) & {"factlattice", "factlattice_engine"})
           for f in files}
    assert {f: v for f, v in bad.items() if v} == {}


def test_every_import_in_the_package_is_standard_library_or_the_optional_engine():
    """The package depends on nothing else: any other top-level name (a host product, a third party) fails."""
    allowed = set(sys.stdlib_module_names) | {"dsd_engine", "factlattice", "factlattice_engine"}
    seen = {}
    for f in os.listdir(PKG):
        if f.endswith(".py"):
            for name in _all_imports(open(os.path.join(PKG, f), encoding="utf-8").read()) - allowed:
                seen.setdefault(f, []).append(name)
    assert seen == {}


def test_the_dependency_scanner_can_fail():
    """Positive control for the test above: a foreign import is outside the allowed set."""
    allowed = set(sys.stdlib_module_names) | {"dsd_engine", "factlattice", "factlattice_engine"}
    assert _all_imports("import os\nfrom somehost.pkg import x\ndef f():\n    import requests\n") - allowed == {"somehost", "requests"}


@pytest.fixture
def blocked_engine(tmp_path):
    """A PYTHONPATH entry whose `factlattice` / `factlattice_engine` raise ImportError: the engine 'is not installed'."""
    d = tmp_path / "block"
    for name in ("factlattice", "factlattice_engine"):
        (d / name).mkdir(parents=True)
        (d / name / "__init__.py").write_text("raise ImportError('engine blocked for this test')\n")
    return str(d)


def test_the_blocker_really_blocks(blocked_engine):
    """Positive control: with the blocker, importing the engine fails in a subprocess."""
    env = dict(os.environ, PYTHONPATH=blocked_engine)
    p = subprocess.run([sys.executable, "-c", "import factlattice"], capture_output=True, text=True, env=env)
    assert p.returncode != 0 and "engine blocked" in p.stderr


def test_a_full_create_answer_read_cycle_works_with_no_engine(tmp_path, blocked_engine, sample_md):
    c = CliClient(tmp_path / "store", env={"PYTHONPATH": blocked_engine})
    # the CLI client puts the repo FIRST on PYTHONPATH; the blocker stays on the path after it
    c._env["PYTHONPATH"] = c._env["PYTHONPATH"] + os.pathsep + blocked_engine
    dsd = c.create("agent-one", sample_md)["dsd_id"]
    c.answer(dsd, ANSWERS)
    shard = tmp_path / "store" / "answers" / f"{dsd}.lts"
    text = shard.read_text(encoding="utf-8")
    assert "- chosen: Ship now" in text and "- chosen: Beta" in text      # human-readable with no engine
    got = c.read(dsd)["answers"]
    assert got["D1"]["selected"] == ["Ship now"] and got["D1"]["comment"] == ANSWERS["D1"]["comment"]
    # and the engine really was unavailable in that process
    p = subprocess.run([sys.executable, "-c", "import dsd_engine, sys; import dsd_engine.writer as w; print(w.factlattice_available())"],
                       capture_output=True, text=True, env=dict(os.environ, PYTHONPATH=(blocked_engine if os.environ.get("DSD_TEST_USE_INSTALLED") else os.path.dirname(HERE) + os.pathsep + blocked_engine)))
    assert p.stdout.strip() == "False"


# -- with the engine ---------------------------------------------------------------------------------------------

def _answer_via_cli(tmp_path, sample_md):
    c = CliClient(tmp_path / "store")
    dsd = c.create("agent-one", sample_md)["dsd_id"]
    c.answer(dsd, ANSWERS)
    return str(tmp_path / "store" / "answers" / f"{dsd}.lts")


def test_engine_lint_reports_zero_errors_on_a_cli_written_answer_file(tmp_path, sample_md):
    factlattice_or_loud_skip()
    f = _answer_via_cli(tmp_path, sample_md)
    p = subprocess.run([sys.executable, "-m", "factlattice_engine.lint", f], capture_output=True, text=True)
    assert p.returncode == 0, p.stdout + p.stderr
    assert " 0 error(s)" in p.stdout, p.stdout[-600:]


def test_engine_parser_reads_every_node_and_property_we_wrote(tmp_path, sample_md):
    """No property loss: the engine's parser sees exactly the nodes and properties our own reader sees."""
    factlattice_or_loud_skip()
    from factlattice import parser

    from dsd_engine.lts_text import parse_blocks

    f = _answer_via_cli(tmp_path, sample_md)
    text = open(f, encoding="utf-8").read()
    ours = {b["node_id"]: b["props"] for b in parse_blocks(text)}
    assert len(ours) == 3 and all(ours.values())          # control: the comparison has something to compare
    theirs = {n.id: {k: (v if isinstance(v, str) else v) for k, v in n.properties.items()} for n in parser.parse_file(f).nodes}
    for node_id, props in ours.items():
        assert node_id in theirs, node_id
        theirs_keys = set(theirs[node_id]) - ENGINE_MINTED_KEYS
        assert theirs_keys == set(props), (node_id, set(props) ^ theirs_keys)
        for k, v in props.items():
            assert str(theirs[node_id][k]).strip() == v.strip(), (node_id, k)


def test_engine_property_loss_scan_finds_nothing(tmp_path, sample_md):
    factlattice_or_loud_skip()
    from factlattice_engine import property_loss

    f = _answer_via_cli(tmp_path, sample_md)
    assert property_loss.scan_file(f) == []


def test_the_typed_writer_is_optional_and_writes_the_same_text(tmp_path):
    factlattice_or_loud_skip()
    from dsd_engine import TypedLtsDecisionWriter

    from dsd_engine import PlainLtsDecisionWriter
    from fixture_nodes import fixture_nodes

    typed = TypedLtsDecisionWriter(str(tmp_path / "t" / "dsd-answers.lts")).mint(fixture_nodes())
    plain = PlainLtsDecisionWriter(str(tmp_path / "p" / "dsd-answers.lts")).mint(fixture_nodes())
    assert open(typed, encoding="utf-8").read() == open(plain, encoding="utf-8").read()


def test_make_decision_writer_falls_back_to_plain_without_the_engine(tmp_path, monkeypatch):
    import dsd_engine.writer as W

    monkeypatch.setattr(W, "factlattice_available", lambda: False)
    w = W.make_decision_writer(str(tmp_path / "a" / "x.lts"), prefer_typed=True)
    assert isinstance(w, W.PlainLtsDecisionWriter)
