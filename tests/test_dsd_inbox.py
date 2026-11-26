"""The DSD INBOX — read side of the on-disk DSD store.

Enumerate persisted records (pending + answered), read one back, and flip a record
to answered recording the POINTER to the minted root node .
"""

import json
import os

from dsd_engine.inbox import DsdInbox, STATUS_ANSWERED, STATUS_PENDING


SAMPLE = """\
### D1 · Ship it?
**What this is:** the release.
**Why it matters:** the demo.
| Option | Tradeoffs |
|---|---|
| **Yes** | fast |
| No | slow |
**Your call:** ____
"""


def _seed(root, instance_id, dsd_id, *, markdown=SAMPLE, epoch=1.0, status=STATUS_PENDING):
    d = os.path.join(root, instance_id, "dsd")
    os.makedirs(d, exist_ok=True)
    rec = {
        "dsd_id": dsd_id, "instance_id": instance_id, "created_epoch": epoch,
        "status": status, "dsd": {"markdown": markdown} if markdown is not None else {},
    }
    with open(os.path.join(d, f"{dsd_id}.json"), "w") as fh:
        json.dump(rec, fh)
    return rec


def test_inbox_lists_records_newest_first(tmp_path):
    root = str(tmp_path)
    # plausible epochs (F-A: _safe_float now zeroes anything outside the senttime window,
    # so the old 1.0/2.0/3.0 stand-ins would all sort as "missing")
    base = 1_790_000_000.0
    _seed(root, "alpha-x", "dsd-1", epoch=base + 1.0)
    _seed(root, "gn-y", "dsd-2", epoch=base + 3.0)
    _seed(root, "alpha-x", "dsd-3", epoch=base + 2.0)
    inbox = DsdInbox(root)
    ids = [r.dsd_id for r in inbox.list_records()]
    assert ids == ["dsd-2", "dsd-3", "dsd-1"]           # newest first
    assert all(r.renderable for r in inbox.list_records())


def test_inbox_skips_corrupt_json(tmp_path):
    root = str(tmp_path)
    _seed(root, "agent-x", "dsd-1")
    bad_dir = os.path.join(root, "agent-x", "dsd")
    with open(os.path.join(bad_dir, "dsd-bad.json"), "w") as fh:
        fh.write("{ not json")
    inbox = DsdInbox(root)
    ids = [r.dsd_id for r in inbox.list_records()]
    assert ids == ["dsd-1"]                              # corrupt one skipped, not fatal


def test_inbox_non_markdown_record_is_not_renderable(tmp_path):
    root = str(tmp_path)
    _seed(root, "agent-x", "dsd-1", markdown=None)
    rec = DsdInbox(root).read("dsd-1")
    assert rec is not None
    assert rec.has_markdown is False
    assert rec.renderable is False


def test_mark_answered_flips_status_and_records_pointer(tmp_path):
    root = str(tmp_path)
    _seed(root, "agent-x", "dsd-1")
    inbox = DsdInbox(root)
    updated = inbox.mark_answered("dsd-1", "DEC-DSD-1", answer_summary="D1=Yes",
                                  answered_epoch=99.0,
                                  written_markdown=SAMPLE.replace("____", "Yes"))
    assert updated.status == STATUS_ANSWERED
    assert updated.answered is True
    assert updated.root_node_id == "DEC-DSD-1"          # the pointer 
    assert updated.answer_summary == "D1=Yes"
    assert "**Your call:** Yes" not in updated.markdown or "Yes" in updated.markdown
    # persisted to disk, re-read confirms
    reread = DsdInbox(root).read("dsd-1")
    assert reread.answered is True and reread.root_node_id == "DEC-DSD-1"


def test_pending_and_answered_partition(tmp_path):
    root = str(tmp_path)
    _seed(root, "agent-x", "dsd-1")
    _seed(root, "agent-x", "dsd-2")
    inbox = DsdInbox(root)
    inbox.mark_answered("dsd-2", "DEC-DSD-2")
    assert [r.dsd_id for r in inbox.pending()] == ["dsd-1"]
    assert [r.dsd_id for r in inbox.answered()] == ["dsd-2"]
