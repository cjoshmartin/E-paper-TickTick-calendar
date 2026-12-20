"""B1 (D-56): the battery % as a number next to the footer's battery icon.

The number's steps and text (cal/screens/todo.py), where it sits, what the
footer text does with the room that's left (measured with the real font
metrics, every footer the badge can draw), and main.py's shown_pct() that
keeps it from flickering between wakes.
"""

import json

import pytest

from cal import screens
from cal.screens import fonts as F
from cal.screens import layout as L
from cal.screens import month as M
from cal.screens import ops as O
from cal.screens import todo

from test_i1_main import env  # noqa: F401  (I1's wake-cycle harness, used as a fixture)

DEC12 = (2026, 12, 12)


# ---------------------------------------------------------------- the number


@pytest.mark.parametrize("pct,shown", [(None, None), (0, 0), (2, 0), (3, 5), (7, 5), (8, 10), (12, 10),
                                       (13, 15), (77, 75), (78, 80), (82, 80), (83, 85), (97, 95),
                                       (98, 100), (100, 100)])
def test_battery_shown_in_5_percent_steps(pct, shown):
    assert todo.battery_shown(pct) == shown


def test_battery_label():
    assert todo.battery_label(None) is None
    assert todo.battery_label(None, usb=True) is None  # no reading: neither number nor icon
    assert todo.battery_label(78) == "80%"
    assert todo.battery_label(5) == "5%"
    assert todo.battery_label(100) == "100%"
    assert todo.battery_label(100, usb=True) == "USB"  # the pin reads VBUS on USB, not the cell


def test_icon_levels_agree_with_the_number():
    """The icon's 5 levels change at the same points whether it's given the raw
    % or the rounded number, so icon and number never disagree."""
    for p in range(101):
        assert todo.battery_level(todo.battery_shown(p)) == todo.battery_level(p), p


# ---------------------------------------------------------------- where it sits


def _status(**kw):
    st = {"offline_since": None, "battery_pct": 78, "updated_at": 1797094800, "next_wake": "18:00",
          "changed_at": 1797076800}
    st.update(kw)
    return st


def _footer(ops):
    """The ops below the footer's rule."""
    return [o for o in ops if O.bbox(o)[1] >= todo.FOOT_Y - 9]


def _in_box(op):
    x, y, w, h = O.bbox(op)
    fx, fy, fw, fh = todo.FOOTER_BOX
    return fx <= x and x + w <= fx + fw and fy <= y and y + h <= fy + fh


@pytest.mark.parametrize("footer", ["changed", "updated"])
def test_number_left_of_the_icon(footer):
    ops = screens.calendar_ops(DEC12, 720, [], _status(), footer=footer)
    (n,) = [o for o in ops if o[0] == "text" and o[3] == "80%"]
    (foot,) = [o for o in ops if o[0] == "text" and o[1:3] == (L.X0, todo.FOOT_Y - 2)]
    _, x, y, s, style, col, why = n
    assert style == todo.PCT_STYLE == F.FOOT and col == O.BLACK and why == ""  # black: red keeps D-7's meaning
    assert y == foot[2]  # the footer text's line
    assert x + F.text_width(s, style) == todo.BATTERY_X - todo.PCT_GAP
    assert L.X0 + F.text_width(foot[3], foot[4]) + todo.FOOT_GAP <= x
    assert all(_in_box(o) for o in _footer(ops))
    frames = [o for o in ops if o[0] == "frame" and o[1] == todo.BATTERY_X]
    assert len(frames) == 1  # the icon stays


def test_no_reading_no_number_no_icon():
    ops = screens.calendar_ops(DEC12, 720, [], _status(battery_pct=None), footer="changed")
    assert not [o for o in ops if o[0] == "text" and (o[3].endswith("%") or o[3] == "USB")]
    assert not [o for o in _footer(ops) if o[0] in ("frame", "box") and o[1] >= todo.BATTERY_X]


def test_on_usb_says_usb_with_a_full_icon():
    ops = screens.calendar_ops(DEC12, 720, [], _status(battery_pct=100, on_usb=True), footer="changed")
    (n,) = [o for o in ops if o[0] == "text" and o[3] == "USB"]
    assert n[1] + F.text_width("USB", todo.PCT_STYLE) == todo.BATTERY_X - todo.PCT_GAP
    assert not [o for o in ops if o[0] == "text" and o[3].endswith("%")]
    fill = [o for o in ops if o[0] == "box" and o[1] == todo.BATTERY_X + 4]
    assert fill and fill[0][3] == 27  # level 4 of 4


def test_hash_follows_the_number_not_the_noise():
    def h(**kw):
        return O.render_hash(screens.calendar_ops(DEC12, 720, [], _status(**kw), footer="changed"))

    assert h(battery_pct=78) == h(battery_pct=80) == h(battery_pct=82)  # all "80%"
    assert h(battery_pct=77) != h(battery_pct=78)  # 75% vs 80%
    assert h(battery_pct=100) != h(battery_pct=100, on_usb=True)
    assert h(on_usb=False) == h()  # a missing on_usb is False


def test_demo_footer_order():
    """Right to left: icon, number, DEMO tag, text; nothing touching."""
    ops = screens.calendar_ops(DEC12, 720, [], _status(battery_pct=100), footer="changed", demo=True)
    (n,) = [o for o in ops if o[0] == "text" and o[3] == "100%"]
    (tag,) = [o for o in ops if o[0] == "box" and o[-1] == "demo"]
    (foot,) = [o for o in ops if o[0] == "text" and o[1:3] == (L.X0, todo.FOOT_Y - 2)]
    assert tag[1] + tag[3] + todo.DEMO_GAP == n[1]
    assert L.X0 + F.text_width(foot[3], foot[4]) + todo.FOOT_GAP <= tag[1]
    assert foot[3] == "Changed 7:00 AM"
    assert all(_in_box(o) for o in _footer(ops))


# ---------------------------------------------------------------- every footer fits


def _widest(clock_24h, style, n=4):
    """The n widest times of day (by the real metrics), plus a few ordinary ones."""
    mins = sorted(range(1440), key=lambda m: -F.text_width(L.hhmm_12(m, clock_24h), style))[:n]
    return sorted(set(mins + [0, 5, 7 * 60, 12 * 60, 18 * 60, 23 * 60 + 59]))


def _changed_statuses(clock_24h):
    """(status, today, now_min) for 'Changed <time>', 'Changed <Wkd> <time>'
    (every weekday) and 'Changed <Mon d>', at the widest times."""
    now_min = 23 * 60 + 59
    day0 = M.days_from_civil(*DEC12)
    updated = day0 * 86400 + now_min * 60  # local = UTC here
    out = []
    for ago in list(range(7)) + [7, 20, 300]:
        for m in _widest(clock_24h, F.FOOT_LONG) + _widest(clock_24h, F.FOOT):
            ch = (day0 - ago) * 86400 + m * 60
            if ch <= updated:
                out.append(_status(updated_at=updated, changed_at=ch))
    return out, now_min


def _updated_statuses(clock_24h):
    out = []
    for now_min in _widest(clock_24h, F.FOOT_LONG, 3):
        for nxt in _widest(clock_24h, F.FOOT_LONG, 3):
            st = _status(next_wake="%02d:%02d" % divmod(nxt, 60))
            out.append((st, now_min))
    return out


LABELS = [dict(battery_pct=100), dict(battery_pct=100, on_usb=True), dict(battery_pct=5),
          dict(battery_pct=None)]


def _check(footer, st, today, now_min, clock_24h, demo):
    ops = todo.footer_ops(today, now_min, st, footer, clock_24h, demo)
    texts = todo.footer_texts(today, now_min, st, footer, clock_24h)
    (foot,) = [o for o in ops if o[0] == "text" and o[1:3] == (L.X0, todo.FOOT_Y - 2)]
    others = [o for o in ops if o is not foot]
    right = min(O.bbox(o)[0] for o in others) if others else todo.BATTERY_X
    assert L.X0 + F.text_width(foot[3], foot[4]) + todo.FOOT_GAP <= right, foot
    assert all(_in_box(o) for o in ops)
    assert foot[4] in (F.FOOT, F.FOOT_LONG)
    return "full" if foot[3] == texts[0] else "short" if foot[3] == texts[-1] else "cut"


@pytest.mark.parametrize("clock_24h", [False, True])
@pytest.mark.parametrize("label", range(len(LABELS)))
def test_changed_footer_never_cut(clock_24h, label):
    """D-40's footer (the one the badge draws): always whole, with "Changed",
    at 18 px; in demo mode too for today's times (the demo list changes every
    day), and at worst without "Changed" for an older one."""
    sts, now_min = _changed_statuses(clock_24h)
    for st in sts:
        st.update(LABELS[label])
        assert _check("changed", st, DEC12, now_min, clock_24h, False) == "full"
        ops = todo.footer_ops(DEC12, now_min, st, "changed", clock_24h)
        assert [o for o in ops if o[1:3] == (L.X0, todo.FOOT_Y - 2)][0][4] == F.FOOT
        kind = _check("changed", st, DEC12, now_min, clock_24h, True)
        if st["changed_at"] >= st["updated_at"] - now_min * 60:  # today
            assert kind == "full"
        else:
            assert kind in ("full", "short")


@pytest.mark.parametrize("clock_24h", [False, True])
@pytest.mark.parametrize("label", range(len(LABELS)))
def test_updated_footer(clock_24h, label):
    """D-37's footer (only with partial updates on): whole with a 24-hour clock;
    without "Updated" with a 12-hour one, never cut. With the DEMO tag too it
    may be cut (partial updates and demo mode together)."""
    for st, now_min in _updated_statuses(clock_24h):
        st.update(LABELS[label])
        kind = _check("updated", st, DEC12, now_min, clock_24h, False)
        if clock_24h or st["battery_pct"] is None:
            assert kind == "full"
        else:
            assert kind in ("full", "short")
        _check("updated", st, DEC12, now_min, clock_24h, True)  # no overlap, inside the box


def test_footer_fit_order():
    room = 200
    long_ = "Updated 12:00 PM %s Next 12:05 AM" % F.DOT
    short = "12:00 PM %s Next 12:05 AM" % F.DOT
    s, style = todo.footer_fit([long_, short], room)
    assert s == short and F.text_width(s, style) <= room
    s, style = todo.footer_fit([long_, short], 40)
    assert s.endswith(F.ELLIPSIS) and style == F.FOOT_LONG and F.text_width(s, style) <= 40
    assert todo.footer_fit(["Changed 7:00 AM"], 300) == ("Changed 7:00 AM", F.FOOT)


# ---------------------------------------------------------------- main.shown_pct


def test_shown_pct_steps_and_direction():
    from main import shown_pct

    assert shown_pct(None, 80) is None
    assert shown_pct(78, None) == 80  # first reading: to the nearest 5
    assert shown_pct(76, 80) == 75  # down a step at once
    assert shown_pct(82, 80) == 80
    assert shown_pct(89, 80) == 80  # up by less than BAT_UP: noise or recovery, held
    assert shown_pct(90, 80) == 90  # up by 10: charged while it slept
    assert shown_pct(91, 80) == 90
    assert shown_pct(100, 40, usb=True) == 100  # on USB
    assert shown_pct(72, 100, usb=False) == 70  # unplugged: the cell's own reading
    assert shown_pct(73, 72) == 70  # a whole % saved before D-56 is put on a step


def test_shown_pct_noise_never_flickers():
    """Readings wobbling across a step boundary give one number."""
    import random

    from main import shown_pct

    rnd = random.Random(56)
    for centre in range(10, 100):
        prev = None
        seen = []
        level = centre
        for _ in range(60):  # 15 days of 4 wakes, discharging slowly, +-3 % of noise
            level -= 0.05
            prev = shown_pct(int(round(level + rnd.uniform(-3, 3))), prev)
            seen.append(prev)
        assert seen == sorted(seen, reverse=True), centre  # only ever goes down
        changes = sum(1 for a, b in zip(seen, seen[1:]) if a != b)
        assert changes <= 2, (centre, seen)


# ---------------------------------------------------------------- the wake


def test_wake_passes_the_number_and_usb(env):  # noqa: F811
    env.power.bat = {"mv": 4330, "pct": 100, "usb": True}
    env.wake("timer")
    st = env.drawn[-1]["status"]
    assert st["on_usb"] is True and st["battery_pct"] == 100
    assert "USB" in [o[3] for o in env.drawn[-1]["ops"] if o[0] == "text"]

    env.power.bat = {"mv": 3920, "pct": 67, "usb": False}
    env.now["t"] += 3600
    env.wake("timer")
    st = env.drawn[-1]["status"]
    assert st["on_usb"] is False and st["battery_pct"] == 65
    assert "65%" in [o[3] for o in env.drawn[-1]["ops"] if o[0] == "text"]
    assert json.loads(env.fs[env.main.STATE_PATH])["bat_pct"] == 65

    env.power.bat = {"mv": 3930, "pct": 69, "usb": False}  # noise up: same screen, panel untouched
    env.now["t"] += 3600
    assert env.wake("timer") == []
    assert json.loads(env.fs[env.main.STATE_PATH])["bat_pct"] == 65

    env.power.bat = {"mv": 3900, "pct": 62, "usb": False}  # a step down: redrawn
    env.now["t"] += 3600
    (u,) = env.wake("timer")
    assert u[2] == "full" and env.drawn[-1]["status"]["battery_pct"] == 60
