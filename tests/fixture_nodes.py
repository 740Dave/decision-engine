"""The synthetic input shared by the writer tests: one fixture DSD answered two ways."""

import hashlib
import os

from dsd_engine import DecisionAnswer, mint_dsd_nodes, parse_dsd
from dsd_engine.persist import _mint_nodes

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE_PATH = os.path.join(HERE, "fixtures", "sample_dsd.md")

# The fixture DSD's id has the REAL shape ("dsd-" and lower-case hex; dsd_engine/inbox.py's _DSD_ID_RX needs 6 to 32 hex digits),
# but it is made at run time from a hash, so no record-id-shaped literal sits in the source. HEX_LOWER / HEX_UPPER are its hex part
# as it appears in a file name or id (lower case) and in a node id or root heading (upper case).
HEX_LOWER = hashlib.sha256(b"dsd-engine test fixture").hexdigest()[:11]
HEX_UPPER = HEX_LOWER.upper()
DSD_ID = "dsd-" + HEX_LOWER


def fixture_answers():
    return {
        "D1": DecisionAnswer(labels=["Ship now"], comment="Agreed.\n\nBut keep the [changelog] short; ¶ mark and a — dash."),
        "D2": DecisionAnswer(labels=["Beta"], comment=""),
    }


_FIELDS = {"sent_epoch": 1767312000.0, "answered_epoch": 1767312600.0}


def fixture_nodes(via="library-ungated"):
    """The fixture DSD's answer nodes, as the engine builds them (``recorded-via`` on the root)."""
    doc = parse_dsd(open(SAMPLE_PATH, encoding="utf-8").read())
    return mint_dsd_nodes(DSD_ID, "agent-one", doc.decisions, fixture_answers(), source_path="sample_dsd.md",
                          decided_on="2026-01-02", answer_fields=_FIELDS, recorded_via=via)


def legacy_fixture_nodes():
    """The same nodes WITHOUT the field: byte-compatibility tests only (the private builder; not an engine path)."""
    doc = parse_dsd(open(SAMPLE_PATH, encoding="utf-8").read())
    return _mint_nodes(DSD_ID, "agent-one", doc.decisions, fixture_answers(), source_path="sample_dsd.md",
                       decided_on="2026-01-02", answer_fields=_FIELDS)
