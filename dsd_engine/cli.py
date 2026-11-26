"""``dsd-engine`` (or ``python -m dsd_engine``): a small command line over the ``dsd_engine.api`` module.

    validate FILE                    check a DSD markdown file against the context guard (no root needed)
    create   --root R --from-id ID FILE   file a DSD
    list     --root R [--status S]   stored DSDs
    show     --root R DSD_ID         one stored DSD with its decisions and (if answered) its answers
    (every command taking --root also takes --answers-dir D to keep the .lts answer files elsewhere)
    answer   --root R DSD_ID FILE    record an answer from a JSON file: {"D1": {"selected": ["Label"], "comment": "..."}}
    answers  --root R [DSD_ID]       list recorded answers read straight from the plain-text answer files

Every command prints JSON with ``--json`` and short text otherwise. Exit codes: 0 ok, 1 refused (the
reason is printed on stderr), 2 usage error.
"""

from __future__ import annotations

import argparse
import json
import sys
from typing import List, Optional

from .answers_reader import AnswersReadError, read_answers, read_roots
from .api import DsdEngine, DsdRefused
from .model import load_dsd, validate_dsd_file
from .persist import describe_recorded_via


def _emit(obj, as_json: bool, text: str) -> None:
    print(json.dumps(obj, indent=2, sort_keys=True) if as_json else text)


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="dsd-engine", description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)

    def common(p, root=True):
        if root:
            p.add_argument("--root", required=True, help="the engine's store directory")
            p.add_argument("--answers-dir", dest="answers_dir", default=None,
                           help="where the .lts answer files live (default: <root>/answers)")
        p.add_argument("--json", action="store_true", help="print JSON")

    p = sub.add_parser("validate", help="check a DSD markdown file")
    p.add_argument("file")
    common(p, root=False)
    p = sub.add_parser("create", help="file a DSD")
    p.add_argument("file")
    p.add_argument("--from-id", required=True, dest="instance_id", help="the sender's id")
    common(p)
    p = sub.add_parser("list", help="list stored DSDs")
    p.add_argument("--status")
    common(p)
    p = sub.add_parser("show", help="show one stored DSD")
    p.add_argument("dsd_id")
    common(p)
    p = sub.add_parser("answer", help="record an answer from a JSON file")
    p.add_argument("dsd_id")
    p.add_argument("file", help="JSON file: {decision id: {selected: [label], comment: text}}")
    p.add_argument("--by", help="refused: the answer format does not record who answered yet")
    p.add_argument("--answer-fields", dest="answer_fields", action=argparse.BooleanOptionalAction, default=None,
                   help="write (or not) the scalar per-answer properties (option positions, timing) on this answer; default: written")
    p.add_argument("--submit-evidence", dest="submit_evidence", default=None,
                   help="text written on the root node's submit-evidence property; square brackets are removed and line breaks folded to spaces")
    common(p)
    p = sub.add_parser("answers", help="list recorded answers from the .lts files")
    p.add_argument("dsd_id", nargs="?")
    common(p)
    return ap


def main(argv: Optional[List[str]] = None) -> int:
    ap = build_parser()
    try:
        a = ap.parse_args(argv)
    except SystemExit as exc:
        return int(exc.code or 0) if exc.code in (0, None) else 2
    try:
        return _run(a)
    except DsdRefused as exc:
        msg = exc.message[len("REFUSED: "):] if exc.message.startswith("REFUSED: ") else exc.message
        print(f"refused: {msg}", file=sys.stderr)
        return 1
    except (OSError, AnswersReadError, ValueError) as exc:
        print(f"error: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1


def _run(a) -> int:
    if a.cmd == "validate":
        v = validate_dsd_file(a.file)
        prefix = "OK: " if v.ok else ("" if v.message.startswith("REFUSED") else "REFUSED: ")
        _emit({"ok": v.ok, "message": v.message, "n_decisions": v.n_decisions}, a.json, prefix + v.message)
        return 0 if v.ok else 1
    eng = DsdEngine(a.root, answers_dir=a.answers_dir, channel="cli")
    if a.cmd == "create":
        with open(a.file, "r", encoding="utf-8") as fh:
            md = fh.read()
        r = eng.create(a.instance_id, md)
        _emit(r, a.json, f"filed {r['dsd_id']} ({r['n_decisions']} decision(s)) from {r['instance_id']}")
    elif a.cmd == "list":
        rows = eng.list(a.status)
        _emit(rows, a.json, "\n".join(f"{r['dsd_id']}  {r['status']:<22} {r['instance_id']}" for r in rows) or "(none)")
    elif a.cmd == "show":
        r = eng.read(a.dsd_id)
        lines = [f"{r['dsd_id']}  {r['status']}  from {r['instance_id']}"
                 + (f"  recorded via: {describe_recorded_via(r['recorded_via'])}" if r["status"] == "answered" else "")]
        for d in r["decisions"]:
            ans = r["answers"].get(d["id"])
            lines.append(f"  {d['id']}: {d['question']}")
            lines.append("      options: " + " | ".join(d["options"]) + (f"   (recommended: {d['recommended']})" if d["recommended"] else ""))
            if ans:
                lines.append(f"      selected: {', '.join(ans['selected']) or '(none)'}")
                lines.append(f"      comment: {ans['comment'] or '(none)'}")
        _emit(r, a.json, "\n".join(lines))
    elif a.cmd == "answer":
        with open(a.file, "r", encoding="utf-8") as fh:
            try:
                answers = json.load(fh)
            except ValueError as exc:
                raise DsdRefused(f"{a.file} is not valid JSON: {exc}") from None
        r = eng.answer(a.dsd_id, answers, answered_by=a.by, answer_fields=a.answer_fields,
                       submit_evidence=a.submit_evidence)
        _emit(r, a.json, f"answered {r['dsd_id']}: {len(r['minted'])} node(s) -> {r['answer_file']}")
    elif a.cmd == "answers":
        res = read_answers(eng.answers_dir, a.dsd_id)
        roots = read_roots(eng.answers_dir)
        rows = [{"node_id": n["node_id"], "chosen": n["props"].get("chosen", ""), "comment": n["props"].get("comment", ""),
                 "dsd_id": n["props"].get("dsd-id", ""),
                 "recorded_via": roots.get(n["props"].get("dsd-id", ""), {}).get("recorded-via"),
                 "recorded_via_label": describe_recorded_via(roots.get(n["props"].get("dsd-id", ""), {}).get("recorded-via"))}
                for n in res["nodes"]]
        _emit({"answers": rows, "files_read": res["files_read"]}, a.json,
              "\n".join(f"{r['node_id']}: {r['chosen']}" + (f"  // {r['comment']}" if r["comment"] not in ("", "(none)") else "")
                        for r in rows) or "(none)")
    return 0
