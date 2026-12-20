"""Daily battery history (B2, D-57): one line per local day, kept for years.

    battlog.record(bat, shown, ymd)   every wake (main.py's summary); never raises

Two files, so a wake writes ~200 bytes and a day ~40:

  /data/battery_day.json   today so far (rewritten atomically every wake: temp
                           file + rename), plus what carries to the next day
  /data/battery.csv        one line per finished day, appended when the first
                           wake of a new day closes yesterday; capped at MAX
                           bytes (the oldest quarter goes; ~800 days fit)

battery.csv's columns (blank = no reading of that kind that day):

  date       local day, YYYY-MM-DD
  wakes      wakes that day (all of them: timer, button, charge-me, ...)
  mv_min     lowest on-battery reading (mV); USB readings are VBUS, never here
  mv_max     highest on-battery reading
  mv_last    the day's last on-battery reading
  pct        the raw % of mv_min (power.CURVE)
  shown      the lowest % the footer showed on battery (D-56's 5 % steps)
  usb        1 if a wake saw USB power
  charge     "usb" (USB seen) or "up" (a reading BAT_UP % or more above the one
             before, on battery: charged while the badge slept), else blank
  mv_pre     the last on-battery reading before that day's charge (if the day
             had one; else the cycle ended at the day before's mv_last)
  mv_post    the first on-battery reading after it (the next cycle's start)

tools/readlog.py reads both files and splits the days into discharge cycles at
the charge marks. littlefs keeps a file's old contents until it's closed, so a
power cut mid-append loses at most that line; the tail is checked before
appending, so a day is never written twice.
"""

import os

PATH = "/data/battery.csv"
DAY_PATH = "/data/battery_day.json"
MAX = 32 * 1024  # ~40 bytes a line: ~800 days
HEADER = "date,wakes,mv_min,mv_max,mv_last,pct,shown,usb,charge,mv_pre,mv_post"
COLS = tuple(HEADER.split(","))
INTS = ("wakes", "mv_min", "mv_max", "mv_last", "pct", "shown", "usb", "mv_pre", "mv_post")
UP_PCT = 10  # main.BAT_UP: a rise this big on battery means it was charged

# ---------------------------------------------------------------- pure (host-tested)


def new_day(date, carry=None):
    """A fresh day's state. `carry`: the day before's state, for the
    reading-to-reading comparison across midnight."""
    d = {"date": date, "wakes": 0, "mv_min": None, "mv_max": None, "mv_last": None, "pct": None,
         "shown": None, "usb": 0, "charge": "", "mv_pre": None, "mv_post": None,
         "prev_pct": None, "after_usb": False}
    if carry:
        d["prev_pct"] = carry.get("prev_pct")
        d["after_usb"] = bool(carry.get("after_usb"))
    return d


def update(d, bat, shown=None):
    """One wake's reading into the day's state (changes and returns d).
    bat: power.battery()'s {"mv", "pct", "usb"} or None (no reading); its
    pct is the raw % of mv (power.CURVE)."""
    d["wakes"] = (d.get("wakes") or 0) + 1
    if not bat or bat.get("mv") is None:
        return d
    mv = bat["mv"]
    if bat.get("usb"):
        d["usb"] = 1
        d["charge"] = "usb"
        if d.get("mv_pre") is None and d.get("mv_last") is not None:
            d["mv_pre"] = d["mv_last"]
        d["after_usb"] = True
        d["prev_pct"] = None
        return d
    pct = bat.get("pct")
    prev = d.get("prev_pct")
    jump = prev is not None and pct is not None and pct >= prev + UP_PCT
    if jump:
        if not d.get("charge"):
            d["charge"] = "up"
        if d.get("mv_pre") is None and d.get("mv_last") is not None:
            d["mv_pre"] = d["mv_last"]
    if jump or d.get("after_usb"):
        d["mv_post"] = mv
    if d.get("mv_min") is None or mv <= d["mv_min"]:
        d["mv_min"] = mv
        d["pct"] = pct
    d["mv_max"] = mv if d.get("mv_max") is None else max(d["mv_max"], mv)
    d["mv_last"] = mv
    if shown is not None:
        d["shown"] = shown if d.get("shown") is None else min(d["shown"], shown)
    d["prev_pct"] = pct
    d["after_usb"] = False
    return d


def line(d):
    """The day's battery.csv line (no newline)."""
    out = []
    for k in COLS:
        v = d.get(k)
        out.append("" if v is None else str(v))
    return ",".join(out)


def parse_line(s):
    """A battery.csv line -> dict (ints where they belong), or None."""
    parts = s.strip().split(",")
    if len(parts) != len(COLS) or len(parts[0]) != 10 or parts[0][4] != "-":
        return None
    d = dict(zip(COLS, parts))
    for k in INTS:
        try:
            d[k] = int(d[k]) if d[k] != "" else None
        except ValueError:
            return None
    return d


def ymd_str(ymd):
    return "%04d-%02d-%02d" % (ymd[0], ymd[1], ymd[2])


def trimmed(text, max_bytes=MAX):
    """battery.csv's text kept under max_bytes: the header and the newest
    three quarters of the lines."""
    lines = [ln for ln in text.splitlines() if ln and ln != HEADER]
    while lines and len(HEADER) + 1 + sum(len(ln) + 1 for ln in lines) > max_bytes * 3 // 4:
        lines = lines[max(1, len(lines) // 4):]
    return HEADER + "\n" + "".join(ln + "\n" for ln in lines)


# ---------------------------------------------------------------- the files


def _last_date(path):
    """The date on battery.csv's last line, or None."""
    try:
        size = os.stat(path)[6]
    except OSError:
        return None
    with open(path, "rb") as f:
        if size > 80:
            f.seek(size - 80)
        tail = f.read()
    rows = tail.decode().strip().split("\n")
    last = rows[-1] if rows else ""
    return last[:10] if len(last) >= 10 and last[4:5] == "-" else None


def _write_text(path, text):
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        f.write(text)
    try:
        os.rename(tmp, path)
    except OSError:
        try:
            os.remove(path)
        except OSError:
            pass
        os.rename(tmp, path)


def append_day(d, path=PATH, max_bytes=MAX):
    """Add a finished day's line, unless the file already ends with that day
    (a power cut between this and the day file's rewrite). -> True if added."""
    if d.get("wakes", 0) <= 0:
        return False
    last = _last_date(path)
    if last is not None and last >= d["date"]:
        return False
    ln = line(d) + "\n"
    try:
        size = os.stat(path)[6]
    except OSError:
        size = 0
    if size == 0:
        _write_text(path, HEADER + "\n" + ln)
    elif size + len(ln) > max_bytes:
        with open(path) as f:
            text = f.read()
        _write_text(path, trimmed(text + ln, max_bytes))
    else:
        with open(path, "a") as f:
            f.write(ln)
    return True


def load_day(path=DAY_PATH):
    from cal import config

    d = config._read_json(path)
    return d if isinstance(d, dict) and isinstance(d.get("date"), str) else None


def record(bat, shown, ymd, path=PATH, day_path=DAY_PATH):
    """This wake into the history (ymd: the local date, or None if the clock
    isn't set: then nothing is recorded). Never raises. -> the day's state."""
    try:
        if not ymd:
            return None
        from cal import config

        date = ymd_str(ymd)
        d = load_day(day_path)
        if d is None or d["date"] != date:
            if d is not None and d["date"] < date:
                try:
                    append_day(d, path)
                except Exception as e:
                    from cal import log

                    log.warn("battery", "battery.csv not written", err=repr(e)[:80])
            d = new_day(date, d)
        update(d, bat, shown)
        config._write_json(day_path, d)
        return d
    except Exception as e:
        try:
            from cal import log

            log.warn("battery", "history not recorded", err=repr(e)[:80])
        except Exception:
            pass
        return None
