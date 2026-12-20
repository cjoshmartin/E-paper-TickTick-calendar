"""I1: main.py's wake cycle on the host, with the board's modules faked.

Real: cal.config (on an in-memory /data), cal.clock and cal.tz, cal.contracts,
cal.source_demo (P0's fixtures), cal.screens' ops and hash. Faked: power (RTC
memory, battery, LEDs, sleep), wifi, portal, the panel (refresh.update) and
screens.calendar's LVGL drawing.
"""

import importlib
import json
import sys
import types

import pytest

from cal import config, contracts as C, log

# Saturday 12 Dec 2026, 07:00 in Australia/Perth (UTC+8) = 2026-12-11 23:00 UTC
T0 = 1797116400 - 86400  # 2026-12-11 23:00:00 UTC


class FakePower(types.ModuleType):
    def __init__(self):
        super().__init__("cal.power")
        self.rtc = {}
        self.bat = {"mv": 4330, "pct": 100, "usb": True}
        self.wake = "timer"
        self.slept = []
        self.flashes = []
        self.busy = []

    def battery(self):
        return dict(self.bat) if self.bat else None

    def wake_reason(self):
        return self.wake

    def rtc_get(self, k, default=None):
        return self.rtc.get(k, default)

    def rtc_set(self, k, v):
        if v is None:
            self.rtc.pop(k, None)
        else:
            self.rtc[k] = v

    def leds_busy(self, on, **kw):
        self.busy.append(on)

    def leds_flash(self, ok, **kw):
        self.flashes.append(ok)

    def sleep_until(self, epoch, **kw):
        self.slept.append(epoch)
        return False

    def resleep_if_early(self, *a, **kw):
        self.slept.append(("resleep", self.rtc.get("_wake_at")))


class FakeWifi(types.ModuleType):
    def __init__(self):
        super().__init__("cal.wifi")
        self.result = (True, "ok")
        self.joins = 0
        self.offs = 0

    def join(self, timeout_s=20):
        self.joins += 1
        return self.result

    def off(self):
        self.offs += 1

    def saved_networks(self):
        sec = config.load_secrets()
        return [(n["ssid"], n["psk"]) for n in sec["wifi"]]


class FakePortal(types.ModuleType):
    def __init__(self):
        super().__init__("cal.portal")
        self.calls = []
        self.result = "timeout"
        self.on_join = None

    def run(self, timeout_s=600, notice=None, draw=True):
        self.calls.append({"timeout_s": timeout_s, "notice": notice, "draw": draw})
        if draw:  # like W1's _run: the setup screen's refresh as an asyncio task
            import asyncio

            asyncio.run(sys.modules["cal.portal.screen"].refresh())
        if self.result == "joined" and self.on_join:
            self.on_join()
        return self.result


class FakeRefresh(types.ModuleType):
    def __init__(self):
        super().__init__("cal.screens.refresh")
        self.state = {"v": 1, "hash": None, "partials": 0}
        self.updates = []

    def load_state(self):
        return dict(self.state)

    def update(self, h, full=False):
        did = "none" if h == self.state["hash"] and not full else "full"
        self.state["hash"] = h
        self.updates.append((h, full, did))
        return {"did": did, "why": "test", "ms": 1}

    def partial_on(self):
        return False


@pytest.fixture
def env(monkeypatch, tmp_path):
    fs = {}

    def read_json(path):
        v = fs.get(path)
        try:
            return None if v is None else json.loads(v)
        except ValueError:
            return None

    def write_json(path, doc):
        fs[path] = json.dumps(doc)

    monkeypatch.setattr(config, "_read_json", read_json)
    monkeypatch.setattr(config, "_write_json", write_json)
    monkeypatch.setattr(log, "path", str(tmp_path / "log.txt"))
    monkeypatch.setattr(log, "echo", False)

    power, wifi, portal, refresh = FakePower(), FakeWifi(), FakePortal(), FakeRefresh()
    import cal
    import cal.screens as screens
    from cal import clock
    from cal.screens import ops

    monkeypatch.setitem(sys.modules, "cal.power", power)
    monkeypatch.setitem(sys.modules, "cal.wifi", wifi)
    monkeypatch.setitem(sys.modules, "cal.portal", portal)
    pscreen = types.ModuleType("cal.portal.screen")

    async def stock_refresh():
        power.busy.append("panel refreshed")

    pscreen.refresh = stock_refresh
    portal.screen = pscreen
    monkeypatch.setitem(sys.modules, "cal.portal.screen", pscreen)
    monkeypatch.setitem(sys.modules, "cal.screens.refresh", refresh)
    monkeypatch.setattr(cal, "power", power, raising=False)
    monkeypatch.setattr(cal, "wifi", wifi, raising=False)
    monkeypatch.setattr(cal, "portal", portal, raising=False)
    monkeypatch.setattr(screens, "refresh", refresh, raising=False)
    drawn = []

    def fake_calendar(today, now_min, tasks, status, footer=None, weather=None, demo=False, events=None):
        o = screens.calendar_ops(today, now_min, tasks, status, footer, weather, demo, events)
        drawn.append({"today": tuple(today[:3]), "status": dict(status), "ops": o, "tasks": tasks,
                      "weather": weather, "demo": demo, "events": events})
        return ops.render_hash(o)

    monkeypatch.setattr(screens, "calendar", fake_calendar)
    from cal import weather  # X1: no internet in host tests (the weather step fails quietly)

    def offline(host, path, *a, **k):
        raise weather.WeatherError("offline in tests")

    monkeypatch.setattr(weather, "https_get", offline)
    from cal import remote  # C1: no internet in host tests; the remote file is "missing" unless set
    import fwguard

    remote_files = {}

    def remote_get(path, cap):
        return (200, remote_files[path]) if path in remote_files else (404, b"")

    monkeypatch.setattr(remote, "get_bytes", remote_get)
    (tmp_path / "root").mkdir()
    monkeypatch.setattr(fwguard, "ROOT", str(tmp_path / "root"))
    monkeypatch.setattr(screens, "footer_mode", lambda: "changed")
    monkeypatch.setattr(screens, "low_battery", lambda last, pct=None: "lowbatt%s" % pct)
    now = {"t": T0}
    monkeypatch.setattr(clock, "now", lambda: now["t"])
    monkeypatch.setattr(clock, "sync", lambda *a, **k: True)
    import main

    main = importlib.reload(main)
    monkeypatch.setattr(main, "WAKES_PATH", str(tmp_path / "wakes.txt"))
    monkeypatch.setattr(main, "mute_driver_leds", lambda: None)
    cal.BOOT.clear()
    cal.BOOT.update(wake="timer", reset_cause=4, setup_requested=False, leds=False)

    cfg = config.default_config()
    cfg.update(tz_name="Australia/Perth", tz_posix="AWST-8", task_source="demo")  # T1: the default is ticktick now
    fs[C.CONFIG_PATH] = json.dumps(cfg)
    fs[C.SECRETS_PATH] = json.dumps({"v": 1, "wifi": [{"ssid": "Home", "psk": "pw123456"}],
                                     "ap_password": "12345678", "ticktick": {}})
    fs[C.DEV_PATH] = json.dumps({"stay_awake": False})

    e = types.SimpleNamespace(fs=fs, power=power, wifi=wifi, portal=portal, refresh=refresh, now=now,
                              main=main, drawn=drawn, tmp=tmp_path, boot=cal.BOOT, remote=remote_files)

    def wake(kind="timer", leds=None, **boot):
        power.wake = kind
        cal.BOOT.update(wake=kind, leds=(kind != "timer") if leds is None else leds, **boot)
        n = len(refresh.updates)
        main.run()
        e.last = refresh.updates[n:]
        return e.last

    e.wake = wake
    e.wakes = lambda: (tmp_path / "wakes.txt").read_text().splitlines()
    return e


def dev(e, **kw):
    d = {"stay_awake": False}
    d.update(kw)
    e.fs[C.DEV_PATH] = json.dumps(d)


# ---------------------------------------------------------------- pure helpers


def test_leds_for():
    from main import leds_for

    assert leds_for("button", 4) and leds_for("reset", 2) and leds_for("power_on", 1)
    assert not leds_for("timer", 4)
    assert not leds_for("reset", 3)  # watchdog


def test_test_next():
    from main import test_next

    assert test_next(1000, None, 10) == 1600
    assert test_next(1605, 1600, 10) == 2200  # from the target, not from when it woke
    assert test_next(2190, 1600, 10) == 2800  # never less than a minute away


def test_stable_sort_keeps_source_order_on_ties():
    from main import stable_sort

    ts = [{"id": str(i), "title": "t%d" % i, "due": "2026-12-12", "time": None, "priority": 0,
           "list": "x", "items": []} for i in range(30)]
    ts.insert(5, {"id": "p", "title": "hi", "due": "2026-12-12", "time": None, "priority": 5,
                  "list": "x", "items": []})
    out = stable_sort(ts)
    assert out[0]["id"] == "p"
    assert [t["id"] for t in out[1:]] == [str(i) for i in range(30)]


def test_list_hash_ignores_nothing_visible():
    from main import list_hash

    a = [{"id": "1", "title": "A", "due": None, "time": None, "priority": 0, "list": "x", "items": []}]
    b = [dict(a[0], title="B")]
    assert list_hash(a) == list_hash([dict(a[0])])
    assert list_hash(a) != list_hash(b)


def test_shown_pct_hysteresis():
    from main import shown_pct

    assert shown_pct(80, None) == 80
    assert shown_pct(79, 80) == 80
    assert shown_pct(77, 80) == 75  # D-56: 5 % steps (test_b1_battery.py)
    assert shown_pct(None, 80) is None


def test_battery_low():
    from main import battery_low

    assert battery_low({"pct": 9, "usb": False, "mv": 3680}, 10, False)
    assert not battery_low({"pct": 10, "usb": False, "mv": 3690}, 10, False)
    assert battery_low({"pct": 11, "usb": False, "mv": 3700}, 10, True)  # stays until 13 %
    assert not battery_low({"pct": 100, "usb": True, "mv": 4330}, 10, True)
    assert not battery_low(None, 10, False)


def test_wakes_line_roundtrip():
    import readlog
    from main import wakes_line

    s = {"v": 4, "t": T0, "wake": "button", "ms": 9123, "did": "full", "mv": 3987, "pct": 76,
         "usb": False, "wifi": "ok", "fetch": "ok", "fails": 0, "heap_min": 6500000,
         "int_min": 270000, "late_s": None, "rc": 4, "next": T0 + 3600}
    (w,) = readlog.parse_wakes(wakes_line(s))
    assert w["wake"] == "button" and w["ms"] == 9123 and w["usb"] == 0 and w["late_s"] is None
    assert w["next"] == T0 + 3600
    assert w["weather"] == "" and w["wx_ms"] is None  # X1's v2 columns, not set here


# ---------------------------------------------------------------- the cycle


def test_first_wake_draws_and_sleeps_to_next_wake_time(env):
    from cal import clock

    (u,) = env.wake("timer")
    assert u[2] == "full"
    doc = json.loads(env.fs[C.TASKS_PATH])
    assert C.tasks_errors(doc) == [] and doc["fetched_at"] == T0
    # 07:00 Perth -> next is 12:00 Perth
    (t,) = env.power.slept
    assert clock.hhmm(t, "AWST-8") == "12:00"
    assert env.power.flashes == []  # timer wake: dark
    st = json.loads(env.fs[env.main.STATE_PATH])
    assert st["changed_at"] == T0 and st["day"] == "2026-12-12"
    assert env.drawn[-1]["status"]["offline_since"] is None
    assert env.drawn[-1]["status"]["next_wake"] == "12:00"
    line = env.wakes()[-1].split(",")
    assert line[2] == "timer" and line[4] == "full" and line[9] == "ok"


def test_nothing_changed_leaves_the_panel_alone(env):
    env.wake("timer")
    env.now["t"] += 5 * 3600
    assert env.wake("button") == []  # hash equal: refresh.update not even called
    assert env.power.flashes == [True]  # D-41 green
    assert env.wakes()[-1].split(",")[4] == "none"


def test_renamed_task_full_refresh_and_changed_time(env, monkeypatch):
    from cal import source_demo

    env.wake("timer")
    real = source_demo.load_fixture

    def renamed(name=source_demo.DEFAULT_FIXTURE):
        d = real(name)
        d["tasks"][0]["title"] = "Renamed task"
        return d

    monkeypatch.setattr(source_demo, "load_fixture", renamed)
    env.now["t"] += 3600
    (u,) = env.wake("button")
    assert u[2] == "full"
    assert env.drawn[-1]["status"]["changed_at"] == env.now["t"]
    assert env.power.flashes == [True]


def test_wifi_fails_offline_bar_red_flash_then_setup_on_the_third(env):
    env.wake("timer")
    fetched = json.loads(env.fs[C.TASKS_PATH])["fetched_at"]
    env.wifi.result = (False, "wrong_password")
    env.now["t"] += 600
    (u,) = env.wake("button")
    assert u[2] == "full"  # the offline bar appears
    assert env.drawn[-1]["status"]["offline_since"] == fetched
    assert env.power.flashes == [False]
    assert env.power.rtc["failed_wakes"] == 1
    env.now["t"] += 600
    assert env.wake("timer") == []  # same offline screen: not redrawn
    assert env.portal.calls == []
    env.now["t"] += 600
    env.wake("timer")
    assert env.power.rtc["failed_wakes"] == 3
    (call,) = env.portal.calls
    assert "Home" in call["notice"] and call["draw"]
    assert env.last == []  # timed out: the setup screen stays on the panel
    # 4th failure: the portal again, same notice, not redrawn
    env.now["t"] += 600
    env.wake("timer")
    assert env.portal.calls[-1]["draw"] is False
    # fixed through the portal: joins, counter reset, calendar back
    env.portal.result = "joined"
    env.portal.on_join = lambda: setattr(env.wifi, "result", (True, "ok"))
    env.now["t"] += 600
    (u,) = env.wake("timer")
    assert u[2] == "full" and env.drawn[-1]["status"]["offline_since"] is None
    assert env.power.rtc["failed_wakes"] == 0
    assert "setup_shown" not in env.power.rtc


def test_no_wifi_saved_portal_timeout_sleeps_to_next_wake(env):
    env.fs[C.SECRETS_PATH] = json.dumps({"v": 1, "wifi": [], "ap_password": "12345678", "ticktick": {}})
    env.wake("power_on")
    assert len(env.portal.calls) == 1 and env.portal.calls[0]["notice"] is None
    assert env.wifi.joins == 0 and env.refresh.updates == []
    assert env.power.flashes == [True, False] and len(env.power.slept) == 1  # drawn; timed out
    assert env.wakes()[-1].split(",")[8] == "no_saved_network"


def test_user_a_opens_setup_even_with_wifi_saved_and_continues_after_timeout(env):
    env.wake("power_on", setup_requested=True)
    assert len(env.portal.calls) == 1
    assert env.wifi.joins == 1 and env.refresh.updates[-1][2] == "full"
    # LEDs: chase through the setup screen, green, chase again for the calendar, green
    assert env.power.busy == ["panel refreshed", True] and env.power.flashes == [True, True]


def test_low_battery_charge_me_once_then_back_on_usb(env):
    env.wake("timer")
    env.power.bat = {"mv": 3650, "pct": 8, "usb": False}
    env.now["t"] += 3600
    env.wake("timer")
    assert env.last == [("lowbatt8", False, "full")]
    assert env.wifi.joins == 1  # no Wi-Fi on the low-battery wake
    env.now["t"] += 3600
    env.wake("timer")
    assert env.last == []  # shown once
    assert env.power.slept[-1] - env.now["t"] == env.main.LOW_BATT_RETRY_S
    env.power.bat = {"mv": 4330, "pct": 100, "usb": True}
    env.now["t"] += 3600
    (u,) = env.wake("timer")
    assert u[2] == "full" and "low_batt_shown" not in env.power.rtc


def test_new_day_forces_full(env):
    env.wake("timer")
    env.now["t"] += 17 * 3600 + 5 * 60  # 00:05 the next day
    (u,) = env.wake("timer")
    assert u[1] is True and u[2] == "full"
    assert env.drawn[-1]["today"] == (2026, 12, 13)


def test_demo_clock_and_pinned_tasks_rebucket_overdue(env):
    dev(env, demo_tasks_day="2026-12-12")
    env.wake("timer")
    before = env.drawn[-1]
    dev(env, demo_tasks_day="2026-12-12", demo_offset_s=17 * 3600 + 5 * 60)
    (u,) = env.wake("timer")
    after = env.drawn[-1]
    assert after["today"] == (2026, 12, 13) and u[1] is True
    overdue = lambda d: [o for o in d["ops"] if o[-1] == "overdue" or "overdue" in str(o[-1:])]
    assert len(overdue(after)) > len(overdue(before))


def test_test_schedule(env):
    dev(env, wake_every_min=10)
    env.wake("timer")
    assert env.power.slept[-1] == T0 + 600


def test_tz_posix_rewritten_from_tz_name(env):
    cfg = json.loads(env.fs[C.CONFIG_PATH])
    cfg.update(tz_name="Australia/Perth", tz_posix="EST5EDT,M3.2.0,M11.1.0")
    env.fs[C.CONFIG_PATH] = json.dumps(cfg)
    env.wake("timer")
    assert json.loads(env.fs[C.CONFIG_PATH])["tz_posix"] == "AWST-8"


def test_corrupt_files_fall_back(env, monkeypatch):
    from cal import config

    monkeypatch.setattr(config, "TASK_SOURCE_DEFAULT", "demo")  # T1: the default is ticktick now
    env.fs[C.CONFIG_PATH] = "{not json"
    env.fs[C.TASKS_PATH] = json.dumps({"v": 1, "fetched_at": "x", "tasks": 3})
    env.fs[env.main.STATE_PATH] = "[]"
    env.wifi.result = (False, "not_found")
    env.wake("timer")  # no valid saved list, Wi-Fi down: nothing drawn, no crash
    assert env.refresh.updates == [] and len(env.power.slept) == 1
    env.wifi.result = (True, "ok")
    (u,) = env.wake("timer")
    assert u[2] == "full"


def test_auth_error_hook(env, monkeypatch):
    from cal import source_demo

    monkeypatch.setattr(source_demo, "connected", lambda: False)
    env.wake("button")
    assert env.power.flashes == [False]
    assert env.wakes()[-1].split(",")[9] == "auth"


def test_early_timer_wake_sleeps_again(env):
    env.power.rtc["_wake_at"] = T0 + 600
    env.wake("timer")
    assert env.power.slept == [("resleep", T0 + 600)]
    assert env.wakes()[-1].split(",")[4] == "resleep"


def test_fetch_error_keeps_saved_list(env, monkeypatch):
    from cal import source_demo

    env.wake("timer")

    def boom(now):
        raise C.FetchError("server down")

    monkeypatch.setattr(source_demo, "fetch", boom)
    env.now["t"] += 3600
    (u,) = env.wake("button")
    assert u[2] == "full" and env.drawn[-1]["status"]["offline_since"] == T0
    assert env.power.flashes == [False]
    assert env.power.rtc.get("failed_wakes", 0) == 0  # D-11 counts Wi-Fi failures only


def test_readlog_report(env, capsys):
    import readlog

    env.wake("timer")
    env.now["t"] += 3600
    env.wake("button")
    wakes = readlog.parse_wakes("\n".join(env.wakes()))
    assert [w["wake"] for w in wakes] == ["timer", "button"]
    readlog.report(wakes, (env.tmp / "log.txt").read_text() if (env.tmp / "log.txt").exists() else "")
    out = capsys.readouterr().out
    assert "timer" in out and "battery:" in out


def test_readlog_battery_estimate():
    import readlog

    ws = [{"t": 0, "mv": 4000, "pct": 80, "usb": 0}, {"t": 86400 * 2, "mv": 3950, "pct": 70, "usb": 0}]
    est = readlog.battery_estimate(ws)
    assert est["pct_per_day"] == 5 and est["days_left"] == 12


def test_readlog_log_events():
    import readlog

    text = ("2026-12-13 07:00:00 +900ms I boot: leds=False reset_cause=3 wake=reset wake_reason=0\n"
            "2026-12-13 07:00:01 +1200ms E main: Traceback | boom\n"
            "2026-12-13 07:00:01 +1200ms I wake: early: sleeping again early_s=200 target=1\n")
    ev = readlog.log_events(text)
    assert ev["watchdog"] == 1 and ev["errors"] == 1 and ev["resleep"] == 1


def test_leds_chase_until_the_setup_screen_is_drawn(env):
    env.fs[C.SECRETS_PATH] = json.dumps({"v": 1, "wifi": [], "ap_password": "12345678", "ticktick": {}})
    env.wake("power_on")
    # the chase isn't stopped before the portal; the flash comes after the panel refresh
    assert env.power.busy == ["panel refreshed"]
    assert env.power.flashes == [True, False]  # setup screen drawn; then the wake failed (timeout)


def test_leds_dark_while_a_portal_waits_without_drawing(env):
    env.power.rtc["setup_shown"] = ""
    env.fs[C.SECRETS_PATH] = json.dumps({"v": 1, "wifi": [], "ap_password": "12345678", "ticktick": {}})
    env.wake("button")
    assert env.portal.calls[-1]["draw"] is False
    assert env.power.busy == [False] and env.power.flashes == [False]


def test_setup_joined_chase_again_for_the_calendar(env):
    env.fs[C.SECRETS_PATH] = json.dumps({"v": 1, "wifi": [], "ap_password": "12345678", "ticktick": {}})
    env.portal.result = "joined"

    def saved():
        env.fs[C.SECRETS_PATH] = json.dumps({"v": 1, "wifi": [{"ssid": "Home", "psk": "pw123456"}],
                                             "ap_password": "12345678", "ticktick": {}})

    env.portal.on_join = saved
    (u,) = env.wake("power_on")
    assert u[2] == "full"
    assert env.power.busy == ["panel refreshed", True]
    assert env.power.flashes == [True, True]
