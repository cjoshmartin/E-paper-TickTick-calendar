"""The left-hand to-do list: title, count, offline bar, rows, footer (R1). Pure.

Fixed regions, so R2 can partial-update a small box (D-37):

    TITLE_BOX   x 0..383,  y 0..65     TO DO and the count
    LIST_BOX    x 0..383,  y 66..614   the offline bar and the rows (a long title
                                       may take a second line, R4/D-48)
    FOOTER_BOX  x 24..359, y 622..651  Changed 7:00 AM (or Updated 12:00 PM ·
                Next 6:00 PM), 80% and the battery icon (B1, D-56)
                (the rule above it, y 620, never changes)

Times: `status` holds UTC epochs; the local time comes from `today` and
`now_min` (the caller's local clock), so this file needs no time-zone code:
the offset is (today + now_min) - updated_at, rounded to 15 minutes, and is
applied to offline_since / changed_at too. Across a DST change those can be an
hour off (a known, minor limitation).
"""

from cal import contracts as C
from cal.screens import fonts as F
from cal.screens import layout as L
from cal.screens import month as M
from cal.screens import ops as O

TITLE_BOX = (0, 0, 384, 66)
LIST_BOX = (0, 66, 384, 549)
FOOTER_BOX = (24, 622, 336, 30)
FOOT_Y = 630  # H - PAD - 18
BATTERY_X = L.X1 - 40
FOOT_GAP = 8  # between the footer text and whatever is right of it
# B1 (D-56): the battery % as a number left of the icon: black (red keeps its
# D-7 meaning), the footer text's face, 5 % steps; "USB" on USB power
PCT_STYLE = (18, 0, "m")  # = fonts.FOOT
PCT_GAP = 6  # between the number and the icon
PCT_STEP = 5
USB_TEXT = "USB"
# D1 (D-54): demo mode's footer tag, white DEMO on a red box left of the battery
# (red at Josh's request, 2026-12-14: the one red that isn't D-7's)
DEMO_STYLE = (18, 0, "b")
DEMO_PAD = 6
DEMO_GAP = 10  # between the tag and the battery's number (or the icon, with none)
DEMO_Y, DEMO_H = 625, 25  # inside FOOTER_BOX (y 622..651)


def local_offset(today, now_min, now_epoch):
    """Seconds to add to a UTC epoch for local time, rounded to 15 minutes."""
    local = M.days_from_civil(*today[:3]) * 86400 + now_min * 60
    return ((local - now_epoch + 450) // 900) * 900


def local_parts(epoch, offset):
    """(y, m, d, minutes after midnight) of a UTC epoch, local."""
    days, secs = divmod(epoch + offset, 86400)
    y, m, d = M.civil_from_days(days)
    return (y, m, d, secs // 60)


def when(epoch, today, offset, clock_24h=False):
    """'7:00 AM' today, 'Fri 7:00 PM' within the last 6 days, else 'Dec 3'."""
    y, m, d, mins = local_parts(epoch, offset)
    ago = M.days_from_civil(*today[:3]) - M.days_from_civil(y, m, d)
    if ago == 0:
        return L.hhmm_12(mins, clock_24h)
    if 0 < ago < 7:
        return "%s %s" % (M.WD_ABBR[M.weekday(y, m, d)], L.hhmm_12(mins, clock_24h))
    return L.short_date(y, m, d)


def battery_level(pct):
    """5 levels, 0..4 (None: no reading, no icon)."""
    if pct is None:
        return None
    return min(4, max(0, (pct + 12) // 25))


def battery_shown(pct):
    """B1 (D-56): the % the footer shows, to the nearest PCT_STEP. main.py's
    shown_pct() already holds it steady between wakes; this keeps any other
    caller (and a value saved before D-56) to the same steps. The icon's
    levels (battery_level) change at the same points for both."""
    if pct is None:
        return None
    return min(100, max(0, (pct + PCT_STEP // 2) // PCT_STEP * PCT_STEP))


def battery_label(pct, usb=False):
    """B1 (D-56): '80%'; 'USB' on USB power (the sense pin reads VBUS there,
    not the cell, so a number would be made up); None with no reading."""
    if pct is None:
        return None
    return USB_TEXT if usb else "%d%%" % battery_shown(pct)


def battery_ops(x, y, level):
    """The 35 x 17 footer battery icon (mockup: battery())."""
    if level is None:
        return []
    out = [O.frame(x, y, 35, 17, 2), O.box(x + 35, y + 5, 4, 7)]
    if level:
        out.append(O.box(x + 4, y + 4, 26 * level // 4 + 1, 9))
    return out


def footer_style(text, room):
    """FOOT (18 px, R3), or the built-in 16 px when the text doesn't fit in
    `room` (the D-37 "Updated ... Next ..." form; D-40's "Changed" fits)."""
    return F.FOOT if F.text_width(text, F.FOOT) <= room else F.FOOT_LONG


def footer_fit(texts, room):
    """(text, style): the first of `texts` (longest form first) that fits
    `room` at FOOT (18 px), else at FOOT_LONG (16 px); else the last one cut."""
    for s in texts:
        style = footer_style(s, room)
        if F.text_width(s, style) <= room:
            return s, style
    return F.cut(texts[-1], F.FOOT_LONG, room), F.FOOT_LONG


def demo_tag_ops(right):
    """D1 (D-54): the footer's DEMO tag, ending at x `right`. -> (ops, left x)."""
    from cal import demo_mode

    w = F.text_width(demo_mode.TAG, DEMO_STYLE) + 2 * DEMO_PAD
    x = right - w
    return [O.box(x, DEMO_Y, w, DEMO_H, O.RED, "demo"),
            O.text(x + DEMO_PAD, FOOT_Y - 2, demo_mode.TAG, DEMO_STYLE, O.WHITE, "demo")], x


def footer_texts(today, now_min, status, footer="updated", clock_24h=False):
    """The footer's text, longest form first. B1 (D-56): each also has a short
    form without its first word, for when the battery's number (and the DEMO
    tag) leave it too little room even at 16 px: D-37's 12-hour form (drawn
    only with partial updates on, D-40), and in demo mode `Changed Wed 10:48
    PM` (the demo list changes every day, so only with demo_tasks_day set)."""
    if footer == "changed" and status.get("changed_at") is not None:
        off = local_offset(today, now_min, status["updated_at"])
        short = when(status["changed_at"], today, off, clock_24h)
        return ["Changed " + short, short]
    nxt = C.parse_hhmm(status["next_wake"])
    short = "%s %s Next %s" % (L.hhmm_12(now_min, clock_24h), F.DOT, L.hhmm_12(nxt, clock_24h))
    return ["Updated " + short, short]


def footer_text(today, now_min, status, footer="updated", clock_24h=False):
    return footer_texts(today, now_min, status, footer, clock_24h)[0]


def footer_ops(today, now_min, status, footer="updated", clock_24h=False, demo=False):
    """The footer below the rule, right to left: the battery icon, its number
    (B1, D-56), the DEMO tag (D1); the text gets the rest of the width."""
    out = []
    right = BATTERY_X
    pct = status.get("battery_pct")
    label = battery_label(pct, bool(status.get("on_usb")))
    if label:
        right -= PCT_GAP
        out.append(O.text(right, FOOT_Y - 2, label, PCT_STYLE, align="r"))
        right -= F.text_width(label, PCT_STYLE)
    if demo:
        tag, right = demo_tag_ops(right - DEMO_GAP)
        out += tag
    foot, style = footer_fit(footer_texts(today, now_min, status, footer, clock_24h),
                             right - FOOT_GAP - L.X0)
    out.append(O.text(L.X0, FOOT_Y - 2, foot, style))
    return out + battery_ops(BATTERY_X, FOOT_Y, battery_level(battery_shown(pct)))


def offline_text(today, now_min, status, clock_24h=False):
    off = local_offset(today, now_min, status["updated_at"])
    return "OFFLINE %s list from %s" % (F.DOT, when(status["offline_since"], today, off, clock_24h))


def list_ops(today, now_min, tasks, status, footer="updated", clock_24h=False, demo=False):
    """`demo` (D1, D-54): demo mode's DEMO tag in the footer. False draws
    exactly what it drew before D1 (same ops, same hash).
    `status` may also hold `on_usb` (B1, D-56; optional, missing = False):
    the footer then says USB instead of the battery's %."""
    out = [O.text(L.X0, 20, "TO DO", F.TITLE),
           O.text(L.X1, 34, "%d open" % len(tasks), F.COUNT, align="r")]  # on TO DO's baseline
    top = L.TOP
    if status.get("offline_since") is not None:
        out.append(O.box(L.X0, top, L.X1 - L.X0 + 1, 31, O.RED, "offline"))
        out.append(O.text(L.X0 + 10, top + 4, F.cut(offline_text(today, now_min, status, clock_24h),
                                                     F.BANNER, L.X1 - L.X0 - 20),
                          F.BANNER, O.WHITE, "offline"))
        top += L.BANNER_H
    rows, _ = L.fit(today, tasks, top, L.BOTTOM, clock_24h)
    for row in rows:
        kind, y = row[0], row[1]
        if kind == "group":
            red = row[3] == "overdue"
            col, why = (O.RED, "overdue") if red else (O.BLACK, "")
            out.append(O.text(L.X0, y + L.GROUP_GAP + 4, row[2], F.GROUP, col, why))
            out.append(O.box(L.X0, y + L.GROUP_GAP + L.ROW_H - 4, L.X1 - L.X0 + 1, 1, col, why))
        elif kind == "task":
            _, _, title, meta, bang, overdue, mw, line2 = row
            col, why = (O.RED, "overdue") if overdue else (O.BLACK, "")
            out.append(O.frame(L.X0, y + 7, 16, 16, 2, col, why))
            out.append(O.text(L.TEXT_X, y + 4, title, F.TASK, col, why))
            if line2:  # R4: hangs under the title's first line
                out.append(O.text(L.TEXT_X, y + 4 + L.WRAP_H, line2, F.TASK, col, why))
            if meta:  # on the title's baseline
                out.append(O.text(L.X1, y + 4, meta, F.META, col, why, align="r"))
            if bang:
                out.append(O.text(L.X1 - mw - 14, y - 2, "!", F.BANG, O.RED, "priority"))
        elif kind == "item":
            _, _, s, overdue, line2 = row
            col, why = (O.RED, "overdue") if overdue else (O.BLACK, "")
            out.append(O.frame(L.ITEM_X, y + 6, 12, 12, 2, col, why))
            out.append(O.text(L.ITEM_TEXT_X, y + 2, s, F.ITEM, col, why))
            if line2:
                out.append(O.text(L.ITEM_TEXT_X, y + 2 + L.WRAP_H, line2, F.ITEM, col, why))
        elif kind == "more":
            out.append(O.text(L.X0, y + 4, "+ %d more in TickTick" % row[2], F.MORE))
        elif kind == "empty":
            out.append(O.text(L.X0, y + 12, "Nothing due this month.", F.TASK))
    # footer: the rule, then the text and battery in their own fixed box
    out.append(O.box(L.X0, FOOT_Y - 10, L.X1 - L.X0 + 1, 1))
    return out + footer_ops(today, now_min, status, footer, clock_24h, demo)
