"""D1: demo mode (plan D-54), on the host.

The toggle logic (wake reason x User A held), the flag on flash, the source
switch (sample tasks, no TickTick), the hidden city, the footer's DEMO tag, the
LEDs, the render hash, and that User A + RESET still opens setup. The wake
cycle runs on I1's harness (tests/test_i1_main.py's `env`).
"""

import json
import sys
import types

import pytest

from cal import config, contracts as C, demo_mode, source_demo
from cal.screens import fonts as F
from cal.screens import ops as O
from cal.screens import todo

from test_i1_main import T0, env  # noqa: F401  (env is a fixture)

CITY = "Springfield"  # a placeholder, never anyone's real city


# ---------------------------------------------------------------- the toggle logic


@pytest.mark.parametrize("wake,boot,later,want", [
    ("button", True, False, "toggle"),    # User A + Menu -: read by boot.py
    ("button", False, True, "toggle"),    # ... or by main.py's second read
    ("button", False, False, None),       # a plain Menu - press: update now
    ("reset", True, False, "setup"),      # User A + RESET: Wi-Fi setup (D-19)
    ("reset", False, True, "setup"),
    ("power_on", True, False, "setup"),
    ("power_on", False, True, "setup"),
    ("reset", False, False, None),
    ("power_on", False, False, None),
    ("timer", True, False, "setup"),      # I1's behaviour kept
    ("timer", False, True, None),         # no second read on a timer wake
    ("timer", False, False, None),
])
def test_wake_action(wake, boot, later, want):
    assert demo_mode.wake_action(wake, boot, lambda: later) == want


def test_wake_action_reads_user_a_again_only_when_needed():
    calls = []

    def later():
        calls.append(1)
        return False

    demo_mode.wake_action("button", True, later)
    demo_mode.wake_action("timer", False, later)
    assert calls == []
    demo_mode.wake_action("button", False, later)
    demo_mode.wake_action("reset", False, later)
    assert len(calls) == 2
    assert demo_mode.wake_action("button", False, None) is None


def test_flag_survives_on_flash(tmp_path):
    p = str(tmp_path / "demo.json")
    assert demo_mode.load(p)["on"] is False  # no file: off
    assert demo_mode.toggle(100, p) is True
    assert json.load(open(p)) == {"v": 1, "on": True, "at": 100}
    assert demo_mode.is_on(demo_mode.load(p))  # a fresh boot reads it back
    assert demo_mode.toggle(200, p) is False
    assert not demo_mode.is_on(demo_mode.load(p))


def test_flag_corrupt_file_is_off(tmp_path):
    p = tmp_path / "demo.json"
    p.write_text("{not json")
    assert not demo_mode.is_on(demo_mode.load(str(p)))
    p.write_text('{"on": "yes"}')
    assert not demo_mode.is_on(demo_mode.load(str(p)))  # only a real true counts
    assert demo_mode.toggle(1, str(p)) is True


def test_flag_is_not_a_config_key():
    # C1's remote settings write config.json; demo mode mustn't be switchable there
    assert "demo" not in json.dumps(sorted(config.default_config()))
    assert demo_mode.PATH not in (C.CONFIG_PATH, C.SECRETS_PATH, C.DEV_PATH)


def test_mask_weather():
    b = {"city": CITY, "now": "86°", "at": "6:00 PM", "high": "93°", "low": "79°", "icon": "sun",
         "unit": "F", "note": None}
    m = demo_mode.mask_weather(b)
    assert m["city"] == demo_mode.CITY_LABEL == "Outside"
    assert {k: v for k, v in m.items() if k != "city"} == {k: v for k, v in b.items() if k != "city"}
    assert b["city"] == CITY  # a copy
    nf = demo_mode.mask_weather({"city": CITY, "note": "not_found"})
    assert nf["city"] == "the city"
    assert demo_mode.mask_weather(None) is None


def test_flash_pattern():
    assert demo_mode.flash_pattern(True, True) == [(True, demo_mode.BLINK_MS)] * 2
    assert demo_mode.flash_pattern(False, True) == [(True, None)]
    assert demo_mode.flash_pattern(True, False) == [(False, None)]
    assert demo_mode.flash_pattern(False, False) == [(False, None)]


# ---------------------------------------------------------------- the screen


def _screen(demo, weather=None, footer="changed"):
    import cal.screens as screens

    tasks = source_demo.fetch((2026, 12, 12, 12, 0, 5))
    status = {"offline_since": None, "battery_pct": 78, "updated_at": T0 + 5 * 3600,
              "next_wake": "18:00", "changed_at": T0}
    return screens.calendar_ops((2026, 12, 12), 12 * 60, tasks, status, footer, weather, demo)


def _texts(ops):
    return [o[3] for o in ops if o[0] == "text"]


def test_demo_false_draws_exactly_what_it_did_before():
    import cal.screens as screens

    tasks = source_demo.fetch((2026, 12, 12, 12, 0, 5))
    status = {"offline_since": None, "battery_pct": 78, "updated_at": T0 + 5 * 3600,
              "next_wake": "18:00", "changed_at": T0}
    old = screens.calendar_ops((2026, 12, 12), 12 * 60, tasks, status, "changed")
    assert _screen(False) == old
    assert O.render_hash(_screen(True)) != O.render_hash(old)


def test_footer_demo_tag():
    ops = _screen(True)
    tag = [o for o in ops if o[-1:] == ("demo",) or "demo" in o]
    boxes = [o for o in tag if o[0] == "box"]
    texts = [o for o in tag if o[0] == "text"]
    assert len(boxes) == 1 and len(texts) == 1
    _, bx, by, bw, bh, bcol = boxes[0][:6]
    assert bcol == O.RED and texts[0][3] == "DEMO" and texts[0][5] == O.WHITE  # red (Josh)
    # inside the footer box, left of the battery, not touching the footer text
    fx, fy, fw, fh = todo.FOOTER_BOX
    assert fx <= bx and bx + bw <= todo.BATTERY_X - 4
    assert fy <= by and by + bh <= fy + fh
    foot = [o for o in ops if o[0] == "text" and o[3].startswith("Changed")]
    (f,) = foot
    assert f[1] + F.text_width(f[3], f[4]) + 4 <= bx
    # the tag's text sits inside its box
    tx = texts[0][1]
    assert bx < tx and tx + F.text_width("DEMO", todo.DEMO_STYLE) < bx + bw
    # the only red added is the tag's box
    reds = lambda o: [x for x in o if x[0] != "qr" and O.color_of(x) == O.RED]
    added = [x for x in reds(ops) if x not in reds(_screen(False))]
    assert added == boxes


def test_footer_demo_tag_cuts_a_long_footer():
    ops = _screen(True, footer="updated")  # D-37's long form doesn't fit next to the tag
    (f,) = [o for o in ops if o[0] == "text" and o[1:3] == (todo.L.X0, todo.FOOT_Y - 2)]
    (b,) = [o for o in ops if o[0] == "box" and "demo" in o]
    assert f[1] + F.text_width(f[3], f[4]) <= b[1] - 8
    assert not f[3].startswith("Updated")  # B1 (D-56): the short form, then cut


def test_hidden_city_in_the_box():
    box = {"city": CITY, "now": "86°", "at": "6:00 PM", "high": "93°", "low": "79°", "icon": "sun",
           "unit": "F", "note": None}
    shown = _texts(_screen(True, demo_mode.mask_weather(box)))
    assert not any(CITY in t for t in shown)
    assert "Outside" in shown and "86°" in shown and "at 6:00 PM" in shown
    assert "H 93°" in shown and "L 79°" in shown
    nf = _texts(_screen(True, demo_mode.mask_weather({"city": CITY, "note": "not_found"})))
    assert not any(CITY in t for t in nf) and "Can't find the city" in nf


# ---------------------------------------------------------------- the wake cycle


REAL = [{"id": "r1", "title": "Private real task", "due": "2026-12-12", "time": None, "priority": 0,
         "list": "Inbox", "items": []}]


class FakeTickTick(types.ModuleType):
    def __init__(self):
        super().__init__("cal.ticktick")
        self.fetches = 0
        self.tasks = [dict(t) for t in REAL]

    def connected(self):
        return True

    def fetch(self, now):
        self.fetches += 1
        return [dict(t) for t in self.tasks]

    def connect_urls(self):
        return ("http://192.168.4.1/ticktick", None)


@pytest.fixture
def d1(env, monkeypatch):
    import cal

    tt = FakeTickTick()
    monkeypatch.setitem(sys.modules, "cal.ticktick", tt)
    monkeypatch.setattr(cal, "ticktick", tt, raising=False)
    cfg = json.loads(env.fs[C.CONFIG_PATH])
    cfg.update(task_source="ticktick", city=CITY, lat=39.8, lon=-89.6, city_source="typed", temp_unit="F")
    env.fs[C.CONFIG_PATH] = json.dumps(cfg)
    env.fs[C.WEATHER_PATH] = json.dumps({"v": 1, "fetched_at": T0, "city": CITY, "unit": "F", "now": 86,
                                         "code": 0, "high": 93, "low": 79})
    held = {"v": False}
    monkeypatch.setattr(env.main, "user_a_held", lambda: held["v"])
    env.tt = tt
    env.held = held

    def combo(later=False):
        """User A + Menu -: held at boot.py's read, or only at the second read."""
        held["v"] = later
        env.power.flashes.clear()
        r = env.wake("button", setup_requested=not later)
        held["v"] = False
        env.boot["setup_requested"] = False
        return r

    env.combo = combo
    return env


def _demo_on(e):
    return demo_mode.is_on(json.loads(e.fs[demo_mode.PATH])) if demo_mode.PATH in e.fs else False


def _titles(d):
    ts = d["tasks"]
    return [t["title"] for t in (ts["tasks"] if isinstance(ts, dict) else ts)]


def test_combo_turns_demo_on_with_sample_tasks_and_no_ticktick(d1):
    d1.wake("timer")  # the real list first
    assert d1.tt.fetches == 1
    real_doc = d1.fs[C.TASKS_PATH]
    d1.now["t"] += 3600
    (u,) = d1.combo()
    assert _demo_on(d1)
    assert d1.portal.calls == []  # not setup
    assert d1.tt.fetches == 1  # TickTick not fetched in demo mode
    assert u[1] is True and u[2] == "full"  # redrawn at once, full refresh
    last = d1.drawn[-1]
    assert last["demo"] is True
    want = [t["title"] for t in source_demo.fetch((2026, 12, 12, 8, 0, 5))]
    assert sorted(_titles(last)) == sorted(want)
    texts = _texts(last["ops"])
    assert "DEMO" in texts and not any("Private real task" in t for t in texts)
    assert not any(CITY in t for t in texts) and "Outside" in texts
    assert d1.fs[C.TASKS_PATH] == real_doc  # the real list is kept for when it's off
    assert d1.power.flashes == [True, True]  # ON: two green blinks
    assert d1.wakes()[-1].split(",")[9] == "demo"


def test_combo_second_read_also_toggles(d1):
    d1.wake("timer")
    d1.now["t"] += 600
    d1.combo(later=True)
    assert _demo_on(d1) and d1.portal.calls == []


def test_demo_stays_on_across_timer_wakes_presses_and_power_loss(d1):
    d1.wake("timer")
    d1.now["t"] += 600
    d1.combo()
    n = len(d1.refresh.updates)
    d1.now["t"] += 4 * 3600
    assert d1.wake("timer") == []  # same demo screen: panel untouched (render hash)
    d1.power.rtc.clear()  # power loss: RTC memory gone, the flag is on flash
    d1.power.flashes.clear()
    d1.now["t"] += 600
    d1.wake("button")  # a plain Menu - press: update now, still demo
    assert _demo_on(d1)
    assert d1.tt.fetches == 1
    assert d1.power.flashes == [True]  # the usual flash, not the toggle's
    assert len(d1.refresh.updates) == n  # still nothing new to draw


def test_demo_hash_changes_only_with_the_weather(d1):
    d1.wake("timer")
    d1.now["t"] += 600
    d1.combo()
    d1.now["t"] += 3600
    assert d1.wake("timer") == []
    # a new forecast: the box changes, so the panel does
    d1.fs[C.WEATHER_PATH] = json.dumps({"v": 1, "fetched_at": d1.now["t"], "city": CITY, "unit": "F",
                                        "now": 88, "code": 0, "high": 93, "low": 79})
    d1.now["t"] += 60
    (u,) = d1.wake("timer")
    assert u[2] == "full" and "88°" in _texts(d1.drawn[-1]["ops"])
    assert "DEMO" in _texts(d1.drawn[-1]["ops"])


def test_combo_again_turns_it_off_and_fetches_ticktick_in_that_wake(d1):
    d1.wake("timer")
    st0 = json.loads(d1.fs[d1.main.STATE_PATH])
    d1.now["t"] += 600
    d1.combo()
    d1.now["t"] += 600
    (u,) = d1.combo()
    assert not _demo_on(d1)
    assert d1.tt.fetches == 2  # the real list, in the same wake
    assert u[1] is True and u[2] == "full"
    last = d1.drawn[-1]
    assert last["demo"] is False and _titles(last) == ["Private real task"]
    texts = _texts(last["ops"])
    assert "DEMO" not in texts and CITY in texts
    assert d1.power.flashes == [True]  # OFF: one green flash
    # the real list's "Changed" time survived the demo session
    st = json.loads(d1.fs[d1.main.STATE_PATH])
    assert st["changed_at"] == st0["changed_at"] and st["list_hash"] == st0["list_hash"]
    assert last["status"]["changed_at"] == st0["changed_at"]


def test_off_with_ticktick_down_shows_the_saved_real_list_and_red(d1):
    d1.wake("timer")
    d1.now["t"] += 600
    d1.combo()

    def down(now):
        raise C.FetchError("down")

    d1.tt.fetch = down
    d1.now["t"] += 600
    d1.combo()
    assert not _demo_on(d1)
    last = d1.drawn[-1]
    assert _titles(last) == ["Private real task"] and last["status"]["offline_since"] is not None
    assert d1.power.flashes == [False]


def test_demo_with_wifi_down_never_shows_the_real_list(d1):
    d1.wake("timer")
    d1.now["t"] += 600
    d1.combo()
    d1.wifi.result = (False, "no_ap")
    d1.now["t"] += 600
    d1.power.flashes.clear()
    d1.wake("button")
    assert _demo_on(d1)
    for d in d1.drawn:
        if d["demo"]:
            assert "Private real task" not in _texts(d["ops"])
            assert d["status"]["offline_since"] is None
    assert d1.power.flashes == [False]  # Wi-Fi failed: red, as D-41
    # turning it on while Wi-Fi is down still draws the sample tasks (failed_wakes
    # reset so I1's 3-failure portal doesn't step in)
    d1.combo()  # off
    d1.power.rtc["failed_wakes"] = 0
    d1.combo()  # on again, Wi-Fi still down
    assert _demo_on(d1) and d1.drawn[-1]["demo"] is True
    assert "Private real task" not in _texts(d1.drawn[-1]["ops"])
    assert d1.power.flashes == [False]  # red: the badge couldn't reach Wi-Fi


def test_user_a_reset_still_opens_setup_and_leaves_demo_alone(d1):
    d1.wake("timer")
    d1.wake("power_on", setup_requested=True)
    assert len(d1.portal.calls) == 1 and not _demo_on(d1)
    d1.boot["setup_requested"] = False
    d1.held["v"] = True  # the second read (~4 s after RESET)
    d1.wake("reset")
    assert len(d1.portal.calls) == 2 and not _demo_on(d1)
    d1.held["v"] = False
    # with demo mode on, setup leaves it on
    d1.combo()
    d1.wake("power_on", setup_requested=True)
    assert len(d1.portal.calls) == 3 and _demo_on(d1)
    assert d1.drawn[-1]["demo"] is True


def test_plain_menu_minus_is_update_now(d1):
    d1.wake("timer")
    d1.now["t"] += 600
    d1.power.flashes.clear()
    d1.wake("button")
    assert not _demo_on(d1) and d1.portal.calls == [] and d1.tt.fetches == 2
    assert d1.power.flashes == [True]


def test_toggle_on_low_battery_still_flips_the_flag(d1):
    d1.wake("timer")
    d1.power.bat = {"mv": 3650, "pct": 8, "usb": False}
    d1.now["t"] += 600
    d1.combo()
    assert _demo_on(d1)
    assert d1.last == [("lowbatt8", False, "full")]  # the charge-me screen, as before
