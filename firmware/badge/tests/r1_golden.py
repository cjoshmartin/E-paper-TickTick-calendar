#!/usr/bin/env python3
"""R1's golden images: every screen drawn from the fixtures (CPython driver).

    python firmware/badge/tests/r1_golden.py            # render in the simulator, write tests/golden/
    python firmware/badge/tests/r1_golden.py --check    # render, compare with tests/golden/ (exit 1 on a diff)
    python firmware/badge/tests/r1_golden.py --sync-fonts   # only copy data/fonts/*.bin into the sim (R3)

Needs the lv_micropython simulator (firmware/sim/SIMULATOR.md): set
LV_MICROPYTHON, or it uses the calendar checkout's build. Each case is drawn
by the real cal/screens code in the sim (tests/r1_simrun.py runs
tests/r1_golden_job.py), the framebuffers are saved and turned into palette
PNGs the way `tools/badge.py fbdump` does. tests/golden/manifest.json keeps
each case's render hash; test_r1_golden.py checks the hashes on the host.

CASES is also what the host tests and the board timing script use.
"""

import json
import os
import subprocess
import sys

TESTS = os.path.dirname(os.path.abspath(__file__))
BADGE = os.path.dirname(TESTS)
REPO = os.path.dirname(os.path.dirname(BADGE))
GOLDEN = os.path.join(TESTS, "golden")
FIXTURES = os.path.join(TESTS, "fixtures")

DEC12 = [2026, 12, 12]
NOON = 720


def _fx(name):
    with open(os.path.join(FIXTURES, name + ".json")) as f:
        return json.load(f)


def cases():
    """[(name, call, args)] for every golden screen. `call` is a C-4 function."""
    st = _fx("status_example")
    off = _fx("status_offline")
    dec = _fx("tasks_dec2026")["tasks"]
    aug_status = dict(st, updated_at=1818259200, changed_at=1818259200)  # 2027-08-14 12:00 EDT
    return [
        ("screen-01-calendar", "calendar", [DEC12, NOON, dec, st]),
        ("screen-02-calendar-offline", "calendar", [DEC12, NOON, dec, off]),
        ("screen-03-wifi-setup", "wifi_setup", ["Calendar-3F2", "48213907", None]),
        ("screen-04-wifi-setup-fallback", "wifi_setup",
         ["Calendar-3F2", "48213907", "Couldn't join Martin-Home on 3 wakes in a row"]),
        ("screen-05-connect-ticktick", "connect_ticktick",
         ["http://192.168.4.1/ticktick", None]),
        ("screen-06-low-battery", "low_battery", [[2026, 12, 12, 12, 0], 6]),
        ("screen-07-calendar-light-month", "calendar", [DEC12, NOON, _fx("tasks_light_month")["tasks"], st]),
        ("extra-overflow", "calendar", [DEC12, NOON, _fx("tasks_overflow")["tasks"], st]),
        ("extra-long-titles", "calendar", [DEC12, NOON, _fx("tasks_long_titles")["tasks"], st]),
        ("extra-month-6-rows", "calendar", [[2027, 8, 14], NOON, _fx("tasks_month_6_rows")["tasks"], aug_status]),
        ("extra-empty", "calendar", [DEC12, NOON, [], dict(st, battery_pct=None)]),
        ("extra-footer-changed", "calendar_changed", [DEC12, NOON, dec, st]),
        ("extra-busy-days", "calendar", [DEC12, NOON, busy_tasks(), dict(st, battery_pct=5)]),
    ] + x1_cases(st, dec, aug_status) + r4_cases(st, dec) + d1_cases(st, dec) \
        + g1_cases(st, dec, aug_status) + b1_cases(st, dec)


def b1_cases(st, dec):
    """B1 (D-56): the battery's number next to the icon, on the screen the
    badge draws (D-40's "Changed" footer, the weather box): on battery, on USB,
    and demo mode's tightest footer (100% and the DEMO tag)."""
    box = {"city": "Perth", "now": "86\u00b0", "at": "12:00 PM", "high": "93\u00b0", "low": "79\u00b0",
           "icon": "sun", "unit": "F", "note": None}
    from cal import events as E

    main = r4_main_tasks(dec)
    return [
        ("b1-battery", "calendar_events", [DEC12, NOON, main, dict(st, battery_pct=78), box, None, False]),
        ("b1-usb", "calendar_events", [DEC12, NOON, main, dict(st, battery_pct=100, on_usb=True), box, None,
                                       False]),
        ("b1-demo-100", "calendar_events", [DEC12, NOON, dec, dict(st, battery_pct=100), dict(box, city="Outside"),
                                            E.demo_events(DEC12), True]),
    ]


def g1_cases(st, dec, aug_status):
    """G1 (D-55): multi-day all-day events as red bars across the grid, with the
    weather box (D-40's "Changed" footer, as on the badge). A 5-row month (2
    lanes, a "+1", a bar across today, one from last month and one into next
    month, a long title cut), a 6-row month (1 lane), a 4-row month (2 lanes),
    and demo mode's sample events. Every title is made up."""
    box = {"city": "Perth", "now": "86\u00b0", "at": "12:00 PM", "high": "93\u00b0", "low": "79\u00b0",
           "icon": "sun", "unit": "F", "note": None}
    ev = lambda n: _fx("events/events_" + n)["events"]  # noqa: E731
    feb_status = dict(st, updated_at=1802278800, changed_at=1802278800)  # 2027-02-10 12:00 EST
    from cal import events as E

    return [
        ("g1-events", "calendar_events", [DEC12, NOON, dec, st, box, ev("dec2026"), False]),
        ("g1-events-6-rows", "calendar_events", [[2027, 8, 14], NOON, _fx("tasks_month_6_rows")["tasks"],
                                                 aug_status, dict(box, icon="cloud"), ev("aug2027"), False]),
        ("g1-events-4-rows", "calendar_events", [[2027, 2, 10], NOON, [], feb_status, dict(box, icon="snow"),
                                                 ev("feb2027"), False]),
        ("g1-demo", "calendar_events", [DEC12, NOON, dec, st, dict(box, city="Outside"),
                                        E.demo_events(DEC12), True]),
    ]


def d1_cases(st, dec):
    """D1 (D-54): demo mode: the sample tasks, the weather box's city hidden
    ("Outside"), the footer's DEMO tag (D-40's "Changed" footer, as on the badge)."""
    box = {"city": "Outside", "now": "86\u00b0", "at": "12:00 PM", "high": "93\u00b0", "low": "79\u00b0",
           "icon": "sun", "unit": "F", "note": None}
    return [
        ("d1-demo", "calendar_demo", [DEC12, NOON, dec, st, box]),
        ("d1-demo-not-found", "calendar_demo", [DEC12, NOON, dec, st, dict(box, city="the city",
                                                                         note="not_found")]),
    ]


# R4 (D-48): the main screen's sample with one long title, as in
# docs/design/screen-01-calendar.png (the frozen fixture keeps the short one).
MAIN_LONG_TITLE = "Renew car registration and book the emissions test"


def r4_main_tasks(dec):
    return [dict(t, title=MAIN_LONG_TITLE) if t["title"] == "Renew car registration" else t for t in dec]


def r4_wrap_tasks():
    """Long titles that all fit when wrapped: a word break, a title with no
    spaces, accents and an emoji, a long checklist item, an undated task."""
    def t(tid, title, due, time=None, priority=0, items=()):
        return {"id": tid, "title": title, "due": due, "time": time, "priority": priority,
                "list": "Inbox", "items": list(items)}
    return [
        t("w1", "Renew the car registration at the DMV before the sticker runs out and bring the insurance card",
          "2026-11-30", priority=5),
        t("w2", "Supercalifragilisticexpialidociousantidisestablishmentarianism", "2026-12-12", "08:15"),
        t("w3", "Pack for the trip", "2026-12-12", items=[
            "Passport, boarding passes, and the printed hotel confirmation", "Chargers"]),
        t("w4", "Caf\u00e9 \u2615 with Zo\u00eb and Jos\u00e9 \U0001f389 \u2014 bring the cr\u00e8me br\u00fbl\u00e9e",
          "2026-12-13", "10:00"),
        t("w5", "Call the bank about the duplicate charge on the card statement", "2026-12-18", "23:59", 5),
        t("w6", "An undated task with a title long enough to need a second line", None),
    ]


def r4_some_tasks():
    """More long titles than the spare height can wrap: the top ones wrap, the
    rest stay cut, and `+ N more` is what it was with one-line titles."""
    out = []
    for i in range(16):
        title = ("Long task number %d with a title that needs a second line" if i % 2 == 0
                 else "Short task %d") % (i + 1)
        out.append({"id": "s%d" % i, "title": title, "due": "2026-12-%02d" % (12 + i // 4), "time": None,
                    "priority": 0, "list": "Inbox", "items": []})
    return out


def r4_cases(st, dec):
    with open(os.path.join(FIXTURES, "ticktick", "expected.json")) as f:
        tt = json.load(f)["tasks"]
    return [
        ("r4-main-wrapped", "calendar", [DEC12, NOON, r4_main_tasks(dec), st]),
        ("r4-wrap-all", "calendar", [DEC12, NOON, r4_wrap_tasks(), st]),
        ("r4-wrap-some", "calendar", [DEC12, NOON, r4_some_tasks(), st]),
        ("r4-ticktick", "calendar", [[2026, 12, 13], NOON, tt, st]),
    ]


def x1_cases(st, dec, aug_status):
    """X1: the weather box (cal/screens/wbox.py) in a 5-row and a 6-row month,
    each icon, stale data and a city that wasn't found."""
    def box(**kw):
        b = {"city": "Perth", "now": "86\u00b0", "at": "12:00 PM", "high": "93\u00b0", "low": "79\u00b0",
             "icon": "sun", "unit": "F", "note": None}
        b.update(kw)
        return b

    aug = _fx("tasks_month_6_rows")["tasks"]
    out = [
        ("x1-weather", "calendar_weather", [DEC12, NOON, dec, st, box()]),
        ("x1-weather-6-rows", "calendar_weather", [[2027, 8, 14], NOON, aug, aug_status,
                                                   box(city="Chicago", now="-12\u00b0", high="102\u00b0",
                                                       low="-5\u00b0", icon="snow")]),
        ("x1-weather-stale", "calendar_weather", [DEC12, NOON, dec, st,
                                                  box(now=None, at=None, high=None, low=None, icon=None)]),
        ("x1-weather-yesterday", "calendar_weather", [DEC12, NOON, dec, st,
                                                      box(at="Fri 6:00 PM", high=None, low=None, icon=None)]),
        ("x1-weather-not-found", "calendar_weather", [DEC12, NOON, dec, st,
                                                      box(city="Xyzzyqqville", note="not_found")]),
        ("x1-weather-long-city", "calendar_weather", [DEC12, NOON, dec, st,
                                                      box(city="Llanfairpwllgwyngyll and Bogota", now="30\u00b0",
                                                          high="34\u00b0", low="26\u00b0", unit="C",
                                                          icon="storm")]),
    ]
    for kind in ("cloud", "rain", "fog"):
        out.append(("x1-icon-" + kind, "calendar_weather", [DEC12, NOON, dec, st, box(icon=kind)]))
    return out


def busy_tasks():
    """Six tasks today and five on the 16th: the grid's "+" (white on today's red)."""
    out = []
    for day, n in (("2026-12-12", 6), ("2026-12-16", 5)):
        for i in range(n):
            out.append({"id": "busy-%s-%d" % (day, i), "title": "Busy task %d on %s" % (i + 1, day[8:]),
                        "due": day, "time": None, "priority": 5 if i == 0 else 0, "list": "Inbox", "items": []})
    return out


def ops_for(call, args):
    """The ops of a case, on the host."""
    from cal import screens

    if call == "calendar_changed":
        return screens.calendar_ops(*args, footer="changed")
    if call == "calendar_weather":  # X1
        return screens.calendar_ops(*args[:4], footer="updated", weather=args[4])
    if call == "calendar_demo":  # D1
        return screens.calendar_ops(*args[:4], footer="changed", weather=args[4], demo=True)
    if call == "calendar_events":  # G1
        return screens.calendar_ops(*args[:4], footer="changed", weather=args[4], events=args[5], demo=args[6])
    if call == "calendar":  # explicit, so the images don't follow R2's switch
        return screens.calendar_ops(*args, footer="updated")
    return getattr(screens, call + "_ops")(*args)


def _lv_micropython():
    p = os.environ.get("LV_MICROPYTHON")
    if p:
        return p
    for root in (REPO, os.path.dirname(os.path.dirname(REPO))):  # worktree -> calendar checkout
        c = os.path.join(root, "firmware/sim/lv_micropython/ports/unix/build-lvgl/micropython")
        if os.path.exists(c):
            return c
    return None


def sync_sim_fonts():
    """Copy firmware/badge/data/fonts/*.bin into the simulator's /data/fonts (R3).
    The sim only copies files that are missing there, so a regenerated font
    would otherwise stay stale."""
    src = os.path.join(BADGE, "data", "fonts")
    dst = os.path.join(REPO, "firmware/sim/data/fonts")
    os.makedirs(dst, exist_ok=True)
    for f in sorted(os.listdir(src)):
        if not f.endswith(".bin"):
            continue
        with open(os.path.join(src, f), "rb") as fh:
            data = fh.read()
        p = os.path.join(dst, f)
        if not os.path.exists(p) or open(p, "rb").read() != data:
            with open(p, "wb") as fh:
                fh.write(data)


def render_in_sim(cs):
    """Render the cases in the simulator; returns {name: (black, red, hash, ms)}."""
    lvm = _lv_micropython()
    if not lvm:
        raise RuntimeError("no lv_micropython simulator: set LV_MICROPYTHON")
    data = os.path.join(REPO, "firmware/sim/data")
    os.makedirs(data, exist_ok=True)
    sync_sim_fonts()
    with open(os.path.join(data, "r1_spec.json"), "w") as f:
        json.dump(cs, f)
    env = dict(os.environ, SDL_VIDEODRIVER="dummy")
    r = subprocess.run([lvm, "-X", "heapsize=96M", os.path.join(TESTS, "r1_simrun.py"),
                        os.path.join(REPO, "firmware/sim/sim.py"), os.path.join(TESTS, "r1_golden_job.py")],
                       capture_output=True, text=True, env=env, timeout=600)
    out = {}
    for line in r.stdout.splitlines():
        if line.startswith("R1CASE "):
            _, name, h, ms = line.split()
            with open(os.path.join(data, "r1_golden", name + ".bin"), "rb") as f:
                raw = f.read()
            out[name] = (raw[:80640], raw[80640:], h, int(ms))
        elif line.startswith("R1WIDTHS ") and line != "R1WIDTHS 0":
            raise RuntimeError("fonts.text_width() differs from LVGL's:\n" + r.stdout[-3000:])
    if len(out) != len(cs):
        raise RuntimeError("simulator run failed:\n" + r.stdout[-3000:] + r.stderr[-3000:])
    return out


def main(argv):
    sys.path.insert(0, BADGE)
    sys.path.insert(0, os.path.join(REPO, "tools"))
    import badge  # tools/badge.py: planes_to_png

    if "--sync-fonts" in argv:
        sync_sim_fonts()
        return 0
    check = "--check" in argv
    cs = cases()
    got = render_in_sim(cs)
    os.makedirs(GOLDEN, exist_ok=True)
    manifest = {}
    bad = 0
    from cal.screens import ops as O

    for name, call, args in cs:
        black, red, h, ms = got[name]
        host_h = O.render_hash(ops_for(call, args))
        if host_h != h:
            print("%s: hash differs between the host (%s) and MicroPython (%s)" % (name, host_h, h))
            bad += 1
        manifest[name] = {"call": call, "hash": h}
        path = os.path.join(GOLDEN, name + ".png")
        if check:
            tmp = path + ".new.png"
            badge.planes_to_png(black, red, tmp)
            diff = _diff(path, tmp)
            os.remove(tmp)
            print("%-34s %s  %4d ms in the sim  %s" % (name, h, ms, "same" if not diff else "%d px differ" % diff))
            bad += bool(diff)
        else:
            badge.planes_to_png(black, red, path)
            print("%-34s %s  %4d ms in the sim  -> %s" % (name, h, ms, os.path.relpath(path, REPO)))
    if not check:
        with open(os.path.join(GOLDEN, "manifest.json"), "w") as f:
            json.dump(manifest, f, indent=1, sort_keys=True)
            f.write("\n")
    return 1 if bad else 0


def _diff(a, b):
    from PIL import Image, ImageChops

    try:
        ia, ib = Image.open(a).convert("RGB"), Image.open(b).convert("RGB")
    except OSError:
        return -1
    d = ImageChops.difference(ia, ib).convert("L").point(lambda v: 255 if v else 0)
    return d.histogram()[255]


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
