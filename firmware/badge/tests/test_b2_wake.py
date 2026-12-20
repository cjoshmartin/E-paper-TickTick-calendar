"""B2 (D-57): the battery history and the battery Sheet inside main.py's wake
(I1's faked board).

Every wake's reading goes into the day's line (battery_day.json, then
battery.csv when the day is over). With a Sheet link saved, a wake with Wi-Fi
POSTs its reading and any queued ones, last on the network, demo mode too; a
wake without Wi-Fi (or the charge-me screen) queues it. A failed POST never
fails the wake, never turns the LEDs red, never counts as a failed wake."""

import json

import pytest

from cal import battlog as B
from cal import contracts as C
from cal import sheet as S
from test_i1_main import T0, env  # noqa: F401  (I1's wake-cycle harness, used as a fixture)

URL = "https://script.google.com/macros/s/AKfycbz" + "x" * 50 + "/exec"
SECRET = "s3cret-" + "k" * 25
OK = (302, "https://script.googleusercontent.com/macros/echo?user_content_key=k")


@pytest.fixture
def b2(env, monkeypatch, tmp_path):  # noqa: F811
    posts = []
    replies = []

    def poster(url, data, budget_ms, cas):
        posts.append(json.loads(data))
        r = replies.pop(0) if replies else OK
        if isinstance(r, Exception):
            raise r
        return r

    monkeypatch.setattr(S, "post", poster)
    monkeypatch.setattr(S, "badge_id", lambda uid=None: "a1b2c3")
    monkeypatch.setattr(B, "PATH", str(tmp_path / "battery.csv"))
    monkeypatch.setattr(B.record, "__defaults__", (str(tmp_path / "battery.csv"), B.DAY_PATH))
    sec = json.loads(env.fs[C.SECRETS_PATH])
    sec["sheet"] = {"url": URL, "secret": SECRET, "name": "desk", "saved_at": T0}
    env.fs[C.SECRETS_PATH] = json.dumps(sec)
    env.power.bat = {"mv": 3912, "pct": 67, "usb": False}
    env.posts, env.replies, env.csv = posts, replies, tmp_path / "battery.csv"
    return env


def col(env, name):
    return env.wakes()[-1].split(",")[env.main.WAKES_FIELDS.index(name)]


def day(env):
    return json.loads(env.fs[B.DAY_PATH])


def test_no_link_records_the_history_but_sends_nothing(env):  # noqa: F811
    env.power.bat = {"mv": 3912, "pct": 67, "usb": False}
    env.wake("timer")
    assert col(env, "sheet") == "none" and col(env, "shown") == "65"
    d = json.loads(env.fs[B.DAY_PATH])
    assert d["date"] == "2026-12-12" and d["wakes"] == 1 and d["mv_min"] == 3912 and d["shown"] == 65
    assert S.QUEUE_PATH not in env.fs
    assert env.wakes()[-1].split(",")[0] == "5"


def test_a_wake_sends_its_reading(b2):
    (u,) = b2.wake("timer")
    (doc,) = b2.posts
    assert doc["k"] == SECRET and doc["id"] == "a1b2c3" and doc["n"] == "desk"
    (row,) = doc["rows"]
    assert row["mv"] == 3912 and row["p"] == 67 and row["s"] == 65 and row["u"] == 0 and row["w"] == "timer"
    assert row["t"] == T0 and row["lt"] == "2026-12-12 07:00"  # Perth (UTC+8)
    assert col(b2, "sheet") == "ok" and int(col(b2, "sh_ms")) >= 0 and col(b2, "fetch") == "ok"
    assert json.loads(b2.fs[S.QUEUE_PATH])["rows"] == []
    assert u[2] == "full"


def test_sent_after_the_other_steps_and_before_wifi_goes_off(b2, monkeypatch):
    order = []
    real_off = b2.wifi.off

    def off():
        order.append("wifi off")
        real_off()

    def poster(url, data, budget_ms, cas):
        order.append("sheet")
        return OK

    monkeypatch.setattr(b2.wifi, "off", off)
    monkeypatch.setattr(S, "post", poster)
    b2.wake("timer")
    assert order[:2] == ["sheet", "wifi off"]


def test_a_failure_queues_and_never_fails_the_wake(b2):
    b2.replies.append(OSError(116, "ETIMEDOUT"))
    b2.wake("button")
    assert col(b2, "sheet") == "timeout" and col(b2, "fetch") == "ok" and col(b2, "fails") == "0"
    assert b2.power.flashes == [True]  # green: the Sheet doesn't count
    assert b2.power.rtc.get("failed_wakes", 0) == 0
    assert len(json.loads(b2.fs[S.QUEUE_PATH])["rows"]) == 1
    b2.now["t"] += 5 * 3600
    b2.wake("timer")
    assert [r["t"] for r in b2.posts[-1]["rows"]] == [T0, T0 + 5 * 3600]
    assert json.loads(b2.fs[S.QUEUE_PATH])["rows"] == []


def test_no_wifi_queues_the_reading_for_the_next_wake(b2):
    b2.wifi.result = (False, "not_found")
    b2.wake("timer")
    assert b2.posts == [] and col(b2, "sheet") == "queued"
    (q,) = json.loads(b2.fs[S.QUEUE_PATH])["rows"]
    assert q["mv"] == 3912 and q["r"] is None
    b2.wifi.result = (True, "ok")
    b2.now["t"] += 3600
    b2.wake("timer")
    assert len(b2.posts[-1]["rows"]) == 2 and col(b2, "sheet") == "ok"


def test_the_charge_me_screen_queues_without_wifi(b2):
    b2.power.bat = {"mv": 3650, "pct": 7, "usb": False}
    b2.wake("timer")
    assert b2.wifi.joins == 0 and b2.posts == [] and col(b2, "sheet") == "queued"
    assert day(b2)["mv_min"] == 3650


def test_demo_mode_still_sends(b2):
    from cal import demo_mode

    b2.fs[demo_mode.PATH] = json.dumps({"v": 1, "on": True, "since": T0})
    b2.wake("timer")
    assert col(b2, "fetch") == "demo" and col(b2, "sheet") == "ok" and len(b2.posts) == 1


def test_sheet_off_dev_switch(b2):
    from test_i1_main import dev

    dev(b2, sheet_off=True)
    b2.wake("timer")
    assert b2.posts == [] and col(b2, "sheet") == "queued"


def test_usb_wakes_are_marked_and_the_day_closes_into_the_csv(b2):
    b2.wake("timer")  # 07:00, 3912 mV
    b2.power.bat = {"mv": 4330, "pct": 100, "usb": True}
    b2.now["t"] += 5 * 3600
    b2.wake("timer")  # 12:00 on USB
    assert b2.posts[-1]["rows"][0]["u"] == 1
    assert day(b2)["charge"] == "usb" and day(b2)["mv_pre"] == 3912
    b2.power.bat = {"mv": 4185, "pct": 98, "usb": False}
    b2.now["t"] += 17 * 3600 + 300  # next day 00:05
    b2.wake("timer")
    lines = b2.csv.read_text().splitlines()
    assert lines[0] == B.HEADER and lines[1].startswith("2026-12-12,2,3912,3912,3912,")
    assert lines[1].endswith(",1,usb,3912,")
    assert day(b2)["date"] == "2026-12-13" and day(b2)["mv_post"] == 4185


def test_the_shown_pct_is_decided_once(b2):
    b2.wake("timer")
    assert b2.drawn[-1]["status"]["battery_pct"] == 65 == int(col(b2, "shown"))
    assert b2.posts[-1]["rows"][0]["s"] == 65 and day(b2)["shown"] == 65


def test_readlog_reads_v5_and_the_sheet_summary(b2, capsys):
    import readlog

    b2.wake("timer")
    b2.replies.append(OSError("down"))
    b2.now["t"] += 3600
    b2.wake("button")
    ws = readlog.parse_wakes("\n".join(b2.wakes()))
    assert [w["sheet"] for w in ws] == ["ok", "failed"] and ws[0]["shown"] == 65
    readlog.report(ws, "")
    assert "battery sheet: failed 1, ok 1" in capsys.readouterr().out
