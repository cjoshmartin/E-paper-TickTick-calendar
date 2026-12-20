# Calendar screens and setup page

*Drawn 2026-12-12 by Claude from Josh's answers. Status: **Draft for Josh's review.***

Every e-paper image here is **960 × 672**, the panel's real size, and has been snapped to the panel's three inks with the firmware's own rule (`README.md`, "Displaying Images"). What you see is what the panel shows. The main screen was also drawn on the real badge on 2026-12-12.

Regenerate them with `tools/make_mockups.py` (Pillow + segno + the Montserrat TTFs, from JulietaUla/Montserrat at commit `555facf`; usage is in the script's header). The sample data is fixed: **Saturday 12 December 2026, the 12:00 PM wake**, 15 open tasks.

**Text sizes (R3, D-42, 2026-12-13):** after Josh looked at the panel, the 14 px headers, times, count and footer became 18 px in real Bold / SemiBold / Medium weights, and the setup screen's labels and footer 20 px (runtime `.bin` fonts on the badge, `firmware/badge/data/fonts/`). Task titles stay 16 px.

R1 builds these screens in LVGL. They should **match in layout, sizes and colour rules**; pixel-exact isn't the goal.

## Main screen

![Calendar](screen-01-calendar.png)

| Region | Spec |
|---|---|
| To-do list | x 0 to 384 (40 %), 24 px padding. Title `TO DO` Montserrat ExtraBold 30, count `15 open` SemiBold 18 on the right, on the title's baseline. |
| Groups | `OVERDUE` (red), `TODAY · SAT DEC 12`, then one group per later day (`MON DEC 14`). Bold 18 caps with a 1 px rule under it. A group header is only drawn if at least one of its tasks fits under it. |
| Task row | 30 px. A 16 px checkbox outline, then the title in Medium 16 (cut with `…`; Josh: fine at 16, and 18 would cut more titles), then on the right, on the title's baseline: the 12-hour time for timed tasks, or the due date for overdue tasks (SemiBold 18). A red `!` before the right-hand text marks priority 5. |
| Long titles (R4, D-48) | A title that doesn't fit takes a **second line** (21 px more) when the list has spare height: it breaks at a word (mid-word if one word is too wide), hangs under the title's text, runs to the right edge, and ends in `…` if it still doesn't fit. Never three lines. Only the height the one-line list leaves free is used, top first, so the same tasks show and `+ N more` doesn't change; titles below stay cut on one line. Checklist items and subtasks wrap the same way in their column. The main screen above shows one (`Renew car registration and book the emissions test`). |
| Red in the list | The whole overdue group (header, boxes, titles, dates). The `!` on priority 5. |
| Overflow | When the next row wouldn't leave room, `+ N more in TickTick` (SemiBold 18). |
| Footer | A 1 px rule, then `Changed 7:00 AM` (when the list last changed, D-35/D-40; Medium 18) in its own fixed box, and a battery icon (34 × 16) on the right with the charge as a number to its left (`80%`, Medium 18, black, 6 px gap; `USB` on USB power; B1, D-56). The `Updated 12:00 PM · Next 6:00 PM` form (D-37), kept in the code for if partial updates are ever turned on, now drops `Updated` with a 12-hour clock to fit beside the number. |
| Updating | A full refresh (~34 s) when the screen changed, nothing when it didn't (D-40). Partial updates were tried in R2 and turned off: the red stayed clean, but Josh found the ghosting bothersome. |
| Divider | 2 px vertical line at x = 384 |
| Month title | `DECEMBER` ExtraBold 40 + `2026` Medium 40 |
| Weekdays | `MON … SUN` Bold 18 (week starts Monday, D-6), 3 px rule under them |
| Day cells | 7 columns × 4, 5 or 6 rows: 96, 92 or 77 px high, so the grid always ends above the weather space. Day number SemiBold 22 (the badge: 24), top left. 1 px rule between weeks. |
| Weather box (X1, D-43/D-44) | x 416 to 934, y 584 to 647 (64 px), under the grid in every month. A 44 px black condition icon (sun, cloud, rain, storm, fog, snow; from Open-Meteo's daily WMO code), the temperature at the last update (48 px, faux bold 2 on the badge), the city (Bold 18) over `at 6:00 PM` (Medium 18), and `H 93°` over `L 79°` right-aligned (24 px, faux bold 1). Black only. A value it doesn't have is a drawn dash; data from another day shows `at Sat 6:00 PM` with dashes for H and L; a typed city that wasn't found reads `Can't find <city>` / `Check the city on the setup page.`; with no location yet the box isn't drawn. `cal/screens/wbox.py`. |
| Today | The cell filled **red**, number and squares in white |
| Task squares | One 10 px square per open task due that day, up to 4, then `+`. **Red** if the task is overdue or priority 5, black otherwise. |

## Light month: subtasks and Anytime

![Light month](screen-07-calendar-light-month.png)

Open **checklist items** show as indented rows under their task (D-25: Medium 16, 12 px box, 24 px rows). They take rows but don't count as tasks in `+ N more`, and they never get split from their task at the bottom edge. Tasks with **no due date** go in an `ANYTIME` group after every dated task, only when there's room (D-26), so they don't appear on the busy main screen.

## Offline

![Calendar, offline](screen-02-calendar-offline.png)

When Wi-Fi or TickTick fails, the saved list stays on screen and a red bar under the title says `OFFLINE · list from 7:00 AM`. "Today" and the overdue split are still worked out from the current date, so a task due yesterday moves to Overdue even while offline.

## Demo mode (D1, D-54)

![Calendar, demo mode](screen-08-calendar-demo.png)

A privacy mode for showing the badge to friends, switched on and off with **User A + Menu −**. The list is the built-in sample tasks (`cal/source_demo.py`, their dates moved around today), never TickTick. The weather box keeps the temperature, icon, time and high/low but shows **`Outside`** instead of the city (a city that wasn't found reads `Can't find the city`). The footer gets a **`DEMO`** tag: white Bold 18 on a **red** box (25 px high, 6 px padding), 10 px left of the battery's number (B1); the `Changed` text keeps the rest of the width. It's the one red that isn't D-7's (Josh asked for it, so it's easy to spot). Nothing else changes: the `Changed` time and the battery stay. There's no offline bar in demo mode (the sample tasks never go stale). Golden images: `tests/golden/d1-demo.png`, `d1-demo-not-found.png`.

## Events from Google Calendar (G1, D-55)

![Calendar with events](screen-09-calendar-events.png)

![Detail: a bar across today, "+1", and a 6-row month](screen-09-detail.png)

*Drawn by the badge's own code in the simulator (`tests/golden/g1-*.png`), not with `make_mockups.py`: what the panel shows. Every event is made up.*

| Region | Spec |
|---|---|
| Which events | **All-day events of 2 or more days** from the Google Calendar secret iCal link(s). Timed and single-day events never show. |
| Bar | Red, **17 px**, spanning its days in the week row; white label in the built-in **16 px with faux bold**, 5 px in, cut with `...` (the built-in font has no `…`; same as the task titles). The label is at the start of each row's piece, so a wrapped event is labelled in every row. |
| Where in a cell | Under the day number (whose digits end at cy+28) and above the task squares (cy+ch−22): the band cy+32 to cy+ch−25. **2 lanes** in 4- and 5-row months (gap 3 or 1 px), **1 lane** in 6-row months (77 px rows leave 20 px). Day numbers, squares and the weather box don't move. |
| Ends | 3 px in from the cell edge where the event starts or ends; flush with the cell edge where it carries on (from the row before, from last month, into next month). |
| Lanes | Row by row, earliest start first (then the longer one): each piece takes the first lane free over its days. |
| `+N` | Pieces that found no lane: `+N` (16 px faux bold, black) 6 px right of the day number of the first day one is hidden, in that row. White on today's square. |
| Today | Today's square stays red. A bar over it keeps its red and white label, set off by white gaps inside the square: 2 px above and below, and 4 px before or after where it starts or ends there. |
| Demo mode | Two made-up events around today instead (`Conference`, 3 days from the day after tomorrow; `Family visit`, the weekend after next); the real ones aren't fetched or drawn. Golden `g1-demo.png`. |

## Battery number in the footer (B1, D-56)

![Calendar with the battery number](screen-10-battery.png)

![Footer detail, 3x: on battery, on USB, and demo mode at 100%](screen-10-detail.png)

*Drawn by the badge's own code in the simulator (`tests/golden/b1-*.png`): what the panel shows. Sample tasks only.*

| Region | Spec |
|---|---|
| Number | The battery % left of the icon: `80%`, Medium 18 (the footer text's face), **black** (red keeps D-7's meaning), right edge 6 px left of the icon, on the footer text's line. **5 % steps**; on battery it only goes down (up again only for a reading 10 % higher, or on USB). |
| On USB | `USB` instead of a number, with a full icon: the sense pin reads USB's voltage there, not the cell's. |
| No reading | Neither number nor icon (as before). |
| Room | Right to left: icon, number, `DEMO` tag (10 px gap), then the footer text, 8 px clear. `Changed …` always fits whole at 18 px; next to `DEMO` and `100%` it drops to 16 px. When even 16 px is too wide the text loses its first word (`12:00 PM · Next 6:00 PM`, an older demo `Wed 10:48 PM`) before anything is cut. |

## Wi-Fi setup

![Setup](screen-03-wifi-setup.png)

Labels (`Network`, `Password`) and the footer are Medium 20; the red notice is Bold 18. The SSID and password are the badge's own (`Calendar-` + 3 hex digits of the MAC, 8 random digits). The QR is `WIFI:T:WPA;S:<ssid>;P:<password>;;`. Shown whenever the captive portal runs.

![Setup after failures](screen-04-wifi-setup-fallback.png)

The same screen opened automatically after the saved Wi-Fi failed on 3 wakes in a row, with a red notice naming the network.

## Connect TickTick

![Connect TickTick](screen-05-connect-ticktick.png)

Option A (T0, D-45; drawn by T1). Shown when there's no TickTick token, TickTick refuses it (401/403), or it expires within 7 days. The read-only token is made on the Mac (`tools/ticktick_login.py`: scan its QR, tap Allow) and reaches the badge over USB, or is pasted on the setup page's TickTick step (`http://192.168.4.1/ticktick`, on the setup Wi-Fi after User A + RESET). The QR opens that paste page. No red.

## Low battery

![Charge me](screen-06-low-battery.png)

Drawn once when the battery drops under the threshold (10 % proposed, OQ-11); then the badge stops waking until it's charged.

## Case, folding stand and wall dock (concept)

![Case, back](case-back-sketch.png)

![Wall dock](case-dock-sketch.png)

![Case, side views](case-side-sketch.png)

To scale, from the badge's real coordinates, by `tools/make_case_sketch.py`. The case slides down onto a wall dock that stays on the wall on Command strips (dovetails, like Sleeper Agent's dock); the dock has a USB-C channel so it charges docked, and two pads on the case's top edge reach User A and the update-now button (SW6) while docked. RESET and BOOT are paper-clip holes, reached with the case out of the dock. The folding leg with TPU feet is for the desk. Spec: [`../case-plan.md`](../case-plan.md). The setup screen's footer says **User A** (D-19: User B is broken).

## Phone setup page

![Setup page flow](setup-page-flow.png)

Served by the badge from `cal/portal/www/`. Five states: pick a network, password + time zone (filled in from `Intl.DateTimeFormat().resolvedOptions().timeZone`), connecting (the page polls `/status`), connected, and failed (nothing saved). The page must work in iOS's and Android's captive mini-browsers, and without JavaScript (the time zone becomes a text box). The badge itself can't show these colours; the page uses the same black, white and red so it feels like the same product.

**X1 (D-43, D-44):** step 2 also has **City for the weather** (the saved city, or blank with "Leave blank to find it automatically"; a typed city overrides the badge's guess from its public IP and is looked up on the next wake, since there's no internet while the setup network is up) and **Temperature °F / °C** (°F by default). The connected page says what happens to the weather ("Will look up Paris after setup, in °C."). Once Connect has worked, the badge answers the phone's captive probe as "online" (Apple's `Success` page, Android's 204), so the iOS sheet's top-right **Cancel** turns into **Done**; the page's own Done button stays, and the setup network closes by itself 60 s after connecting.
