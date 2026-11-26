"""30 rounds x 6 processes answering one DSD at the same instant. A caller told ``ok`` must be the caller whose answer
is stored: exactly one ok per round, the rest refused, and no false ok in any round."""
import os

from race_harness import run_race


def test_six_processes_thirty_rounds_exactly_one_ok_and_no_false_ok(tmp_path):
    s = run_race(rounds=30, procs=6, workdir=str(tmp_path))
    assert s["errors"] == 0, s
    assert s["false_ok_callers"] == 0 and s["rounds_with_false_ok"] == 0, s          # 0 of 30
    assert s["rounds_with_several_ok"] == 0 and s["rounds_with_no_ok"] == 0, s
    assert s["ok_total"] == 30 and s["refused_total"] == 150, s
    assert os.path.isdir(os.path.join(str(tmp_path), "store", "answers"))             # control: answers really were written
