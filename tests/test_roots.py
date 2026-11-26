"""One definition of a root, shared by every writer and by the readers."""

import pytest

from dsd_engine import DsdNode, LtsFileDecisionWriter, PlainLtsDecisionWriter
from dsd_engine.answers_reader import read_root, read_roots
from dsd_engine.persist import DsdMintRefused, check_recorded_via, is_root_node
from dsd_engine.roots import DECISION, OTHER, ROOT, node_kind, root_node_id

VIA = "cli-ungated"


def _n(node_id, **props):
    return DsdNode(node_id, "title", dict(props))


# (id, props, kind): the table every consumer agrees on
CASES = [
    ("DEC-DSD-ABC", {"dsd-id": "dsd-abc", "answered-count": "1"}, ROOT),
    ("DEC-DSD-ABC", {"dsd-id": "dsd-abc"}, ROOT),                                  # no answered-count
    ("DEC-DSD-ABC", {}, ROOT),                                                     # nothing but the id
    ("DEC-DSD-A-B", {"dsd-id": "dsd-a-b"}, ROOT),                                  # hyphenated slug
    ("DEC-DSD-A-B", {}, ROOT),
    ("DEC-DSD-X-D1", {"dsd-id": "dsd-x-d1"}, ROOT),                                # a root whose slug ends like a decision id
    ("DEC-DSD-ABC-D1", {"dsd-id": "dsd-abc", "decision-ref": "D1", "part-of": "[DEC-DSD-ABC]"}, DECISION),
    ("DEC-DSD-A-B-D2", {"dsd-id": "dsd-a-b"}, DECISION),
    ("FOO-BAR", {"dsd-id": "dsd-abc", "answered-count": "1"}, OTHER),             # the reviewer's cases
    ("FOO-BAR", {"answered-count": "1"}, OTHER),
    ("dec-dsd-abc", {"dsd-id": "dsd-abc", "answered-count": "1"}, OTHER),
    ("dec-dsd-abc", {}, OTHER),
    ("dsd-a-b", {"dsd-id": "dsd-a-b", "answered-count": "1"}, OTHER),
    ("DEC-DSD-ABC-D1", {"decision-ref": "D1"}, DECISION),
    ("FOO-D1", {"decision-ref": "D1", "dsd-id": "dsd-abc"}, OTHER),                # a decision with an unrecognised id
    ("SOMETHING-ELSE", {}, OTHER),
]


@pytest.mark.parametrize("node_id,props,kind", CASES)
def test_node_kind_table(node_id, props, kind):
    assert node_kind(node_id, props) == kind and is_root_node(_n(node_id, **props)) == (kind == ROOT)


def test_root_node_id_is_defined_once():
    import dsd_engine.persist as P
    import dsd_engine.roots as R
    assert P.root_node_id is R.root_node_id and root_node_id("dsd-a-b") == "DEC-DSD-A-B"


def _writers(tmp):
    return [PlainLtsDecisionWriter(str(tmp / "p" / "dsd-answers.lts")), LtsFileDecisionWriter(str(tmp / "l" / "dsd-answers.lts"))]


@pytest.mark.parametrize("node_id,props,kind", [c for c in CASES if c[2] == OTHER and ("dsd-id" in c[1] or "answered-count" in c[1])])
def test_a_node_that_looks_like_an_answer_but_has_an_unrecognised_id_is_refused_by_every_writer(tmp_path, node_id, props, kind):
    for variant in (dict(props), dict(props, **{"recorded-via": VIA})):                # with and without the field
        node = _n(node_id, **variant)
        with pytest.raises(DsdMintRefused):
            check_recorded_via([node])
        for w in _writers(tmp_path):
            with pytest.raises(DsdMintRefused):
                w.mint([node])


def test_the_typed_writer_refuses_them_too(tmp_path):
    from conftest import factlattice_or_loud_skip
    factlattice_or_loud_skip()
    from dsd_engine import TypedLtsDecisionWriter
    w = TypedLtsDecisionWriter(str(tmp_path / "t" / "dsd-answers.lts"))
    for node_id in ("FOO-BAR", "dec-dsd-abc", "dsd-a-b"):
        with pytest.raises(DsdMintRefused):
            w.mint([_n(node_id, **{"dsd-id": "dsd-abc", "answered-count": "1"})])
    with pytest.raises(DsdMintRefused):
        w.mint([_n("DEC-DSD-A-B", **{"dsd-id": "dsd-a-b"})])                          # a recognised root without the field


@pytest.mark.parametrize("node_id,props", [(c[0], c[1]) for c in CASES if c[2] == ROOT])
def test_a_recognised_root_without_the_field_is_refused_and_with_it_is_written_and_read_back(tmp_path, node_id, props):
    dsd = props.get("dsd-id") or "dsd-" + node_id[len("DEC-DSD-"):].lower()
    without = _n(node_id, **dict(props, **{"dsd-id": dsd}))
    for w in _writers(tmp_path):
        with pytest.raises(DsdMintRefused):
            w.mint([without])
    w = PlainLtsDecisionWriter(str(tmp_path / "ok" / "dsd-answers.lts"))
    w.mint([_n(node_id, **dict(props, **{"dsd-id": dsd, "recorded-via": VIA}))])
    corpus = str(tmp_path / "ok")
    assert read_root(corpus, dsd)["recorded-via"] == VIA                              # the reader finds it ...
    assert read_roots(corpus)[dsd]["recorded-via"] == VIA                             # ... and read_roots agrees with read_root


def test_read_roots_and_read_root_agree_on_hyphenated_slugs_and_roots_without_answered_count(tmp_path):
    w = PlainLtsDecisionWriter(str(tmp_path / "dsd-answers.lts"))
    for dsd in ("dsd-a-b", "dsd-1a2b", "dsd-x-d1"):
        w.mint([_n(root_node_id(dsd), **{"dsd-id": dsd, "recorded-via": VIA}),
                _n(root_node_id(dsd) + "-D1", **{"dsd-id": dsd, "decision-ref": "D1", "part-of": f"[{root_node_id(dsd)}]", "chosen": "x"})])
    roots = read_roots(str(tmp_path))
    assert sorted(roots) == ["dsd-1a2b", "dsd-a-b", "dsd-x-d1"]                        # decision nodes are not roots
    for dsd in roots:
        assert read_root(str(tmp_path), dsd) == roots[dsd]


def test_a_decision_node_is_never_returned_as_a_root(tmp_path):
    w = PlainLtsDecisionWriter(str(tmp_path / "dsd-answers.lts"))
    w.mint([_n("DEC-DSD-ABC", **{"dsd-id": "dsd-abc", "recorded-via": VIA}),
            _n("DEC-DSD-ABC-D1", **{"dsd-id": "dsd-abc", "decision-ref": "D1", "part-of": "[DEC-DSD-ABC]"})])
    assert list(read_roots(str(tmp_path))) == ["dsd-abc"]


# -- the decision side: one definition, hyphenated slugs read end to end ----------------------------------------------

import json  # noqa: E402
import os  # noqa: E402

from dsd_engine import DsdEngine  # noqa: E402
from dsd_engine.answers_reader import parse_nodes, read_answers  # noqa: E402
from test_round2 import SAMPLE  # noqa: E402


def _rename_record(engine, old_id, new_id):
    """Give a filed DSD a hyphenated id, as a record on disk (the engine mints hex ids; the readers must cope with any)."""
    rec = engine._inbox.read_direct(old_id)
    data = json.load(open(rec.path, encoding="utf-8"))
    data["dsd_id"] = new_id
    new_path = os.path.join(os.path.dirname(rec.path), new_id + ".json")
    json.dump(data, open(new_path, "w", encoding="utf-8"))
    os.unlink(rec.path)


def test_a_hyphenated_slug_dsd_is_answered_and_read_back_end_to_end_and_not_mixed_with_its_prefix_sibling(tmp_path):
    e = DsdEngine(str(tmp_path))
    for new in ("dsd-a", "dsd-a-b"):
        _rename_record(e, e.create("agent-one", SAMPLE)["dsd_id"], new)
    e.answer("dsd-a-b", {"D1": {"selected": ["Ship now"], "comment": "for a-b"}, "D2": {"selected": ["Beta"]}})
    e.answer("dsd-a", {"D1": {"selected": ["Wait a week"], "comment": "for a"}, "D2": {"selected": ["Alpha"]}})
    assert os.path.isfile(str(tmp_path / "answers" / "dsd-a-b.lts")) and os.path.isfile(str(tmp_path / "answers" / "dsd-a.lts"))
    ab, a = e.read("dsd-a-b"), e.read("dsd-a")
    assert ab["answers"]["D1"] == {"selected": ["Ship now"], "comment": "for a-b", "comment_stored": "for a-b"}
    assert ab["answers"]["D2"]["selected"] == ["Beta"] and sorted(ab["answers"]) == ["D1", "D2"]
    assert a["answers"]["D1"]["comment"] == "for a" and a["answers"]["D2"]["selected"] == ["Alpha"] and sorted(a["answers"]) == ["D1", "D2"]
    assert ab["recorded_via"] == a["recorded_via"] == "library-ungated"
    nodes_ab = read_answers(str(tmp_path / "answers"), "dsd-a-b")["nodes"]
    nodes_a = read_answers(str(tmp_path / "answers"), "dsd-a")["nodes"]
    assert [n["node_id"] for n in nodes_ab] == ["DEC-DSD-A-B-D1", "DEC-DSD-A-B-D2"]
    assert [n["node_id"] for n in nodes_a] == ["DEC-DSD-A-D1", "DEC-DSD-A-D2"]          # no cross-attribution by prefix
    assert len(read_answers(str(tmp_path / "answers"))["nodes"]) == 4                    # and the whole corpus read sees all four


def test_parse_nodes_uses_the_shared_definition():
    text = ("## t [DEC-DSD-A-B]\n\n- dsd-id: dsd-a-b\n\n## d [DEC-DSD-A-B-D1]\n\n- chosen: x\n\n"
            "## d [FOO-D1]\n\n- chosen: no\n\n## d [dec-dsd-a-D1]\n\n- chosen: no\n\n## d [DEC-DSD-X-D12]\n\n- chosen: y\n")
    assert [n["node_id"] for n in parse_nodes(text)] == ["DEC-DSD-A-B-D1", "DEC-DSD-X-D12"]    # roots and unrecognised ids are not decisions
