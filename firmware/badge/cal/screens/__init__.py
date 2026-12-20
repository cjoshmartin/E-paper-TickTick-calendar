"""The calendar's screens (R1): contract C-4.

    from cal import screens
    h = screens.calendar(today, now_min, tasks, status)   # -> render hash
    h = screens.calendar(..., weather=box)                # X1: the weather box
    h = screens.calendar(..., demo=True)                  # D1: the footer's DEMO tag
    h = screens.calendar(..., events=evs)                 # G1: multi-day event bars
    h = screens.wifi_setup(ssid, password, notice=None)
    h = screens.connect_ticktick(url, alt_url)
    h = screens.low_battery(last_update, pct=None)
    screens.refresh.update(h)                             # R2: puts it on the panel

Each call draws into the display's framebuffers (LVGL, then lib.epd's planes)
and returns the render hash: 16 hex digits, the same for the same picture and
different when any visible input changes. None of them starts a panel refresh.

Arguments:
  today        (y, m, d) local date, or clock.local_now()'s (y, m, d, hh, mm, wd)
  now_min      local minutes after midnight of this wake (the footer's "Updated")
  tasks        C-1 task dicts (or the whole C-1 document); sorted here
  status       C-4 dict (contracts.STATUS_KEYS). offline_since: the epoch the
               shown list was fetched (tasks.json fetched_at) when the wake
               failed to fetch, else None. updated_at: this wake's UTC epoch.
               Optional `on_usb` (B1, D-56): True on USB power, where the
               footer says USB instead of the battery's % (missing = False).
  last_update  local time of the last list, (y, m, d, hh, mm[, ...]), or None
  pct          optional battery % for the charge-me text (extension of C-4)

`*_ops()` give the same screens as plain data without LVGL (host tests).

The main screen's code is split into todo.py (left) and month.py (right);
there's no calendar.py module because `screens.calendar` is C-4's function
and a submodule of that name would shadow it.
"""

# The footer: "updated" (D-37: Updated 12:00 PM · Next 6:00 PM) or the D-35
# fallback "changed" (Changed 7:00 AM). None follows R2's switch: "updated"
# when refresh.py does partial updates, "changed" when every change is a full
# refresh (so the footer doesn't force one every wake).
FOOTER = None
CLOCK_24H = False  # D-6: 12-hour
WEEK_START = 0  # D-6: Monday

last_ops = None  # the ops of the last screen drawn (for R2 and debugging)


def _tasks(tasks):
    from cal.screens import layout

    if isinstance(tasks, dict):
        tasks = tasks.get("tasks") or []
    return layout.sort_stable(tasks)


def footer_mode():
    if FOOTER:
        return FOOTER
    try:
        from cal.screens import refresh
    except ImportError:  # before R2
        return "updated"
    return "updated" if refresh.partial_on() else "changed"


def calendar_ops(today, now_min, tasks, status, footer=None, weather=None, demo=False, events=None):
    """`weather` (X1, optional): cal.weather.box()'s dict for the box under the
    grid; None leaves the space empty (and the hash as before X1).
    `demo` (D1, D-54): the footer's DEMO tag. The caller passes the demo tasks
    and the weather with its city masked (cal.demo_mode); False changes nothing.
    `events` (G1, D-55): C-9 event dicts (cal/events.py); the ones touching
    this month are drawn as red bars across the grid. None or [] draws
    nothing (and the hash is as before G1)."""
    from cal.screens import month as M
    from cal.screens import ops as O
    from cal.screens import todo

    today = tuple(today[:3])
    tasks = _tasks(tasks)
    out = todo.list_ops(today, now_min, tasks, status, footer or footer_mode(), CLOCK_24H, demo=demo)
    out.append(O.box(384, 24, 2, 625))  # the 2 px divider at x = 384
    out += M.grid_ops(today[0], today[1], today, tasks, WEEK_START)
    if events:
        from cal import events as E
        from cal.screens import bars

        out += bars.ops(today[0], today[1], today, E.for_month(events, today[0], today[1]), WEEK_START)
    if weather:
        from cal.screens import wbox

        out += wbox.ops(weather)
    return out


def wifi_setup_ops(ssid, password, notice=None):
    from cal.screens import status as S

    return S.wifi_setup_ops(ssid, password, notice)


def connect_ticktick_ops(url, alt_url=None):
    from cal.screens import status as S

    return S.connect_ticktick_ops(url, alt_url)


def low_battery_ops(last_update, pct=None):
    from cal.screens import status as S

    return S.low_battery_ops(last_update, pct, CLOCK_24H)


def _show(ops):
    global last_ops
    from cal.screens import ops as O
    from cal.screens import draw

    h = O.render_hash(ops)
    draw.render(ops)
    last_ops = ops
    return h


def calendar(today, now_min, tasks, status, footer=None, weather=None, demo=False, events=None):
    return _show(calendar_ops(today, now_min, tasks, status, footer, weather, demo, events))


def wifi_setup(ssid, password, notice=None):
    return _show(wifi_setup_ops(ssid, password, notice))


def connect_ticktick(url, alt_url=None):
    return _show(connect_ticktick_ops(url, alt_url))


def low_battery(last_update, pct=None):
    return _show(low_battery_ops(last_update, pct))
