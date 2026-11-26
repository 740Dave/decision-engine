"""Many processes answering ONE DSD at the same instant; counts how often a caller is told ``ok`` for an answer
that is NOT the stored one.

As a module: ``run_race(rounds, procs, workdir)``. As a script (to measure an OLDER copy of the package):
    python race_harness.py <PACKAGE_PARENT_DIR> <ROUNDS> <PROCS> <WORKDIR>
The package is imported from <PACKAGE_PARENT_DIR> when given, so the same harness measures any version.
"""
import json
import multiprocessing as mp
import os
import sys

SAMPLE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "sample_dsd.md")
CHOICES = [("Ship now", "Beta"), ("Wait a week", "Alpha")]


def _worker(idx, store, inq, outq, barrier, pkg_parent):
    if pkg_parent:
        sys.path.insert(0, pkg_parent)
    from dsd_engine import DsdEngine, DsdRefused

    eng = DsdEngine(store, channel="cli" if idx % 2 else "library")
    d1, d2 = CHOICES[idx % 2]
    while True:
        dsd_id = inq.get()
        if dsd_id is None:
            return
        barrier.wait()
        try:
            r = eng.answer(dsd_id, {"D1": {"selected": [d1], "comment": f"worker-{idx}"}, "D2": {"selected": [d2]}})
            outq.put({"worker": idx, "outcome": "ok", "recorded_via": r["recorded_via"], "comment": f"worker-{idx}"})
        except DsdRefused as exc:
            outq.put({"worker": idx, "outcome": "refused", "message": str(exc)[:120]})
        except Exception as exc:                                  # noqa: BLE001 - anything else is a finding too
            outq.put({"worker": idx, "outcome": "error", "message": f"{type(exc).__name__}: {exc}"[:200]})


def run_race(rounds, procs, workdir, pkg_parent=None):
    if pkg_parent:
        sys.path.insert(0, pkg_parent)
    from dsd_engine import DsdEngine
    from dsd_engine.answers_reader import read_answers, read_root

    ctx = mp.get_context("spawn")
    store = os.path.join(workdir, "store")
    eng = DsdEngine(store)
    barrier = ctx.Barrier(procs)
    outq = ctx.Queue()
    inqs = [ctx.Queue() for _ in range(procs)]
    ws = [ctx.Process(target=_worker, args=(i, store, inqs[i], outq, barrier, pkg_parent)) for i in range(procs)]
    for w in ws:
        w.start()
    stats = {"rounds": rounds, "procs": procs, "rounds_with_false_ok": 0, "false_ok_callers": 0, "rounds_with_several_ok": 0,
             "rounds_with_no_ok": 0, "errors": 0, "ok_total": 0, "refused_total": 0, "examples": []}
    content = open(SAMPLE, encoding="utf-8").read()
    try:
        for _ in range(rounds):
            dsd_id = eng.create("agent-one", content)["dsd_id"]
            for q in inqs:
                q.put(dsd_id)
            results = [outq.get(timeout=120) for _ in range(procs)]
            nodes = {n["props"].get("decision-ref"): n["props"] for n in read_answers(eng.answers_dir, dsd_id)["nodes"]}
            root = read_root(eng.answers_dir, dsd_id) or {}
            stored_comment, stored_via = nodes.get("D1", {}).get("comment"), root.get("recorded-via")
            oks = [r for r in results if r["outcome"] == "ok"]
            stats["ok_total"] += len(oks)
            stats["refused_total"] += sum(r["outcome"] == "refused" for r in results)
            stats["errors"] += sum(r["outcome"] == "error" for r in results)
            false_oks = [r for r in oks if r["comment"] != stored_comment or r["recorded_via"] != stored_via]
            stats["false_ok_callers"] += len(false_oks)
            stats["rounds_with_false_ok"] += bool(false_oks)
            stats["rounds_with_several_ok"] += len(oks) > 1
            stats["rounds_with_no_ok"] += len(oks) == 0
            if false_oks and len(stats["examples"]) < 2:
                stats["examples"].append({"stored": [stored_comment, stored_via], "told_ok": false_oks[:2]})
    finally:
        for q in inqs:
            q.put(None)
        for w in ws:
            w.join(30)
    return stats


if __name__ == "__main__":
    pkg, rounds, procs, workdir = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
    os.makedirs(workdir, exist_ok=True)
    print(json.dumps(run_race(rounds, procs, workdir, pkg), indent=1))
