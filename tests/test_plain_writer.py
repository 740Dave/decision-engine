"""The no-engine writer: plain text, all-or-nothing, idempotent, parameterised header."""

import os

import pytest

from dsd_engine import DsdNode, PlainLtsDecisionWriter
from dsd_engine.persist import DsdMintRefused
from dsd_engine.settings import DsdSettings
from fixture_nodes import DSD_ID, HEX_LOWER, HEX_UPPER, fixture_nodes


def _mint(tmp_path, nodes=None, settings=None):
    w = PlainLtsDecisionWriter(str(tmp_path / "answers" / "dsd-answers.lts"), settings=settings)
    shard = w.mint(nodes if nodes is not None else fixture_nodes())
    return w, shard


def _text(path):
    return open(path, encoding="utf-8").read()


def test_default_header_is_neutral_and_complete(tmp_path):
    _, shard = _mint(tmp_path)
    head = _text(shard).split("\n## ", 1)[0]
    assert head.startswith("---\n") and f'id: "SPEC:DSD-ANSWERS-DSD-{HEX_UPPER}"' in head
    assert "domain: DSD" in head and 'title: "DSD Engine' in head
    assert head.rstrip().endswith(f"[SPEC:DSD-ANSWERS-DSD-{HEX_UPPER}]")


def test_root_prefix_is_a_parameter(tmp_path):
    s = DsdSettings(root_prefix="SPEC:ACME-ANSWERS-", domain="ACME", product="Acme DSD", scope="Acme answers.")
    _, shard = _mint(tmp_path, settings=s)
    head = _text(shard).split("\n## ", 1)[0]
    assert f'id: "SPEC:ACME-ANSWERS-DSD-{HEX_UPPER}"' in head and f"[SPEC:ACME-ANSWERS-DSD-{HEX_UPPER}]" in head
    assert 'scope: "Acme answers."' in head and "domain: ACME" in head


def test_the_body_does_not_depend_on_the_settings(tmp_path):
    _, a = _mint(tmp_path / "a")
    _, b = _mint(tmp_path / "b", settings=DsdSettings(root_prefix="SPEC:Z-", domain="Z", product="Z", scope="z"))
    assert _text(a).split("\n## ", 1)[1] == _text(b).split("\n## ", 1)[1]


@pytest.mark.parametrize("bad", ["SPEC:NOHYPHEN", "spec:lower-", "SPEC:-", "SPEC:A B-", ""])
def test_bad_root_prefix_is_refused(bad):
    from dsd_engine import DsdSettingsError
    with pytest.raises(DsdSettingsError):
        DsdSettings(root_prefix=bad)


def test_plain_writer_is_idempotent(tmp_path):
    w, shard = _mint(tmp_path)
    first = open(shard, "rb").read()
    w.mint(fixture_nodes())
    assert open(shard, "rb").read() == first
    assert "already present" in w.last_detail


def test_plain_writer_appends_new_nodes_to_an_existing_shard(tmp_path):
    w, shard = _mint(tmp_path)
    before = _text(shard)
    extra = DsdNode(f"DEC-DSD-{HEX_UPPER}-D3", "DSD answer D3", {"dsd-id": DSD_ID, "chosen": "X"})
    w.mint([extra])
    text = _text(shard)
    assert text.startswith(before.rstrip("\n"))
    assert f"[DEC-DSD-{HEX_UPPER}-D3]" in text and text.count("## DSD answers for agent-one") == 1


def test_a_refused_mint_writes_nothing_and_leaves_the_shard_identical(tmp_path):
    w, shard = _mint(tmp_path)
    before = open(shard, "rb").read()
    bad = DsdNode(f"DEC-DSD-{HEX_UPPER}-D7", "line one\nline two", {"dsd-id": DSD_ID})  # a title cannot span lines
    with pytest.raises(DsdMintRefused):
        w.mint([bad])
    assert open(shard, "rb").read() == before


def test_a_refused_first_mint_creates_no_file(tmp_path):
    w = PlainLtsDecisionWriter(str(tmp_path / "answers" / "dsd-answers.lts"))
    bad = DsdNode("DEC-DSD-ZZ-D1", "a\nb", {"dsd-id": "dsd-zz"})
    with pytest.raises(DsdMintRefused):
        w.mint([bad])
    assert not os.path.exists(os.path.join(str(tmp_path), "answers", "dsd-zz.lts"))


def test_the_property_loss_check_can_fail(tmp_path, monkeypatch):
    """Control for the writer's own gate: a renderer that DROPS a property must be refused, not written."""
    real = DsdNode.to_lts

    def lossy(self, level=2):
        text = real(self, level)
        return "\n".join(ln for ln in text.split("\n") if not ln.startswith("- comment:"))

    monkeypatch.setattr(DsdNode, "to_lts", lossy)
    w = PlainLtsDecisionWriter(str(tmp_path / "answers" / "dsd-answers.lts"))
    with pytest.raises(DsdMintRefused) as ei:
        w.mint(fixture_nodes())
    assert "property loss" in str(ei.value)


def test_a_crash_during_the_replace_leaves_the_old_shard(tmp_path, monkeypatch):
    w, shard = _mint(tmp_path)
    before = open(shard, "rb").read()

    def boom(*a, **k):
        raise OSError("disk went away")

    monkeypatch.setattr(os, "replace", boom)
    extra = DsdNode(f"DEC-DSD-{HEX_UPPER}-D3", "DSD answer D3", {"dsd-id": DSD_ID, "chosen": "X"})
    with pytest.raises(OSError):
        w.mint([extra])
    assert open(shard, "rb").read() == before
    assert [n for n in os.listdir(os.path.dirname(shard)) if n.endswith(".tmp")] == []


@pytest.mark.parametrize("bad_id", ["../x", "dsd-answers", "00-conv", "a/b"])
def test_shard_names_are_guarded(tmp_path, bad_id):
    w = PlainLtsDecisionWriter(str(tmp_path / "answers" / "dsd-answers.lts"))
    with pytest.raises(ValueError):
        w.shard_path(bad_id)


def test_the_reader_accepts_any_root_prefix(tmp_path):
    """Shards written under different root prefixes are read side by side by the one reader."""
    from dsd_engine.answers_reader import read_answers

    for i, prefix in enumerate(("SPEC:DSD-ANSWERS-", "SPEC:ACME-ANSWERS-", "SPEC:OLD-STYLE-X-")):
        nodes = fixture_nodes()
        hex_i = HEX_LOWER[:-1] + str(i)                      # a different real-shape id per shard (the last hex digit is 0, 1, 2)
        did = "dsd-" + hex_i
        for n in nodes:
            n.node_id = n.node_id.replace(HEX_UPPER, hex_i.upper())
            n.properties["dsd-id"] = did
            if "part-of" in n.properties:
                n.properties["part-of"] = n.properties["part-of"].replace(HEX_UPPER, hex_i.upper())
        w = PlainLtsDecisionWriter(str(tmp_path / "answers" / "dsd-answers.lts"), settings=DsdSettings(root_prefix=prefix))
        w.mint(nodes)
    got = read_answers(str(tmp_path / "answers"))
    assert len(got["nodes"]) == 6 and len(got["files_read"]) == 3
    assert {n["props"]["chosen"] for n in got["nodes"]} == {"Ship now", "Beta"}
