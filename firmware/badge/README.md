# The badge calendar

This firmware turns the 2026 Supercon Billboard Badge into a battery wall calendar. The month is on the right. On the left is every open task due this month, plus anything overdue in red. It wakes four times a day (00:05, 07:00, 12:00 and 18:00 local time), fetches the list, and redraws the e-paper panel only when the picture would change. Then it goes back to deep sleep.

The tasks come from **TickTick** (`cal/ticktick.py`), read with a read-only token that lasts 180 days (phase T1; renewal steps in [`docs/handoffs/T1.md`](../../docs/handoffs/T1.md)). The demo source (`cal/source_demo.py`) is kept for tests.

**Multi-day events from Google Calendar** (G1, D-55) show as red bars across the month: every all-day event of 2 or more days, read from the calendar's secret iCal link ("Events from Google Calendar" below).

The full design is in [`docs/calendar-plan.md`](../../docs/calendar-plan.md), and the screens are in [`docs/design/`](../../docs/design/).

## Events from Google Calendar

All-day events of 2 or more days from Google Calendar show as **red bars** across the month grid, like a wall calendar (D-55). Timed and single-day events don't show.

* **The link:** Google Calendar on the web → Settings → your calendar → **Integrate calendar** → **Secret address in iCal format**. It's a password for that calendar, so never put it in chat, git or `remote/badge.json`.
* **Putting it on the badge** (from the repo on the Mac): `tools/gcal_link.py paste` shows a one-time page address. Open it on the phone, paste the link (up to 3 calendars), Save. Then `tools/gcal_link.py install`, and press Menu − with the badge on USB. **No cable?** Hold User A, press RESET, join the setup Wi-Fi, tap **Google Calendar link**, paste, Save, Done.
* **Changing or removing it:** paste again (that replaces the old links), or `tools/gcal_link.py install --remove`. If the link ever leaks, press **Reset** next to it in Google Calendar: the old link stops working at once. A removed link takes the bars away at the next wake.
* **Each wake** reads the feed after the tasks and the weather. Google sends it gzipped, about 10 times smaller. A failure (no internet, a reset link, a feed over 4 MB or 60 s) keeps the bars from the last good read and is only logged (`events: link failed`). It never flashes red.
* **Repeating events:** yearly, monthly (same date), weekly (any weekdays) and daily repeats, with an end date or a count, skipped dates, and moved or cancelled single instances. Rarer rules ("the 2nd Tuesday", BYSETPOS) are skipped and logged (`repeat rule skipped`).
* **On the grid:** at most 2 bars per week row (1 in a 6-row month); more show as `+N` next to the day number.

## Battery

The battery is a single-cell LiPo on **J1**, a JST-PH 2.0 two-pin socket: red to `BAT +`, black to `BAT −`. Check the polarity before you plug it in, because JST leads aren't standard.

Josh's cell is a **505060 LiPo, 1800 mAh, with a protection board** (Novacell 505060P, 5 × 50 × 60 mm). Anything up to about 7 mm thick fits behind the board. Use a cell with a protection board.

The MCP73831 charges it at 500 mA from USB-C (about 4 h from empty). On USB the badge runs from USB and the cell only charges. The power switch (SW3) cuts everything: off, it never wakes.

The footer shows the charge next to the battery icon: `80%`, in steps of 5 %. On battery it only counts down (a reading has to be 10 % higher to move it back up, as after a charge the badge slept through), so voltage noise can't make it jump around. On USB it says `USB` instead, with a full icon: there the sense pin reads USB's voltage, not the cell's, so it can't tell how charged the cell is. Below 10 % the charge-me screen takes over (below).

For how long a charge lasts, see the I1 handoff ([`docs/handoffs/I1.md`](../../docs/handoffs/I1.md)) and plan section 7. `tools/readlog.py` turns the voltage logged on every wake into a real figure.

### Battery history and the battery Sheet (B2, D-57)

* **On the badge:** every wake adds its reading to that day's line in `/data/battery.csv` (date, wakes, lowest, highest and last mV on battery, the raw and shown %, whether USB was seen, and a **charge mark**: `usb`, or `up` for a reading 10 % above the one before, a charge the badge slept through). Today's line lives in `/data/battery_day.json` until the first wake of the next day appends it. One small atomic write a wake, one append a day; the file is capped at 32 KB, about two years, oldest days first out. `tools/readlog.py` splits the days into **charge cycles** and prints each one's start and end (date, %), days, % per day and the projected life of a full charge.
* **In a Google Sheet (optional):** every wake with Wi-Fi POSTs its reading, plus any it queued while offline (up to 48), to an Apps Script web app on Josh's account ([`tools/sheet/battery_log.gs`](../../tools/sheet/battery_log.gs)). It's the last network step, with a 6 s budget, over verified TLS (Google's GTS roots, as for the calendar). Apps Script answers with a redirect after the script has run; the badge counts that as sent and doesn't follow it. A failure keeps the readings queued and never makes the wake red. Demo mode sends too (battery readings aren't personal). Cost: ~2–3 s on each of 4 wakes a day, about 0.3 mAh a day, ~3 days off a ~4-month charge.
* **The Sheet's columns:** Received, Badge (its name, or its chip id), Badge ID (last 3 bytes of the chip id), Local time, Epoch (UTC), mV, Battery %, Shown %, USB, Wake, Firmware, Wi-Fi dBm, Chip °C. A **Chart <badge>** tab per badge plots % and mV over time (on-battery readings only). The script skips a reading it already has (same badge and time).
* **Setting it up:** `tools/sheet_link.py paste`, then the five steps in the top-level README; `tools/sheet_link.py install --name <name>` on each badge over USB (`--remove` takes it off), `test` adds a test row from the Mac, `status` shows what's saved (masked). The web app URL and the secret are in `secrets.json` `sheet` and masked in the log; on the Mac they're in `sheet.env` (chmod 600, git-ignored). If they leak, run `paste --new-secret`, paste the new script, and make a new deployment.

## Setting it up

1. Switch it on (or press RESET). With no Wi-Fi saved it shows the **setup screen**: a network name (`Calendar-XXX`), an 8-digit password and a QR code.
2. Scan the QR code with your phone (or join that network by hand). The setup page should open by itself; if it doesn't, open any `http://` address, for example `http://192.168.4.1`.
3. Pick your Wi-Fi (2.4 GHz only) and type its password. The page fills in your phone's time zone. Change it if it's wrong.
4. **Connected** → tap **Done**. The badge saves the Wi-Fi and the time zone, closes its network, and draws the calendar about a minute later.

If nobody sets it up within 10 minutes, the setup network closes. The setup screen stays up, and the badge tries again at the next wake time (or when you press RESET or the update button).

## Setting it up again

* **Hold User A (SW4), press and release RESET, and keep holding User A until the blue LEDs start** (about 2 s). The setup screen comes up even with Wi-Fi saved. The old network is kept until a new one joins.
* **On its own**, after the saved Wi-Fi fails on **3 wakes in a row**. Until then the calendar shows a red `OFFLINE · list from …` bar over the last list. The setup screen then says in red which network it couldn't reach. It tries the saved network first on every later wake, so fixing the router is enough.

## The update button

**SW6** (silkscreen "Menu −") wakes the badge at once: it fetches, and redraws if anything changed.

* The LED bar shows a **dim blue chase** within about 1.5 s of the press, while it works, and until the panel has finished redrawing (when something changed).
* Then a **short green flash** means it worked (whether or not anything changed), and a **red flash** means Wi-Fi or the fetch failed.
* If nothing changed, **the panel isn't touched**. The flash is the only sign it worked.

RESET and power-on give the same LED feedback. Scheduled wakes keep the LEDs dark.

## Remote control (from GitHub)

Edit [`remote/badge.json`](../../remote/badge.json) on `main` from the GitHub app, and the badge picks it up at its next wake (or at once with a press of the update button). It can set the city, °F/°C, the wake times and the low-battery level, force one full refresh (`"refresh"`), and install a new firmware version (`"firmware": "badge-2"`). What each key does, with examples: [`remote/README.md`](../../remote/README.md). Releasing a version: [`remote/RELEASING.md`](../../remote/RELEASING.md).

* **A key in the file wins over the badge's own setting; take it out and the badge's own setting is back.** The setup page still changes the badge's own settings.
* A broken, missing or unreachable file changes nothing, and never makes a wake fail or flash red.
* **The file is public:** never put a password or the TickTick code in it. **Anyone who can commit to the repository can install code on the badge** (only Josh today).
* A firmware install downloads the build, checks every file's sha256, swaps it in and restarts. If the new version doesn't finish 2 wakes in a row, the next start puts the old one back by itself (`fwguard.py`, which only a USB deploy changes).

## Buttons

| Press | What it does |
|---|---|
| **Menu −** (SW6, the update button) | Wakes it: fetches and redraws if anything changed (above) |
| **User A + RESET**: hold User A (SW4), press and release RESET, keep holding User A until the blue LEDs start | Wi-Fi setup (above) |
| **User A + Menu −**: hold User A, tap Menu −, keep holding User A until the blue LEDs start | Turns **demo mode** on or off (below) |
| RESET alone, or power on | A normal wake, like the update button |

Menu + (GPIO40) and User B do nothing: GPIO40 can't wake the chip from deep sleep, and User B is broken on Josh's badge. While the badge is awake (the LEDs are running, or it's drawing) a press of Menu − does nothing; wait until the LEDs go dark.

## Demo mode

A privacy mode for showing the badge to friends (D-54).

* **Turn it on:** hold **User A**, tap **Menu −**, and keep holding User A until the blue LEDs start (about 1 to 2 s). Let go. The panel redraws (about a minute, the blue chase runs until it's done), then the LEDs blink **green twice**.
* **Turn it off:** the same again. It fetches your TickTick list in that same wake and redraws, then **one green flash**.
* A **red** flash at the end means Wi-Fi (or, turning it off, TickTick) failed. The switch still happened: the footer shows whether `DEMO` is on.

While it's on:

* The month shows two **made-up events** (`Conference`, `Family visit`) instead of your Google Calendar ones, which aren't fetched.
* The list is the **built-in sample tasks** (`cal/source_demo.py`, their dates moved to land around today), not your TickTick list. **TickTick isn't fetched at all.**
* The weather box shows **`Outside`** instead of the city. The temperature, icon, time and high/low stay.
* The footer has a small red **`DEMO`** tag next to the battery's number.
* Nothing else changes: the footer's `Changed` time and the battery stay.

It stays on through scheduled wakes, update-button presses, RESET and power loss, until you press User A + Menu − again: the flag is in `/data/demo.json` on flash. It can't be switched from anywhere else (not the setup page, not remote settings). The real list in `/data/tasks.json` isn't touched while it's on, so turning it off goes straight back to it, and if TickTick can't be reached then, the saved real list shows with the offline bar.

Only the weather changes the demo screen during the day, so the scheduled wakes refresh no more than they do with the real list. User A + RESET still opens Wi-Fi setup, in demo mode or not.

## When the battery is low

Below 10 % (on battery) it draws **Charge me** once and stops updating. It checks for USB every hour, so after you plug in USB-C it comes back within the hour, or at once if you press the update button.

## What it does on each wake

```
battery (before Wi-Fi) → low? charge-me screen, sleep
User A + update button? → demo mode flips (on or off)
setup needed? (no Wi-Fi saved, User A at reset) → setup portal
join Wi-Fi → fails: offline bar over the saved list; 3rd failure in a row → setup portal with a red notice
set the clock (NTP) → remote file (C1) → fetch the tasks → save /data/tasks.json (demo mode: the sample tasks, nothing fetched or saved)
→ the weather → the Google Calendar events (a failure keeps the last good ones; demo mode: made-up ones)
→ the battery reading (and any queued ones) to the battery Sheet, if set up (a failure keeps them queued)
Wi-Fi off; same picture as the panel? nothing : full refresh (~35 s with red)
work out the next wake time → the day's battery line (and the Sheet's queue if it wasn't sent) → deep sleep
```

The footer reads `Changed 7:00 AM`: when the list last changed, not when it last woke. On its right are the battery's number and icon (`80%`, or `USB`; see Battery). A wake where nothing changed doesn't touch the panel (D-40). A watchdog resets the board if a wake hangs for 3 minutes.

## Files on the badge

| File | What |
|---|---|
| `/data/config.json` | Time zone, wake times, task source (`demo` now, `ticktick` after T1) |
| `/data/secrets.json` | Saved Wi-Fi networks, the setup password, the TickTick token, the Google Calendar link(s) (`gcal`) and the battery Sheet's web app URL, secret and badge name (`sheet`). Plain text (D-27): anyone with the badge and a cable can read them. |
| `/data/events.json` | The multi-day events last read from Google Calendar (C-9): this month and the next |
| `/data/tasks.json` | The last list fetched (shown when offline) |
| `/data/last_frame.bin`, `/data/refresh.json` | The picture on the panel and its hash |
| `/data/wake.json` | When the list last changed (the real list and, separately, the demo list), the last day drawn, the battery % shown (D-56's 5 % step) |
| `/data/battery.csv`, `/data/battery_day.json` | The battery history (B2): one line per finished day; today so far |
| `/data/sheet_queue.json` | Battery readings not sent to the Sheet yet (at most 48) |
| `/data/demo.json` | Demo mode on or off (`{"v": 1, "on": true, "at": <epoch>}`); no file means off |
| `/data/log.txt` | The last ~16 KB of log lines (secrets masked) |
| `/data/wakes.txt` | One line per wake: why it woke, awake time, what the panel did, battery, Wi-Fi, fetch, weather, remote file, Google Calendar events, the footer's %, the battery Sheet step (v5) |
| `/data/dev.json` | Developer switches (below). Normally `{"stay_awake": false}` |
| `/data/remote.json`, `/data/remote_state.json` | The last good remote overrides; the refresh value seen, the remote city's coordinates, the last failed install |
| `/cal/version.json` | Which firmware version this is (`ref`, `commit`): written by `tools/deploy.py` or a remote install |
| `/fwguard.py`, `/upd/` | The update guard (swap, trial, rollback) and its working folder: `state.json` while an update is in progress, `last.json` (what happened last), `prev/` (the version before) |

## Reading the log

```bash
export BADGE_WHO=me; PY=.venv/bin/python
$PY tools/badge.py lock --minutes 10
$PY tools/readlog.py          # plug in USB; press SW6 if it's asleep
$PY tools/badge.py unlock
```

It prints one line per wake (reason, awake time, refresh path, battery voltage and %, Wi-Fi, fetch, failures, minimum heap, how late the timer wake was), counts watchdog resets and errors, and estimates the battery life from the on-battery wakes. Then the battery history: each charge cycle with its % per day and the projected life of a full charge. It then resets the badge, so the badge runs a wake and goes back to sleep.

## Flashing and developing

* Copy the code: `tools/deploy.py` (changed files only, then a reset) or `tools/deploy.py --full`. The rules for sharing the one badge are in [`docs/phases/README.md`](../../docs/phases/README.md).
* The MicroPython firmware: [`firmware/README.md`](../README.md), "Flashing without the BOOT button".
* Host tests: `pytest firmware/badge/tests`.
* Never use Ctrl-D (soft reset) on the badge, because LVGL doesn't survive it. Use `tools/badge.py run` or `reset`.

### Developer switches (`/data/dev.json`)

| Switch | What |
|---|---|
| `"stay_awake": true` | Run the wake once, then stay at the REPL instead of sleeping. No watchdog either. |
| `"wake_every_min": 10` | Test schedule: a timer wake every 10 minutes |
| `"demo_offset_s": 3600` | Demo clock: local time = real time + this, for testing the 00:05 wake |
| `"demo_tasks_day": "2026-12-12"` | Pin the demo tasks' dates to that day (by default they move with today) |
| `"portal_timeout_s": 120` | A shorter setup portal |
| `"partial_updates": true`, `"partial_cap": 8` | R2's partial updates (off: D-40) |
| `"remote_branch": "c1-test-remote"` | Read the remote file from another branch (tests) |
| `"remote_off": true` | Don't read the remote file at all |
| `"sheet_off": true` | Don't POST to the battery Sheet (readings still queue, up to 48) |

With `stay_awake` off the badge is asleep most of the time, and USB serial is gone while it sleeps. `tools/badge.py wait-port --timeout 700` catches the next wake. Any `tools/badge.py` command then stops the wake (Ctrl-C), and `run` restarts it cleanly with `main.py` skipped. After a Ctrl-C the watchdog still resets the board 3 minutes later, unless `stay_awake` was on.
