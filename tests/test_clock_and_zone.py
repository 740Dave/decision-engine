"""The clock and the zone of `decided-in-session` are injectable; the default is UTC."""

import datetime as dt
import os
import subprocess
import sys

import pytest

from dsd_engine import DsdEngine
from dsd_engine.api import decided_date

EPOCH = 1767355200.0           # 2026-01-02T12:00:00Z
SAMPLE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "sample_dsd.md")
ANS = {"D1": {"selected": ["Ship now"]}, "D2": {"selected": ["Beta"]}}


def _decided(tmp_path, **kw):
    eng = DsdEngine(str(tmp_path), clock=lambda: EPOCH, **kw)
    d = eng.create("agent-one", open(SAMPLE, encoding="utf-8").read())["dsd_id"]
    eng.answer(d, ANS)
    text = open(os.path.join(str(tmp_path), "answers", d + ".lts"), encoding="utf-8").read()
    vals = {ln.split(": ", 1)[1] for ln in text.split("\n") if ln.startswith("- decided-in-session: ")}
    assert len(vals) == 1
    return vals.pop()


def test_default_zone_is_utc(tmp_path):
    assert _decided(tmp_path) == "2026-01-02"


def test_zone_changes_the_date_across_midnight(tmp_path):
    assert _decided(tmp_path / "e", tz="Pacific/Kiritimati") == "2026-01-03"      # UTC+14: already the next day
    assert _decided(tmp_path / "w", tz="Pacific/Pago_Pago") == "2026-01-02"       # UTC-11
    assert _decided(tmp_path / "t", tz=dt.timezone(dt.timedelta(hours=-13))) == "2026-01-01"   # a tzinfo works too


def test_bad_zone_is_refused_up_front(tmp_path):
    with pytest.raises(ValueError):
        DsdEngine(str(tmp_path), tz="Not/AZone")
    with pytest.raises(ValueError):
        DsdEngine(str(tmp_path), tz=5)


def test_the_clock_is_what_stamps_the_answer(tmp_path):
    eng = DsdEngine(str(tmp_path), clock=lambda: EPOCH)
    d = eng.create("agent-one", open(SAMPLE, encoding="utf-8").read())["dsd_id"]
    eng.answer(d, ANS)
    assert eng.read(d)["answered_epoch"] == EPOCH


def _local_date_in(zone):
    code = ("import sys; sys.path.insert(0, %r); from dsd_engine.api import decided_date; "
            "import datetime as d; print(decided_date(%r, 'local'), d.date.fromtimestamp(%r).isoformat())"
            % (os.path.dirname(os.path.dirname(os.path.abspath(__file__))), EPOCH, EPOCH))
    p = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=dict(os.environ, TZ=zone))
    assert p.returncode == 0, p.stderr
    return p.stdout.split()


def test_local_means_the_machine_zone_exactly_as_the_standard_library_stamps_it():
    east, west = _local_date_in("Pacific/Kiritimati"), _local_date_in("Pacific/Pago_Pago")
    assert east[0] == east[1] == "2026-01-03" and west[0] == west[1] == "2026-01-02"
    assert east[0] != west[0]                                                      # control: the zone really moved the date


def test_utc_helper_matches_a_known_instant():
    assert decided_date(EPOCH, dt.timezone.utc) == "2026-01-02"
    assert decided_date(0, dt.timezone.utc) == "1970-01-01"
