"""Job for tests/r1_simrun.py: draw every case in /data/r1_spec.json (R1).

Written by tests/r1_golden.py. Saves each frame to /data/r1_golden/<name>.bin
(black plane, then red) and prints `R1CASE <name> <hash> <ms>`.
"""

import json
import os
import time

from cal import screens

try:
    os.mkdir("/data/r1_golden")
except OSError:
    pass

with open("/data/r1_spec.json") as f:
    spec = json.load(f)

for name, call, args in spec:
    t0 = time.ticks_ms()
    if call == "calendar_changed":
        h = screens.calendar(*args, footer="changed")
    elif call == "calendar_weather":  # X1
        h = screens.calendar(*args[:4], footer="updated", weather=args[4])
    elif call == "calendar_demo":  # D1
        h = screens.calendar(*args[:4], footer="changed", weather=args[4], demo=True)
    elif call == "calendar_events":  # G1
        h = screens.calendar(*args[:4], footer="changed", weather=args[4], events=args[5], demo=args[6])
    elif call == "calendar":
        h = screens.calendar(*args, footer="updated")
    else:
        h = getattr(screens, call)(*args)
    ms = time.ticks_diff(time.ticks_ms(), t0)
    with open("/data/r1_golden/%s.bin" % name, "wb") as f:
        f.write(bytes(display._framebuffer_black))
        f.write(bytes(display._framebuffer_red))
    print("R1CASE", name, h, ms)

# fonts.text_width() must match LVGL's own measure (lv.text_get_width) exactly
from cal.screens import fonts as F

bad = 0
styles = [(size, 0) for size in (14, 16, 24, 28, 32, 40, 48)] + [(size, 0, face) for size, face in sorted(F.FILES)]
for style in styles:
    font = F.lv_font(style)[0]  # R3: the runtime .bin fonts too
    if len(style) > 2 and F.loaded(style[0], style[2]) is None:
        bad += 1
        print("R1WIDTH", style, "didn't load")
        continue
    for s in ("TO DO", "15 open", "Renew car registration", "Email landlord about heater", "Nov 28",
              "3:30 PM", "12:00 AM", "Update the README", "+ 6 more in TickTick", "Cafe with Zoe and Jose",
              "AVAWATo.r,Ty'Yo", "WAVE yoyo Tj fj LT", "Set up Wi-Fi", "DECEMBER ", "Charge me",
              "TODAY \u2022 SAT DEC 12", "Updated 12:00 PM \u2022 Next 6:00 PM", "\u00b0F",
              "OFFLINE \u2022 list from Fri 7:00 PM", "Changed 7:00 AM", "DEMO", "100% 80% 65% 5% USB", "Password", "-12\u00b0 \u2014 H 91\u00b0 L 79\u00b0",
              "\u21bb 7:00 AM \u00b7 Wait\u2026 \u2013 ok"):
        if len(style) == 2 and any(ord(c) > 255 and c != "\u2022" for c in s):
            continue  # not in the built-in fonts
        want = lv.text_get_width(s, len(s.encode()), font, 0)
        got = F.text_width(s, style)
        if want != got:
            bad += 1
            print("R1WIDTH", style, repr(s), "lvgl", want, "fonts", got)
print("R1WIDTHS", bad)
