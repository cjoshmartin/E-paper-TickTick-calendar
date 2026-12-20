# E-paper TickTick calendar

A battery-powered wall calendar built from the **2026 Hackaday Supercon Billboard Badge**. It shows this month's calendar, the TickTick tasks still to do, multi-day trips from Google Calendar and the weather, on the badge's 9.7-inch black, white and red e-paper display.

![The calendar screen: the to-do list on the left, the month with red event bars on the right, the weather underneath](docs/design/screen-09-calendar-events.png)

*The main screen, drawn from sample tasks and events.*

> **A hard fork, not the Supercon badge firmware.** This repo started as Hackaday's Billboard Badge code. The badge apps, the app switcher, Bluetooth presence and `user_apps/` were removed, and the firmware now does one thing: show the calendar. It isn't meant to be merged back. The original hardware files are kept, and the [hardware notes](#the-badge-hardware) below describe the board.

## What it does

* **To-do list (left):**
  * every open TickTick task due this month;
  * every overdue task, at the top in red;
  * tasks with no date, under ANYTIME;
  * subtasks indented under their parent;
  * long titles wrap onto a second line when there's room.
* **Month (right):** weeks start on Monday, and today is marked in red.
* **Trips and other multi-day events:** all-day Google Calendar events of 2 or more days are drawn as red bars across their days, like on a paper wall calendar. A bar that runs past Sunday continues on the next week's row. There are up to 2 bars per week, then `+N`. Timed and single-day events aren't shown. The badge reads your calendar's private iCal link.
* **Weather (under the month):** the temperature at the last update, the icon, and today's high and low, from [Open-Meteo](https://open-meteo.com/). It works out your city from the badge's internet address; you can type a different one on the setup page. °F by default, °C optional.
* **Battery:** deep sleep between updates. It wakes at **00:05, 07:00, 12:00 and 18:00** local time, fetches, redraws, and sleeps again. It should last about 4 months on a 1800 mAh cell. The footer shows the charge as a number next to the battery icon (`80%`, in steps of 5 % that only count down until you charge it), or `USB` while it's plugged in.
* **Battery history:** every wake adds its reading to a day-by-day log on the badge (`/data/battery.csv`, about two years), with each charge marked, so `tools/readlog.py` can show how long each charge lasted. With a Google Sheet set up (below), every wake with Wi-Fi also adds a row there: time, battery voltage and %, USB, wake, firmware, Wi-Fi signal. Readings taken offline are kept and sent at the next wake. Two badges can share one Sheet, each with its own name and chart.
* **Demo mode:** hold **User A** and tap **Menu −** to hide your own data when showing the badge to people. It shows sample tasks and events, hides the city, and puts a red **DEMO** tag in the footer. Do it again to turn it off.
* **Remote control from GitHub:** edit [`remote/badge.json`](remote/badge.json) in the GitHub app to change the city, °F/°C, the wake times or the low-battery level; to force a full redraw; or to install a new firmware version, which rolls back by itself if it fails. Changes apply at the next wake. See [`remote/README.md`](remote/README.md). The file is public, so never put a password or token in it.
* **Update now:** the **Menu −** button wakes it at once. The LEDs show a blue chase while it works, then a green flash (done) or a red flash (Wi-Fi or fetch failed).
* **Wi-Fi setup from your phone:** the badge shows its own setup network with a password and a QR code. Your phone opens the setup page, where you pick your Wi-Fi; the time zone comes from the phone.
* **TickTick sign-in:** a read-only token that lasts 180 days. The screen tells you when it needs renewing.

## Setting it up

1. Charge the badge over USB-C, and switch it on.
2. **Wi-Fi:** with no Wi-Fi saved, the setup screen comes up by itself. Scan its QR code with your phone, pick your network on the page that opens, and tap **Connect**, then **Done**.
3. **Setting it up again later:** hold **User A**, press and release **RESET**, and keep holding User A until the blue LEDs start.
4. **TickTick:** run `tools/ticktick_login.py` on a computer, then tap **Allow** in TickTick. The steps are in [`docs/handoffs/T1.md`](docs/handoffs/T1.md). The same steps renew the token every 180 days.
5. **Google Calendar (optional):** in Google Calendar on the web, open Settings → your calendar → **Integrate calendar**, and copy the **Secret address in iCal format** (it ends in `/basic.ics`). Run `tools/gcal_link.py paste`, paste the link on the page it opens from your phone, then run `tools/gcal_link.py install`. You can also paste it on the setup page's **Google Calendar link** step. Up to 3 calendars are supported. The link works like a password: keep it out of chats and git. If it leaks, press **Reset** next to it in Google Calendar.
6. **Battery Sheet (optional):** run `tools/sheet_link.py paste` and open the page it prints (on the Mac is easiest). Then:
   1. Make a new Google Sheet ([sheets.new](https://sheets.new)) → **Extensions → Apps Script**.
   2. On the page tap **Copy the script**. In Apps Script, select everything in `Code.gs`, paste over it, and save.
   3. **Deploy → New deployment** → gear → **Web app**. Execute as **Me**, Who has access **Anyone** → **Deploy** → **Authorize access** (if Google warns, **Advanced → Go to …**).
   4. Copy the **Web app URL** (it ends in `/exec`), paste it on the page, and tap **Save**. The page checks it with the script.
   5. Plug in each badge in turn, press **Menu −**, and run `tools/sheet_link.py install --name <name>`. `tools/sheet_link.py test` adds a test row from the Mac.

   The URL and the script's secret work like a password: keep them out of chats and git. The script is [`tools/sheet/battery_log.gs`](tools/sheet/battery_log.gs).

How it all works (the buttons, the LEDs, setup, battery life) is in [`firmware/badge/README.md`](firmware/badge/README.md).

## The case

A thin printed case with a fold-out desk stand that leans the badge back about 20°. It slides onto a wall dock that's held up by Command picture-hanging strips, so you can lift the calendar off the wall to charge it or set it up. Everything is in [`hardware/calendar_case/`](hardware/calendar_case/). To print it on a Bambu A1, open `3mf/calendar_case_all.3mf`: plate 1 is the case, plate 2 the dock, plate 3 the TPU feet. The case prints with eight small brim ears that hold its corners and the dock grooves' mouths flat; peel them off after printing (see the case README). Two pads on the case's sides press the buttons, on the wall or on the desk: seen from the front, the left one (engraved `A`) is **User A** and the right one (an update arrow) is **update now**; press them inward. Before printing the case, print the 22-minute **button test piece** (`3mf/button_coupon.3mf`) and try it on the badge.

![The case from the back, with the stand folded](hardware/calendar_case/previews/case_back.png)

The original snap-on back cover from Supercon is still in [`hardware/back_cover/`](hardware/back_cover/).

## Repository map

| Path | What's there |
|---|---|
| `firmware/badge/` | The MicroPython calendar firmware: `main.py` runs the wake cycle and `cal/` holds the modules |
| `firmware/badge/tests/` | Host tests (`pytest firmware/badge/tests`) and their fixtures |
| `tools/` | `badge.py` (talk to the badge over USB), `deploy.py` (copy the firmware to it), `readlog.py` (wake and battery log), `ticktick_login.py` (TickTick sign-in), `gcal_link.py` (Google Calendar link), `sheet_link.py` (battery Sheet link), `make_manifest.py` (release manifests) |
| `tools/sheet/` | `battery_log.gs`, the Apps Script behind the battery Sheet |
| `remote/` | `badge.json`, the remote settings the badge reads on every wake; `RELEASING.md`, how to ship a firmware update |
| `hardware/calendar_case/` | The OpenSCAD case, stand and wall dock, with checks, previews and print files |
| `docs/calendar-plan.md` | The plan, and every design decision (D-1 onwards) |
| `docs/case-plan.md` | The case and dock plan (E-D1 onwards) |
| `docs/phases/`, `docs/handoffs/` | The brief and the handoff notes for each build phase |
| `docs/design/` | The screen designs |
| `docs/spikes/` | The TickTick API spike and what it found |
| `.github/workflows/` | Builds each `badge-N` release tag onto the `badge-builds` branch |
| `prompts/` | The requests and answers that shaped the project |

## Developing

```sh
python3 -m venv .venv && .venv/bin/pip install -r tools/requirements.txt
.venv/bin/python -m pytest firmware/badge/tests       # host tests
.venv/bin/python tools/deploy.py                      # copy firmware/badge/ to the badge (changed files only)
.venv/bin/python tools/readlog.py                     # one line per wake, a battery estimate, each charge's life
```

The badge sleeps most of the time, so its USB port only shows up while it's awake. Press **Menu −** to wake it, then use `tools/badge.py wait-port`. To keep it awake while you work, set `/data/dev.json` to `{"stay_awake": true}`; set it back to `false` when you're done. Secrets (`dev_wifi.json`, `ticktick_spike.env`, `gcal.env`, `sheet.env`) live in git-ignored files in the repo root.

**Releases:** the badge installs whatever tag the `firmware` line in `remote/badge.json` on `main` names, so a USB deploy of any other commit is replaced at its next wake. To ship a change, tag it `badge-N`, deploy that clean tag, then set the `firmware` line. [`remote/RELEASING.md`](remote/RELEASING.md) has the steps.

**Keep this README in sync:** every change that adds or changes a feature, a setup step, a tool or the release flow updates this file in the same pull request.

## The badge hardware

The badge pairs a 9.7-inch Pervasive Displays E2969JS0B1 three-colour e-paper panel (960 × 672, recycled from price tags) with an ESP32-S3.

| | |
|---|---|
| Buttons | Menu + / − on GPIO40 / GPIO15 (the silkscreen labels are swapped: the calendar's update button is **GPIO15**, marked "Menu −"); User A / B on GPIO39 / GPIO16 |
| LEDs | A row of WS2812-compatible LEDs on GPIO38 |
| Free GPIOs | GPIO9 and GPIO41; the SAO ports add more (SAO1: 2, 42; SAO2: 4, 5; SAO3: 7, 6; I²C: SDA 17, SCL 18) |
| Battery | A single-cell LiPo on J1 (JST-PH 2.0). Check the polarity: red to `BAT +` |

On the badge used here, User B (GPIO16) doesn't work, so setup uses User A.

## Credits

The Billboard Badge is Hackaday's 2026 Supercon badge. Its silkscreen credits art to Bogdan Rosu and Joe Kim, code to [bwasserman] and Hackaday, and the screens to [atc1441], and thanks Espressif and Supplyframe. The calendar firmware, the case and the docs in this fork were built by Josh Martin with Claude Code.
