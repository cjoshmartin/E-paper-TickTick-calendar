"""B2: the daily battery history (cal/battlog.py, D-57)."""

import json
import os

import pytest

from cal import battlog as B
from cal import config, log
from cal.power import pct_from_mv


@pytest.fixture
def files(tmp_path, monkeypatch):
    monkeypatch.setattr(log, "echo", False)
    monkeypatch.setattr(log, "path", str(tmp_path / "log.txt"))
    return str(tmp_path / "battery.csv"), str(tmp_path / "battery_day.json")


def bat(mv, usb=False):
    return {"mv": mv, "pct": 100 if usb else pct_from_mv(mv), "usb": usb}


def test_a_day_on_battery():
    d = B.new_day("2026-12-20")
    for mv, shown in ((3912, 65), (3905, 65), (3899, 65), (3890, 60)):
        B.update(d, bat(mv), shown)
    assert (d["wakes"], d["mv_min"], d["mv_max"], d["mv_last"]) == (4, 3890, 3912, 3890)
    assert d["pct"] == pct_from_mv(3890) and d["shown"] == 60
    assert d["usb"] == 0 and d["charge"] == "" and d["mv_pre"] is None and d["mv_post"] is None
    assert B.line(d) == "2026-12-20,4,3890,3912,3890,%d,60,0,,," % pct_from_mv(3890)


def test_usb_readings_never_count_as_the_cell():
    d = B.new_day("2026-12-20")
    B.update(d, bat(3700), 15)
    B.update(d, bat(4330, usb=True), None)  # VBUS, not the cell
    B.update(d, bat(4330, usb=True), None)
    assert (d["mv_min"], d["mv_max"], d["mv_last"], d["usb"], d["charge"]) == (3700, 3700, 3700, 1, "usb")
    assert d["mv_pre"] == 3700 and d["mv_post"] is None  # unplugged after the day's last wake
    B.update(d, bat(4180), 100)  # unplugged: the first reading after the charge
    assert d["mv_post"] == 4180 and d["mv_max"] == 4180 and d["mv_last"] == 4180
    B.update(d, bat(4170), 95)
    assert d["mv_post"] == 4180  # only the first one after it


def test_charged_while_asleep_is_a_jump_up():
    d = B.new_day("2026-12-20")
    B.update(d, bat(3720), 20)
    B.update(d, bat(3730), 20)  # noise: no jump
    assert d["charge"] == ""
    B.update(d, bat(4150), 95)  # charged between wakes without a wake seeing USB
    assert d["charge"] == "up" and d["mv_pre"] == 3730 and d["mv_post"] == 4150 and d["usb"] == 0


def test_a_jump_across_midnight_marks_the_new_day():
    d1 = B.new_day("2026-12-20")
    B.update(d1, bat(3720), 20)
    d2 = B.new_day("2026-12-21", d1)
    B.update(d2, bat(4180), 100)
    assert d2["charge"] == "up" and d2["mv_pre"] is None and d2["mv_post"] == 4180  # ended at d1's mv_last


def test_usb_on_the_day_before_marks_the_next_days_first_reading_as_the_start():
    d1 = B.new_day("2026-12-20")
    B.update(d1, bat(4330, usb=True))
    d2 = B.new_day("2026-12-21", d1)
    B.update(d2, bat(4190), 100)
    assert d2["charge"] == "" and d2["mv_post"] == 4190  # the charge mark is on d1


def test_no_reading_counts_the_wake_only():
    d = B.update(B.new_day("2026-12-20"), None)
    assert d["wakes"] == 1 and d["mv_min"] is None and B.line(d) == "2026-12-20,1,,,,,,0,,,"


def test_parse_line_roundtrip_and_junk():
    d = B.new_day("2026-12-20")
    B.update(d, bat(3720), 20)
    B.update(d, bat(4150), 95)
    p = B.parse_line(B.line(d))
    assert p["mv_pre"] == 3720 and p["charge"] == "up" and p["wakes"] == 2
    for junk in ("", B.HEADER, "2026-12-20,1", "x" * 60, "2026-12-20,a,,,,,,0,,,"):
        assert B.parse_line(junk) is None


def test_record_appends_yesterday_once_and_keeps_today_in_the_day_file(files, monkeypatch):
    path, day = files
    monkeypatch.setattr(config, "_write_json", config._write_json)  # the real atomic write
    B.record(bat(3900), 60, (2026, 12, 20), path, day)
    B.record(bat(3895), 60, (2026, 12, 20), path, day)
    assert not os.path.exists(path)
    assert json.load(open(day))["wakes"] == 2
    B.record(bat(3890), 60, (2026, 12, 21), path, day)
    lines = open(path).read().splitlines()
    assert lines[0] == B.HEADER and lines[1].startswith("2026-12-20,2,3895,3900,3895,")
    assert json.load(open(day))["date"] == "2026-12-21"
    # a power cut after the append but before the day file was rewritten: not appended twice
    with open(day, "w") as f:
        json.dump(dict(B.new_day("2026-12-20"), wakes=2), f)
    B.record(bat(3885), 55, (2026, 12, 21), path, day)
    assert len(open(path).read().splitlines()) == 2


def test_record_without_a_clock_or_with_a_broken_disk_never_raises(files):
    path, day = files
    assert B.record(bat(3900), 60, None, path, day) is None
    assert not os.path.exists(day)
    assert B.record(bat(3900), 60, (2026, 12, 20), "/nonexistent/dir/b.csv", "/nonexistent/dir/d.json") is None


def test_the_file_is_capped_and_keeps_the_newest(files):
    path, _ = files
    import datetime as dt

    start = dt.date(2025, 1, 1)
    small = 2048
    for i in range(400):
        d = B.new_day((start + dt.timedelta(days=i)).isoformat())
        B.update(d, bat(4100 - i), 90)
        assert B.append_day(d, path, max_bytes=small)
        assert os.path.getsize(path) <= small
    lines = open(path).read().splitlines()
    assert lines[0] == B.HEADER
    assert lines[-1].startswith((start + dt.timedelta(days=399)).isoformat())
    assert all(B.parse_line(ln) for ln in lines[1:])
    assert len(lines) > 20  # trimming drops a quarter, not everything


def test_years_fit_in_the_real_cap():
    d = B.new_day("2026-12-20")
    for mv in (4190, 4100, 3990, 3700):
        B.update(d, bat(mv), 100)
    B.update(d, bat(4330, usb=True))
    B.update(d, bat(4185), 100)
    longest = len(B.line(d)) + 1
    assert B.MAX // longest >= 600  # a worst-case line every day: well over a year and a half
    typical = len("2026-12-20,4,3874,3912,3880,61,60,0,,,") + 1
    assert B.MAX // typical >= 800  # ~2 years of ordinary days


def test_no_tuple_startswith_or_fstrings():
    """MicroPython has neither (C1 found the tuple form the hard way)."""
    src = open(B.__file__).read()
    assert ".startswith((" not in src and 'f"' not in src
