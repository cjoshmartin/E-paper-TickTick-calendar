# E-paper calendar: implementation plan

*Written 2026-12-12 by Claude from Josh's answers in the session. Status: **Draft, waiting for Josh's review.***

The 2026 Supercon Billboard Badge becomes a single-purpose wall calendar: the current month on the right, every open TickTick task due this month (plus anything overdue) on the left. It runs on battery, wakes four times a day, updates the panel and goes back to deep sleep. A Wi-Fi captive portal sets it up from a phone.

The work is split into **tracks that separate agents can build at the same time** (§9). The interfaces between them are fixed first, in P0 (§6).

| Read this | For |
|---|---|
| [`design/README.md`](design/README.md) | The screens and the phone setup page, drawn at real size |
| [`spikes/ticktick-spike-plan.md`](spikes/ticktick-spike-plan.md) | How the TickTick questions get answered |
| [`case-plan.md`](case-plan.md) | The OpenSCAD case with a folding stand, and the wall dock it slides out of (track E) |
| [`phases/README.md`](phases/README.md) | The rules for every phase agent, and the parallel schedule |
| [`handoffs/TEMPLATE.md`](handoffs/TEMPLATE.md) | What each phase leaves behind |
| [`../prompts/prompt-1-calendar-plan.md`](../prompts/prompt-1-calendar-plan.md) | The brief this plan was written from |

![The main screen](design/screen-01-calendar.png)

---

## 0. Inputs (Josh's answers, 2026-12-12)

| # | Question | Josh's answer |
|---|---|---|
| D-1 | What does the badge become? | A calendar device only. Rewrite `firmware/badge/` in place. The app switcher goes away. Docs live in `docs/`. |
| D-2 | Where do the TickTick sign-in and token live? | **Decided by the spike** (T0). Three options are on the table (§4.2). |
| D-3 | Which tasks? | Every open task with a due date in the current month. |
| D-4 | Overdue from earlier months? | Yes: every open task with a due date before today, at the top in red. |
| D-5 | Layout | To-do list on the left, month calendar on the right. |
| D-6 | Week and clock | Week starts **Monday**. **12-hour** times. |
| D-7 | What red means | **Today's date**, **overdue tasks**, **high priority** (TickTick priority 5). |
| D-8 | Power | **Battery, deep sleep.** |
| D-9 | Wake times | **00:05, 07:00, 12:00 and 18:00** local time. |
| D-10 | Buttons | **Nothing** during normal use, except the **update-now button** (D-33). |
| D-11 | Getting back into Wi-Fi setup | **Both**: hold **User A** while pressing **RESET** (User B is broken on Josh's badge, so D-19 moved it to User A), *and* automatically after the saved Wi-Fi fails on **3 wakes in a row**. |
| D-12 | Setup access point security | **WPA2 with a random password**, shown on the panel with a Wi-Fi QR code. |
| D-13 | Time zone | **From the phone's browser** during setup. |
| D-14 | Using the badge on USB | Agents are **free** to copy files to it and reflash it. |
| D-15 | Tracking | Plan and phase briefs in the repo only. **No Linear tickets yet.** |
| D-16 | Splitting the work | Plan it so **several agents can work in parallel**. |
| D-17 | Battery soak | **Skip the 7-day soak.** Battery life is calculated from measurements instead. |
| D-18 | Battery | A **505060 LiPo, 1800 mAh** on J1. |
| D-19 | Setup button | **User A** (GPIO39). User B is broken on Josh's badge. |
| D-21 | Upstream | **Hard fork.** Delete or change anything the calendar doesn't need. |
| D-22 | Current meter | **None.** Battery life is estimated, then seen in use from the voltage logged every wake. |
| D-23 | If the LEDs drain the battery | **Accept it** (recharge more often). |
| D-24 | TickTick service | **ticktick.com**, no developer app registered yet |
| D-25 | Recurring tasks and subtasks | **Next occurrence only**; open **checklist items shown indented** under their task |
| D-26 | Tasks with no due date | **Shown at the bottom** in an `ANYTIME` group, if there's room |
| D-27 | Secrets on flash | **Plain text is fine** |
| D-28 | Portal times out with no Wi-Fi ever saved | **Retry at the next scheduled wake** |
| D-29 | LEDs | ~~A brief dim blink while updating~~ → superseded by D-41 (button presses only) |
| D-30 | Wake timing | **Up to 5 min late is fine** |
| D-31 | Low battery | **10 %** |
| D-32 | Claude's proposals | **Approved:** LVGL with built-in fonts, redraw only on change, bundled time-zone table, dev stay-awake flag |
| D-33 | Update now | **SW6, GPIO15** (the board's silkscreen says "Menu −"; `lib/button.py` calls it Menu + because the labels are swapped). GPIO15 can **wake the chip from deep sleep**, so a press wakes it, fetches and updates. Reachable docked through a top-edge pad (case plan E-D24). RESET and power-on still start the same wake. |
| D-34 | Setup access point | **Approved:** one phone at a time (`max_clients = 1`), and no TickTick/TLS calls while the AP is up |
| D-35 | Footer | ~~When the list last changed~~ → superseded by D-37 |
| D-36 | Updating the panel | **Partial update: only redraw what changed** (Josh: "Do a partial update only update the information that has changed"). Nothing changed → the panel isn't touched (the LEDs still blink, D-29). Feasibility with red on the panel is proved in R2 (§5). |
| D-37 | Footer, revised | **`Updated 12:00 PM · Next 6:00 PM` again, refreshed with a partial update on most wakes, plus a full refresh now and then** (Josh: "most of the time the footer with a partial update ... it might need an additional full screen update occasionally"). The full ones: the 00:05 wake every day, any change that touches red, and after a cap of partial updates (R2 sets it). If R2 can't do partial updates safely, the footer falls back to D-35's "Changed" time. |
| D-38 | Order and Josh's time | **TickTick second to last, the case last**, because they take the most time and help. **The plan should be mostly hands-off for Josh**: until TickTick lands the calendar runs on demo tasks, and his asks are batched into a few sessions (`phases/README.md`, "Josh's touchpoints"). |
| D-39 | Pre-approved | Agents may, without asking: drop the Mac's Wi-Fi briefly for portal tests; install dev tools (OpenSCAD, the simulator build, Python packages in virtualenvs); create and delete a TickTick test list through the API with the spike's dev app; **merge their own phase PRs** into `cjoshmartin/e-paper-calender` once every check passes (never `main`). |
| D-40 | Updating the panel, after R2 (supersedes the partial path of D-36/D-37) | **Full refreshes only: partial updates off** (Josh, 2026-12-13, after looking at the panel: a full refresh then 8 partial updates left the red "solid red, no speckles, fading, pink or grey haze", but **the ghosting bothers him; he'd rather have full refreshes only**). A screen that changed gets a full refresh (~34 s with red); a screen that didn't change isn't touched. The footer shows when the list last changed, `Changed 7:00 AM` (D-35), so it doesn't force a refresh every wake. R2's partial-update code stays behind a switch (`cal/screens/refresh.py` `PARTIAL`, cap 8). |
| D-41 | LED feedback (supersedes D-29) | **Only when someone presses a button** (the update button SW6, or RESET): within a second of the wake, a **dim blue chase** while it fetches and draws, then a **short green flash** if it worked (changed or not) or **red** if Wi-Fi or the fetch failed, then dark. **Scheduled wakes stay dark** (nobody's watching, saves battery, no light at midnight). Josh, 2026-12-13: "light up the leds after the device wakes up from a button press so that way we can give feedback that something happened". With partial updates off (D-40), a press with nothing changed leaves the panel untouched, so the LEDs are the only sign it worked. **Amended 2026-12-13 (Josh, I1 session: "the leds should keep doing something til the screen is finished updated"):** the blue chase keeps running until the **panel refresh has finished** (the setup screen or the calendar fully drawn), then the green or red flash; if nothing is drawn (nothing changed) it runs until the fetch is done. During setup: chase while the setup screen draws, a flash, dark while it waits for the phone, then the chase again while the calendar draws. |
| D-42 | Text size (after the 2026-12-13 panel look) | **The 16 px task titles are fine; the 14 px group headers, times and footer, and the setup screen's footer, are too small.** Make them bigger with runtime `.bin` fonts (18–20 px, real Bold/SemiBold weights) loaded by the firmware's own `binfont` loader: no reflash. The flashed firmware has Montserrat 14, 16 and 24–48 only. Phase R3. |
| D-43 | Weather (Josh, 2026-12-13) | **In the empty space under the calendar grid: the temperature at the last update plus today's high and low**, from **Open-Meteo** (free, no key). **A City field on the setup page** (looked up once, coordinates saved). **°F by default, with a °F / °C choice on the setup page.** Built **right after I1, before TickTick**. Adds contract C-8 (`/data/weather.json` and config keys). Phase X1. |
| D-44 | Weather location and the iPhone "Done" button (Josh, 2026-12-13, after the I1 session) | **Find the location automatically, and let Josh correct it.** Josh asked for the browser's location API. It can't work here: browsers only allow it on HTTPS pages, and the setup page is plain `http://192.168.4.1`. Instead, on the first wake after setup with no city saved, the badge looks up its **approximate location from its public IP** (a free HTTPS service, no key; one call, not every wake), saves `city`, `lat` and `lon`, and the weather box shows the city name so a wrong guess is visible. The setup page's City field shows the saved city and **overrides it** when Josh types a different one. **iPhone "Done":** after a successful Connect, the portal answers Apple's captive probe with its "Success" page, so the iOS sign-in sheet changes **Cancel** to **Done**. The portal then closes on its own after a short grace period. Seen on Josh's iPhone: the setup page opened by itself and the time zone filled in correctly. Phase X1. |
| D-45 | TickTick sign-in, after the spike (Josh, 2026-12-13, T0) | **Option A: a read-only token from the dev app** (Josh picked "A: read-only, renew yearly-ish (Recommended)"). The badge holds a `tasks:read` OAuth token from `Badge Calendar (dev)`, made on the Mac with `tools/ticktick_spike/oauth_local.py` (Josh taps Allow on his phone). The token lasts **180 days** and has **no refresh token**, so Josh taps Allow again about twice a year. The badge shows the Connect-TickTick screen when the token is refused or near expiry. The client secret never goes on the badge. Shape in C-3. Evidence: [`spikes/ticktick-spike-findings.md`](spikes/ticktick-spike-findings.md). |
| D-46 | TickTick subtasks (Josh, 2026-12-13, T0) | **Indented under their parent** (Josh picked "Indented under parent (Recommended)"): the parent task, then its **open** subtasks indented below it, as D-25 does for checklist items. **Note for T1:** subtasks come back from the API as separate tasks with `parentId` (the parent lists them in `childIds`). 13 of Josh's 34 open tasks are subtasks, 12 of them undated, some nested more than one level. Put each open subtask's title in its parent's `items` after the open checklist items (C-1 unchanged), one indent level whatever the depth, and don't list it again as its own row. A subtask whose parent isn't shown (done, or due after this month) is shown as an ordinary task. |
| D-47 | Weather box after X1 (Josh, 2026-12-13) | **Weather box keeps 'now + time + high/low'** (Josh, 2026-12-13, after X1). He accepted that this makes every wake a full refresh, with about 125 days of battery instead of about 190. Josh's answer: *"Keep now + time + high/low."* |
| D-48 | Long task titles (Josh, 2026-12-13, looking at his real tasks on the panel) | **A title that doesn't fit wraps onto a second line, but only into spare space** (Josh: *"if there is space on the screen can you have the long worded task wrap to a second line if there is space on the screen"*). The list is laid out with one-line titles first, exactly as before; the height left over (above `+ N more`, or above the footer when every task shows) is spare. Going down the list, each title or checklist item/subtask that was cut gets a second line (21 px) while the spare lasts; the rest keep `...` on one line. So wrapping **never hides a task** and `+ N more` never changes. The break is at a word (mid-word, no hyphen, when the first word alone is too wide); the second line hangs under the title's text, runs to the right edge (the time/date column and `!` are on the first line only) and ends in `...` if it still doesn't fit. **Never a third line.** Items wrap the same way in their narrower column. Red, the times/dates column and the group headers are unchanged. Phase R4. |
| D-49 | Remote control: when changes land (Josh, 2026-12-14) | **At the next scheduled wake** (Josh: *"Next scheduled wake"*). No extra wakes: a change in the remote file applies at 00:05, 07:00, 12:00 or 18:00, or at an SW6 press. Battery stays at about 125 days (D-47); the fetch adds one small TLS GET per wake. Phase C1. |
| D-50 | Remote control: what Josh controls (Josh, 2026-12-14) | **Update now, settings and firmware.** *Update now* becomes a **forced full refresh** at the next wake (every scheduled wake already fetches): a `refresh` value the badge remembers, so each new value redraws once (useful against ghosting). *Settings:* city, °F/°C, wake times, the low-battery level. *Firmware update:* the badge downloads and installs a new version from GitHub, **pinned** to the tag or sha the file names (a merge to `main` alone changes nothing), with a **safe rollback** if it fails. Never the MicroPython/LVGL binary, the font format, eFuses, flash encryption or secure boot. |
| D-51 | Remote control: where (Josh, 2026-12-14) | **A file on GitHub** (Josh: *"A file on GitHub"*): `remote/badge.json` on `main`, edited from the GitHub app or website, read on every wake over verified TLS (pinned roots). A key in the file wins over the badge's own setting; removing it brings the local setting back. A missing, unreachable or broken file changes nothing. |
| D-52 | Remote control: who (Josh, 2026-12-14) | **Public file in the repo** (Josh: *"its fine as public file in the repo right?"*; the coordinator: yes, with rules). **Never secrets in it** (Wi-Fi and the TickTick token stay on the badge); a city put there is public; **anyone with write access to the repo can run code on the badge** (only Josh today). The badge checks GitHub's certificate and every file's sha256; a signed manifest is recommended, not built. |
| D-53 | Remote control: status back (Josh, 2026-12-14) | **None for now** (Josh didn't pick "status back to me"). Each remote change and its result goes in the badge's own log (`/data/log.txt`, `wakes.txt` v3, `tools/readlog.py`). |
| D-54 | Demo mode: a privacy mode for showing the badge to friends (Josh, 2026-12-14) | **Toggle: "User A + Menu −"**: hold **User A** (GPIO39, SW4), tap **Menu −** (SW6, GPIO15, the update button, which wakes the chip from deep sleep), and keep holding User A until the blue LEDs start; each time, demo mode flips. (Josh asked about Menu + (GPIO40): it can't wake the chip, only RTC GPIOs 0–21 can, and the new case has pads only for User A and Menu −.) The wake reason keeps it apart from **User A + RESET** (setup, D-19): a GPIO15 wake with User A held is the toggle, a RESET/power-on with User A held is setup; User A is read twice, as I1 does (~1–2 s and ~4 s). A plain Menu − press is still "update now". **What it hides:** the task titles (the built-in sample tasks from `cal/source_demo.py`, dates moved around today, **instead of** TickTick, which isn't fetched at all) and **the city name** in the weather box (shown as the neutral label **`Outside`**; temperature, icon, time and high/low stay). **Nothing else:** the footer's `Changed` time and the battery stay. **How it ends: "When I toggle it off"**: it stays on across scheduled wakes and power loss until the combo again (the flag is in `/data/demo.json`, not RTC memory). **Marker:** a small **`DEMO`** tag in the footer, **white on red** (Josh, after checking it on the panel: *"make demo appear in red please"*; the one red outside D-7). **Not** switchable from remote settings. Toggling redraws at once (full refresh); the LEDs chase, then **two green blinks for on, one for off** (red if Wi-Fi or the fetch failed). Off fetches TickTick in that same wake. Phase D1, [`handoffs/D1.md`](handoffs/D1.md). |
| D-55 | Multi-day events from Google Calendar (Josh, 2026-12-15) | **Calendar: "Google Calendar"**, read from the calendar's **"Secret address in iCal format"**: a private, read-only `.ics` link, with no sign-in on the badge. **Display: "Bars across the month grid"**: each event is a thin labelled **bar** spanning its days, like a wall calendar; it wraps at the week's end and carries on in the next row. **Which events: "All-day events of 2+ days"**: only all-day events (`DTSTART;VALUE=DATE`) spanning 2 or more days (iCal's `DTEND` is exclusive); timed and single-day events are ignored. **Colour: "Red"**: the bars are red, with white labels (the second red outside D-7, after D-54's tag). A bar crossing today's red square keeps its red and is set off by white gaps inside the square. **"Only for now"**: events only, no TickTick changes. G1's choices: the link is a credential, kept in `secrets.json` (C-3 `gcal`, up to 3 links) and masked in the log, and it reaches the badge from a one-time page on the Mac plus USB (`tools/gcal_link.py`), or the setup page's `/calendar` step. The feed is streamed, gunzipped and parsed line by line; this month and the next are kept (C-9 `/data/events.json`). Simple yearly, monthly, weekly and daily repeats, EXDATE, moved and cancelled instances are supported; other repeat rules are skipped and logged. At most 2 lanes per week row (1 in a 6-row month), then `+N`. Fetched after the tasks and the weather. A failure keeps the last good events, is never red and never a failed wake. Demo mode shows two made-up events instead. Phase G1, [`handoffs/G1.md`](handoffs/G1.md). |
| D-56 | Battery % as a number (Josh, 2026-12-20) | **The footer shows the battery % as a number next to the icon** (Josh: *"Can we update the code to show battery percentage as a number with the battery icon."*): e.g. **`80%`**, black (red keeps D-7's meaning), Medium 18 like the footer text, 6 px left of the icon, which stays. **Steps of 5 %**, and on battery the number **only goes down**: it moves down a step as soon as a reading rounds lower, and up only on USB or for a reading 10 % or more above it (charged while the badge slept). The voltage curve is flat in the middle (~3 % per 10 mV), so whole percents, or a number that can go back up, would wobble from wake to wake. (Every wake already redraws for the weather box's time, D-47, so this is about the number looking steady, not about extra refreshes.) **On USB** the sense pin reads VBUS, not the cell (`power.py`: the % is a fixed 100 there), so the footer says **`USB`** with a full icon instead of a made-up number; the screen gets `on_usb` as an optional extra in C-4's `status` (missing = false). **No reading** (None): neither number nor icon, as before. **Room:** right to left the icon, the number, the `DEMO` tag (D-54), then the footer text in what's left, measured with the real font metrics: D-40's `Changed …` (the badge's footer) always fits whole at 18 px; in demo mode `Changed <time>` fits (at 16 px with `100%`), and an older `Changed Wed 10:48 PM` (only with `demo_tasks_day` set) drops `Changed`. D-37's `Updated 12:00 PM · Next 6:00 PM` (only with partial updates on) fits whole with a 24-hour clock and drops `Updated` with a 12-hour one (`12:00 PM · Next 6:00 PM`); only with the `DEMO` tag too is it cut. The charge-me screen (D-31) is unchanged. Phase B1, [`handoffs/B1.md`](handoffs/B1.md). |
| D-57 | Battery tracking: a history on the badge and a Google Sheet (Josh, 2026-12-20) | **Both** (Josh chose both over today's `wakes.txt` alone, which holds ~1–2 months and needs USB). **1. On the badge:** `/data/battery.csv`, **one line per local day**: `date,wakes,mv_min,mv_max,mv_last,pct,shown,usb,charge,mv_pre,mv_post` (on-battery mV only, the raw % of the lowest reading, the lowest shown %, USB seen, a **charge mark** `usb` or `up`, and the readings either side of the charge). Today's line is in `/data/battery_day.json`, rewritten atomically (temp + rename) each wake; the first wake of a new day appends yesterday (checked against the file's last date, so a power cut can't write it twice). **Capped at 32 KB** (~800 days), the oldest quarter dropped. `up` = a reading 10 % (D-56's `BAT_UP`) above the one before, on battery: a charge the badge slept through. `tools/readlog.py` splits the days into **charge cycles** (start/end date and %, days, % per day, projected life of a full charge). **2. A Google Sheet on Josh's account:** an **Apps Script web app** bound to a Sheet (`tools/sheet/battery_log.gs`, "Execute as: me", "Who has access: Anyone"); the badge POSTs JSON, the script checks a **shared secret**, appends one row per reading and skips one it already has (same badge id and epoch), and keeps a chart tab per badge. Columns: Received, Badge (name or id), Badge ID (last 3 bytes of the chip id, hex), Local time, Epoch (UTC), mV, Battery %, Shown %, USB, Wake, Firmware, Wi-Fi dBm, Chip °C. **Sent every wake with Wi-Fi** (B2's choice, as the coordinator leaned): Wi-Fi is up anyway, 4 points a day show the curve and a dead badge within hours; it costs ~2–3 s × 4 ≈ 0.3 mAh/day, ~3 days off ~125, against ~1 day for once a day. The last network step, **6 s budget** (DNS aside), verified TLS with G1's GTS roots; Apps Script's **302 to script.googleusercontent.com counts as sent and isn't followed** (a 302 to accounts.google.com means the deployment isn't "Anyone"). Not sent (no Wi-Fi, no clock, charge-me screen, a failure): **queued** in `/data/sheet_queue.json`, at most **48**, the newest, all sent in the next POST. Never fails the wake or turns the LEDs red. **Demo mode sends too** (battery readings aren't personal; the Sheet is private). The **URL and the secret are credentials**: C-3 gains an optional `sheet` `{"url", "secret", "name"?, "saved_at"}` (masked in the log; `name` isn't secret), set over USB by `tools/sheet_link.py install --name` from `sheet.env` (main checkout, chmod 600, git-ignored), which `tools/sheet_link.py paste` fills from a one-time LAN page that also hands out the script with the secret filled in. Not on the setup portal (not needed). `wakes.txt` v5 adds `shown`, `sheet`, `sh_ms`. Phase B2, [`handoffs/B2.md`](handoffs/B2.md). |
| D-20 | Case | A new **OpenSCAD** case: thin back with cut-outs, **print-in-place folding stand at 20°**, and a **wall dock** that stays on the wall on Command strips while the case slides on and off it on dovetails (charge it and press User A while docked), printed on a **Bambu**. Details and Josh's answers: [`case-plan.md`](case-plan.md) §0. |

Anything not in this table is either a proposal marked *(proposed)* or an open question in §12. Josh answered every open question on 2026-12-12 (D-21 to D-32), and the battery's polarity was checked from his photo.

## 1. What's on the board today

Checked over USB on 2026-12-12 (`/dev/cu.usbmodem21101`, raw REPL, nothing written except one test image, see below):

| Item | Value |
|---|---|
| MCU | ESP32-S3-WROOM-1, 240 MHz, octal PSRAM |
| Firmware | lv_micropython, `MicroPython v1.20.0-2527.g44aa2b153.dirty on 2026-11-04` (MicroPython 1.24.1 core, LVGL 9) |
| Free heap after boot | 6.6 MB (PSRAM-backed) |
| Filesystem | 5.2 MB, **2.5 MB free** |
| On the board vs this repo | **Older.** `/lib` lacks `presence.py`, `epd_partial.py`, `epd_grayscale.py`, `smooth_text.py`, `binfont.py`. P0 brings it up to date. |
| Panel type | No `/data/hwconf`, so the driver assumes the **B1** panel |
| Modules present | `requests`, `ssl`, `ntptime`, `network`, `btree`, `lvgl` (Montserrat 8 to 48 built in) |
| RTC | Not set (`2000-01-01`): nothing sets the time today |
| Test | The main-screen mockup (`design/screen-01-calendar.png`) was copied to `/data/calendar-mockup.png` and drawn with the firmware's own `draw_png` + `update` |

From the hardware files (`hardware/billboard_pcb/`):

| Part | Why it matters here |
|---|---|
| Panel: Pervasive Displays E2969JS0B1, 960 × 672, black/white/red | Keeps its image with no power, so deep sleep costs nothing on screen. A refresh with red takes about 20 s. |
| Battery: single-cell LiPo on J1, a JST-PH 2.0 two-pin connector (`ZX-PH2.0-WT2P`), with test pads TP1/TP2 | The repo gives no capacity and no battery is in the BOM; `hardware/back_cover/README.md` only says the cover fits a pouch up to about 7 mm thick. **Josh's battery (2026-12-12): a Novacell 505060P LiPo, 3.7 V, 1800 mAh, 6.66 Wh**, 5.0 × 50 × 60 mm, so it fits the 7 mm limit. The `P` means a built-in **protection board** (on one 50 mm edge), which cuts the cell off before over-discharge. **Polarity checked from Josh's photo on 2026-12-12: black to `BAT −`, red to `BAT +`. Correct.** |
| Charger MCP73831-2 (4.20 V), PROG resistor 2 kΩ → **500 mA** charge current (schematic note "2 k -> 500 mA") | About 0.28C for 1800 mAh: gentle. A full charge from empty takes roughly 4 h. |
| Power path: a PFET runs the board from USB when plugged in, from the battery otherwise (schematic note "VBUS > VBat: PFET blocks, battery charges"); power slide switch SW3 | On USB the badge doesn't drain the cell. With SW3 off, nothing wakes. |
| LDO AP2112K-3.3 | About 55 µA quiescent, always on |
| Battery sense: GPIO14, a 1/2 divider on the LDO's input. The silkscreen beside it says *"Voltage Divider: Remove this resistor to save 18 uA standby"*. **Keep it:** it's how the firmware reads battery % for the low-battery screen (D-31). | On **ADC2**, which Wi-Fi blocks. Read it **before** Wi-Fi starts. On USB it reads ~2.35 V (USB through the diode, halved; `firmware/sim/SIMULATOR.md`), on battery ≤ 2.1 V, so it also tells USB from battery. |
| 8 × WS2812B (XL-2121) on the always-on 3.3 V rail | **No power switch.** Their idle current probably dominates deep sleep (§7, R-1). |
| Buttons: User A = GPIO39 (SW4), User B = GPIO16 (SW7, **broken on Josh's badge**), Menu + = GPIO15, Menu − = GPIO40 | User A is read once at boot for setup (D-19). **GPIO15 (SW6) is the update-now button and wakes the chip** (D-33); GPIO16 is RTC-capable too, but User B is broken, so it must never be relied on. GPIO39 and GPIO40 can't wake the chip. |

## 2. Architecture

### 2.1 One wake, start to finish

Every wake is a fresh boot: deep sleep on the ESP32-S3 throws away RAM and the MicroPython heap. Only the RTC clock, 8 KB of RTC memory and the flash filesystem survive. So the firmware is a straight-line program, not a long-running app loop.

```mermaid
flowchart TD
  W([Wake: timer, update button GPIO15,<br/>RESET or power-on]) --> B[Read battery<br/>before Wi-Fi: ADC2]
  B -->|below 10 %| LB[Low-battery screen<br/>if not shown yet] --> SL
  B --> S{Setup needed?<br/>no Wi-Fi saved, or<br/>User A held at reset, or<br/>3 failed wakes}
  S -->|yes| P[Captive portal<br/>10 min max] --> J
  S -->|no| J[Join Wi-Fi]
  J -->|fails| F[failed_wakes += 1<br/>offline banner over the saved list] --> SL
  J --> N[Set the clock: NTP]
  N --> RM[Remote file remote/badge.json:<br/>settings, refresh, firmware C1]
  RM -->|new firmware| UP[Stage, check sha256,<br/>reset: fwguard swaps it in]
  RM --> T{TickTick token?}
  T -->|no| TT[Connect-TickTick screen<br/>route from spike T0] --> SL
  T --> G[Fetch tasks] -->|fails| F
  G --> C[Save tasks.json<br/>failed_wakes = 0]
  C --> R{Screen different from<br/>what's on the panel?}
  R -->|yes| D[Draw + refresh<br/>~20 s with red]
  R -->|no| SL
  D --> SL[Work out the next wake time<br/>00:05 / 07:00 / 12:00 / 18:00<br/>deep sleep]
```

Pressing the **update-now button** (SW6, GPIO15, D-33) wakes the chip into this same cycle. RESET and power-on do too.

### 2.2 Module layout (`firmware/badge/`, rewritten in place)

Each module has **one owning track**, so parallel agents don't edit the same files (§9.3).

```
firmware/badge/
  boot.py               P0   unchanged behaviour, minus the app-switcher imports
  main.py               P0 skeleton → I1   the wake cycle in §2.1, nothing else
  lib/                  existing driver files (epd.py, large_png.py, led_bar.py, button.py, board.py …): kept, not edited
  cal/
    __init__.py
    contracts.py        P0   frozen dataclass-like shapes and constants (§6)
    config.py           P0   /data/config.json and /data/secrets.json: load, save, defaults
    log.py              P0   one-line logs to the serial port and a small ring file /data/log.txt
    wifi.py             P0 stub → W1   join(), scan(), off(), last_reason()
    source_demo.py      P0   demo tasks from the fixtures (C-1), the task source until T1 (D-38)
    portal/             W1   softAP, captive DNS, HTTP server, setup pages, QR
      ap.py dns.py http.py pages.py qr.py www/*.html|css|js
    tz.py               S1   POSIX TZ rules: IANA name → rule → local time, DST
    tzdata.json         S1   IANA → POSIX table (from posix_tz_db, MIT)
    clock.py            S1   NTP with retries, local "today", next wake time
    power.py            S1   battery %, deep sleep, RTC-memory counters, LEDs off
    ticktick.py         T1   the client chosen by the spike
    tasks.py            T1   normalising TickTick JSON → contract C-1, bucketing helpers
    screens/            R1   everything drawn on the panel
      calendar.py month.py todo.py status.py layout.py fonts.py
  apps/                 deleted (the app switcher and its apps go away; D-1)
  data/                 config.json, secrets.json, tasks.json, tzdata.json, log.txt (runtime)
  tests/                host tests, CPython + pytest, for pure logic (each track adds its own files)
tools/
  badge.py              P0   raw-REPL helper: run, put, get, ls, reset, fbdump, lock (§9.4)
  deploy.py             P0   copy firmware/badge/ to the board (only changed files)
  ticktick_spike/       T0   host-side spike scripts
hardware/calendar_case/ E0–E2  the OpenSCAD case and stand (case-plan.md §3); hardware/back_cover/ stays as the reference
docs/                   this plan, case-plan.md, design/, spikes/, phases/, handoffs/
```

New code goes in `cal/` to keep the calendar's own code together. This is a **hard fork** (D-21), so P0 deletes whatever the calendar doesn't use (the app switcher, `apps/`, unused drivers such as `presence.py` and `sao.py`, and `user_apps/`; **not** `epd_partial.py`, which R2 needs), listing each deletion in its handoff.

### 2.3 Drawing

Screens are drawn with **LVGL** (already on the board, with Montserrat 8 to 48 built in), the same way `apps/schedule.py` does, then pushed with `display.update()`. Long titles use `LV_LABEL_LONG_MODE_DOTS`. The mockups in `design/` use the same font and the same pixel rule, so R1 can match them closely. Pixel-exact matching isn't the goal: LVGL's hinting differs from Pillow's.

## 3. Wi-Fi setup (captive portal)

![Setup screen](design/screen-03-wifi-setup.png)

![Phone pages](design/setup-page-flow.png)

### 3.1 Sequence

```mermaid
sequenceDiagram
  participant B as Badge
  participant P as Phone
  participant R as Home router
  B->>B: Scan for networks (STA), pick AP channel = strongest network's channel
  B->>B: softAP "Calendar-XXX" (WPA2, 8-digit password), captive DNS, HTTP :80
  B->>B: Draw setup screen: SSID, password, WIFI: QR
  P->>B: Scan QR → join AP
  P->>B: OS captive probe (/hotspot-detect.html, /generate_204 …)
  B-->>P: Setup page (network list from the scan)
  P->>B: POST /connect {ssid, password, tz from Intl.DateTimeFormat}
  B->>R: Join (AP_STA), 20 s timeout
  alt joined, got an IP
    B->>B: Save Wi-Fi + time zone (only now)
    B-->>P: "Connected" (page polls /status)
    P->>B: POST /done (or 60 s pass)
    B->>B: AP off → continue the wake cycle
  else failed
    B-->>P: "Couldn't join: wrong password / not found / timed out", nothing saved
  end
```

### 3.2 Details

| Topic | Plan |
|---|---|
| AP name and password | `Calendar-` + last 3 hex digits of the MAC. 8 random digits made on first boot, kept in `secrets.json`. The QR is `WIFI:T:WPA;S:<ssid>;P:<pw>;;` (D-12). |
| Captive DNS | Answers every lookup with `192.168.4.1`. Built from Photo Upload's `CaptiveDNS` (`user_apps/photo_upload/photo_upload.py`), credited to Travis Foss. |
| Captive probe routes | `/hotspot-detect.html` and `/library/test/success.html` (Apple), `/generate_204` and `/gen_204` (Android), `/connecttest.txt` and `/ncsi.txt` (Windows), `/canonical.html` (Firefox). All return or redirect to the setup page. |
| Time zone (D-13) | The page reads `Intl.DateTimeFormat().resolvedOptions().timeZone` (for example `America/New_York`) into a field you can still change. Without JavaScript the field is an empty text box with a datalist. The badge turns the name into a POSIX rule with `cal/tz.py` (S1). |
| Network list | Merge duplicate SSIDs, sort by signal, cap at 15, mark open/locked. "Other network…" for hidden SSIDs. Enterprise (802.1X) networks are refused with a message. |
| Saving | Credentials are saved **only after the badge gets an IP**. Nothing is saved on failure. |
| Failure reasons | From `WLAN.status()`: wrong password, not found, timed out. Shown on the phone and in the log. |
| WPA3-only networks | Refused with a message, as Photo Upload does. |
| Timeout | 10 min with nobody joined → sleep until the next scheduled wake, then open the portal again (D-28). With Wi-Fi saved before (the automatic fallback), the next wake tries the saved Wi-Fi first. |
| Triggers (D-11) | No Wi-Fi saved; **User A held at reset** (read GPIO39 in `boot.py` before anything else); `failed_wakes >= 3` in RTC memory. The automatic case shows a red notice (`design/screen-04-wifi-setup-fallback.png`) and **keeps the old credentials** until new ones join. |
| No TLS while the AP is up | Approved (D-34). Like Sleeper Agent: keeps heap and radio simple. The TickTick fetch happens after the AP is off. |
| After Wi-Fi | If TickTick isn't connected yet, the portal continues to the TickTick step on the **home network** (§4). With option A (D-45) the setup page has a **TickTick sign-in** step to paste the token made on the Mac (`tools/ticktick_login.py`, or it goes over USB); `design/screen-05-connect-ticktick.png` says how. |

## 4. TickTick

### 4.1 What the docs say (Context7, `developer.ticktick.com`, read 2026-12-12)

| Item | Docs |
|---|---|
| Authorize | `https://ticktick.com/oauth/authorize?client_id&scope&state&redirect_uri&response_type=code` |
| Token | `POST https://ticktick.com/oauth/token`, client ID and secret as HTTP Basic auth, `grant_type=authorization_code` |
| Scopes | `tasks:read`, `tasks:write`. **We only need `tasks:read`.** |
| Refresh token | **Not mentioned.** Token lifetime not stated. → spike question Q-1. **T0 measured: 180 days, no refresh token.** |
| Projects | `GET https://api.ticktick.com/open/v1/project` |
| One project's tasks (with undated ones) | `GET /open/v1/project/{id}/data`. The inbox is projectId `inbox` (Q-4). |
| Filter | `POST /open/v1/task/filter`: projectIds, startDate/endDate (the docs say on the task's **startDate**; **T0 measured: it's the due date**), priority, tag, status. **At most 200 tasks.** |
| Undone in a range | `POST /open/v1/task/undone`: **at most a 14-day range**; `inbox` allowed |
| Task fields we need | `id, projectId, title, dueDate, startDate, isAllDay, timeZone, priority (0/1/3/5), status (0 open, 2 done), repeatFlag, items[]` |

No single documented endpoint answers "open tasks **due** this month plus all overdue" directly. The spike measures which combination does (Q-3). **T0's answer:** one `POST /open/v1/task/filter {"status":[0]}` (no dates) returns every open task; the badge applies §4.3 itself. See the call sequence in [`spikes/ticktick-spike-findings.md`](spikes/ticktick-spike-findings.md).

### 4.2 Where the token lives: three options, decided by T0 (D-2)

```mermaid
flowchart LR
  subgraph A["A · Laptop helper"]
    A1[Mac script<br/>OAuth once] -->|token pasted in portal<br/>or copied over USB| A2[Badge] -->|Bearer token| A3[api.ticktick.com]
  end
  subgraph B["B · Badge does OAuth"]
    B1[Phone] -->|authorize| B2[ticktick.com] -->|redirect ?code=| B3[Badge web page] -->|code + client secret| B2
  end
  subgraph C["C · Small web service"]
    C1[Service holds token<br/>+ secret] -->|fetch| C3[api.ticktick.com]
    C2[Badge] -->|GET compact JSON<br/>device key| C1
  end
```

| | A · Laptop helper | B · Badge does OAuth | C · Small web service |
|---|---|---|---|
| Secrets on the badge | Access token | Access token **and client secret** | Device key only |
| Needs a server | No | No | Yes (to build and host) |
| Re-auth when the token expires | Run the script again | Scan the QR again | On a web page, any time |
| Blocked if | Token lifetime is short | TickTick refuses an `http://` LAN redirect URI | Not blocked; it's more work |
| Badge parses | Raw TickTick JSON | Raw TickTick JSON | Our own small JSON (can pre-filter, pre-sort) |

T0 scores these with measured facts and writes the decision into §11 with Josh's OK. **T1 builds only the chosen option.** Whatever is chosen, T1 writes contract C-1 (§6), so R1 and I1 don't care.

### 4.3 Turning tasks into the list

| Rule | Detail |
|---|---|
| Include | `status == 0` and due date ≤ last day of this month (so overdue from any month is included, D-4) |
| Include, last | Open tasks with **no due date**, in an `ANYTIME` group after every dated task, only if there's room (D-26) |
| Exclude | Completed, abandoned |
| Due date of an all-day task | TickTick stores all-day dates as an instant in the task's `timeZone` (for example `2019-11-14T03:00:00+0000`). Convert with **that task's zone**, not the badge's, then take the date (Q-6). |
| Timed task | Converted to the badge's zone. 12-hour time on the right (D-6). |
| Recurring | The next open occurrence (what the API returns). Not expanded (D-25). |
| Subtasks / checklist items | **Open** items shown indented under their task, one smaller row each (D-25). Completed items hidden. They count as rows, not as tasks, in `+ N more`. |
| Long titles | Cut with `...` on one line; a second line only from spare height, top first (D-48) |
| Order | Overdue (oldest first) → Today → each later day; within a day, priority 5, 3, 1, 0, then time, then TickTick `sortOrder` |

## 5. Screens

See [`design/README.md`](design/README.md) for every screen with sizes and rules. The short version:

| Screen | When | Red |
|---|---|---|
| Calendar (`screen-01`) | Normal | Today's cell, overdue tasks and their date squares, the `!` on priority-5 tasks |
| Calendar, offline (`screen-02`) | Fetch or Wi-Fi failed; shows the saved list | Plus the "OFFLINE · list from 7:00 AM" bar |
| Wi-Fi setup (`screen-03`) | Portal running | None |
| Wi-Fi setup, automatic (`screen-04`) | After 3 failed wakes | The notice bar |
| Connect TickTick (`screen-05`) | No token, refused (401/403), or expiring within 7 days (option A, T1) | None |
| Charge me (`screen-06`) | Battery under 10 % (D-31) | The battery level |
| Calendar, light month (`screen-07`) | Few dated tasks: shows the `ANYTIME` group and indented checklist items | As the main screen |
| Calendar, demo mode (`screen-08`) | Demo mode on (D-54): the sample tasks, `Outside` instead of the city, a `DEMO` tag in the footer | As the main screen |
| Calendar with events (`screen-09`) | A Google Calendar link saved (D-55): all-day events of 2+ days as bars across the grid | Plus the event bars (white labels) |
| Footer battery (`screen-10`) | Every calendar screen (D-56): `80%` next to the battery icon, `USB` on USB power | As the main screen (the number is black) |

A refresh with red takes about **34 s** (measured in P0), so the panel is only redrawn when the screen **would change** (D-32), and then with a **full refresh** (D-40):

* A hash of the drawn inputs (date, visible rows, banner, the battery's number and icon (D-56), the footer's text) identifies the screen. Same hash as the frame on the panel → the panel isn't touched.
* Otherwise it's a **full refresh** of the whole screen (`screens.refresh.update(hash)`, R2). The frame shown is kept in `/data/last_frame.bin` (161 KB).
* The footer shows when the list last changed, `Changed 7:00 AM` (D-35), not the wake time, so a wake where nothing changed doesn't refresh at all.
* **Partial updates were tried and turned off (D-40).** R2 made them work with red already on the panel (`lib/epd_partial.py`'s session opened on the frame on the glass; ~1.6 s, red unharmed after a full refresh plus 8 partial updates), but Josh found the ghosting bothersome. The code stays behind `refresh.PARTIAL` (off) with a cap of 8. D-36/D-37's partial path is superseded.
* Anything that refreshes the panel outside `refresh.update()` (the setup screen, scripts) makes the saved frame invalid, so the next update is a full refresh (R2's guard).

## 6. Contracts between tracks (frozen in P0)

These let R1, W1 and S1 be built at the same time against fixtures, I1 run end to end on demo tasks, and T1 drop in later. P0 writes them as `cal/contracts.py` plus JSON fixtures in `firmware/badge/tests/fixtures/`. **After P0, only Josh can change a contract** (phases README, rule 1).

**C-1 `/data/tasks.json`**: written by the task source (`cal/source_demo.py` until T1, then `cal/ticktick.py`), read by R1 and I1.
```json
{
  "v": 1,
  "fetched_at": 1797094831,
  "tasks": [
    {"id": "6247ee29630c800f064fd145", "title": "Pick up dry cleaning",
     "due": "2026-12-12", "time": "15:30", "priority": 0, "list": "Errands",
     "items": ["Bring the receipt"]},
    {"id": "6247ee29630c800f064fd146", "title": "Fix the bike light",
     "due": null, "time": null, "priority": 0, "list": "Inbox", "items": []}
  ]
}
```
`fetched_at` is UTC epoch seconds. `due` is the local date after §4.3's conversion. `due` is `null` for an undated task (the `ANYTIME` group, D-26). `time` is local `HH:MM` 24-hour or `null` for all-day. `items` holds the titles of **open** checklist items, in TickTick order (D-25). `priority` is 0, 1, 3 or 5. Sorted as in §4.3. At most 200 tasks.

**C-2 `/data/config.json`** (`cal/config.py`, P0): `{"v":1, "tz_name":"America/New_York", "tz_posix":"EST5EDT,M3.2.0,M11.1.0", "wake_times":["00:05","07:00","12:00","18:00"], "week_start":0, "clock_24h":false, "low_battery_pct":10, "task_source":"demo"}`. `task_source` is `"demo"` until T1 switches it to `"ticktick"`.
**C-3 `/data/secrets.json`** (`cal/config.py`, P0): `{"v":1, "wifi":[{"ssid":"…","psk":"…"}], "ap_password":"48213907", "ticktick":{"access_token":"…", "scope":"tasks:read", "obtained_at":1797155000, "expires_at":1812707000}}`. Never logged. `ticktick` (filled in by T0, D-45): `{}` means not connected. Otherwise `access_token` is the read-only OAuth token (an opaque string), `scope` is what TickTick granted, and `obtained_at` and `expires_at` are UTC epoch seconds (`expires_at` = `obtained_at` + `expires_in`, 180 days). There's no refresh token. `contracts.ticktick_errors()` checks it.

**C-4 Screen API** (R1): `screens.calendar(today, now_min, tasks, status)`, `screens.wifi_setup(ssid, password, notice=None)`, `screens.connect_ticktick(url, alt_url)`, `screens.low_battery(last_update)`. `status = {"offline_since": epoch|None, "battery_pct": int|None, "updated_at": epoch, "next_wake": "18:00", "changed_at": epoch}` (D-37; `changed_at` is for the D-35 fallback). Each call draws into the framebuffers and returns a **render hash**. It does not start the refresh: `screens.refresh.update(hash)` (R2) decides between nothing, a partial update and a full refresh (§5).

**C-5 Wi-Fi API** (P0 stub, W1 real): `wifi.join(timeout_s=20) -> (ok, reason)`, `wifi.scan() -> [(ssid, rssi, authmode, channel)]`, `wifi.off()`. The P0 stub joins from `/data/dev_wifi.json` (git-ignored) so S1 and R2 can test on the board before W1 lands. `portal.run(timeout_s=600, notice=None) -> "joined" | "timeout"`.

**C-6 Clock and power API** (S1): `clock.sync() -> bool`, `clock.local_now() -> (y, m, d, hh, mm, wd)`, `clock.next_wake(now) -> epoch`, `power.battery_pct() -> int|None`, `power.rtc_get(key)`, `power.rtc_set(key, value)`, `power.sleep_until(epoch)` (also arms the **GPIO15 button wake**, D-33), `power.wake_reason() -> "timer"|"button"|"reset"|"power_on"`, `power.leds_busy(on)` (the dim blink while a wake updates, D-29). RTC-memory keys: `failed_wakes`, `render_hash`, `low_batt_shown`.

**C-7 TickTick API** (T1): `ticktick.fetch(now) -> list[task dict as C-1]` (raises `AuthError` or `FetchError`), `ticktick.connected() -> bool`.

**C-8 `/data/weather.json`** (X1, approved with D-43/D-44): `{"v":1, "fetched_at": epoch, "city": "Perth", "unit": "F", "now": 86, "code": 1, "high": 93, "low": 79}`, written by `cal/weather.py` (whole degrees in `unit`; `code` is today's WMO code from Open-Meteo). C-2 gains `city`, `lat`, `lon` (null until known), `city_source` (`"ip"`, `"typed"` or null) and `temp_unit` (`"F"` default, or `"C"`). `contracts.validate_weather()`; fixtures in `tests/fixtures/weather/`.

**C-9 `/data/events.json`** (G1, D-55): `{"v":1, "fetched_at": epoch, "from": "2026-12-01", "to": "2027-01-31", "events": [{"id": "26edc90526e4", "title": "Design conference", "start": "2026-12-09", "end": "2026-12-11", "cal": 0}]}`, written by `cal/events.py`. Only all-day events of 2+ days that touch the window `from`..`to` (this month and the next, in the badge's local dates). `start` and `end` are the **first and last day, inclusive** (iCal's exclusive `DTEND` minus a day), floating dates. `title` is the event's SUMMARY, unescaped, at most 80 characters. `id` is a short hash of the UID and the occurrence. `cal` is which link (0..2) it came from. Sorted by start, then the longer first, then the title; at most 40. A link that fails keeps its last good events. C-3 gains an optional **`gcal`**: `{"urls": ["https://calendar.google.com/calendar/ical/…/private-…/basic.ics"], "saved_at": epoch|null}` (0 to 3 links; credentials, never logged). `contracts.validate_events()`, `gcal_errors()`; fixtures in `tests/fixtures/events/` (synthetic).

C-3 also takes an optional **`sheet`** (B2, D-57): `{"url": "https://script.google.com/macros/s/…/exec", "secret": "<16 to 128 of A-Z a-z 0-9 - _>", "name": "desk"|absent, "saved_at": epoch|null}`, the battery Sheet's web app and shared secret (credentials, masked; `name` isn't). Checked by `cal/sheet.py` `errors()`, not `contracts.py` (whose `secrets_errors` ignores keys it doesn't know), so no contract file changed.

## 7. Power

The awake times are **measured** (I1, 2026-12-13, on the badge with demo tasks). The currents are estimates, because there's no meter (D-22): about 110 mA awake (80 to 150), and P0's datasheet sleep figures.

| State | Estimate | Note |
|---|---|---|
| Wake, nothing changed | **~10 s** awake (9.4 to 11.1 s measured) | Boot ~1.2 to 1.7 s, imports ~1.5 s, Wi-Fi 3.6 s, NTP 0.2 s, fetch + screen hash ~2.8 s; the panel isn't touched (D-40) |
| Wake with a change (full refresh) | **~50 s** awake (49 to 51 s) | The same ~12 s, plus the draw (~1.2 s), the red refresh (~34 s) and saving the frame (~1.7 s) |
| Offline wake (Wi-Fi fails) | **~11 s** (wrong password 6.8 s; up to 20 s per saved network on a timeout), **~51 s** the first time, when the offline bar appears | The automatic setup portal on the 3rd failure adds up to 10 min with the radio on |
| Per day, awake | 1 full (00:05, the date moves) + 3 unchanged ≈ **80 s ≈ 2.4 mAh**; every wake a change (X1's temperature, D-43) ≈ 4 × 55 s ≈ **6.7 mAh** | Button presses add ~10 or ~50 s each |
| ESP32-S3 deep sleep | ~8 to 10 µA | Datasheet, RTC timer + GPIO15 wake |
| AP2112K LDO | ~55 µA | |
| Battery divider | **~185 µA** | R9 = R10 = 10 kΩ (P0; the silkscreen's 18 µA is 10× too low) |
| Protection board, charger | ~4 µA | |
| Asleep without the LEDs | **~255 µA ≈ 6.1 mAh a day** | The divider is ~70 % of it |
| 8 × WS2812B idle | **~2 to 8 mA** (estimated) ≈ 48 to 190 mAh a day | On the unswitched 3.3 V rail. Can't be measured (no meter, D-22); **accepted** (D-23). |
| Remote file (C1, D-49) | **+0.7 to 3.6 s a wake, median 1.3 s** (measured) | One verified TLS GET of `remote/badge.json`: ~0.16 mAh/day, about a day less than ~125 days. A firmware install adds ~30 s once (download, checks, restarts) |
| Battery Sheet (B2, D-57) | **+~2 to 3 s a wake** (estimated: TLS ~1 s + the script ~1 to 2 s; 6 s cap) | One verified TLS POST to Apps Script: ~0.3 mAh/day, about 3 days less than ~125. The history file is one ~200-byte write a wake |
| LED feedback on button presses (D-41) | dim, ~10 to 50 s per press | Negligible; scheduled wakes stay dark (lib/epd's own refresh LEDs are muted) |

**Battery life, Josh's 1800 mAh 505060**, counting 1620 mAh (down to the 10 % charge-me screen, D-31), before any allowance for ageing or cold:

| | Demo tasks / few changes (~8.5 mAh/day) | A change every wake, e.g. weather (~12.8 mAh/day) |
|---|---|---|
| **If the LEDs draw nothing asleep** | **~190 days (~6 months)** | **~125 days (~4 months)** |
| If they draw 2 mA | ~29 days | ~27 days |
| If they draw 8 mA | ~8 days | ~8 days |

The LEDs, if they draw what WS2812-class parts usually do, are 85 to 95 % of the drain; without them the divider is the biggest load. `tools/readlog.py` reads the voltage every wake logs (`/data/wakes.txt`) and prints the real % per day and days left once the badge has been on battery for a few days. A 1-hour run can't show it: at these currents the cell drops well under 1 %.

**R-1 is the biggest risk in the plan:** if the LEDs really draw milliamps in sleep, the 1800 mAh cell lasts about 1 to 4 weeks instead of about 6 months. Josh has no current meter (D-22) and **accepts** the battery life whatever it turns out to be (D-23). So nobody measures it up front: every wake logs the battery voltage to `/data/log.txt`, and `tools/readlog.py` (I1) turns the drop per day into a real battery-life figure once the calendar is in use.

Other power rules (S1): the status LED off; the RGB LEDs dark except the button-press feedback (D-41: blue chase while working, then a green or red flash); `EPD_PWR_EN` low before sleep; Wi-Fi off before sleep; no `time.sleep` busy-waits longer than needed.

## 8. Security

| Item | Plan |
|---|---|
| Setup AP | WPA2, 8 random digits, `max_clients = 1` (D-34), only while setup runs |
| Wi-Fi password and TickTick token on flash | Plain JSON in `/data/secrets.json`. **Anyone with the badge and a USB cable can read them.** There's no flash encryption on this firmware. **Accepted by Josh** for a wall calendar (D-27). |
| TLS to TickTick | T0 checks that MicroPython's `ssl` on this build can **verify** `api.ticktick.com`'s certificate with a pinned root (`cadata`). Unverified TLS would let anyone on the network read the token. |
| Logs | Never print passwords or tokens. `cal/log.py` masks anything from `secrets.json`. |
| Scope | `tasks:read` only |

## 9. Order and parallel plan

### 9.1 Tracks

| Track | Phases | Owns | Needs the board? |
|---|---|---|---|
| **Foundations** | P0 | Skeleton, contracts, tools, board update, power measurement | Yes |
| **TickTick** | T0 spike → T1 client | `tools/ticktick_spike/`, `cal/ticktick.py`, `cal/tasks.py` | T0: 15 min (TLS test). T1: yes, short |
| **Rendering** | R1 → R2 | `cal/screens/` (R2: `cal/screens/refresh.py` and keeping `lib/epd_partial.py`) | R1 mostly no (host + simulator); R2 yes, the partial-update tests |
| **Wi-Fi setup** | W1 | `cal/wifi.py`, `cal/portal/` | Yes, the longest board user |
| **Sleep, clock, power** | S1 | `cal/tz.py`, `cal/tzdata.json`, `cal/clock.py`, `cal/power.py` | Yes, in short sessions |
| **Integration** | I1 | `main.py`, `boot.py`, the README, `tools/readlog.py`, the final hardening pass | Yes |
| **Case** | E0 → E1 → E2 | `hardware/calendar_case/` | **No USB lock**: no firmware. Josh needs the badge in hand for fit checks (E0 weighing, E2). **Last** (D-38). |

### 9.2 Order and dependencies

```mermaid
flowchart LR
  subgraph wave0["Wave 0"]
    P0[P0 Foundations<br/>contracts · tools · board update · demo tasks]
  end
  subgraph wave1["Wave 1 (3 agents in parallel)"]
    R1[R1 Calendar screens] --> R2[R2 Partial updates<br/>with red on the panel]
    W1[W1 Wi-Fi captive portal]
    S1[S1 Sleep, clock, time zone, battery]
  end
  subgraph wave2["Wave 2"]
    I1[I1 Integration + hardening:<br/>the wake cycle on demo tasks]
  end
  subgraph wave2b["Wave 2, alongside I1"]
    R3[R3 Bigger small text<br/>runtime fonts]
  end
  subgraph wave3a["Wave 3"]
    X1[X1 Weather under the calendar]
  end
  subgraph wave3["Wave 4: second to last"]
    T0[T0 TickTick spike] --> T1[T1 TickTick client<br/>+ switch from demo tasks]
  end
  subgraph wave4["Wave 5: last"]
    E0[E0 Case tooling<br/>+ coupons] --> E1[E1 Case, stand<br/>+ wall dock] --> E2[E2 Print + fit]
  end
  P0 --> R1 & W1 & S1
  R2 & W1 & S1 --> I1
  R2 --> R3
  I1 & R3 --> X1 --> T0
  JD{{Josh says yes to the<br/>recommended sign-in}} -.-> T1
  T1 --> E0
```

| Wave | Agents at once | Phases | Blocked by |
|---|---|---|---|
| 0 | 1 | P0 | Nothing |
| 1 | 3 | R1 → R2, W1, S1 | P0 merged (contracts frozen, board updated, tools work) |
| 2 | 2 | I1 on demo tasks, and R3 (bigger small text) | R2, W1, S1 merged |
| 3 | 1 | X1 (weather, D-43) | I1 and R3 merged |
| 4 | 1 | T0 → T1 | X1 merged; Josh registers the TickTick app and says yes to a sign-in option |
| 5 | 1 | E0 → E1 → E2 | T1 merged; Josh's prints |

TickTick comes second to last and the case last (D-38): they need the most of Josh's time, so everything that can run without him goes first. Josh's few sessions are listed in `phases/README.md`, "Josh's touchpoints".

There is **no multi-day battery soak** (Josh, 2026-12-12). Battery life is worked out from P0's measured sleep current and I1's measured awake time per wake, not observed over a week.

### 9.3 How parallel agents stay out of each other's way

1. **One worktree and one branch per phase**, from `cjoshmartin/e-paper-calender`: `git worktree add .worktrees/<phase> -b cjoshmartin/cal-<phase> cjoshmartin/e-paper-calender`. Merge back by PR to the calendar branch; the agent merges its own PR once every check passes (D-39).
2. **File ownership** (§2.2): a phase edits only its own files, plus its own tests in `tests/test_<track>_*.py`. Anything else, including `cal/contracts.py`, goes through Josh.
3. **Fixtures, not each other's code**: R1 draws from `tests/fixtures/tasks_*.json`; I1 runs on `cal/source_demo.py`; T1 tests against recorded TickTick JSON from T0; S1 and R2 join Wi-Fi with P0's stub until W1 lands.
4. **One board**: the lock in §9.4.

### 9.4 Sharing the one badge

There's one badge and one USB port, and a serial port can only be opened by one process at a time.

* `tools/badge.py lock --who <phase> --minutes 20` takes the lock file `~/.cache/badge-cal/board.lock` (who, PID, since, until). Every other `tools/badge.py` command refuses to run without the caller's own lock, and `unlock` releases it.
* Take the lock for one task at a time, at most 20 minutes; release it as soon as the step is done. If it's taken, work on host-side tasks and try again later. **Never** take a live lock. A lock 30 min past its `until` whose PID is gone is stale; take it and note it in the handoff.
* Deep sleep drops the USB serial port. A badge in a sleep test is "in use" for the whole test.
* A **dev stay-awake flag** (approved, D-32), `/data/dev.json {"stay_awake": true}`: the wake cycle runs once and then waits at the REPL instead of sleeping. P0 sets it on the board; I1 turns it off for its timed tests and leaves it off at the end.

## 10. Risks

| ID | Risk | Likelihood | Mitigation |
|---|---|---|---|
| R-1 | LED idle current drains the battery in weeks | Medium–high | Accepted by Josh (D-23); the voltage logged every wake shows the real battery life (§7) |
| R-2 | TickTick tokens expire with no refresh (manual re-auth every N days) | Medium | T0 measures `expires_in`; option C absorbs it; the screen-05 flow makes re-auth one scan |
| R-3 | TickTick rejects `http://` / LAN redirect URIs | Medium | Rules out option B only; T0 tests it first |
| R-4 | No endpoint gives "due this month" cleanly; 200-task caps | Medium | T0 compares the three endpoints on Josh's real account |
| R-5 | All-day dates land on the wrong day near midnight / across zones | Medium | Q-6 in T0; unit tests in T1 with fixtures in 3 zones |
| R-6 | RTC drift in deep sleep makes wakes late | Low–medium | NTP every wake; re-sleep if early; S1 measures drift over a 6 h sleep |
| R-7 | MicroPython TLS can't verify the certificate, or runs out of internal RAM during TLS | Low–medium | T0 board step; PSRAM is plentiful but mbedTLS uses internal RAM |
| R-8 | Captive-portal quirks per phone OS (auto-open, AP_STA channel switch drops the phone) | Medium | AP on the home network's channel (§3.1); W1's phone matrix |
| R-9 | Building the simulator on macOS (documented for Ubuntu only) | Medium | P0 tries; if it fails, R1 renders on the board with `fbdump` |
| R-10 | Rewriting `firmware/badge/` in place makes upstream merges painful | None now | Hard fork (D-21): upstream merges aren't a goal |
| R-11 | Partial updates disturb the red already on the panel, or ghost | Medium | R2 tests it on the panel; daily full refresh at 00:05; fallback to full refreshes (§5) |
| R-12 | The GPIO15 button wake doesn't hold its pull-up in deep sleep, or wakes by itself | Low | S1 tests the wake; RTC pull-up held in sleep |

## 11. Decisions log

| # | Decision | Chosen | Instead of | Why | Who |
|---|---|---|---|---|---|
| 1–39 | See §0 | | | | Josh, 2026-12-12 |
| 40 | Updating the panel | Full refresh on change, nothing on no change; partial updates off | Partial updates of what changed (D-36/D-37) | Red stayed clean, but the ghosting bothered Josh (R2, `handoffs/R2.md`) | Josh, 2026-12-13 |
| 17 | Drawing toolkit | LVGL + built-in Montserrat | Raw framebuf text | Already on the board; sizes 8–48 compiled in | Claude, **approved by Josh** (D-32) |
| 18 | New code location | `firmware/badge/cal/` | Inside `lib/` | Keeps the calendar's code together (the hard fork, D-21, removed the upstream reason) | Claude |
| 19 | Redraw policy | Only when the render hash changes | Every wake | A red refresh costs ~20 s of battery and flashes the panel | Claude, **approved by Josh** (D-32) |
| 20 | Time zone data | Bundled IANA → POSIX table + small rule evaluator | Ask the phone for UTC offsets | Handles DST without the phone | Claude, **approved by Josh** (D-32) |
| 21 | TickTick auth option | **A:** the Mac helper makes a read-only (`tasks:read`) OAuth token from the dev app; the badge keeps only that token (D-45) | B (badge does OAuth: client secret on the badge, needs a fixed address), C (web service: more to build and host, same 180-day re-auth), D (personal API token: no re-auth, but full read and write access) | Keeps the badge read-only, no server, smallest T1 build after D. 180-day token, no refresh: about two Allow taps a year (T0 findings) | Josh, 2026-12-13: "A: read-only, renew yearly-ish (Recommended)" |
| 22 | TickTick subtasks | Indented under the parent, open ones only (D-46) | Their own rows | Matches checklist items (D-25); Josh uses subtasks, not checklists | Josh, 2026-12-13: "Indented under parent (Recommended)" |
| 23 | Long titles | A second line from spare height only, top first (D-48) | Wrap every long title (pushes tasks into `+ N more`); wrap by priority or shortest-first | Never hides a task that showed before; the simplest rule that does that: one pass, one number (the spare height) | Josh asked (2026-12-13); the rule is R4's, per the coordinator's brief |
| 24 | Remote control | `remote/badge.json` on `main`, read every wake; firmware builds per tag on `badge-builds`, installed only when the file names a new ref, swapped by `fwguard.py` with a 2-wake trial and automatic rollback (D-49 to D-53) | A small web service; status reports; automatic updates on every merge; a full binary OTA | No server; Josh edits it from his phone; a merge can't brick the badge; the MicroPython binary is never touched | Josh, 2026-12-14 (D-49 to D-53); the design is C1's |
| 25 | Demo mode | User A + Menu − toggles the sample tasks and a hidden city, kept on flash until toggled off (D-54) | Menu + (can't wake the chip, no pad on the case); a remote switch; RTC memory only (lost on power loss) | Josh's answers, 2026-12-14. The city shows as `Outside` (a neutral word that still reads naturally over the time) rather than nothing; two green blinks mean on, one means off | Josh, 2026-12-14: "User A + Menu −", "When I toggle it off"; the label and LED pattern are D1's |
| 26 | Google Calendar events | Multi-day all-day events from the calendar's secret iCal link, streamed and parsed on the badge, drawn as red bars across the grid (D-55) | The Google Calendar API with OAuth (a sign-in and a refresh token on the badge, a Cloud project); a Mac or cloud relay that trims the feed; events in the to-do list | Josh's answers. The secret link needs no sign-in and no server; gzip makes Google's feed ~10× smaller, so the badge can read it whole | Josh, 2026-12-15: "Google Calendar", "Bars across the month grid", "All-day events of 2+ days", "Red"; the parsing, lanes and today's gaps are G1's |
| 27 | Battery number | `80%` left of the footer's battery icon, in 5 % steps that only go down on battery; `USB` on USB power (D-56) | Whole percents (wobble with ADC noise); a number that can go back up; `100%` on USB (the pin reads VBUS, not the cell); a charging bolt (no glyph in the fonts) | A steady, honest number in the room the footer has | Josh, 2026-12-20 (asked for the number); the steps, the direction rule and `USB` are B1's |
| 28 | Battery tracking | A daily history on the badge (`battery.csv`, ~2 years, charge marks, cycles in `readlog.py`) and a row per wake in Josh's Google Sheet through an Apps Script web app with a shared secret, queued when offline (D-57) | `wakes.txt` only (~1–2 months, needs USB); a Sheet row once a day; the Sheets API with OAuth on the badge; following the 302 | Years of history with no cable, and a live view of both badges, for ~3 days of battery | Josh, 2026-12-20 ("both"); every wake, the 6 s budget, the queue and demo mode are B2's |

## 12. Open questions for Josh

All answered on 2026-12-12.

| ID | Question | Answer |
|---|---|---|
| OQ-1 | Battery: which one; connected; polarity; meter? | 505060P, 1800 mAh (D-18); no meter (D-22); connected, **polarity correct** (checked from Josh's photo, 2026-12-12) |
| OQ-2 | TickTick or Dida365; existing developer app? | ticktick.com, no app yet (D-24) |
| OQ-3 | Portal times out with no Wi-Fi saved | Retry at the next scheduled wake (D-28) |
| OQ-4 | Recurring tasks, subtasks | Next occurrence; open checklist items indented (D-25) |
| OQ-5 | LEDs | ~~Brief dim blink while updating (D-29)~~ → button presses only: blue while working, then green or red (D-41) |
| OQ-6 | Fork or upstream | Hard fork (D-21) |
| OQ-7 | If the LEDs drain the battery | Accept it (D-23) |
| OQ-8 | Undated tasks | `ANYTIME` group at the bottom if there's room (D-26) |
| OQ-9 | Plain-text secrets | Fine (D-27) |
| OQ-10 | Wake drift | Up to 5 min late is fine (D-30) |
| OQ-11 | Low-battery threshold | 10 % (D-31) |
| OQ-12 | A button for update now? | SW6 / GPIO15, reachable docked (D-33) |
| OQ-13 | Setup AP proposals | Approved (D-34) |
| OQ-14 | Footer times force a refresh each wake | Show when the list last changed (D-35) |
| OQ-15 | Update with nothing changed | Partial updates of only what changed (D-36) |
| OQ-16 | Footer | `Updated · Next` with partial updates, full refreshes now and then (D-37) |
| OQ-17 | Order, hands-off, pre-approvals | TickTick second to last, case last; hands-off; four pre-approvals (D-38, D-39) |

The case's questions (E-OQ1 to E-OQ15) are all answered in [`case-plan.md`](case-plan.md) §6.
