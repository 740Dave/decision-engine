"""The ONE reader of the DSD-answer corpus.

The answers corpus is a DIRECTORY. The writers (:class:`~dsd_engine.writer.PlainLtsDecisionWriter` and :class:`~dsd_engine.writer.TypedLtsDecisionWriter`) write each DSD's
nodes to its OWN file ``<corpus dir>/<dsd_id>.lts`` and never write the configured single file ``dsd-answers.lts``; that file is read
only, in case an older answer lives there, and ``00-*.lts`` files are conventions, not answers. This reader is used by
``DsdEngine.read`` and the ``answers`` command, so both see the same nodes.

* ``path`` is the configured answers file (the legacy single file) OR the corpus directory itself.
* With a ``dsd_id``: that DSD's shard first, the legacy file second (nodes of the DSD found in either are returned, shard first).
* Without one: every ``*.lts`` in the directory (``00-*`` skipped), the legacy file included.
* ``files_read`` names every file that was opened. A path that does not exist, a directory that cannot be listed or a file that cannot
  be read RAISES :class:`AnswersReadError`; it is never answered with an empty list (an unreadable corpus must not read as "no answers").
  A missing shard is NOT an error (that DSD simply has no nodes there).

Headless, stdlib only.
"""
from __future__ import annotations

import os
import re
from typing import Any, Dict, List, Optional, Tuple

from .roots import DECISION, ROOT, node_kind, root_node_id

_PROP_RE = re.compile(r"^- ([a-z][a-z0-9_-]*):\s?(.*)$")
_SHARD_STEM_RE = re.compile(r"\A[A-Za-z0-9][A-Za-z0-9._-]{0,127}\Z")
LEGACY_NAME = "dsd-answers.lts"


class AnswersReadError(Exception):
    """The answers corpus (or a file of it) could not be read; the message names the path and the reason."""


def _corpus_dir_and_legacy(path: str) -> Tuple[str, Optional[str]]:
    p = os.path.abspath(os.path.expanduser(str(path)))
    if os.path.isdir(p):
        legacy = os.path.join(p, LEGACY_NAME)
        return p, legacy
    return os.path.dirname(p) or ".", p                 # a file: the configured legacy file; its directory is the corpus


def parse_nodes(text: str) -> List[Dict[str, Any]]:
    """Per-decision answer nodes of one file's text, each ``{node_id, props}``. Which nodes are decision nodes is decided
    by :func:`dsd_engine.roots.node_kind`, the same definition the writers and :func:`read_roots` use (so hyphenated
    slugs, e.g. ``DEC-DSD-A-B-D1``, are read)."""
    from .lts_text import parse_blocks

    return [{"node_id": b["node_id"], "props": b["props"]} for b in parse_blocks(text)
            if node_kind(b["node_id"], b["props"]) == DECISION]


_DECISION_SUFFIX_RE = re.compile(r"D[0-9]+\Z")


def _is_decision_of(node_id: str, root_id: str) -> bool:
    """True when ``node_id`` is ``<root_id>-D<number>`` EXACTLY. A prefix test alone would hand the decision nodes of
    ``dsd-a-b`` (``DEC-DSD-A-B-D1``) to ``dsd-a`` (root ``DEC-DSD-A``)."""
    return node_id.startswith(root_id + "-") and bool(_DECISION_SUFFIX_RE.match(node_id[len(root_id) + 1:]))


def _read_file(path: str) -> str:
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            return fh.read()
    except OSError as exc:
        raise AnswersReadError(f"cannot read the answers file {path}: {exc.__class__.__name__}: {exc}") from None


def read_answers(path: str, dsd_id: Optional[str] = None) -> Dict[str, Any]:
    """``{"nodes": [{node_id, props}], "files_read": [path, ...]}`` (see the module docstring). Raises :class:`AnswersReadError`."""
    if not path:
        raise AnswersReadError("no answers corpus path given")
    corpus_dir, legacy = _corpus_dir_and_legacy(path)
    if not os.path.isdir(corpus_dir):
        raise AnswersReadError(f"the answers corpus {path} does not exist (no directory {corpus_dir})")
    files: List[str] = []
    nodes: List[Dict[str, Any]] = []
    if dsd_id is not None:
        if not _SHARD_STEM_RE.match(str(dsd_id)) or ".." in str(dsd_id):
            raise AnswersReadError(f"{dsd_id!r} is not a usable DSD id")

        root_id = root_node_id(str(dsd_id))
        candidates = [os.path.join(corpus_dir, str(dsd_id) + ".lts")]
        if legacy and os.path.abspath(legacy) != os.path.abspath(candidates[0]):
            candidates.append(legacy)
        for c in candidates:
            if not os.path.exists(c):
                continue
            if os.path.isdir(c):
                raise AnswersReadError(f"{c} is a directory, not an answers file")
            text = _read_file(c)
            files.append(c)
            nodes += [n for n in parse_nodes(text) if _is_decision_of(n["node_id"], root_id)]
        return {"nodes": nodes, "files_read": files}
    try:
        names = sorted(os.listdir(corpus_dir))
    except OSError as exc:
        raise AnswersReadError(f"cannot list the answers corpus directory {corpus_dir}: {exc}") from None
    for name in names:
        if not name.endswith(".lts") or name.startswith("00-") or name.startswith("."):
            continue
        fp = os.path.join(corpus_dir, name)
        if not os.path.isfile(fp):
            continue
        files.append(fp)
        nodes += parse_nodes(_read_file(fp))
    if os.path.isfile(path) and os.path.abspath(path) not in [os.path.abspath(f) for f in files]:
        raise AnswersReadError(f"the configured answers file {path} is not a readable .lts file of its corpus")
    return {"nodes": nodes, "files_read": files}


def read_roots(path: str) -> Dict[str, Dict[str, str]]:
    """``{dsd-id: root-node props}`` for every answered DSD in the corpus (the root node carries ``dsd-id``,
    ``instance-id``, ``recorded-via`` when present, ...). Keys on node ids (``DEC-DSD-<ID>``), never on the
    root heading prefix. Raises :class:`AnswersReadError` like :func:`read_answers`."""
    from .lts_text import parse_blocks

    corpus_dir, legacy = _corpus_dir_and_legacy(path)
    if not os.path.isdir(corpus_dir):
        raise AnswersReadError(f"the answers corpus {path} does not exist (no directory {corpus_dir})")
    try:
        names = sorted(os.listdir(corpus_dir))
    except OSError as exc:
        raise AnswersReadError(f"cannot list the answers corpus directory {corpus_dir}: {exc}") from None
    out: Dict[str, Dict[str, str]] = {}
    for name in names:
        if not name.endswith(".lts") or name.startswith("00-") or name.startswith("."):
            continue
        fp = os.path.join(corpus_dir, name)
        if not os.path.isfile(fp):
            continue
        for b in parse_blocks(_read_file(fp)):
            if node_kind(b["node_id"], b["props"]) == ROOT:
                out[b["props"].get("dsd-id") or b["node_id"]] = b["props"]
    return out


def read_root(path: str, dsd_id: str) -> Optional[Dict[str, str]]:
    """The root node's props of ONE answered DSD (its shard first, then the legacy file), or None when it has no
    root node there. Raises :class:`AnswersReadError` for an unusable id or an unreadable file."""
    from .lts_text import parse_blocks

    if not _SHARD_STEM_RE.match(str(dsd_id)) or ".." in str(dsd_id):
        raise AnswersReadError(f"{dsd_id!r} is not a usable DSD id")
    corpus_dir, legacy = _corpus_dir_and_legacy(path)
    want = root_node_id(str(dsd_id))
    candidates = [os.path.join(corpus_dir, str(dsd_id) + ".lts")]
    if legacy and os.path.abspath(legacy) != os.path.abspath(candidates[0]):
        candidates.append(legacy)
    for c in candidates:
        if not os.path.isfile(c):
            continue
        for b in parse_blocks(_read_file(c)):
            if b["node_id"] == want and node_kind(b["node_id"], b["props"]) == ROOT:
                return b["props"]
    return None
