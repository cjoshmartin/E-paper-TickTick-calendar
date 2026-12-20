#!/usr/bin/env python3
"""Draw the calendar's design mockups.

Every e-paper screen is drawn at the panel's real size (960 x 672) and then
snapped to the panel's three inks with the same rule the firmware uses
(README.md, "Displaying Images"): red if R > 50 % and G, B < 50 %, black if all
three are < 50 %, white otherwise. What you see in the PNG is what the panel
shows. The phone pages are drawn at 390 x 844 (an iPhone 15's viewport).

    python3 -m venv .venv && .venv/bin/pip install pillow segno
    .venv/bin/python docs/design/tools/make_mockups.py --fonts <dir with Montserrat-*.ttf>

Montserrat (OFL) is the font LVGL ships on the badge: https://github.com/JulietaUla/Montserrat
"""

import argparse
import calendar
import datetime as dt
import os

import segno
from PIL import Image, ImageDraw, ImageFont

W, H = 960, 672
WHITE, BLACK, RED = (255, 255, 255), (0, 0, 0), (255, 0, 0)
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
FONTS = None

# The sample day every mockup is drawn for: Saturday 12 December 2026, 12:00 PM wake.
TODAY = dt.date(2026, 12, 12)

# (due date, time or None, title, priority 0/1/3/5)
TASKS = [
    # R4 (D-48): one long title, to show a title wrapping onto a second line.
    # The frozen fixture (tasks_dec2026.json) keeps "Renew car registration";
    # the golden image r4-main-wrapped draws this list on the badge's code.
    (dt.date(2026, 11, 28), None, "Renew car registration and book the emissions test", 5),
    (dt.date(2026, 12, 9), None, "Return library books", 0),
    (dt.date(2026, 12, 10), None, "Email landlord about heater", 3),
    (dt.date(2026, 12, 12), "3:30 PM", "Pick up dry cleaning", 0),
    (dt.date(2026, 12, 12), None, "Order SAO parts", 5),
    (dt.date(2026, 12, 12), None, "Call Mom", 0),
    (dt.date(2026, 12, 13), None, "Meal prep for the week", 0),
    (dt.date(2026, 12, 14), "9:00 AM", "Dentist", 0),
    (dt.date(2026, 12, 14), None, "Ship calendar PR", 3),
    (dt.date(2026, 12, 16), "12:30 PM", "Team holiday lunch", 0),
    (dt.date(2026, 12, 18), None, "Pay credit card", 5),
    (dt.date(2026, 12, 22), None, "Wrap gifts", 0),
    (dt.date(2026, 12, 24), "6:00 PM", "Christmas Eve dinner", 0),
    (dt.date(2026, 12, 27), None, "Clean out the garage", 0),
    (dt.date(2026, 12, 31), None, "Plan 2027 goals", 1),
]

# Open checklist items, shown indented under their task (Josh, OQ-4)
SUBTASKS = {"Ship calendar PR": ["Write the tests", "Update the README"]}

# A lighter month, to show the ANYTIME group for undated tasks (Josh, OQ-8),
# which only appears when the dated tasks leave room.
LIGHT_TASKS = [t for t in TASKS if t[2] in (
    "Return library books", "Pick up dry cleaning", "Call Mom", "Ship calendar PR", "Pay credit card")]
LIGHT_ANYTIME = ["Fix the bike light", "Read Snow Crash", "Book a haircut"]


def font(weight, size):
    return ImageFont.truetype(os.path.join(FONTS, f"Montserrat-{weight}.ttf"), size)


def snap(img):
    """Map every pixel to white, black or red exactly as the firmware does."""
    px = img.load()
    for y in range(img.height):
        for x in range(img.width):
            r, g, b = px[x, y][:3]
            if r > 127 and g < 128 and b < 128:
                px[x, y] = RED
            elif r < 128 and g < 128 and b < 128:
                px[x, y] = BLACK
            else:
                px[x, y] = WHITE
    return img


def save(img, name, epd=True):
    if epd:
        img = snap(img).quantize(palette=_palette(), dither=Image.Dither.NONE)
    path = os.path.join(OUT, name)
    img.save(path, optimize=True)
    print("wrote", os.path.relpath(path))


def _palette():
    p = Image.new("P", (1, 1))
    p.putpalette(list(WHITE + BLACK + RED) + [0] * (256 - 3) * 3)
    return p


def text_w(d, s, f):
    return d.textlength(s, font=f)


def ellipsize(d, s, f, max_w):
    if text_w(d, s, f) <= max_w:
        return s
    while s and text_w(d, s + "…", f) > max_w:
        s = s[:-1]
    return s.rstrip() + "…"


def wrap2(d, s, f, w1, w2):
    """R4 (D-48): (line 1, line 2) broken at a word (mid-word if the first word
    is too wide), line 2 cut with "…"; line 2 is None when `s` fits `w1`."""
    if text_w(d, s, f) <= w1:
        return s, None
    n = len(s)
    while n and text_w(d, s[:n], f) > w1:
        n -= 1
    cut = s.rfind(" ", 0, n + 1)
    if cut > 0:
        return s[:cut].rstrip(), ellipsize(d, s[cut:].lstrip(), f, w2)
    return s[:n], ellipsize(d, s[n:].lstrip(), f, w2)


def qr(d, data, x, y, size, color=BLACK):
    q = segno.make(data, error="l", micro=False)
    m = q.matrix
    n = len(m) + 8  # 4-module quiet zone each side
    box = size // n
    off = (size - box * n) // 2 + 4 * box
    for r, row in enumerate(m):
        for c, v in enumerate(row):
            if v:
                d.rectangle([x + off + c * box, y + off + r * box,
                             x + off + (c + 1) * box - 1, y + off + (r + 1) * box - 1], fill=color)
    return q.version


def battery(d, x, y, pct, color=BLACK):
    d.rectangle([x, y, x + 34, y + 16], outline=color, width=2)
    d.rectangle([x + 35, y + 5, x + 38, y + 11], fill=color)
    d.rectangle([x + 4, y + 4, x + 4 + int(26 * pct / 100), y + 12], fill=color)


def checkbox(d, x, y, color):
    d.rectangle([x, y, x + 15, y + 15], outline=color, width=2)


# ------------------------------------------------------------- main screen --

LIST_W = 384  # left 40 %: the to-do list
PAD = 24


def group_tasks(today, tasks):
    over = [t for t in tasks if t[0] < today]
    today_l = [t for t in tasks if t[0] == today]
    later = [t for t in tasks if t[0] > today]
    return over, today_l, later


def task_rows(t, overdue):
    """A task row, then its open checklist items indented under it (Josh, OQ-4)."""
    rows = [("task", t, overdue)]
    rows += [("sub", s, overdue) for s in SUBTASKS.get(t[2], [])]
    return rows


def draw_list(d, offline=None, tasks=TASKS, anytime=(), demo=False):
    # R3 (D-42): headers, times, count, "+ N more" and the footer at 18 px in real
    # weights; task titles and checklist items 16 px, as the badge draws them.
    f_title = font("ExtraBold", 30)
    f_group = font("Bold", 18)
    f_task = font("Medium", 16)
    f_sub = font("Medium", 16)
    f_meta = font("SemiBold", 18)
    f_bar = font("Bold", 18)
    f_foot = font("Medium", 18)
    x0, x1 = PAD, LIST_W - PAD
    y = PAD - 4

    over, today_l, later = group_tasks(TODAY, tasks)
    d.text((x0, y), "TO DO", font=f_title, fill=BLACK)
    count = f"{len(tasks) + len(anytime)} open"
    d.text((x1 - text_w(d, count, f_meta), y + 14), count, font=f_meta, fill=BLACK)
    y += 46

    if offline:
        d.rectangle([x0, y, x1, y + 30], fill=RED)
        d.text((x0 + 10, y + 4), offline, font=f_bar, fill=WHITE)
        y += 40

    row_h, sub_h = 30, 24
    bottom = H - PAD - 34  # leave room for the footer
    rows = []  # ("group", label, color), ("task", task, overdue), ("sub", title, overdue)
    if over:
        rows.append(("group", "OVERDUE", RED))
        for t in over:
            rows += task_rows(t, True)
    rows.append(("group", "TODAY · " + TODAY.strftime("%a %b ").upper() + str(TODAY.day), BLACK))
    for t in sorted(today_l, key=lambda t: -t[3]):
        rows += task_rows(t, False)
    last = None
    for t in later:
        if t[0] != last:
            rows.append(("group", t[0].strftime("%a %b ").upper() + str(t[0].day), BLACK))
            last = t[0]
        rows += task_rows(t, False)
    if anytime:  # undated tasks, last, only if there's room (Josh, OQ-8)
        rows.append(("group", "ANYTIME", BLACK))
        rows += [("task", (None, None, a, 0), False) for a in anytime]

    # Pass 1: which rows fit with one-line titles (as before R4).
    fit, more, yy = [], 0, y
    for i, row in enumerate(rows):
        remaining = sum(1 for r in rows[i:] if r[0] == "task")
        # A task needs its own row plus room for the "+ N more" line after it;
        # a group header also needs room for its first task, so it's never orphaned.
        h_need = {"group": row_h * 3 + 6, "task": row_h * 2, "sub": sub_h + row_h}[row[0]]
        if remaining > 0 and yy + h_need > bottom:
            more = remaining
            break
        fit.append(row)
        yy += {"group": row_h + 6, "task": row_h, "sub": sub_h}[row[0]]
    # R4 (D-48): the height left over is spare; cut titles and items wrap onto a
    # second line (21 px), top first, while it lasts. Nothing else moves off.
    spare = bottom - yy - (row_h if more else 0)
    wrap_h = 21

    shown = 0
    for row in fit:
        if row[0] == "group":
            y += 6
            d.text((x0, y + 4), row[1], font=f_group, fill=row[2])
            d.line([x0, y + row_h - 4, x1, y + row_h - 4], fill=row[2], width=1)
            y += row_h
        elif row[0] == "sub":
            color = RED if row[2] else BLACK
            sx = x0 + 26
            d.rectangle([sx, y + 6, sx + 11, y + 17], outline=color, width=2)
            w = x1 - sx - 20
            line1, line2 = wrap2(d, row[1], f_sub, w, w) if spare >= wrap_h else (ellipsize(d, row[1], f_sub, w), None)
            d.text((sx + 20, y + 2), line1, font=f_sub, fill=color)
            if line2:
                d.text((sx + 20, y + 2 + wrap_h), line2, font=f_sub, fill=color)
                spare -= wrap_h
                y += wrap_h
            y += sub_h
        else:
            due, time_s, title, prio = row[1]
            color = RED if row[2] else BLACK
            checkbox(d, x0, y + 7, color)
            tx = x0 + 26
            meta = (due.strftime("%b ") + str(due.day)) if row[2] else (time_s or "")
            mw = text_w(d, meta, f_meta) + 8 if meta else 0
            if prio == 5:
                d.text((x1 - mw - 14, y + 2), "!", font=font("ExtraBold", 20), fill=RED)
                mw += 18
            w1 = x1 - tx - mw
            line1, line2 = (wrap2(d, title, f_task, w1, x1 - tx) if spare >= wrap_h
                            else (ellipsize(d, title, f_task, w1), None))
            d.text((tx, y + 4), line1, font=f_task, fill=color)
            if meta:
                d.text((x1 - text_w(d, meta, f_meta), y + 4), meta, font=f_meta, fill=color)
            if line2:  # hangs under the title, runs to the right edge
                d.text((tx, y + 4 + wrap_h), line2, font=f_task, fill=color)
                spare -= wrap_h
                y += wrap_h
            y += row_h
            shown += 1
    if more:
        d.text((x0, y + 4), f"+ {more} more in TickTick", font=f_meta, fill=BLACK)

    # footer
    fy = H - PAD - 18
    d.line([x0, fy - 10, x1, fy - 10], fill=BLACK, width=1)
    foot = "Changed 7:00 AM"  # D-40: when the list last changed (full refreshes only)
    d.text((x0, fy - 2), foot, font=f_foot, fill=BLACK)
    battery(d, x1 - 40, fy, 78)
    # B1 (D-56): the battery % as a number left of the icon (5 % steps: 78 -> 80%)
    pct = "80%"
    px = x1 - 40 - 6 - text_w(d, pct, f_foot)
    d.text((px, fy - 2), pct, font=f_foot, fill=BLACK)
    if demo:  # D1 (D-54): demo mode's tag, white on red (Josh), left of the battery's number
        tag = "DEMO"
        f_tag = font("Bold", 18)
        tw = text_w(d, tag, f_tag) + 12
        tx = int(px) - 10 - tw
        d.rectangle([tx, 625, tx + tw - 1, 649], fill=RED)
        d.text((tx + 6, fy - 2), tag, font=f_tag, fill=WHITE)


def draw_month(d, year, month, today, x0, y0, x1, y1, tasks=TASKS):
    f_month = font("ExtraBold", 40)
    f_year = font("Medium", 40)
    f_wd = font("Bold", 18)
    f_day = font("SemiBold", 22)

    name = calendar.month_name[month].upper()
    d.text((x0, y0 - 6), name, font=f_month, fill=BLACK)
    d.text((x0 + text_w(d, name + " ", f_month), y0 - 6), str(year), font=f_year, fill=BLACK)
    y = y0 + 62

    cal = calendar.Calendar(firstweekday=0)  # Monday first (Josh, 2026-12-12)
    weeks = cal.monthdayscalendar(year, month)
    cw = (x1 - x0) // 7
    for i, wd in enumerate(["MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"]):
        d.text((x0 + i * cw + 8, y), wd, font=f_wd, fill=BLACK)
    y += 26
    d.line([x0, y, x0 + cw * 7, y], fill=BLACK, width=3)
    # R3: keep 64 px (+ 8 px gap) under the grid for X1's weather box (D-43);
    # the rows shrink, the day numbers don't.
    ch = min(96, (y1 - 64 - 8 - y) // len(weeks))

    by_day = {}
    for t in tasks:
        if t[0].year == year and t[0].month == month:
            by_day.setdefault(t[0].day, []).append(t)

    for r, week in enumerate(weeks):
        for c, day in enumerate(week):
            cx, cy = x0 + c * cw, y + r * ch
            if day == 0:
                continue
            date = dt.date(year, month, day)
            is_today = date == today
            if is_today:
                d.rectangle([cx + 2, cy + 3, cx + cw - 3, cy + ch - 3], fill=RED)
            ink = WHITE if is_today else BLACK
            d.text((cx + 8, cy + 6), str(day), font=f_day, fill=ink)
            # one small square per task, up to 4, then "+"
            tasks = by_day.get(day, [])
            for k, t in enumerate(tasks[:4]):
                hot = t[3] == 5 or date < today
                sq = WHITE if is_today else (RED if hot else BLACK)
                sx, sy = cx + 9 + k * 14, cy + ch - 22
                d.rectangle([sx, sy, sx + 9, sy + 9], fill=sq)
            if len(tasks) > 4:
                d.text((cx + 9 + 4 * 14, cy + ch - 26), "+", font=f_wd, fill=ink)
        d.line([x0, y + (r + 1) * ch, x0 + cw * 7, y + (r + 1) * ch], fill=BLACK, width=1)


# X1 (D-43, D-44): the weather under the grid, in R3's space (x 416..934,
# y 584..647). Black only. The badge draws it from cal/screens/wbox.py.
WEATHER = {"city": "Perth", "now": "86°", "at": "at 12:00 PM", "high": "H 93°", "low": "L 79°"}
# D1 (D-54): demo mode hides the city behind a neutral label
DEMO_WEATHER = dict(WEATHER, city="Outside")


def sun(d, x, y):
    d.ellipse([x + 12, y + 12, x + 31, y + 31], fill=BLACK)
    for bx, by, bw, bh in ((20, 0, 4, 8), (20, 36, 4, 8), (0, 20, 8, 4), (36, 20, 8, 4),
                           (6, 6, 5, 5), (33, 6, 5, 5), (6, 33, 5, 5), (33, 33, 5, 5)):
        d.rectangle([x + bx, y + by, x + bx + bw - 1, y + by + bh - 1], fill=BLACK)


def draw_weather(d, w=WEATHER):
    x0, y0, x1, h = LIST_W + PAD + 8, 584, 934, 64
    sun(d, x0, y0 + (h - 44) // 2)
    big = font("Bold", 48)
    d.text((x0 + 58, y0 + h // 2), w["now"], font=big, fill=BLACK, anchor="lm")
    mid = x0 + 58 + 112
    d.text((mid, y0 + 8), w["city"], font=font("Bold", 18), fill=BLACK)
    d.text((mid, y0 + 36), w["at"], font=font("Medium", 18), fill=BLACK)
    f = font("Bold", 24)
    d.text((x1, y0 + 4), w["high"], font=f, fill=BLACK, anchor="ra")
    d.text((x1, y0 + h - 4), w["low"], font=f, fill=BLACK, anchor="rd")


def screen_calendar(offline=None, tasks=TASKS, anytime=(), weather=WEATHER, demo=False):
    img = Image.new("RGB", (W, H), WHITE)
    d = ImageDraw.Draw(img)
    draw_list(d, offline, tasks, anytime, demo)
    d.line([LIST_W, PAD, LIST_W, H - PAD], fill=BLACK, width=2)
    draw_month(d, TODAY.year, TODAY.month, TODAY, LIST_W + PAD + 8, PAD, W - PAD, H - PAD, tasks)
    if weather:
        draw_weather(d, weather)
    return img


# --------------------------------------------------------- other screens --

def screen_setup(notice=None):
    img = Image.new("RGB", (W, H), WHITE)
    d = ImageDraw.Draw(img)
    ssid, pw = "Calendar-3F2", "48213907"
    d.text((48, 44), "Set up Wi-Fi", font=font("ExtraBold", 48), fill=BLACK)
    y = 120
    if notice:
        d.rectangle([48, y, 520, y + 34], fill=RED)
        d.text((60, y + 6), notice, font=font("Bold", 18), fill=WHITE)
        y += 52
    f_n, f_b, f_s = font("ExtraBold", 28), font("Medium", 20), font("Bold", 24)
    steps = [
        ("Scan the code with your phone's camera.", "Or join this network by hand:"),
        ("The setup page opens by itself.", "Pick your Wi-Fi and type its password."),
        ("The calendar loads.", "This takes about 30 seconds."),
    ]
    for i, (a, b) in enumerate(steps, 1):
        d.ellipse([48, y, 88, y + 40], fill=BLACK)
        d.text((60 if i != 1 else 62, y + 4), str(i), font=f_n, fill=WHITE)
        d.text((108, y + 2), a, font=font("SemiBold", 22), fill=BLACK)
        d.text((108, y + 32), b, font=f_b, fill=BLACK)
        y += 78
        if i == 1:
            d.text((108, y - 14), "Network", font=f_b, fill=BLACK)
            d.text((220, y - 18), ssid, font=f_s, fill=BLACK)
            d.text((108, y + 18), "Password", font=f_b, fill=BLACK)
            d.text((220, y + 14), pw, font=f_s, fill=BLACK)
            y += 68
    f_foot = font("Medium", 20)  # R3: the footer at 20 px
    d.line([48, H - 80, W - 48, H - 80], fill=BLACK, width=1)
    d.text((48, H - 68), "Setup closes in 10 min if nobody joins, then the calendar sleeps.", font=f_foot, fill=BLACK)
    d.text((48, H - 40), "To open it again: hold User A and press RESET.", font=f_foot, fill=BLACK)
    # QR: v2-L holds the WIFI: string for an 12-char SSID + 8-digit password
    d.rectangle([600, 120, 912, 432], outline=BLACK, width=2)
    qr(d, f"WIFI:T:WPA;S:{ssid};P:{pw};;", 604, 124, 304)
    d.text((612, 448), "Scan to join", font=font("Bold", 20), fill=BLACK)
    return img


def screen_ticktick():
    """Option A (T0, D-45; T1): the read-only token comes from the Mac, over USB
    or pasted on the setup page."""
    img = Image.new("RGB", (W, H), WHITE)
    d = ImageDraw.Draw(img)
    d.text((48, 44), "Connect TickTick", font=font("ExtraBold", 48), fill=BLACK)
    d.text((48, 120), "Sign in so the calendar can read your tasks. It never changes them.",
           font=font("Medium", 22), fill=BLACK)
    y = 190
    for i, (a, b) in enumerate([
        ("On your Mac, run tools/ticktick_login.py.", "Scan its code with your phone, tap Allow."),
        ("Plug the calendar into the Mac.", "Then press its update button (Menu -)."),
        ("Your month appears here.", "Sign-ins last 6 months, then it asks again."),
    ], 1):
        d.ellipse([48, y, 88, y + 40], fill=BLACK)
        d.text((61, y + 4), str(i), font=font("ExtraBold", 28), fill=WHITE)
        d.text((108, y + 2), a, font=font("SemiBold", 22), fill=BLACK)
        d.text((108, y + 32), b, font=font("Medium", 20), fill=BLACK)
        y += 84
    d.text((48, y + 6), "No cable? Hold User A and press RESET,", font=font("Medium", 20), fill=BLACK)
    d.text((48, y + 38), "join the setup Wi-Fi, paste the code at", font=font("Medium", 20), fill=BLACK)
    d.text((48, y + 74), "http://192.168.4.1/ticktick", font=font("Bold", 26), fill=BLACK)
    d.rectangle([624, 180, 912, 468], outline=BLACK, width=2)
    qr(d, "http://192.168.4.1/ticktick", 628, 184, 280)
    d.text((636, 483), "Paste page (setup Wi-Fi)", font=font("Medium", 18), fill=BLACK)
    return img


def screen_low_battery():
    img = Image.new("RGB", (W, H), WHITE)
    d = ImageDraw.Draw(img)
    bx, by = 330, 170
    d.rectangle([bx, by, bx + 260, by + 130], outline=BLACK, width=10)
    d.rectangle([bx + 265, by + 40, bx + 290, by + 90], fill=BLACK)
    d.rectangle([bx + 18, by + 18, bx + 50, by + 112], fill=RED)
    t = "Charge me"
    f = font("ExtraBold", 56)
    d.text(((W - text_w(d, t, f)) / 2, 350), t, font=f, fill=BLACK)
    for i, s in enumerate(["Battery is at 6 %. The calendar has stopped updating.",
                           "Plug in USB-C. It updates again within a minute."]):
        f2 = font("Medium", 22)
        d.text(((W - text_w(d, s, f2)) / 2, 440 + i * 34), s, font=f2, fill=BLACK)
    s = "Last list: 12:00 PM Sat Dec 12"
    f3 = font("SemiBold", 16)
    d.text(((W - text_w(d, s, f3)) / 2, H - 60), s, font=f3, fill=BLACK)
    return img


# ------------------------------------------------------------ phone pages --

PW, PH = 390, 844
INK, MUTED, LINE, ACCENT, BG, CARD = (17, 17, 17), (110, 110, 110), (225, 225, 225), (214, 40, 40), (247, 246, 243), (255, 255, 255)


def phone(title, body, sheet="Cancel"):
    img = Image.new("RGB", (PW, PH), BG)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, 0, PW - 1, PH - 1], radius=44, outline=(40, 40, 40), width=6)
    d.text((28, 24), "9:41", font=font("SemiBold", 15), fill=INK)
    # the iOS sign-in sheet's corner button: Cancel, then Done once the badge
    # answers Apple's probe with Success after Connect (X1, D-44)
    d.text((PW - 28, 46), sheet, font=font("SemiBold" if sheet == "Done" else "Medium", 15),
           fill=(10, 100, 230), anchor="ra")
    d.text((28, 70), "CALENDAR SETUP", font=font("Bold", 12), fill=ACCENT)
    d.text((28, 90), title, font=font("ExtraBold", 28), fill=INK)
    body(d, 150)
    return img


def field(d, y, label, value, secret=False):
    d.text((28, y), label, font=font("SemiBold", 13), fill=MUTED)
    d.rounded_rectangle([28, y + 20, PW - 28, y + 66], radius=10, fill=CARD, outline=LINE, width=2)
    d.text((44, y + 33), "•" * 10 if secret else value, font=font("Medium", 17), fill=INK)
    return y + 84


def button(d, y, label, primary=True):
    d.rounded_rectangle([28, y, PW - 28, y + 52], radius=12, fill=INK if primary else CARD,
                        outline=INK, width=2)
    f = font("Bold", 17)
    d.text(((PW - text_w(d, label, f)) / 2, y + 15), label, font=f, fill=CARD if primary else INK)
    return y + 68


def bars(d, x, y, n):
    for i in range(4):
        h = 5 + i * 4
        d.rectangle([x + i * 6, y + 18 - h, x + i * 6 + 3, y + 18], fill=INK if i < n else LINE)


def page_networks(d, y):
    d.text((28, y), "Pick the Wi-Fi the calendar should use.", font=font("Medium", 15), fill=MUTED)
    y += 36
    d.rounded_rectangle([28, y, PW - 28, y + 6 * 56], radius=14, fill=CARD, outline=LINE, width=2)
    for i, (name, n, lock) in enumerate([("Martin-Home", 4, True), ("Martin-Home-Guest", 3, True),
                                         ("NETGEAR-4F", 2, True), ("xfinitywifi", 2, False),
                                         ("DIRECT-HP-Printer", 1, True), ("Other network…", 0, False)]):
        ry = y + i * 56
        if i:
            d.line([44, ry, PW - 44, ry], fill=LINE, width=1)
        d.text((44, ry + 17), name, font=font("SemiBold" if i == 0 else "Medium", 16), fill=INK)
        if n:
            bars(d, PW - 72, ry + 18, n)
        if lock:  # small padlock: shackle arc over a body
            lx, ly = PW - 98, ry + 20
            d.arc([lx + 1, ly - 7, lx + 11, ly + 5], 180, 360, fill=MUTED, width=2)
            d.rounded_rectangle([lx - 1, ly, lx + 13, ly + 11], radius=2, fill=MUTED)
    y += 6 * 56 + 18
    d.text((28, y), "Only 2.4 GHz networks show up here.", font=font("Medium", 13), fill=MUTED)
    button(d, y + 32, "Scan again", primary=False)


def page_password(d, y):
    y = field(d, y, "NETWORK", "Martin-Home")
    y = field(d, y, "PASSWORD", "", secret=True)
    d.text((28, y - 10), "Show password", font=font("SemiBold", 13), fill=ACCENT)
    y += 26
    y = field(d, y, "TIME ZONE (from this phone)", "America/New_York")
    d.text((28, y - 10), "Used for 'today' and the midnight update.", font=font("Medium", 13), fill=MUTED)
    y += 26
    # X1: the weather's city (blank: found from the internet address) and units
    d.text((28, y), "CITY FOR THE WEATHER", font=font("SemiBold", 13), fill=MUTED)
    d.rounded_rectangle([28, y + 20, PW - 28, y + 66], radius=10, fill=CARD, outline=LINE, width=2)
    d.text((44, y + 33), "Leave blank to find it automatically", font=font("Medium", 15), fill=(160, 160, 160))
    y += 84
    d.text((28, y - 10), "Leave blank to find it automatically.", font=font("Medium", 13), fill=MUTED)
    y += 22
    d.text((28, y), "TEMPERATURE", font=font("SemiBold", 13), fill=MUTED)
    half = (PW - 56 - 10) // 2
    for i, u in enumerate(("°F", "°C")):
        bx = 28 + i * (half + 10)
        d.rounded_rectangle([bx, y + 20, bx + half, y + 66], radius=10, fill=CARD, outline=LINE, width=2)
        cx = bx + half // 2 - 18
        d.ellipse([cx, y + 35, cx + 15, y + 50], outline=INK, width=2)
        if i == 0:
            d.ellipse([cx + 4, y + 39, cx + 11, y + 46], fill=INK)
        d.text((cx + 24, y + 33), u, font=font("Medium", 17), fill=INK)
    y += 90
    button(d, y, "Connect")


def page_connecting(d, y):
    cx, cy = PW // 2, y + 110
    d.arc([cx - 40, cy - 40, cx + 40, cy + 40], 200, 470, fill=INK, width=8)
    f = font("Bold", 20)
    s = "Joining Martin-Home…"
    d.text(((PW - text_w(d, s, f)) / 2, cy + 70), s, font=f, fill=INK)
    for i, s in enumerate(["Keep this page open.", "Your phone may drop off this network",
                           "for a few seconds. That's expected."]):
        f2 = font("Medium", 15)
        d.text(((PW - text_w(d, s, f2)) / 2, cy + 110 + i * 24), s, font=f2, fill=MUTED)


def page_done(d, y):
    cx, cy = PW // 2, y + 110
    d.ellipse([cx - 44, cy - 44, cx + 44, cy + 44], fill=INK)
    d.line([cx - 20, cy, cx - 4, cy + 16, cx + 22, cy - 14], fill=CARD, width=9, joint="curve")
    f = font("Bold", 22)
    s = "Connected"
    d.text(((PW - text_w(d, s, f)) / 2, cy + 70), s, font=f, fill=INK)
    for i, s in enumerate(["The calendar joined Martin-Home.", "It loads on the badge in about a minute.",
                           "The weather finds your city by itself", "after setup, in °F."]):
        f2 = font("Medium", 15)
        d.text(((PW - text_w(d, s, f2)) / 2, cy + 110 + i * 24), s, font=f2, fill=MUTED)
    button(d, cy + 230, "Done")


def page_failed(d, y):
    d.rounded_rectangle([28, y, PW - 28, y + 96], radius=14, fill=(253, 236, 236), outline=ACCENT, width=2)
    d.text((44, y + 16), "Couldn't join Martin-Home", font=font("Bold", 17), fill=ACCENT)
    d.text((44, y + 44), "The password was wrong.", font=font("Medium", 15), fill=INK)
    d.text((44, y + 66), "Nothing was saved.", font=font("Medium", 15), fill=INK)
    y += 120
    y = field(d, y, "PASSWORD", "", secret=True)
    y += 10
    y = button(d, y, "Try again")
    button(d, y, "Pick another network", primary=False)


def phones():
    pages = [("Choose Wi-Fi", page_networks), ("Martin-Home", page_password),
             ("Connecting", page_connecting), ("All set", page_done), ("Try again", page_failed)]
    gap = 36
    sheet = Image.new("RGB", (len(pages) * (PW + gap) + gap, PH + 2 * gap + 30), (255, 255, 255))
    d = ImageDraw.Draw(sheet)
    for i, (title, body) in enumerate(pages):
        x = gap + i * (PW + gap)
        sheet.paste(phone(title, body, "Done" if body is page_done else "Cancel"), (x, gap))
        d.text((x + 4, PH + gap + 8), f"{i + 1}. {title}", font=font("Bold", 18), fill=INK)
    return sheet


def main():
    global FONTS
    ap = argparse.ArgumentParser()
    ap.add_argument("--fonts", required=True, help="directory with Montserrat-{Regular,Medium,SemiBold,Bold,ExtraBold}.ttf")
    FONTS = ap.parse_args().fonts
    save(screen_calendar(), "screen-01-calendar.png")
    save(screen_calendar(offline="OFFLINE · list from 7:00 AM"), "screen-02-calendar-offline.png")
    save(screen_setup(), "screen-03-wifi-setup.png")
    save(screen_setup(notice="Couldn't join Martin-Home on 3 wakes in a row"), "screen-04-wifi-setup-fallback.png")
    save(screen_ticktick(), "screen-05-connect-ticktick.png")
    save(screen_low_battery(), "screen-06-low-battery.png")
    save(screen_calendar(tasks=LIGHT_TASKS, anytime=LIGHT_ANYTIME), "screen-07-calendar-light-month.png")
    # D1 (D-54): demo mode, the built-in sample tasks (the same sample as screen-01)
    save(screen_calendar(weather=DEMO_WEATHER, demo=True), "screen-08-calendar-demo.png")
    save(phones(), "setup-page-flow.png", epd=False)


if __name__ == "__main__":
    main()
