# Calendar phases: hand-off guide

The calendar is built in **thirteen phases** (ten firmware, three case) by separate agents, some of them at the same time. Each phase has a self-contained brief in this folder. Hand an agent **one brief** and tell it:

> Read `docs/phases/README.md` (the rules), then `docs/phases/<ID>-*.md`, and carry it out.

The full design is in [`../calendar-plan.md`](../calendar-plan.md). The briefs point to the sections each phase needs.

**This plan is meant to be hands-off for Josh** (D-38). Agents do everything a person doesn't have to, batch what's left into a few short sessions (§"Josh's touchpoints"), and use the approvals Josh gave up front (§"Pre-approved") instead of stopping to ask.

## Order, and what runs in parallel

TickTick comes second to last and the case comes last (Josh, D-38): they take the most time and the most of Josh's help. Until TickTick lands, the calendar runs end to end on **demo tasks** (`cal/source_demo.py`, from P0's fixtures).

```mermaid
flowchart LR
  P0[P0 Foundations] --> R1[R1 Screens] --> R2[R2 Partial updates]
  P0 --> W1[W1 Wi-Fi portal]
  P0 --> S1[S1 Sleep, clock, power]
  R2 & W1 & S1 --> I1[I1 Integration + hardening<br/>on demo tasks]
  R2 --> R3[R3 Bigger small text]
  I1 & R3 --> X1[X1 Weather]
  X1 --> T0[T0 TickTick spike] --> T1[T1 TickTick client<br/>+ switch from demo tasks]
  T1 --> E0[E0 Case tooling + coupons] --> E1[E1 Case, stand + wall dock] --> E2[E2 Print + fit]
```

| Wave | Start when | Phases (in parallel where listed together) | Brief | Needs the board? |
|---|---|---|---|---|
| 0 | Now | **P0** | [P0-foundations.md](P0-foundations.md) | Yes |
| 1 | P0 merged | **R1 → R2**, **W1**, **S1** (three agents) | [R1](R1-screens.md), [R2](R2-partial-updates.md), [W1](W1-wifi-portal.md), [S1](S1-sleep-clock-power.md) | Yes, shared through the lock |
| 2 | R2, W1, S1 merged | **I1**, **R3** (two agents) | [I1-integration.md](I1-integration.md), [R3-bigger-text.md](R3-bigger-text.md) | Yes, shared through the lock |
| 3 | I1 and R3 merged | **X1** | [X1-weather.md](X1-weather.md) | Yes |
| 4 | X1 merged | **T0 → T1** | [T0](T0-ticktick-spike.md), [T1](T1-ticktick-client.md) | T0: 15 min; T1: short sessions |
| 5 | T1 merged | **E0 → E1 → E2** | [E0](E0-case-tooling-and-hinge.md), [E1](E1-case-and-stand.md), [E2](E2-case-print-and-fit.md) | No (badge in hand for fit checks) |

At most **three agents** run at once (wave 1). There's no multi-day battery soak (D-17).

## Josh's touchpoints

Everything Josh is asked to do, in order. Agents collect their asks into these sessions and don't add others unless something blocks them.

| When | What | Time |
|---|---|---|
| End of wave 1 | Look at the panel after R2's partial-update tests (is the red clean, any ghosting?) and say partial updates on or off; look at R1's screens on the panel; press SW6 once when S1's agent asks | ~15 min |
| I1 | Set it up once from your phone (scan the QR, pick your Wi-Fi); then unplug USB and leave it for the 1-hour battery run | ~5 min + waiting |
| R3 + X1 | Look at the bigger text and the weather box from across the room; set your city and °F/°C once on the setup page | ~5 min |
| T0 | Register a TickTick developer app and paste its client ID and secret into the `.env` file the agent names; click **Allow** once; say yes to the agent's recommended sign-in option (or pick another) | ~15 min |
| T1 | Sign in once through the chosen route; glance at the list against TickTick | ~5 min |
| E0 | Print the coupons on the Bambu; say which hinge and dovetail fit best; weigh the badge; measure the battery (with its protection board), its lead and your USB-C plug; buy the strips the agent names | ~15 min + printing |
| E1 | *(optional)* Look at the previews | |
| E2 | Print the case, dock and feet; fit the badge; stick the dock up; try docking, charging docked, the stand | ~30 min + printing |

## Pre-approved (Josh, 2026-12-12)

Agents may do these without asking (D-39):

* **Drop the Mac's Wi-Fi briefly** to join the badge's setup access point for portal tests, then restore it.
* **Install dev tools**: OpenSCAD (Homebrew), the lv_micropython simulator build, and esptool, mpremote, pytest and similar in project virtualenvs.
* **Create and delete a TickTick test list** through the API with the spike's own dev app (write access for the spike only; the badge stays read-only).
* **Merge their own phase PR** into `cjoshmartin/e-paper-calender` once every check in the brief passes (never into `main`).
* **Copy files to the badge and reflash it** (D-14).

## Rules for every phase agent

1. **Sources of truth: don't change them without Josh.**
   - `docs/calendar-plan.md` §0 (Josh's answers), §6 (the contracts), §11 (the decisions log)
   - `firmware/badge/cal/contracts.py` and `firmware/badge/tests/fixtures/` once P0 has frozen them
   - `docs/design/` (the screens)

   If your phase seems to need a change to any of these, **stop and ask Josh**. Explain the problem, give options and a recommendation. Don't work around it silently: other agents build against the same contract.
2. **Read before you build:** this README, your brief, the plan sections it lists, and **every handoff already in `docs/handoffs/`**.
3. **Stay in your files** (table below). Don't edit another track's files, even to fix a bug: record it in your handoff, and if it blocks you, ask.
4. **Your own worktree and branch.** `git fetch` then `git worktree add .worktrees/<id> -b cjoshmartin/cal-<id> origin/cjoshmartin/e-paper-calender` (for example `.worktrees/w1`). Commit there. Rebase on the calendar branch, run every check, open a PR into `cjoshmartin/e-paper-calender`, and **merge it yourself** when every check in your brief passes (pre-approved). Never push to `main`.
5. **Sharing the board.** There is one badge, on `/dev/cu.usbmodem*`.
   - Use `tools/badge.py` (made in P0) for everything: `lock`, `run`, `put`, `get`, `ls`, `reset`, `fbdump`, `unlock`. Don't open the serial port any other way while someone else holds the lock.
   - Take the lock for one step at a time, at most 20 minutes (longer only when your brief says so, for example S1's 6 h sleep test). Release it as soon as you're done.
   - If it's taken, do host-side work and try again. A lock more than 30 min past its `until` whose process (the lock records its PID) is gone is stale: take it and say so in your handoff. Never take a live one.
   - Leave the board as you found it: dev stay-awake flag on, your test files removed, `tools/deploy.py` run from the calendar branch if you flashed your own branch.
   - Never burn eFuses, and never enable flash encryption or secure boot.
6. **Host tests first.** Pure logic (dates, time zones, task bucketing, layout fitting, HTTP parsing) goes in plain functions with no `machine`/`network`/`lvgl` imports, tested by `pytest firmware/badge/tests` under CPython. Each track names its files `tests/test_<track>_*.py`, so they don't collide.
7. **Check it yourself first.** Use `tools/badge.py fbdump` for what the screen shows, the serial log for what the badge did, the Mac's Wi-Fi for the portal. Ask Josh only for what needs a person: eyes on the real panel's colours, a phone, unplugging USB, a button, an account, a printer.
8. **Owner checks go in the touchpoint sessions above.** Put exact steps in one message, sent once. If your phase needs something that isn't in that table, ask once, with everything together.
9. **Questions.** If the brief doesn't answer a choice that changes behaviour, data, interfaces or security, ask Josh; don't guess. Keep working on everything else while you wait, and send all your questions in one message.
10. **Secrets.** Wi-Fi passwords, the TickTick client secret and tokens go in git-ignored files (`/data/dev_wifi.json`, `tools/ticktick_spike/.env`) or the environment, never in tracked files, logs or the chat.
11. **Tick boxes as you go.** When an acceptance check has actually passed, change `- [ ]` to `- [x]` in your brief. Never tick one that hasn't been verified.
12. **Finish with the handoff** `docs/handoffs/<ID>.md` from [`../handoffs/TEMPLATE.md`](../handoffs/TEMPLATE.md), in your PR. The agents after you depend on it.
13. **Keep the top-level `README.md` in sync** (Josh, 2026-12-15: "always keep the readme in sync"). If your phase adds or changes a feature, a button, a setup step, a tool or the release flow, update `README.md`, and `firmware/badge/README.md` where it covers the same thing, in the same PR.
14. **The repo is public.** Never commit Josh's location, Wi-Fi name, LAN addresses, real task or event titles, or any secret. Use neutral placeholders, and keep real-panel `fbdump` images out of git.

## Who owns which files

| Track | Files |
|---|---|
| P0 | `firmware/badge/boot.py`, `main.py` (skeleton), `cal/__init__.py`, `cal/contracts.py`, `cal/config.py`, `cal/log.py`, `cal/wifi.py` (stub), `cal/source_demo.py`, `tests/conftest.py`, `tests/fixtures/`, `tools/badge.py`, `tools/deploy.py`, deleting `apps/` and the app switcher |
| R1 | `cal/screens/` except `refresh.py`, `tests/test_r1_*.py`, `docs/design/r1-*.png` (dumps of the real screens) |
| R2 | `cal/screens/refresh.py`, `tests/test_r2_*.py`; reads `lib/epd_partial.py` (asks Josh before editing it) |
| W1 | `cal/wifi.py` (replaces the stub, same API), `cal/portal/`, `tests/test_w1_*.py` |
| S1 | `cal/tz.py`, `cal/tzdata.json`, `cal/clock.py`, `cal/power.py`, `tests/test_s1_*.py` |
| I1 | `main.py`, `boot.py`, `firmware/badge/README.md` (new), `tools/readlog.py`, `tests/test_i1_*.py`. Small fixes in other tracks' files only when its acceptance checks need them, each listed in the handoff. |
| T0 | `tools/ticktick_spike/`, `docs/spikes/ticktick-spike-findings.md`, `tests/fixtures/ticktick/` (adds files; P0's fixtures are untouched) |
| R3 | `cal/screens/fonts.py` and the screens' text styles, `cal/screens/metrics.py`, `data/fonts/`, golden images, `docs/design/tools/make_mockups.py` and the size table in `docs/design/README.md` |
| X1 | `cal/weather.py`, C-8 in `cal/contracts.py` (approved, D-43), the weather box in `cal/screens/`, the City and units fields in `cal/portal/`, `tests/test_x1_*.py`, `tests/fixtures/weather/` |
| T1 | `cal/ticktick.py`, `cal/tasks.py`, `tests/test_t1_*.py`, the TickTick sign-in page and route added to `cal/portal/` (W1 is merged by then), the `task_source` default in `cal/config.py` |
| R4 | The title/item wrap in `cal/screens/layout.py` and `todo.py` (D-48), `tests/test_r4_*.py`, the `r4-*` golden cases in `tests/r1_golden.py`, `draw_list` in `docs/design/tools/make_mockups.py` |
| C1 | `cal/remote.py`, `fwguard.py`, `cal/certs/isrg_x1.der`, `digicert_g2.der`, `remote/`, `tools/make_manifest.py`, `.github/workflows/badge-build.yml`, `tests/test_c1_*.py`; the guard block at the top of `boot.py`, `main.py`'s remote step ([C1-remote-control.md](C1-remote-control.md)) |
| D1 | Demo mode (D-54): `cal/demo_mode.py` (new), its steps in `main.py` (the User A read, the source switch, the hidden city, the toggle flash), the footer tag in `cal/screens/todo.py` and `calendar_ops(demo=)` in `cal/screens/__init__.py`, `tests/test_d1_*.py`, the `d1-*` golden cases, `screen-08` in `docs/design/` |
| G1 | Google Calendar events (D-55): `cal/events.py` (new), `cal/screens/bars.py` (new), `cal/portal/gcal.py` (new) and its route and button in `cal/portal/`, C-9 and C-3's `gcal` in `cal/contracts.py`, `calendar_ops(events=)` in `cal/screens/__init__.py`, `main.py`'s events step, `cal/certs/gts_r*.der`, `tools/gcal_link.py`, `tests/test_g1_*.py`, `tests/g1_board.py`, `tests/fixtures/events/`, the `g1-*` golden cases, `screen-09` in `docs/design/` |
| B1 | The battery's number in the footer (D-56): `battery_shown`/`battery_label`/`footer_ops`/`footer_fit` in `cal/screens/todo.py`, `shown_pct()` and `status["on_usb"]` in `main.py`, `tests/test_b1_*.py`, the `b1-*` golden cases, `screen-10` in `docs/design/` and the footer in `make_mockups.py` |
| B2 | Battery tracking (D-57): `cal/battlog.py` (daily history), `cal/sheet.py` (the battery Sheet client), their hooks in `main.py` (`sheet_step`, `battery_history`, `wakes.txt` v5), `tools/sheet_link.py`, `tools/sheet/battery_log.gs`, the history and cycles in `tools/readlog.py`, `"name"` skipped by `config.secret_values`, `tests/test_b2_*.py` |
| E0–E2 | `hardware/calendar_case/` (all of it), `docs/case-plan.md` §2 final numbers (E2), `docs/design/tools/make_case_sketch.py`. Never `hardware/back_cover/` (the reference) or anything under `firmware/`. The case track has no `pytest` tests; its check is `make check` in `hardware/calendar_case/`. |
