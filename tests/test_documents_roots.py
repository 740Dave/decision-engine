"""Documents attached to a DSD: roots are an explicit argument (the engine ships no default root)."""

import os

from dsd_engine import DsdEngine
from dsd_engine import documents as D
from dsd_documents_support import SAMPLE_DOCS, sha


def _tree(tmp_path):
    root = tmp_path / "docs"
    out = tmp_path / "elsewhere"
    root.mkdir()
    out.mkdir()
    ok = root / "notes.md"
    ok.write_text("hello")
    stray = out / "other.md"
    stray.write_text("nope")
    return root, ok, stray


def test_classify_allows_inside_a_root_and_refuses_outside(tmp_path):
    root, ok, stray = _tree(tmp_path)
    assert D.classify(str(ok), [str(root)])["ok"]
    assert D.classify(str(stray), [str(root)])["code"] == D.REFUSAL_OUTSIDE_ROOTS


def test_with_no_roots_every_document_is_refused(tmp_path):
    root, ok, _ = _tree(tmp_path)
    assert D.classify(str(ok), None)["code"] == D.REFUSAL_OUTSIDE_ROOTS
    assert D.classify(str(ok), [])["code"] == D.REFUSAL_OUTSIDE_ROOTS


def test_executable_and_bad_extension_are_refused(tmp_path):
    root, ok, _ = _tree(tmp_path)
    ex = root / "run.md"
    ex.write_text("x")
    ex.chmod(0o755)
    assert D.classify(str(ex), [str(root)])["code"] == D.REFUSAL_EXECUTABLE
    py = root / "s.py"
    py.write_text("x")
    assert D.classify(str(py), [str(root)])["code"] == D.REFUSAL_EXTENSION


def test_engine_records_document_hashes_at_send_when_roots_are_given(tmp_path):
    root, ok, stray = _tree(tmp_path)
    md = SAMPLE_DOCS.format(top=str(ok), d1a=str(ok), d1b=str(stray))
    eng = DsdEngine(str(tmp_path / "store"), doc_roots=[str(root)])
    r = eng.create("agent-one", md)
    by = {(e["scope"], e["index"]): e for e in r["documents"]}
    assert by[("top", 0)]["sha256"] == sha(str(ok))
    assert by[("D1", 1)]["status"] == D.REFUSAL_OUTSIDE_ROOTS and by[("D1", 1)]["sha256"] == ""
    assert any("outside-allowed-roots" in w for w in r["document_warnings"])      # loud, but the DSD still filed
    eng.answer(r["dsd_id"], {"D1": {"selected": ["Yes"]}, "D2": {"selected": ["Now"]}})
    shard = open(os.path.join(str(tmp_path / "store"), "answers", r["dsd_id"] + ".lts"), encoding="utf-8").read()
    assert f"sha256:{sha(str(ok))}" in shard                                       # documents-at-send reaches the answer file
