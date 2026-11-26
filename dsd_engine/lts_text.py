"""A tiny, dependency-free reader for the plain-text ``.lts`` node grammar the engine writes.

A node is a heading ``## <title> [<NODE-ID>]`` followed by property lines ``- key: value``. This is the
reader the plain writer uses to check its own output before touching the disk, and what lets a person (or a
script) read an answer file with no engine installed. It is deliberately NOT a full ``.lts`` parser: that is
lts-engine's job, and the test-suite cross-checks the two when the engine is importable.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List

HEADING_RE = re.compile(r"^(#{2,6}) (.*) \[([^\[\]]+)\]\s*$")
PROP_RE = re.compile(r"^- ([a-z][a-z0-9_-]*):\s?(.*)$")


def parse_blocks(text: str) -> List[Dict[str, Any]]:
    """Every node block of ``text``: ``{node_id, title, level, props}`` (props keep file order; a repeated key
    keeps its LAST value, as the answers reader does). Front matter and the level-1 root heading are skipped."""
    out: List[Dict[str, Any]] = []
    cur = None
    for line in text.split("\n"):
        m = HEADING_RE.match(line)
        if m:
            cur = {"node_id": m.group(3), "title": m.group(2), "level": len(m.group(1)), "props": {}}
            out.append(cur)
        elif line.startswith("#"):
            cur = None
        elif cur is not None:
            pm = PROP_RE.match(line)
            if pm:
                cur["props"][pm.group(1)] = pm.group(2)
    return out
