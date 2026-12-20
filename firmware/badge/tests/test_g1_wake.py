"""G1 (D-55): the events step inside main.py's wake (with I1's faked board).

After the tasks and the weather; a failure keeps the last good events, never
turns the LEDs red, never counts as a failed wake; the events are in the
render hash; demo mode never shows (or fetches) the real ones."""

import json

import pytest

from cal import contracts as C
from cal import demo_mode
from cal import events as E
from cal import weather as W
from test_i1_main import T0, env  # noqa: F401  (I1's wake-cycle harness, used as a fixture)

LINK = "https://calendar.google.com/calendar/ical/someone%40example.com/private-0123456789abcdef0123456789abcdef/basic.ics"


def ics(*evs):
    body = "".join("BEGIN:VEVENT\r\nDTSTART;VALUE=DATE:%s\r\nDTEND;VALUE=DATE:%s\r\nUID:%s@example.invalid\r\n"
                   "SUMMARY:%s\r\nEND:VEVENT\r\n" % (s, e, t.replace(" ", ""), t) for s, e, t in evs)
    return ("BEGIN:VCALENDAR\r\nVERSION:2.0\r\n" + body + "END:VCALENDAR\r\n").encode()


@pytest.fixture
def g1(env, monkeypatch):  # noqa: F811
    calls = []
    feed = {"body": ics(("20261209", "20261212", "Design conference"))}

    def fetcher(url, parser, deadline, feed_wdt=None):
        calls.append("events")
        b = feed["body"]
        if isinstance(b, Exception):
            raise b
        parser.feed(b)
        if feed_wdt:
            feed_wdt()
        return {"status": 200, "gzip": True, "bytes": len(b)}

    def weather_get(host, path, *a, **k):
        calls.append("weather")
        raise W.WeatherError("offline in tests")

    monkeypatch.setattr(E, "stream_feed", fetcher)
    monkeypatch.setattr(W, "https_get", weather_get)
    sec = json.loads(env.fs[C.SECRETS_PATH])
    sec["gcal"] = {"urls": [LINK], "saved_at": T0}
    env.fs[C.SECRETS_PATH] = json.dumps(sec)
    env.calls, env.feed = calls, feed
    return env


def col(env, name):
    return env.wakes()[-1].split(",")[env.main.WAKES_FIELDS.index(name)]


def bars(d):
    return [op for op in d["ops"] if op[-1] == "event" and op[0] == "text"]


def test_no_link_no_fetch_no_bars(env):  # noqa: F811
    env.wake("timer")
    assert col(env, "events") == "none" and env.drawn[-1]["events"] is None
    assert C.EVENTS_PATH not in env.fs


def test_fetched_after_tasks_and_weather_and_drawn(g1):
    (u,) = g1.wake("timer")
    # the existing order is kept: tasks, the weather (IP lookup + fallback here), then the events
    assert g1.calls[-1] == "events" and set(g1.calls[:-1]) == {"weather"}
    assert col(g1, "events") == "ok" and int(col(g1, "ev_ms")) >= 0 and col(g1, "fetch") == "ok"
    assert g1.wakes()[-1].split(",")[0] == "5"  # v5: B2
    doc = json.loads(g1.fs[C.EVENTS_PATH])
    assert C.events_errors(doc) == [] and doc["events"][0]["title"] == "Design conference"
    assert [op[3] for op in bars(g1.drawn[-1])] == ["Design conference"]
    assert u[2] == "full"


def test_a_failure_keeps_the_last_good_and_is_never_red(g1):
    g1.wake("timer")
    before = g1.fs[C.EVENTS_PATH]
    for err in (C.FetchError("HTTP 404"), E.TooBig("bigger than 4096 KB"), OSError("DNS")):
        g1.feed["body"] = err
        g1.power.flashes.clear()
        g1.wake("button")  # a person's wake: LEDs on
        assert col(g1, "events") in ("failed", "toobig") and col(g1, "fetch") == "ok"
        assert g1.power.flashes == [True]  # green: the events never make it red
        assert g1.power.rtc.get("failed_wakes", 0) == 0
        assert g1.fs[C.EVENTS_PATH] == before
        assert [op[3] for op in bars(g1.drawn[-1])] == ["Design conference"] if g1.drawn else True


def test_an_exception_inside_the_step_is_contained(g1, monkeypatch):
    def boom(*a, **k):
        raise MemoryError("no room")

    monkeypatch.setattr(E, "update", boom)
    g1.power.flashes.clear()
    g1.wake("button")
    assert col(g1, "events") == "error" and g1.power.flashes == [True]


def test_events_are_in_the_render_hash(g1):
    g1.wake("timer")
    n = len(g1.refresh.updates)
    g1.wake("timer")  # same everything: the panel isn't touched
    assert len(g1.refresh.updates) == n
    g1.feed["body"] = ics(("20261209", "20261212", "Design conference"), ("20261219", "20261221", "Choir weekend"))
    (u,) = g1.wake("timer")
    assert u[2] == "full"
    assert [op[3] for op in bars(g1.drawn[-1])] == ["Design conference", "Choir weekend"]


def test_offline_wake_draws_the_saved_events(g1):
    g1.wake("timer")
    g1.wifi.result = (False, "timeout")
    g1.calls.clear()
    g1.feed["body"] = ics(("20261219", "20261221", "Should not be fetched"))
    g1.wake("button")
    assert "events" not in g1.calls and col(g1, "events") == ""
    if g1.drawn:
        assert [op[3] for op in bars(g1.drawn[-1])] == ["Design conference"]


def test_removing_the_link_removes_the_bars(g1):
    g1.wake("timer")
    sec = json.loads(g1.fs[C.SECRETS_PATH])
    del sec["gcal"]
    g1.fs[C.SECRETS_PATH] = json.dumps(sec)
    (u,) = g1.wake("timer")
    assert col(g1, "events") == "none" and bars(g1.drawn[-1]) == [] and u[2] == "full"


def test_demo_mode_hides_the_real_events_and_doesnt_fetch_them(g1):
    g1.wake("timer")  # real events saved
    g1.fs[demo_mode.PATH] = json.dumps({"v": 1, "on": True, "at": T0})
    g1.calls.clear()
    g1.wake("timer")
    assert "events" not in g1.calls and col(g1, "events") == ""
    d = g1.drawn[-1]
    assert d["demo"] and [e["title"] for e in d["events"]] == ["Conference", "Family visit"]
    assert "Design conference" not in [op[3] for op in d["ops"] if op[0] == "text"]
    assert json.loads(g1.fs[C.EVENTS_PATH])["events"][0]["title"] == "Design conference"  # kept for later
