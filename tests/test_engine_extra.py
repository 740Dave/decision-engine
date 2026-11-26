"""The `engine` extra must give a WORKING engine, not the empty `factlattice` 0.0.0 placeholder that holds that name on PyPI.

Two parts:
* offline, always run: the extra is a direct reference to FactLattice's public repository at an exact commit (never a branch,
  never a bare name), and the judge below really fails on the placeholder;
* NETWORK: in a clean venv, install this package with `[engine]` and import the engine module the decision engine uses
  (`factlattice_engine.authoring`, see dsd_engine/writer.py). Skipped LOUDLY, with its reason, when git or the network is
  unavailable. How CI runs it: on a job that has network and git, `python -m pytest tests/test_engine_extra.py -rs` and
  require zero skips; setting DSD_REQUIRE_NETWORK_TESTS=1 turns that skip into a failure, so a CI job cannot pass by skipping.
"""

import json
import os
import re
import shutil
import subprocess
import sys
import tomllib
import venv

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
FL_URL = "https://github.com/740Dave/factlattice.git"
PIN_RE = re.compile(r"\Afactlattice @ git\+https://github\.com/740Dave/factlattice\.git@[0-9a-f]{40}\Z")


def judge(info):
    """The problems with what a clean venv imported after `pip install dsd-engine[engine]`. Empty list = a working engine."""
    problems = []
    if info.get("version") in (None, "", "0.0.0"):
        problems.append(f"factlattice is the placeholder or absent (version {info.get('version')!r})")
    if not info.get("engine_importable"):
        problems.append("factlattice_engine.authoring (the engine module dsd_engine imports) is not importable")
    if not info.get("has_add_node"):
        problems.append("factlattice_engine.authoring has no add_node")
    if not info.get("available"):
        problems.append("dsd_engine.writer.factlattice_available() is False")
    if info.get("writer") != "TypedLtsDecisionWriter":
        problems.append(f"make_decision_writer(prefer_typed=True) gave {info.get('writer')!r}, not the typed writer")
    return problems


def _extra():
    with open(os.path.join(REPO, "pyproject.toml"), "rb") as fh:
        return tomllib.load(fh)["project"]["optional-dependencies"]["engine"]


def test_the_engine_extra_is_an_exact_commit_reference_not_a_name_or_a_branch():
    extra = _extra()
    assert len(extra) == 1 and PIN_RE.match(extra[0]), extra


@pytest.mark.parametrize("info", [
    {"version": "0.0.0", "engine_importable": False, "has_add_node": False, "available": False, "writer": "PlainLtsDecisionWriter"},
    {"version": "0.1.0", "engine_importable": False, "has_add_node": False, "available": False, "writer": "PlainLtsDecisionWriter"},
    {"version": "0.1.0", "engine_importable": True, "has_add_node": True, "available": True, "writer": "PlainLtsDecisionWriter"},
])
def test_the_judge_fails_on_the_placeholder_and_on_a_missing_or_unused_engine(info):
    assert judge(info)


def test_the_judge_passes_a_working_engine():
    assert judge({"version": "0.1.0", "engine_importable": True, "has_add_node": True, "available": True,
                  "writer": "TypedLtsDecisionWriter"}) == []


def _skip_or_fail(reason):
    if os.environ.get("DSD_REQUIRE_NETWORK_TESTS", "") not in ("", "0"):
        pytest.fail("LOUD FAIL (DSD_REQUIRE_NETWORK_TESTS is set): " + reason)
    pytest.skip("LOUD SKIP: " + reason + "; the check that the engine extra gives a working engine did NOT run")


_PROBE = r"""
import importlib, importlib.metadata, json
info = {"version": None, "engine_importable": False, "has_add_node": False, "available": False, "writer": None}
try:
    info["version"] = importlib.metadata.version("factlattice")
except importlib.metadata.PackageNotFoundError:
    pass
try:
    mod = importlib.import_module("factlattice_engine.authoring")
    info["engine_importable"] = True
    info["has_add_node"] = hasattr(mod, "add_node")
except Exception as exc:
    info["error"] = repr(exc)
from dsd_engine.writer import factlattice_available, make_decision_writer
info["available"] = factlattice_available()
info["writer"] = type(make_decision_writer("x.lts", prefer_typed=True)).__name__
print(json.dumps(info))
"""


def test_the_engine_extra_gives_a_working_engine_in_a_clean_venv(tmp_path):
    if shutil.which("git") is None:
        _skip_or_fail("git is not available")
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0")
    try:
        r = subprocess.run(["git", "ls-remote", FL_URL, "HEAD"], capture_output=True, text=True, timeout=60, env=env)
    except subprocess.TimeoutExpired:
        _skip_or_fail("the network is not reachable (git ls-remote timed out)")
    if r.returncode != 0:
        _skip_or_fail("the network or the repository is not reachable (git ls-remote failed)")
    # a copy of just what the package needs, so the run writes nothing into the tree under test
    src = tmp_path / "src"
    src.mkdir()
    shutil.copytree(os.path.join(REPO, "dsd_engine"), src / "dsd_engine", ignore=shutil.ignore_patterns("__pycache__"))
    for name in ("pyproject.toml", "README.md", "LICENSE"):
        shutil.copy(os.path.join(REPO, name), src / name)
    env_dir = tmp_path / "venv"
    venv.EnvBuilder(with_pip=True, symlinks=True).create(str(env_dir))
    py = str(env_dir / "bin" / "python")
    p = subprocess.run([py, "-m", "pip", "install", "--quiet", "--disable-pip-version-check", f"{src}[engine]"],
                       capture_output=True, text=True, timeout=900, env=env)
    assert p.returncode == 0, f"pip install of the extra failed:\n{p.stdout[-1500:]}\n{p.stderr[-1500:]}"
    out = subprocess.run([py, "-I", "-c", _PROBE], capture_output=True, text=True, timeout=120, cwd=str(tmp_path))
    assert out.returncode == 0, out.stderr
    info = json.loads(out.stdout.strip().splitlines()[-1])
    problems = judge(info)
    assert problems == [], f"the engine extra does not give a working engine: {problems}; probe: {info}"
