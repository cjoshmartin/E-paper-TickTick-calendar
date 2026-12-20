"""The calendar's wake cycle (docs/calendar-plan.md section 2.1), I1.

Every wake is a fresh boot (timer, the update button SW6, RESET, power-on) and
runs this once, top to bottom, then deep-sleeps until the next wake time:

  battery (before Wi-Fi) -> low? charge-me screen, sleep
  setup needed (no Wi-Fi saved, User A held at reset)? -> captive portal
  join Wi-Fi -> fails: failed_wakes += 1, offline bar over the saved list,
                       3rd failure in a row: the portal with a red notice (D-11)
  NTP -> fetch from the task source (config task_source: demo now, T1's
  ticktick later) -> save tasks.json -> the weather (X1: cal/weather.py,
  weather.json; a failure keeps the last one) -> the multi-day events (G1:
  cal/events.py, events.json; a failure keeps the last good ones, never red)
  -> the battery reading to Josh's Google Sheet (B2: cal/sheet.py, with any
  queued ones; a failure keeps them queued, never red) -> Wi-Fi off
  -> draw only if the screen would change
  (D-40: full refresh, else nothing) -> next wake time -> deep sleep

LEDs (D-41): boot.py starts S1's dim blue chase on a button/RESET/power-on
wake; this file ends it with a green (worked) or red (Wi-Fi or fetch failed)
flash. Timer wakes stay dark. lib/epd.py's own debug LEDs (red blink during a
refresh) are muted (mute_driver_leds). A demo-mode toggle ends with two green
blinks (on) or the usual one (off).

Demo mode (D1, D-54; cal/demo_mode.py): User A held on an SW6 wake flips it
(User A on a RESET wake is still Wi-Fi setup). While it's on, the list is the
sample tasks (cal/source_demo.py) and TickTick isn't fetched, the weather box
hides the city, and the footer has a DEMO tag. /data/tasks.json keeps the real
list, so turning it off goes straight back to it (fetched in that same wake).

Dev switches in /data/dev.json (all off by default):
  stay_awake        true: run once, then back to the REPL instead of sleeping
                    (no watchdog either)
  wake_every_min    N: test schedule, a timer wake every N minutes
  demo_offset_s     S: the demo clock, local time = real time + S (the 00:05
                    checks without waiting for midnight)
  demo_tasks_day    "YYYY-MM-DD": pin the demo tasks' dates to that day (by
                    default they move with today)
  portal_timeout_s  S: a shorter setup portal for tests
  partial_updates, partial_cap: R2's switches (cal/screens/refresh.py)
  sheet_off         true: don't POST to the battery Sheet (readings still queue)

The task source hook (T1): source(cfg) picks the module named by task_source;
it needs fetch(now) -> [C-1 task dicts] and connected() -> bool, and raises
contracts.AuthError (no or bad token: need_auth() shows the Connect-TickTick
screen) or contracts.FetchError (offline bar, keep the saved list).

Every wake ends with one summary line in /data/log.txt and in /data/wakes.txt,
and its battery reading goes into the day's line of the battery history
(B2: cal/battlog.py, /data/battery.csv; tools/readlog.py prints them all).

tools/badge.py skips this file once (it writes /data/dev_skip_main, then
resets) to get a clean interpreter without running a wake. Ctrl-C stops it at
any time (back to the REPL; the watchdog, if started, still resets the board
3 min later). Don't soft-reset (Ctrl-D): LVGL's state doesn't survive it, so
this file hard-resets instead.
"""

import gc
import machine
import os
import time

import cal

WDT_MS = 180000  # whole-cycle watchdog; fed between steps
PORTAL_SLACK_S = 300  # the portal may run past its timeout (a join, the refresh)
UNSET_RETRY_S = 3 * 3600  # clock never set (RESET or power loss and no NTP): try again then
LOW_BATT_RETRY_S = 3600  # charge-me shown: look for USB this often
LOW_BATT_HYST = 3  # leave the charge-me screen at threshold + this, or on USB
BAT_STEP = 5  # D-56: the footer's battery % in 5 % steps
BAT_UP = 10  # D-56: on battery the % only goes up for a reading this far above it
WDT_RESET = 3  # machine.WDT_RESET
STATE_PATH = "/data/wake.json"  # list hash, changed_at, last day drawn, battery % shown
WAKES_PATH = "/data/wakes.txt"  # one CSV line per wake (tools/readlog.py)
WAKES_MAX = 32 * 1024
WAKES_FIELDS = ("v", "t", "wake", "ms", "did", "mv", "pct", "usb", "wifi", "fetch",
                "fails", "heap_min", "int_min", "late_s", "rc", "next",
                "weather", "wx_ms",  # v2 (X1): the weather step and its time
                "remote", "rm_ms", "fw",  # v3 (C1): the remote file, its time, the firmware ref
                "events", "ev_ms",  # v4 (G1): the Google Calendar events step and its time
                "shown", "sheet", "sh_ms")  # v5 (B2): the footer's %, the battery Sheet step and its time

# ---------------------------------------------------------------- pure helpers (host-tested)


def leds_for(wake, reset_cause):
    """D-41: LED feedback only when a person started this wake: SW6, RESET or
    power-on (the RESET button reports power-on on the S3). Not a timer, and not
    a watchdog reset."""
    return wake in ("button", "reset", "power_on") and reset_cause != WDT_RESET


def user_a_held():
    """User A (GPIO39) held now. boot.py reads it ~1 to 1.7 s after RESET (or
    SW6); this second look, ~2 s later, catches a finger that came off RESET
    first and User A a moment later, or that pressed User A as the LEDs
    started. On an SW6 wake it means the demo-mode toggle (D-54)."""
    try:
        return machine.Pin(39, machine.Pin.IN, machine.Pin.PULL_UP).value() == 0
    except Exception:
        return False


def setup_needed(setup_requested, wifi_saved):
    """Open the portal before joining: User A held at reset, or no Wi-Fi saved.
    (3 failed wakes opens it after the saved Wi-Fi fails again, in run().)"""
    return bool(setup_requested or not wifi_saved)


def test_next(now, prev_target, every_min):
    """The test schedule's next wake: prev_target + N min (so wakes don't creep
    by the awake time), skipping slots less than a minute away."""
    step = int(every_min * 60)
    t = prev_target if prev_target else now
    t += step
    while t <= now + 60:
        t += step
    return t


def stable_sort(tasks):
    """C-1 order (plan 4.3), keeping the source's order on ties. MicroPython's
    sort isn't stable, so contracts.sort_tasks() can shuffle ties (R1 handoff)."""
    from cal import contracts as C

    keyed = [(C.task_sort_key(t), i) for i, t in enumerate(tasks)]
    keyed.sort()
    return [tasks[i] for _, i in keyed]


def list_hash(tasks):
    """A short hash of what the list says (not when it was fetched)."""
    import hashlib
    import binascii

    rows = [(t.get("id"), t.get("title"), t.get("due"), t.get("time"), t.get("priority"),
             t.get("list"), tuple(t.get("items") or ())) for t in tasks]
    return binascii.hexlify(hashlib.sha256(repr(rows).encode()).digest()[:8]).decode()


def shown_pct(pct, prev, usb=False):
    """The footer's battery % (D-56): in BAT_STEP steps, and on battery it only
    goes down, so ADC noise (on the flat middle of the curve 10 mV is ~3 %)
    can't flip the number, and cost a full refresh, wake after wake. It goes
    up on USB, or when a reading is BAT_UP or more above the number shown
    (charged while the badge slept)."""
    if pct is None:
        return None
    step = lambda p: min(100, (p + BAT_STEP // 2) // BAT_STEP * BAT_STEP)  # noqa: E731
    s = step(pct)
    if usb or prev is None:
        return s
    prev = step(prev)  # also a value saved before D-56 (any whole %)
    return s if s < prev or pct >= prev + BAT_UP else prev


def battery_low(bat, threshold, shown):
    """Below the threshold on battery -> True. Once the charge-me screen is up
    (`shown`) it stays until USB or threshold + LOW_BATT_HYST."""
    if not bat or bat.get("usb") or bat.get("pct") is None:
        return False
    limit = threshold + (LOW_BATT_HYST if shown else 0)
    return bat["pct"] < limit


def wakes_line(s):
    """The /data/wakes.txt CSV line for a summary dict."""
    out = []
    for k in WAKES_FIELDS:
        v = s.get(k)
        if v is None:
            v = ""
        elif v is True:
            v = 1
        elif v is False:
            v = 0
        out.append(str(v).replace(",", ";"))
    return ",".join(out)


def ymd(s):
    from cal import contracts as C

    return C.parse_date(s) if s else None


# ---------------------------------------------------------------- small board helpers


def _ms():
    """ms since the interpreter started (ROM and bootloader time not counted)."""
    try:
        return time.ticks_ms()
    except AttributeError:  # CPython (host tests)
        return int(time.monotonic() * 1000)


def _read_json(path):
    from cal import config

    return config._read_json(path)


def _write_json(path, doc):
    from cal import config

    config._write_json(path, doc)


def load_state():
    st = _read_json(STATE_PATH)
    return st if isinstance(st, dict) else {}


def load_tasks_doc():
    """/data/tasks.json if it's a valid C-1 document, else None (a corrupt file
    is ignored, not fatal)."""
    from cal import contracts as C
    from cal import log

    doc = _read_json(C.TASKS_PATH)
    if doc is None:
        return None
    errs = C.tasks_errors(doc)
    if errs:
        log.warn("tasks", "saved list ignored", err=errs[0])
        return None
    return doc


def mute_driver_leds():
    """lib/epd.py blinks LED 0 red through a whole refresh, green after it, and
    blue while LVGL flushes (debug code from the badge's demo firmware). The
    calendar's LEDs belong to D-41 (cal/power.py), so give lib.led_bar's bar a
    buffer that never reaches the LEDs. lib/ isn't edited (plan 2.2)."""
    try:
        from lib import led_bar

        class _Mute(list):
            def fill(self, v):
                pass

            def write(self):
                pass

        led_bar.leds.leds = _Mute([(0, 0, 0)] * led_bar.NUM_LEDS)
    except Exception as e:
        from cal import log

        log.warn("leds", "couldn't mute lib.led_bar", err=repr(e))


class Watchdog:
    """machine.WDT for the whole cycle (brief item 8), fed between steps. During
    the portal a timer feeds it, but only until a deadline, so a hang there
    still resets the board. Off with stay_awake (the REPL would be reset)."""

    def __init__(self, on):
        self.wdt = machine.WDT(timeout=WDT_MS) if on else None
        self.timer = None
        self.until = 0

    def feed(self):
        if self.wdt:
            self.wdt.feed()

    def _tick(self, _t):
        if _ms() < self.until:  # ticks_ms can't wrap within one wake
            self.feed()

    def hold(self, seconds):
        """Keep it fed for up to `seconds` (a long step such as the portal)."""
        if not self.wdt:
            return
        self.feed()
        self.until = _ms() + int(seconds * 1000)
        self.timer = machine.Timer(2)  # 3 is power's LED timer
        self.timer.init(period=min(10000, WDT_MS // 3), mode=machine.Timer.PERIODIC, callback=self._tick)

    def release(self):
        if self.timer:
            self.timer.deinit()
            self.timer = None
        self.feed()


def _heap():
    """(gc free, internal RAM free) now."""
    gc.collect()
    free = gc.mem_free() if hasattr(gc, "mem_free") else None
    internal = None
    try:
        import esp32

        internal = sum(r[2] for r in esp32.idf_heap_info(esp32.HEAP_DATA) if r[0] < 1 << 20)
    except Exception:
        pass
    return free, internal


# ---------------------------------------------------------------- the task source (T1's hook)


def source(cfg):
    """The task source named by config.json task_source (C-2, C-7):
    "demo" -> cal/source_demo.py; "ticktick" -> cal/ticktick.py (T1)."""
    if cfg.get("task_source") == "ticktick":
        from cal import ticktick

        return ticktick
    from cal import source_demo

    return source_demo


def fetch_tasks(src, cfg, dev, today, demo=False):
    """C-1 task dicts from the source, in contract order. Raises AuthError
    (no token) or FetchError / anything else (keep the saved list). `demo`:
    demo mode's sample tasks (D-54), whatever task_source says."""
    from cal import contracts as C

    if not src.connected():
        raise C.AuthError("not connected")
    arg = today
    if (demo or cfg.get("task_source") != "ticktick") and ymd(dev.get("demo_tasks_day")):
        arg = ymd(dev["demo_tasks_day"])  # demo tasks pinned to a day (dev switch)
    return stable_sort(list(src.fetch(arg)))


def need_auth(src, w):
    """T1's hook: the source has no TickTick token, or it was refused
    (AuthError). Draw the Connect-TickTick screen (R1 screen-05) with the
    source's URLs if it gives them (T1: connect_urls() -> (url, alt_url)), then
    sleep to the next wake like a failed fetch (the saved list stays)."""
    from cal import log

    urls = getattr(src, "connect_urls", None)
    if not urls:
        log.warn("auth", "source not connected and has no connect_urls(): nothing drawn")
        return
    from cal import screens
    from cal.screens import refresh

    h = screens.connect_ticktick(*urls())
    panel(w, refresh.update(h))


# ---------------------------------------------------------------- one wake


class Wake:
    """What this wake did, for the summary line."""

    def __init__(self, wake, reset_cause, leds, wdt):
        self.s = {"v": 5, "wake": wake, "rc": reset_cause, "did": "none", "wifi": "-",
                  "fetch": "-", "fails": 0}
        self.leds = leds
        self.wdt = wdt
        self.toggled = None  # D-54: True/False when this wake turned demo mode on/off
        self.bat = None  # power.battery()'s reading (B2: the history and the Sheet)
        self.heap_min = None
        self.int_min = None
        self.sample()

    def sample(self):
        free, internal = _heap()
        if free is not None:
            self.heap_min = free if self.heap_min is None else min(self.heap_min, free)
        if internal is not None:
            self.int_min = internal if self.int_min is None else min(self.int_min, internal)

    def step(self):
        self.sample()
        self.wdt.feed()

    def note(self, r):
        """refresh.update()'s result."""
        if r:
            self.s["did"] = r.get("did", "none")
            self.s["refresh_ms"] = r.get("ms")

    def summary(self, next_epoch=None):
        from cal import clock, log

        s = self.s
        confirm_update()
        if s.get("did") != "update":  # an update's wake runs again on the new version
            battery_history(self)
        s["t"] = clock.now()
        s["ms"] = _ms()
        s["heap_min"] = self.heap_min
        s["int_min"] = self.int_min
        s["next"] = next_epoch
        log.info("wake", "summary", **{k: s.get(k) for k in WAKES_FIELDS if k != "v"})
        try:
            line = wakes_line(s) + "\n"
            try:
                size = os.stat(WAKES_PATH)[6]
            except OSError:
                size = 0
            if size + len(line) > WAKES_MAX:
                with open(WAKES_PATH) as f:
                    old = f.read()
                old = old[len(old) // 2:]
                old = old[old.find("\n") + 1:]
                _write_json_text(WAKES_PATH, old + line)
            else:
                with open(WAKES_PATH, "a") as f:
                    f.write(line)
        except Exception as e:
            log.warn("wake", "wakes.txt not written", err=repr(e))

    def finish(self, ok, next_epoch):
        """The summary, then D-41's flash (button/RESET wakes only), then sleep.
        Returns only with stay_awake."""
        from cal import power

        self.summary(next_epoch)
        if self.leds:
            if self.toggled is None:
                power.leds_flash(ok)
            else:
                flash_toggle(self.toggled, ok)
        self.wdt.release()
        power.sleep_until(next_epoch)


def sheet_row(w, wifi_up=False):
    """B2: this wake's reading for the battery Sheet (cal.sheet.reading)."""
    from cal import clock, sheet

    t = clock.now() if clock.is_set() else None
    lt = None
    if t is not None:
        y, m, d, hh, mm, _ = clock.local_now(t)
        lt = "%04d-%02d-%02d %02d:%02d" % (y, m, d, hh, mm)
    return sheet.reading(w.bat, w.s.get("shown"), w.s.get("wake"), w.s.get("fw"), t, lt,
                         rssi=sheet.rssi() if wifi_up else None, temp=sheet.chip_temp())


def sheet_step(w):
    """B2 (D-57): POST this wake's battery reading, with any queued ones, to
    Josh's Sheet. Wi-Fi up and the clock set; also in demo mode (battery data
    isn't personal). Never fails the wake, never touches w.s["fetch"] (the
    LEDs) or failed_wakes: a failure keeps the rows queued."""
    try:
        from cal import sheet

        r = sheet.step(sheet_row(w, wifi_up=True))
        w.s["sheet"] = r["did"]
        w.s["sh_ms"] = r["ms"]
    except Exception as e:
        from cal import log

        w.s["sheet"] = "error"
        log.exception("sheet", e)
    w.step()


def battery_history(w):
    """B2: every wake's reading into /data/battery.csv's day line (cal.battlog),
    and, if this wake didn't send to the Sheet, into the Sheet's queue. Never
    raises."""
    try:
        from cal import battlog, clock

        battlog.record(w.bat, w.s.get("shown"), clock.local_now()[:3] if clock.is_set() else None)
        if w.s.get("sheet") is None:
            from cal import sheet

            if sheet.enqueue(sheet_row(w)):
                w.s["sheet"] = "queued"
    except Exception as e:
        try:
            from cal import log

            log.warn("battery", "history step failed", err=repr(e)[:80])
        except Exception:
            pass


def flash_toggle(on, ok):
    """D-54: the end of a demo-mode toggle wake. On: two short green blinks;
    off: the usual green flash; red if Wi-Fi or the fetch failed."""
    from cal import demo_mode, power

    for i, (good, ms) in enumerate(demo_mode.flash_pattern(on, ok)):
        if i and hasattr(time, "sleep_ms"):  # (CPython host tests: no gap)
            time.sleep_ms(demo_mode.BLINK_GAP_MS)
        if ms:
            power.leds_flash(good, ms=ms)
        else:
            power.leds_flash(good)


def demo_toggle(w, now):
    """D-54: flip demo mode (User A + SW6) and save it to flash. Returns
    whether it's on now; a failed write leaves it as it was."""
    from cal import demo_mode, log

    try:
        on = demo_mode.toggle(now)
    except Exception as e:
        log.exception("demo", e)
        return demo_mode.is_on(demo_mode.load())
    w.toggled = on
    w.s["demo"] = "on" if on else "off"
    log.info("demo", "toggled (User A + SW6)", on=on)
    return on


def _write_json_text(path, text):
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        f.write(text)
    os.rename(tmp, path)


def next_wake(dev, now_real, offset, clock_ok, cfg=None):
    """(real epoch to wake at, local "HH:MM" for the footer). `cfg`: this
    wake's config, remote overrides included (C1: wake_times)."""
    from cal import clock, power

    every = dev.get("wake_every_min")
    if isinstance(every, (int, float)) and not isinstance(every, bool) and every > 0:
        prev = power.rtc_get("_wake_at") if power.wake_reason() == "timer" else None
        t = test_next(now_real, prev, every)
    elif not clock_ok:
        t = now_real + UNSET_RETRY_S
    else:
        wt = cfg.get("wake_times") if cfg else None
        t = clock.next_wake(now_real + offset, wake_times=wt, rule_text=clock.rule(cfg) if cfg else None) - offset
    return t, clock.hhmm(t + offset)


def portal(w, notice=None, dev=None):
    """The captive portal (W1), watchdog held for its length.

    LEDs (D-41 as amended 2026-12-13: "keep doing something until the screen
    has finished updating"): on a person's wake the chase keeps running while
    the setup screen is drawn and refreshed, then a green (or red) flash, then
    dark while the portal waits for the phone. W1's screen.refresh() is wrapped
    for that (no W1 file is changed).

    The setup screen stays on the panel after a timeout (its footer says how to
    open setup again), so a later portal with the same notice doesn't redraw it
    (RTC key setup_shown; any other screen clears it)."""
    from cal import contracts as C
    from cal import log, portal as P, power

    timeout = (dev or {}).get("portal_timeout_s") or C.PORTAL_TIMEOUT_S
    key = notice or ""
    draw = power.rtc_get("setup_shown") != key
    if w.leds:
        if draw:
            chase_through_setup_refresh()
        else:
            power.leds_busy(False)  # nothing to draw: dark while it waits
    w.wdt.hold(timeout + PORTAL_SLACK_S)
    try:
        result = P.run(timeout_s=timeout, notice=notice, draw=draw)
    finally:
        w.wdt.release()
    if draw:
        power.rtc_set("setup_shown", key)
    w.s["portal"] = result
    log.info("portal", "result", result=result, notice=bool(notice), drawn=draw)
    w.sample()
    return result


def chase_again(w):
    """The wake carries on after a portal: the chase again while it fetches and
    draws the calendar."""
    from cal import power

    if w.leds:
        power.leds_busy(True)


def chase_through_setup_refresh():
    """Wrap W1's async screen.refresh() so the LED chase ends with a flash once
    the setup screen's panel refresh has finished (green), or failed (red)."""
    from cal import log, power
    from cal.portal import screen

    stock = getattr(screen, "_i1_stock_refresh", None) or screen.refresh
    screen._i1_stock_refresh = stock

    async def refresh():
        ok = False
        try:
            await stock()
            ok = True
        finally:
            try:
                power.leds_flash(ok)
                log.info("leds", "setup screen drawn: flash", ok=ok)
            except Exception:
                pass

    screen.refresh = refresh


def weather_step(w, cfg, now_real, local=None):
    """X1: the weather (Wi-Fi up, clock set), after the tasks. Never fails the
    wake and never touches w.s["fetch"] (the LEDs' green/red) or failed_wakes:
    a failure keeps the last /data/weather.json."""
    try:
        from cal import weather

        from cal import remote

        # where the weather is for goes back to config.json, or, for the remote
        # file's city, to remote_state.json (C1): never a remote override
        r = weather.update(cfg, now_real, save_cfg=lambda c: remote.save_place(c, local))
        w.s["weather"] = r["did"]
        w.s["wx_ms"] = r["ms"]
    except Exception as e:  # update() doesn't raise; an import or memory error might
        from cal import log

        w.s["weather"] = "error"
        log.exception("weather", e)
    w.step()


def events_step(w, today, now_real):
    """G1 (D-55): the Google Calendar events, after the tasks and the weather.
    Like the weather, it never fails the wake and never touches w.s["fetch"]
    (the LEDs' green/red) or failed_wakes: a failure keeps the last good
    /data/events.json. No link saved: nothing fetched (and no bars)."""
    try:
        from cal import events

        r = events.update(today, now_real, feed_wdt=w.wdt.feed)
        w.s["events"] = r["did"]
        w.s["ev_ms"] = r["ms"]
    except Exception as e:  # update() doesn't raise; an import or memory error might
        from cal import log

        w.s["events"] = "error"
        log.exception("events", e)
    w.step()


def events_for_screen(today, demo=False):
    """The C-9 events the grid draws: demo mode's made-up ones (D-54: the real
    ones stay hidden), else /data/events.json (this wake's or the last good),
    else None (no bars)."""
    try:
        from cal import events

        if demo:
            return events.demo_events(today)
        if not events.connected():
            return None
        doc = events.load_events()
        return doc["events"] if doc else None
    except Exception as e:
        from cal import log

        log.exception("events", e)
        return None


def weather_box(cfg, now_real, offset, demo=False):
    """What the weather box shows (cal.weather.box()), or None to leave the
    space empty. The data comes from /data/weather.json (this wake's fetch or
    the last one). `demo` (D-54): the city is hidden (cal.demo_mode)."""
    try:
        from cal import clock, weather

        b = weather.box(weather.load_weather(), cfg, now_real, lambda e: clock.local_now(e + offset),
                        cfg.get("clock_24h", False))
        if demo:
            from cal import demo_mode

            b = demo_mode.mask_weather(b)
        from cal import log

        log.info("weather", "box", line=weather.box_line(b))
        return b
    except Exception as e:
        from cal import log

        log.exception("weather", e)
        return None


def remote_cfg(local):
    """C1: config.json with the remote file's overrides (the last ones
    fetched) on top. Falls back to config.json alone."""
    try:
        from cal import remote

        return remote.current(local)
    except Exception as e:
        from cal import log

        log.exception("remote", e)
        return local


def confirm_update():
    """C1: a wake that gets this far keeps a newly installed version
    (fwguard's trial ends). Never raises."""
    try:
        import fwguard

        ref = fwguard.confirm()
        if ref:
            from cal import log

            log.info("firmware", "kept: this version finished a wake", ref=ref)
    except Exception as e:
        print("confirm_update:", repr(e))


def remote_step(w, local, dev, bat, now_real):
    """C1, right after Wi-Fi and the clock: read remote/badge.json, then
    install a firmware build if its line asks for one (stage, then reset:
    fwguard.py swaps it in on the way up and this wake runs again on the new
    version). Never fails the wake. -> this wake's config."""
    try:
        from cal import log, remote

        r = remote.check(dev)
        w.s["remote"] = r["did"]
        w.s["rm_ms"] = r["ms"]
        w.step()
        staged, _ = remote.firmware_step(r["ov"], now_real, button=w.leds, bat=bat, feed=w.step,
                                         carry={"wake": w.s["wake"], "leds": w.leds})
        if staged:
            w.s["did"] = "update"
            w.summary(None)
            log.flush()
            wifi_off()
            machine.reset()
    except Exception as e:
        from cal import log

        w.s["remote"] = "error"
        log.exception("remote", e)
    w.step()
    return remote_cfg(local)


def installed_ref():
    """C1: the firmware ref /cal/version.json names (tools/deploy.py or a
    remote install writes it), or None."""
    try:
        from cal import remote

        return (remote.installed() or {}).get("ref")
    except Exception:
        return None


def wifi_off():
    try:
        from cal import wifi

        wifi.off()
    except Exception:
        pass


def remote_refresh_due():
    try:
        from cal import remote

        return remote.refresh_due()
    except Exception:
        return False


def remote_refreshed():
    try:
        from cal import remote

        remote.mark_refreshed()
    except Exception as e:
        from cal import log

        log.exception("remote", e)


def panel(w, r):
    """refresh.update()'s result: note it; the setup screen is gone."""
    from cal import power

    w.note(r)
    if r and r.get("did") != "none":
        power.rtc_set("setup_shown", None)


def run():
    from cal import clock, config, log, power, wifi
    from cal import contracts as C

    boot = cal.BOOT
    why = power.wake_reason()
    rc = boot.get("reset_cause")
    leds = bool(boot.get("leds"))
    bat = power.battery()  # before any Wi-Fi: GPIO14 is on ADC2
    dev = config.load_dev()
    stay = bool(dev.get("stay_awake"))
    w = Wake(why, rc, leds, Watchdog(not stay))
    w.bat = bat
    if bat:
        w.s.update(mv=bat["mv"], pct=bat["pct"], usb=bat["usb"])
    w.s["fw"] = installed_ref()
    mute_driver_leds()

    cfg = config.load_config()
    rule = clock.rule(cfg)
    if rule != cfg["tz_posix"] and rule != "UTC0":
        # tz_posix saved before S1 (or by hand) disagrees with tz_name's rule:
        # keep the file honest (clock.rule() already prefers the name)
        log.info("config", "tz_posix rewritten from tz_name", tz_name=cfg["tz_name"], was=cfg["tz_posix"],
                 now=rule)
        cfg["tz_posix"] = rule
        config.save_config(cfg)
    local = cfg
    cfg = remote_cfg(local)  # C1: the remote file's overrides (from the last fetch)
    offset = dev.get("demo_offset_s") or 0
    if not isinstance(offset, int):
        offset = 0
    st = load_state()
    # D-56: the footer's %, decided once (the screen, the history and the Sheet use it)
    w.s["shown"] = shown_pct(bat["pct"] if bat else None, st.get("bat_pct"), bool(bat and bat["usb"]))
    failed = power.rtc_get("failed_wakes", 0) or 0

    # ---- what User A means on this wake (D-54): + SW6 flips demo mode, + RESET is setup
    from cal import demo_mode

    action = demo_mode.wake_action(why, boot.get("setup_requested"), user_a_held)
    demo = demo_toggle(w, clock.now()) if action == "toggle" else demo_mode.is_on(demo_mode.load())
    log.info("wake", "start", wake=why, leds=leds, setup_requested=boot.get("setup_requested"),
             failed_wakes=failed, task_source=cfg["task_source"], stay_awake=stay,
             every_min=dev.get("wake_every_min"), demo_offset_s=offset or None, demo=demo)

    # ---- low battery (D-31): the charge-me screen once, then sleep until USB
    shown = bool(power.rtc_get("low_batt_shown"))
    if battery_low(bat, cfg["low_battery_pct"], shown):
        if not shown:
            from cal import screens
            from cal.screens import refresh

            doc = load_tasks_doc()
            last = clock.local_now(doc["fetched_at"] + offset) if doc and clock.is_set() else None
            panel(w, refresh.update(screens.low_battery(last, bat["pct"])))
            power.rtc_set("low_batt_shown", True)
        w.s["fetch"] = "low_battery"
        log.info("battery", "low: charge me", pct=bat["pct"], mv=bat["mv"])
        return w.finish(False, clock.now() + LOW_BATT_RETRY_S)
    if shown:
        power.rtc_set("low_batt_shown", None)

    # ---- setup: User A held at reset, or no Wi-Fi saved (D-11)
    asked = action == "setup"
    if asked and not boot.get("setup_requested"):
        log.info("setup", "User A held after boot.py's read: setup requested")
    if setup_needed(asked, config.has_wifi(config.load_secrets())):
        result = portal(w, dev=dev)
        if result != "joined" and not config.has_wifi(config.load_secrets()):
            # D-28: nobody set it up and there's nothing to join: the setup screen
            # stays, and the next scheduled wake opens the portal again
            wifi.off()
            w.s["wifi"] = "no_saved_network"
            t, _ = next_wake(dev, clock.now(), offset, clock.is_set(), cfg)
            return w.finish(False, t)
        local = config.load_config()  # the portal may have saved a new time zone
        cfg = remote_cfg(local)
        chase_again(w)
    w.step()

    # ---- Wi-Fi
    ok, reason = wifi.join()
    gave_up = False
    if not ok and config.has_wifi(config.load_secrets()):
        failed += 1
        power.rtc_set("failed_wakes", failed)
        if failed >= C.FAILED_WAKES_FOR_SETUP:
            # D-11's automatic setup, keeping the saved networks until a new one joins
            nets = wifi.saved_networks()
            name = nets[0][0] if nets else "the saved Wi-Fi"
            notice = "Couldn't reach %s on the last %d wakes." % (name, C.FAILED_WAKES_FOR_SETUP)
            if portal(w, notice=notice, dev=dev) == "joined":
                chase_again(w)
                ok, reason = wifi.join()  # the portal leaves the station connected
            else:
                gave_up = True  # the setup screen stays up (its footer says what to do)
    w.s["wifi"] = reason
    w.step()
    if ok and failed:
        failed = 0
        power.rtc_set("failed_wakes", 0)
    w.s["fails"] = failed

    synced = False
    if ok:
        synced = clock.sync()
        if synced and why == "timer":
            target = power.rtc_get("_wake_at")
            if target is not None:
                # when the chip woke (NTP time minus the time since boot), not now:
                # a portal or a slow join may have run in between
                w.s["late_s"] = clock.now() - _ms() // 1000 - target
                if clock.early_by(target) > clock.EARLY_S:
                    w.s["did"] = "resleep"
                    w.summary(target)
                    w.wdt.release()
                    power.resleep_if_early()  # sleeps again; returns only with stay_awake
                    return
    clock_ok = clock.is_set()
    now_real = clock.now()
    if ok and clock_ok:
        cfg = remote_step(w, local, dev, bat, now_real)  # C1: before tasks and weather
    now = now_real + offset
    today = clock.local_now(now)
    t_next, next_hhmm = next_wake(dev, now_real, offset, clock_ok, cfg)
    if gave_up:
        wifi.off()
        return w.finish(False, t_next)

    # ---- tasks
    doc = None
    fetched = False
    src = None
    if demo and clock_ok:
        # D-54: the sample tasks, made here (no network), never TickTick; and not
        # saved, so /data/tasks.json keeps the real list for when it's turned off
        from cal import source_demo

        try:
            tasks = fetch_tasks(source_demo, cfg, dev, today, demo=True)
            doc = C.validate_tasks({"v": C.TASKS_VERSION, "fetched_at": now_real, "tasks": tasks})
            fetched = True
            w.s["fetch"] = "demo"
        except Exception as e:
            w.s["fetch"] = "failed"
            log.exception("fetch", e)
        w.step()
        if ok:
            weather_step(w, cfg, now_real)
    elif ok and clock_ok:
        src = source(cfg)
        try:
            tasks = fetch_tasks(src, cfg, dev, today)
            doc = C.validate_tasks({"v": C.TASKS_VERSION, "fetched_at": now_real, "tasks": tasks})
            _write_json(C.TASKS_PATH, doc)
            fetched = True
            w.s["fetch"] = "ok"
        except C.AuthError as e:
            w.s["fetch"] = "auth"
            log.warn("fetch", "not signed in", err=repr(e))
        except Exception as e:  # FetchError, network, parse
            w.s["fetch"] = "failed"
            log.exception("fetch", e)
        w.step()
        weather_step(w, cfg, now_real, local)
        events_step(w, today, now_real)
    elif ok:
        w.s["fetch"] = "no_clock"
        log.warn("fetch", "skipped: the clock isn't set (NTP failed after a power loss or RESET)")
    if ok and clock_ok and not dev.get("sheet_off"):
        sheet_step(w)  # B2: the battery Sheet, last on the network (demo mode too)
    wifi.off()  # before drawing (R2) and before sleep
    w.step()

    if w.s["fetch"] == "auth":
        need_auth(src, w)
        return w.finish(False, t_next)

    if doc is None and not demo:  # demo mode never shows the saved (real) list
        doc = load_tasks_doc()
    if doc is None or not clock_ok:
        log.warn("render", "nothing to draw", saved_list=doc is not None, clock_set=clock_ok)
        return w.finish(False, t_next)

    # ---- what the list says, and when it last changed (D-35 footer). Demo
    # mode keeps its own keys, so the real list's hash and time survive it.
    hk, ck = ("demo_list_hash", "demo_changed_at") if demo else ("list_hash", "changed_at")
    if w.toggled:
        st.pop(hk, None)  # just turned on: "Changed" is now
    lh = list_hash(doc["tasks"])
    changed_at = st.get(ck)
    if fetched and (lh != st.get(hk) or not changed_at):
        changed_at = now
        st[hk] = lh
        st[ck] = changed_at
    if not changed_at:
        changed_at = doc["fetched_at"] + offset
    pct = w.s["shown"]
    status = {
        "offline_since": None if fetched else doc["fetched_at"] + offset,
        "battery_pct": pct,
        "on_usb": bool(bat and bat["usb"]),  # D-56: the footer says USB (C-4 extra)
        "updated_at": now,
        "next_wake": next_hhmm,
        "changed_at": changed_at,
    }
    day = C.format_date(*today[:3])
    full = st.get("day") is not None and st.get("day") != day  # first wake of a new day (00:05)
    force = remote_refresh_due()  # C1: a new "refresh" value in the remote file
    now_min = today[3] * 60 + today[4]

    # ---- the panel: nothing if the screen is the same (D-40), else a full refresh
    from cal import screens
    from cal.screens import ops, refresh

    wx = weather_box(cfg, now_real, offset, demo)
    evs = events_for_screen(today, demo)  # G1: bars across the grid (in the hash)
    full = full or w.toggled is not None  # D-54: a toggle redraws at once
    h = ops.render_hash(screens.calendar_ops(today, now_min, doc, status, weather=wx, demo=demo, events=evs))
    if h == refresh.load_state().get("hash") and not full and not force:
        log.info("render", "same screen: panel not touched", hash=h)
    else:
        gc.collect()
        h = screens.calendar(today, now_min, doc, status, weather=wx, demo=demo, events=evs)
        w.step()
        panel(w, refresh.update(h, full=full or force))
        if force:
            remote_refreshed()
    st.update(day=day, bat_pct=pct, v=1)
    _write_json(STATE_PATH, st)
    w.step()
    return w.finish(fetched and ok, t_next)


def safe_sleep(w=None):
    """After an unexpected error: LEDs off (red flash on a person's wake), Wi-Fi
    off, sleep to the next wake time (or an hour). Never stays awake with the
    radio on."""
    from cal import log, power

    try:
        if cal.BOOT.get("leds"):
            power.leds_flash(False)
    except Exception:
        pass
    try:
        from cal import config

        if config.load_dev().get("stay_awake"):
            return
    except Exception:
        pass
    try:
        from cal import clock

        from cal import config

        cfg = remote_cfg(config.load_config())
        t = clock.next_wake(wake_times=cfg["wake_times"], rule_text=clock.rule(cfg)) if clock.is_set() \
            else clock.now() + 3600
    except Exception:
        t = None
    log.flush()
    try:
        if t is not None:
            power.sleep_until(t)
    except Exception as e:
        log.exception("main", e)
        log.flush()
    machine.deepsleep(3600 * 1000)


def main():
    import lvgl

    # `import lvgl` initialises LVGL, and a soft reset leaves its state pointing
    # into the wiped heap (a stale default display shows it). The next LVGL call
    # would crash, so start again with a hard reset.
    if lvgl.display_get_default() is not None:
        machine.reset()

    from cal import log

    try:
        run()
    except KeyboardInterrupt:
        log.warn("main", "interrupted (Ctrl-C)")
        try:
            from cal import power

            power.leds_busy(False)
        except Exception:
            pass
    except Exception as e:
        log.exception("main", e)
        safe_sleep()
    finally:
        log.info("main", "done", ms=_ms())
        log.flush()


if __name__ == "__main__":
    try:
        os.remove("/data/dev_skip_main")  # contracts.DEV_SKIP_MAIN_PATH
        _skip = True
    except OSError:
        _skip = False

    if _skip:
        from cal import log

        log.info("main", "skipped once for tools/badge.py")
        log.flush()
    else:
        main()
