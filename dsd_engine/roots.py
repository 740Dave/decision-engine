"""ONE definition of what a node of an answer file is: the root of an answered DSD, one of its decision nodes, or neither.

Every writer (plain, typed, single-file) and every reader (``read_root``, ``read_roots``) calls :func:`node_kind`, so
they cannot disagree. Standard library only; imports nothing else from the package.

A node's kind comes from its id and from the properties that say what it is, never from an incidental property:

* ``decision``: it has a ``decision-ref`` or ``part-of`` property, or its id is ``DEC-DSD-<slug>-D<number>``; it counts
  as a decision node only if its id has the decision shape.
* ``root``: its id is ``root_node_id`` of its own ``dsd-id`` property (this is what makes a root whose slug happens to
  end like a decision id, such as ``dsd-x-d1``, a root), or it is not a decision and its id is ``DEC-DSD-<slug>``
  with an UPPER-case slug of letters, digits and hyphens (hyphenated slugs included).
* ``other``: anything else.
"""

from __future__ import annotations

import re
from typing import Mapping

_SLUG_RE = re.compile(r"[^A-Z0-9-]")
ROOT_ID_RE = re.compile(r"DEC-DSD-[A-Z0-9]+(?:-[A-Z0-9]+)*")
DECISION_ID_RE = re.compile(r"DEC-DSD-[A-Z0-9]+(?:-[A-Z0-9]+)*-D[0-9]+")

ROOT, DECISION, OTHER = "root", "decision", "other"


def root_node_id(dsd_id: str) -> str:
    """The stable, distinctive root id for an answered DSD, derived from the persisted ``dsd_id`` (e.g. ``dsd-18f3a``
    -> ``DEC-DSD-18F3A``)."""
    tail = dsd_id[4:] if dsd_id.lower().startswith("dsd-") else dsd_id
    slug = _SLUG_RE.sub("-", tail.upper()).strip("-") or "X"
    return f"DEC-DSD-{slug}"


def node_kind(node_id: str, props: Mapping[str, object]) -> str:
    """``"root"``, ``"decision"`` or ``"other"`` (see the module docstring)."""
    dsd_id = props.get("dsd-id")
    if isinstance(dsd_id, str) and dsd_id and "decision-ref" not in props and "part-of" not in props \
            and node_id == root_node_id(dsd_id):
        return ROOT
    if "decision-ref" in props or "part-of" in props or DECISION_ID_RE.fullmatch(node_id):
        return DECISION if DECISION_ID_RE.fullmatch(node_id) else OTHER
    return ROOT if ROOT_ID_RE.fullmatch(node_id) else OTHER


def is_root(node_id: str, props: Mapping[str, object]) -> bool:
    return node_kind(node_id, props) == ROOT


def looks_like_an_answer_node(props: Mapping[str, object]) -> bool:
    """True when the properties say 'this belongs to an answered DSD' (``answered-count`` or ``dsd-id``). Such a node
    whose kind is ``other`` is a root or decision node with an unrecognised id, and the writers refuse it."""
    return "answered-count" in props or "dsd-id" in props
