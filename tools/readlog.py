#!/usr/bin/env python3
"""Read the calendar's wake log from the badge: one line per wake.

USB serial is gone while the badge sleeps, so every wake writes a summary to
/data/wakes.txt (one CSV line, main.py) and its details to /data/log.txt.
This copies both off the badge and prints:

    when (local)      wake    awake  panel  battery          wifi    fetch  fails  heap min   late
    12-13 07:00:01    timer   8.1 s  none   3987 mV 76 %     ok      ok     0      6.52 MB     +3 s

then counts watchdog resets and errors, and estimates the battery life from
the on-battery wakes (the drop in % per day, plan section 7).

The battery history (B2, D-57: /data/battery.csv, one line per day, kept for
about two years, and /data/battery_day.json, today so far) is read too and
split into discharge cycles at the charge marks (USB seen, or a jump up):

    cycle from              to                 days   %/day  full charge
    1     2027-01-01  99%  2027-04-12  18%    101    0.80  ~112 days
    2     2027-04-13  99%  2027-04-20  93%      7    0.86  ~105 days  (ongoing)

    BADGE_WHO=<id> tools/readlog.py              # the lock is needed; waits for the port
    tools/readlog.py --dir SAVED                  # read copies saved earlier (no badge)

The badge must be awake to answer: plug it in and press SW6 (the update
button) if it's asleep; this waits up to --wait seconds for the port, then
interrupts the wake to read the files, and finally resets the badge so it
runs a normal wake and goes back to sleep (--no-reset to leave it at the REPL).
"""

import argparse
import datetime as dt
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "firmware", "badge"))  # cal.battlog, cal.power

# main.py WAKES_FIELDS: v1 (I1), v2 adds the weather step (X1), v3 the remote
# file, its time and the installed firmware ref (C1), v4 the Google Calendar
# events step and its time (G1), v5 the footer's %, the battery Sheet step and its time (B2)
FIELDS_V1 = ("v", "t", "wake", "ms", "did", "mv", "pct", "usb", "wifi", "fetch",
             "fails", "heap_min", "int_min", "late_s", "rc", "next")
FIELDS_V2 = FIELDS_V1 + ("weather", "wx_ms")
FIELDS_V3 = FIELDS_V2 + ("remote", "rm_ms", "fw")
FIELDS_V4 = FIELDS_V3 + ("events", "ev_ms")
FIELDS = FIELDS_V4 + ("shown", "sheet", "sh_ms")
INTS = ("t", "ms", "mv", "pct", "usb", "fails", "heap_min", "int_min", "late_s", "rc", "next", "wx_ms",
        "rm_ms", "ev_ms", "shown", "sh_ms")
WDT_RESET = 3
FULL_CELL_PCT = 100


def parse_wakes(text):
    """wakes.txt -> list of dicts (bad lines skipped)."""
    out = []
    for line in text.splitlines():
        parts = line.strip().split(",")
        if parts[0] == "1" and len(parts) == len(FIELDS_V1):
            parts += [""] * (len(FIELDS) - len(FIELDS_V1))  # before X1: no weather step
        elif parts[0] == "2" and len(parts) == len(FIELDS_V2):
            parts += [""] * (len(FIELDS) - len(FIELDS_V2))  # before C1: no remote step
        elif parts[0] == "3" and len(parts) == len(FIELDS_V3):
            parts += [""] * (len(FIELDS) - len(FIELDS_V3))  # before G1: no events step
        elif parts[0] == "4" and len(parts) == len(FIELDS_V4):
            parts += [""] * (len(FIELDS) - len(FIELDS_V4))  # before B2: no battery Sheet step
        elif parts[0] != "5" or len(parts) != len(FIELDS):
            continue
        d = dict(zip(FIELDS, parts))
        for k in INTS:
            try:
                d[k] = int(d[k]) if d[k] != "" else None
            except ValueError:
                d[k] = None
        out.append(d)
    return out


_KV = re.compile(r"(\w+)=('(?:[^']*)'|\S+)")


def parse_log_line(line):
    """'2026-12-13 07:00:01 +812ms I tag: msg k=v ...' -> (stamp, level, tag, msg, {k: v})."""
    m = re.match(r"(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d) \+(\d+)ms ([IWE]) (\w+):\s?(.*)", line)
    if not m:
        return None
    stamp, _ms, level, tag, rest = m.groups()
    fields = {k: v.strip("'") for k, v in _KV.findall(rest)}
    msg = _KV.sub("", rest).strip()
    return stamp, level, tag, msg, fields


def summaries_from_log(text):
    """The 'wake: summary' lines of log.txt as wake dicts (when wakes.txt is missing)."""
    out = []
    for line in text.splitlines():
        p = parse_log_line(line)
        if not p or p[2] != "wake" or not p[3].startswith("summary"):
            continue
        d = {"v": "5"}
        for k in FIELDS[1:]:
            v = p[4].get(k)
            if v in (None, "None"):
                d[k] = None
            elif k in INTS:
                try:
                    d[k] = int(v) if v not in ("True", "False") else int(v == "True")
                except ValueError:
                    d[k] = None
            else:
                d[k] = v
        out.append(d)
    return out


def log_events(text):
    """Counts from log.txt: watchdog resets, errors, early re-sleeps."""
    ev = {"boots": 0, "watchdog": 0, "errors": 0, "resleep": 0, "error_lines": []}
    for line in text.splitlines():
        p = parse_log_line(line)
        if not p:
            continue
        _, level, tag, msg, f = p
        if tag == "boot":
            ev["boots"] += 1
            if f.get("reset_cause") == str(WDT_RESET):
                ev["watchdog"] += 1
        if level == "E":
            ev["errors"] += 1
            ev["error_lines"].append(line[:200])
        if tag == "wake" and msg.startswith("early"):
            ev["resleep"] += 1
    return ev


def fmt_time(t, tz=None):
    if t is None:
        return "?"
    d = dt.datetime.fromtimestamp(t, tz)
    return d.strftime("%m-%d %H:%M:%S")


def wake_row(w, tz=None):
    bat = "-"
    if w.get("mv"):
        bat = "%d mV %s" % (w["mv"], "USB" if w.get("usb") else "%d %%" % (w.get("pct") or 0))
    heap = "%.2f MB" % (w["heap_min"] / 1e6) if w.get("heap_min") else "-"
    internal = "%d KB" % (w["int_min"] // 1024) if w.get("int_min") else "-"
    late = "%+d s" % w["late_s"] if w.get("late_s") is not None else "-"
    return "%-15s %-8s %6s  %-8s %-14s %-17s %-11s %5s  %-8s %-7s %6s" % (
        fmt_time(w.get("t"), tz), w.get("wake") or "?",
        "%.1f s" % (w["ms"] / 1000) if w.get("ms") is not None else "?",
        w.get("did") or "-", bat, w.get("wifi") or "-", w.get("fetch") or "-",
        w.get("fails") if w.get("fails") is not None else "-", heap, internal, late)


HEADER = "%-15s %-8s %6s  %-8s %-14s %-17s %-11s %5s  %-8s %-7s %6s" % (
    "when", "wake", "awake", "panel", "battery", "wifi", "fetch", "fails", "heap min", "int min", "late")


def battery_estimate(wakes, low_pct=10):
    """From the on-battery wakes: % per day and days left to low_pct, or None."""
    bw = [w for w in wakes if w.get("mv") and not w.get("usb") and w.get("pct") is not None and w.get("t") is not None]
    if len(bw) < 2:
        return None
    first, last = bw[0], bw[-1]
    days = (last["t"] - first["t"]) / 86400
    drop = first["pct"] - last["pct"]
    mv_drop = first["mv"] - last["mv"]
    est = {"from": first, "to": last, "days": days, "pct_drop": drop, "mv_drop": mv_drop, "n": len(bw)}
    if days >= 0.5 and drop > 0:
        rate = drop / days
        est["pct_per_day"] = rate
        est["days_left"] = max(0, last["pct"] - low_pct) / rate
        est["days_full"] = (FULL_CELL_PCT - low_pct) / rate
    return est


def stats_by_kind(wakes):
    """Awake time per kind of wake: (did, fetch ok?) -> [ms]."""
    out = {}
    for w in wakes:
        if w.get("ms") is None:
            continue
        kind = w.get("did") or "none"
        if w.get("fetch") not in ("ok", None, "-"):
            kind += "/" + w["fetch"]
        elif w.get("wifi") not in ("ok", None, "-"):
            kind += "/wifi " + w["wifi"]
        out.setdefault((w.get("wake"), kind), []).append(w["ms"])
    return out


def report(wakes, log_text, out=None, tz=None, last=None):
    out = out or sys.stdout
    shown = wakes[-last:] if last else wakes
    print(HEADER, file=out)
    for w in shown:
        print(wake_row(w, tz), file=out)
    print("", file=out)
    print("%d wakes in the file (%d shown)" % (len(wakes), len(shown)), file=out)
    ev = log_events(log_text or "")
    print("log.txt: %d boots, %d watchdog resets, %d errors, %d early re-sleeps"
          % (ev["boots"], ev["watchdog"], ev["errors"], ev["resleep"]), file=out)
    for line in ev["error_lines"][-5:]:
        print("  " + line, file=out)
    kinds = stats_by_kind(wakes)
    if kinds:
        print("\nawake time by wake type:", file=out)
        for (wake, kind), ms in sorted(kinds.items(), key=lambda kv: str(kv[0])):
            print("  %-9s %-22s n=%-3d median %.1f s  max %.1f s"
                  % (wake, kind, len(ms), sorted(ms)[len(ms) // 2] / 1000, max(ms) / 1000), file=out)
    wx = [w for w in wakes if w.get("weather")]
    if wx:  # X1: the weather step (v2 lines)
        res = {}
        for w in wx:
            res[w["weather"]] = res.get(w["weather"], 0) + 1
        ms = sorted(w["wx_ms"] for w in wx if w.get("wx_ms") is not None)
        print("\nweather: %s%s" % (", ".join("%s %d" % kv for kv in sorted(res.items())),
                                   "; median %.1f s, max %.1f s" % (ms[len(ms) // 2] / 1000, ms[-1] / 1000)
                                   if ms else ""), file=out)
    rm = [w for w in wakes if w.get("remote")]
    if rm:  # C1: the remote file (v3 lines)
        res = {}
        for w in rm:
            res[w["remote"]] = res.get(w["remote"], 0) + 1
        ms = sorted(w["rm_ms"] for w in rm if w.get("rm_ms") is not None)
        refs = sorted(set(w["fw"] for w in rm if w.get("fw")))
        print("\nremote file: %s%s; firmware %s" % (", ".join("%s %d" % kv for kv in sorted(res.items())),
                                                   "; median %.1f s, max %.1f s" % (ms[len(ms) // 2] / 1000,
                                                                                    ms[-1] / 1000) if ms else "",
                                                   ", ".join(refs) or "-"), file=out)
    ev = [w for w in wakes if w.get("events")]
    if ev:  # G1: the Google Calendar events step (v4 lines)
        res = {}
        for w in ev:
            res[w["events"]] = res.get(w["events"], 0) + 1
        ms = sorted(w["ev_ms"] for w in ev if w.get("ev_ms") is not None)
        print("\nevents: %s%s" % (", ".join("%s %d" % kv for kv in sorted(res.items())),
                                  "; median %.1f s, max %.1f s" % (ms[len(ms) // 2] / 1000, ms[-1] / 1000)
                                  if ms else ""), file=out)
    sh = [w for w in wakes if w.get("sheet")]
    if sh:  # B2: the battery Sheet step (v5 lines)
        res = {}
        for w in sh:
            res[w["sheet"]] = res.get(w["sheet"], 0) + 1
        ms = sorted(w["sh_ms"] for w in sh if w.get("sh_ms") is not None and w["sheet"] not in ("none", "queued"))
        print("\nbattery sheet: %s%s" % (", ".join("%s %d" % kv for kv in sorted(res.items())),
                                         "; median %.1f s, max %.1f s" % (ms[len(ms) // 2] / 1000, ms[-1] / 1000)
                                         if ms else ""), file=out)
    est = battery_estimate(wakes)
    print("", file=out)
    if est is None:
        print("battery: fewer than 2 wakes on battery: no estimate yet", file=out)
    else:
        print("battery: %d wakes on battery over %.2f days: %d -> %d %% (%d -> %d mV)"
              % (est["n"], est["days"], est["from"]["pct"], est["to"]["pct"], est["from"]["mv"],
                 est["to"]["mv"]), file=out)
        if "pct_per_day" in est:
            print("  %.1f %% a day: about %.0f days left to 10 %%, %.0f days for a full charge"
                  % (est["pct_per_day"], est["days_left"], est["days_full"]), file=out)
        else:
            print("  too short or no drop yet for a rate (needs half a day and a 1 %% drop)", file=out)
    return ev


# ---------------------------------------------------------------- the battery history (B2)

LOW_PCT = 10  # the charge-me level (config low_battery_pct's default)
MIN_DAYS = 2  # a cycle shorter than this gets no rate


def parse_history(csv_text, day_json=None):
    """battery.csv (+ battery_day.json's today) -> day dicts, oldest first,
    one per date (today's file wins over a line with the same date)."""
    import json

    from cal import battlog

    days = {}
    for line in (csv_text or "").splitlines():
        d = battlog.parse_line(line)
        if d:
            days[d["date"]] = d
    if day_json:
        try:
            d = json.loads(day_json) if isinstance(day_json, str) else day_json
            if isinstance(d, dict) and isinstance(d.get("date"), str):
                days[d["date"]] = battlog.parse_line(battlog.line(d)) or days.get(d["date"])
        except ValueError:
            pass
    return [days[k] for k in sorted(days) if days[k]]


def _date(s):
    return dt.date.fromisoformat(s)


def battery_cycles(days, low_pct=LOW_PCT):
    """Split the days into discharge cycles at the charge marks. Each cycle:
    start/end date and mV and %, days, % per day, projected full-charge life
    (100 % to low_pct at that rate), and whether its start or end is known
    ("start": "charge" | "log", "end": "charge" | "now")."""
    from cal.power import pct_from_mv

    cycles = []
    cur = None

    def close(c, how):
        if c and c.get("start_mv") is not None and c.get("end_mv") is not None:
            c["end"] = how
            c["start_pct"], c["end_pct"] = pct_from_mv(c["start_mv"]), pct_from_mv(c["end_mv"])
            c["days"] = (_date(c["end_date"]) - _date(c["start_date"])).days
            drop = c["start_pct"] - c["end_pct"]
            if c["days"] >= MIN_DAYS and drop > 0:
                c["pct_per_day"] = drop / c["days"]
                c["full_days"] = (100 - low_pct) / c["pct_per_day"]
            cycles.append(c)

    for d in days:
        if d.get("charge"):
            if cur is not None and d.get("mv_pre") is not None:
                cur["end_date"], cur["end_mv"] = d["date"], d["mv_pre"]
            close(cur, "charge")
            cur = {"start": "charge", "charge": d["charge"], "start_date": None, "start_mv": None,
                   "end_date": None, "end_mv": None}
            if d.get("mv_post") is not None:
                cur.update(start_date=d["date"], start_mv=d["mv_post"], end_date=d["date"], end_mv=d["mv_last"])
            continue
        if d.get("mv_max") is None:
            continue
        if cur is None:
            cur = {"start": "log", "charge": "", "start_date": d["date"], "start_mv": d["mv_max"]}
        elif cur["start_mv"] is None:
            cur.update(start_date=d["date"], start_mv=d["mv_max"])
        cur["end_date"], cur["end_mv"] = d["date"], d["mv_last"]
    close(cur, "now")
    return cycles


def history_report(days, out=None):
    out = out or sys.stdout
    print("", file=out)
    if not days:
        print("battery history: none yet (battery.csv starts with B2's firmware)", file=out)
        return []
    usb = sum(1 for d in days if d.get("usb"))
    print("battery history: %d days, %s to %s (%d with USB, %d charge marks)"
          % (len(days), days[0]["date"], days[-1]["date"], usb, sum(1 for d in days if d.get("charge"))), file=out)
    cycles = battery_cycles(days)
    if not cycles:
        print("  no discharge cycle yet (needs on-battery days)", file=out)
        return cycles
    print("  %-5s %-17s %-17s %5s %7s  %s" % ("cycle", "from", "to", "days", "%/day", "full charge"), file=out)
    for i, c in enumerate(cycles, 1):
        rate = "%.2f" % c["pct_per_day"] if "pct_per_day" in c else "-"
        full = "~%.0f days" % c["full_days"] if "full_days" in c else "(too short)"
        note = []
        if c["start"] == "log":
            note.append("started before the log")
        if c["end"] == "now":
            note.append("ongoing")
        print("  %-5d %s %4s  %s %4s  %5d %7s  %s%s"
              % (i, c["start_date"], "%d%%" % c["start_pct"], c["end_date"], "%d%%" % c["end_pct"], c["days"],
                 rate, full, ("  (" + ", ".join(note) + ")") if note else ""), file=out)
    return cycles


def fetch_from_badge(who, wait_s, save_dir, reset=True):
    import badge

    badge.require_lock(who)
    badge.wait_port(wait_s)
    files = {}
    with badge.Board() as b:
        b.enter_raw()  # interrupts a running wake (main.py logs "interrupted")
        for remote in ("/data/wakes.txt", "/data/log.txt", "/data/battery.csv", "/data/battery_day.json"):
            try:
                files[remote] = b.fs_read(remote).decode(errors="replace")
            except Exception as e:
                print("note: %s: %s" % (remote, e), file=sys.stderr)
                files[remote] = ""
        if reset:
            b.exec_no_follow("import machine\nmachine.reset()\n")
    os.makedirs(save_dir, exist_ok=True)
    for remote, text in files.items():
        with open(os.path.join(save_dir, os.path.basename(remote)), "w") as f:
            f.write(text)
    return files


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--who", default=os.environ.get("BADGE_WHO"))
    p.add_argument("--dir", help="read wakes.txt and log.txt saved earlier, not the badge")
    p.add_argument("--save", help="where to keep the copies (default ~/.cache/badge-cal/logs/<time>)")
    p.add_argument("--wait", type=float, default=120, help="seconds to wait for the badge's port")
    p.add_argument("--last", type=int, help="show only the newest N wakes")
    p.add_argument("--utc", action="store_true", help="times in UTC (default: this Mac's zone)")
    p.add_argument("--no-reset", action="store_true", help="leave the badge at the REPL")
    a = p.parse_args(argv)
    if a.dir:
        def rd(name):
            try:
                with open(os.path.join(a.dir, name)) as f:
                    return f.read()
            except OSError:
                return ""
        files = {n: rd(n) for n in ("wakes.txt", "log.txt", "battery.csv", "battery_day.json")}
    else:
        save = a.save or os.path.expanduser(
            "~/.cache/badge-cal/logs/" + time.strftime("%Y%m%d-%H%M%S"))
        files = {os.path.basename(k): v for k, v in
                 fetch_from_badge(a.who, a.wait, save, reset=not a.no_reset).items()}
        print("saved to %s" % save, file=sys.stderr)
    wakes = parse_wakes(files["wakes.txt"]) or summaries_from_log(files["log.txt"])
    report(wakes, files["log.txt"], tz=dt.timezone.utc if a.utc else None, last=a.last)
    history_report(parse_history(files["battery.csv"], files["battery_day.json"] or None))
    return 0


if __name__ == "__main__":
    sys.exit(main())
