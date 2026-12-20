"""R3: bigger small text (runtime .bin fonts), the fallback, and the space kept for X1's weather."""

import hashlib
import os
import re
import sys

import pytest

from cal import screens
from cal.screens import fonts as F
from cal.screens import layout as L
from cal.screens import metrics as MX
from cal.screens import month as M
from cal.screens import ops as O
from cal.screens import status as S
from cal.screens import todo

TESTS = os.path.dirname(os.path.abspath(__file__))
BADGE = os.path.dirname(TESTS)
REPO = os.path.dirname(os.path.dirname(BADGE))
FONTS = os.path.join(BADGE, "data", "fonts")
GENERATOR = os.path.join(REPO, "firmware", "tools", "build_calendar_fonts.js")
sys.path.insert(0, TESTS)
import r1_golden  # noqa: E402

DEC12 = (2026, 12, 12)
RUNTIME = [(size, 0, face) for size, face in sorted(F.FILES)]


# ------------------------------------------------------------------ the font files

def _generator():
    with open(GENERATOR) as f:
        return f.read()


def test_every_runtime_font_is_in_the_repo_and_small():
    total = 0
    for name in F.FILES.values():
        p = os.path.join(FONTS, name)
        assert os.path.exists(p), name
        total += os.path.getsize(p)
    assert total < 120 * 1024, total  # the brief's budget
    assert os.path.exists(os.path.join(FONTS, "OFL.txt"))


def test_font_files_are_the_generators_output():
    """Each file's SHA-256 is the one build_calendar_fonts.js checks, so the files
    can be rebuilt (README.txt in data/fonts says how)."""
    src = _generator()
    for name in F.FILES.values():
        m = re.search(r"name: '%s'.*?hash: '([0-9a-f]{64})'" % re.escape(name), src)
        assert m, name
        with open(os.path.join(FONTS, name), "rb") as f:
            assert hashlib.sha256(f.read()).hexdigest() == m.group(1), name


def test_metrics_cover_the_runtime_fonts():
    src = _generator()
    rng = re.search(r"const RANGE = '([^']+)'", src).group(1)
    want = []
    for part in rng.split(","):
        a, _, b = part.partition("-")
        want += list(range(int(a, 16), int(b or a, 16) + 1))
    want.append(0x21BB)  # the arrow, from FontAwesome
    assert [ord(c) for c in MX.RCHARS] == want
    for style in RUNTIME:
        k = F.key(style)
        assert k in MX.LINE and len(MX.ADV[k]) == len(MX.RCHARS) and len(MX.KERN[k]) % 3 == 0, k


def test_runtime_sizes_are_bigger_than_r1s():
    for s in ("OVERDUE", "3:30 PM", "Changed 7:00 AM", "Network"):
        assert F.text_width(s, (18, 0, "m")) > F.text_width(s, (16, 0)) > F.text_width(s, (14, 0))
        assert F.text_width(s, (20, 0, "m")) > F.text_width(s, (18, 0, "m"))
        # real weights: Bold is wider than SemiBold, wider than Medium
        assert F.text_width(s, (18, 0, "b")) >= F.text_width(s, (18, 0, "sb")) >= F.text_width(s, (18, 0, "m"))
    # the characters X1 and the footer may want are in the runtime fonts
    for ch in "°·–—•…↻":
        assert ch in MX.RCHARS
    assert F.text_width("↻", F.FOOT) > 0


def test_styles_josh_asked_for():
    """D-42: the 14 px headers, times and footer, and the setup screen's labels and footer, are bigger."""
    for st in (F.GROUP, F.META, F.FOOT, F.COUNT, F.MORE, F.BANNER, F.WEEKDAY):
        assert st[0] >= 18 and len(st) == 3, st
    assert F.GROUP[2] == "b" and F.META[2] == "sb"
    assert F.LABEL[0] == 20 and F.SMALL[0] == 20
    assert F.TASK == (16, 0)  # Josh: fine


# ------------------------------------------------------------------ loading and the fallback

@pytest.fixture
def fresh_fonts(monkeypatch):
    import lvgl

    monkeypatch.setattr(F, "_loaded", {})
    from lib import smooth_text

    monkeypatch.setattr(smooth_text, "_LOADED_FONTS", {})
    return lvgl


def test_missing_font_falls_back_to_the_built_in_size(fresh_fonts, monkeypatch, tmp_path):
    lv = fresh_fonts
    monkeypatch.setattr(F, "FONT_DIR", str(tmp_path) + "/")  # no files there
    font, bold = F.lv_font(F.GROUP)  # Bold 18 -> built-in 16, faux bold
    assert font is lv.font_montserrat_16 and bold == 1
    font, bold = F.lv_font(F.FOOT)  # Medium 18 -> built-in 16
    assert font is lv.font_montserrat_16 and bold == 0
    font, bold = F.lv_font(F.SMALL)
    assert font is lv.font_montserrat_16 and bold == 0
    # tried once per boot, not on every draw
    calls = []
    monkeypatch.setattr("lib.smooth_text.load_font", lambda *a: calls.append(a))
    F.lv_font(F.GROUP)
    assert calls == []
    # built-in styles are untouched
    assert F.lv_font((24, 1)) == (lv.font_montserrat_24, 1)


def test_present_font_loads_once(fresh_fonts, monkeypatch):
    lv = fresh_fonts
    monkeypatch.setattr(F, "FONT_DIR", FONTS + "/")
    made = []

    def create(data, n):
        made.append(n)
        return ("font", n)

    monkeypatch.setattr(lv, "binfont_create_from_buffer", create, raising=False)
    f1, b1 = F.lv_font(F.GROUP)
    f2, _ = F.lv_font(F.GROUP)
    assert f1 == f2 == ("font", os.path.getsize(os.path.join(FONTS, F.FILES[(18, "b")]))) and b1 == 0
    assert len(made) == 1
    F.preload()
    assert len(made) == len(F.FILES)


# ------------------------------------------------------------------ layout: no overlap, nothing lost

def _texts(ops):
    return [op for op in ops if op[0] == "text"]


def _overlap(a, b):
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    return ax < bx + bw and bx < ax + aw and ay < by + bh and by < ay + ah


@pytest.mark.parametrize("name,call,args", r1_golden.cases(), ids=[c[0] for c in r1_golden.cases()])
def test_no_text_overlaps_or_leaves_the_screen(name, call, args):
    ops = r1_golden.ops_for(call, args)
    texts = _texts(ops)
    boxes = [O.bbox(op) for op in texts]
    for op, (x, y, w, h) in zip(texts, boxes):
        assert x >= 0 and y >= 0 and x + w <= 960 and y + h <= 672, op
    for i in range(len(texts)):
        for j in range(i + 1, len(texts)):
            if texts[i][3] == "!" or texts[j][3] == "!":
                continue  # the priority mark sits in the row's gap (checked below)
            if "event" in (texts[i][6], texts[j][6]):  # G1's bar labels: by their ink (cal/screens/bars.py)
                from cal.screens import bars

                assert not _overlap(bars.ink_box(texts[i]), bars.ink_box(texts[j])), (texts[i], texts[j])
                continue
            assert not _overlap(boxes[i], boxes[j]), (texts[i], texts[j])


@pytest.mark.parametrize("fx", ["tasks_dec2026", "tasks_long_titles", "tasks_overflow", "tasks_light_month"])
def test_titles_meta_and_bang_dont_touch(fixture, fx):
    rows, _ = L.fit(DEC12, fixture(fx)["tasks"])
    for r in rows:
        if r[0] != "task":
            continue
        _, y, title, meta, bang, overdue, mw = r[:7]  # R4 added line2
        end = L.TEXT_X + F.text_width(title, F.TASK)
        meta_x = L.X1 - F.text_width(meta, F.META) if meta else L.X1
        assert end <= meta_x - 8 or not meta, r
        if bang:
            assert end < L.X1 - mw - 14, r  # the "!" starts after the title


def test_busy_fixture_rows_unchanged(fixture):
    """The busy main screen shows as many rows as R1's did, and `+ 6 more`."""
    rows, shown = L.fit(DEC12, fixture("tasks_dec2026")["tasks"])
    assert shown == 9 and rows[-1][0] == "more" and rows[-1][2] == 6
    assert not any(r[2].endswith(F.ELLIPSIS) for r in rows if r[0] == "task")  # no title cut
    ops = screens.calendar_ops(DEC12, 720, fixture("tasks_dec2026")["tasks"], fixture("status_example"))
    assert any(op[0] == "text" and op[3] == "+ 6 more in TickTick" and op[4] == F.MORE for op in ops)
    # the overflow fixture: 60 tasks
    rows, shown = L.fit(DEC12, fixture("tasks_overflow")["tasks"])
    assert rows[-1][0] == "more" and rows[-1][2] == 60 - shown


def test_footer_sizes(fixture):
    st = fixture("status_example")
    ops = screens.calendar_ops(DEC12, 720, [], st, footer="changed")
    foot = [op for op in ops if op[0] == "text" and op[3].startswith("Changed")]
    assert foot and foot[0][4] == F.FOOT  # D-40's footer at 18 px
    ops = screens.calendar_ops(DEC12, 720, [], dict(st, battery_pct=None), footer="updated")
    foot = [op for op in ops if op[0] == "text" and op[3].startswith("Updated")]
    assert foot[0][4] == F.FOOT_LONG  # the long D-37 form only fits at 16
    assert F.text_width(foot[0][3], F.FOOT_LONG) <= todo.BATTERY_X - todo.FOOT_GAP - L.X0
    # B1 (D-56): next to the battery's number it drops "Updated" (and fits at 18)
    ops = screens.calendar_ops(DEC12, 720, [], st, footer="updated")
    (foot,) = [op for op in ops if op[0] == "text" and op[1:3] == (L.X0, todo.FOOT_Y - 2)]
    (pct,) = [op for op in ops if op[0] == "text" and op[3] == "80%"]
    assert foot[3:5] == ("12:00 PM %s Next 6:00 PM" % F.DOT, F.FOOT)
    assert L.X0 + F.text_width(foot[3], foot[4]) + todo.FOOT_GAP <= pct[1]


def test_setup_labels_fit_before_their_values():
    ops = S.wifi_setup_ops("Calendar-3F2", "48213907")
    for label in ("Network", "Password"):
        op = [o for o in ops if o[0] == "text" and o[3] == label][0]
        assert op[4] == F.LABEL and op[1] + F.text_width(label, F.LABEL) <= 220 - 8
    for o in ops:
        if o[0] == "text" and o[1] == 48 and o[2] > 560:
            assert o[4] == F.SMALL and 48 + F.text_width(o[3], F.SMALL) <= 912


def test_notice_fits_its_bar():
    ops = S.wifi_setup_ops("Calendar-3F2", "48213907", "Couldn't join Martin-Home on 3 wakes in a row")
    note = [o for o in ops if o[0] == "text" and o[-1] == "notice"][0]
    assert note[3] == "Couldn't join Martin-Home on 3 wakes in a row"  # not cut
    assert 60 + F.text_width(note[3], F.NOTE) <= 48 + 473


# ------------------------------------------------------------------ the weather box's space (X1)

def _months():
    for y in (2026, 2027, 2028, 2029, 2030, 2031):
        for m in range(1, 13):
            yield y, m


def test_six_row_months_exist_in_the_sweep():
    rows = {len(M.weeks(y, m)) for y, m in _months()}
    assert rows == {4, 5, 6}


@pytest.mark.parametrize("y,m", list(_months()))
def test_weather_space_is_free_in_every_month(y, m):
    """At least 64 px under the grid, in 4-, 5- and 6-row months; nothing drawn there."""
    today = (y, m, 15)
    tasks = [{"id": "t%d" % d, "title": "x", "due": "%04d-%02d-%02d" % (y, m, d), "time": None,
              "priority": 5 if d % 3 == 0 else 0, "list": "Inbox", "items": []} for d in range(1, 29) for _ in (0, 1)]
    ops = M.grid_ops(y, m, today, tasks)
    bottom = max(O.bbox(op)[1] + O.bbox(op)[3] for op in ops)
    wx, wy, ww, wh = M.WEATHER_BOX
    assert wh >= 64 and wy + wh <= M.GY1
    assert M.GY1 - bottom >= 64, (y, m, bottom)
    assert bottom <= wy, (y, m, bottom)
    for op in ops:
        assert not _overlap(O.bbox(op), M.WEATHER_BOX), op


def test_weather_box_is_clear_of_the_left_side(fixture):
    ops = screens.calendar_ops(DEC12, 720, fixture("tasks_overflow")["tasks"], fixture("status_offline"))
    for op in ops:
        if op[0] != "qr":
            assert not _overlap(O.bbox(op), M.WEATHER_BOX), op


def test_day_numbers_keep_their_size():
    assert F.DAY == (24, 0)
    assert M.cell_height(6) >= 2 * F.line_height(F.DAY) + 20  # number + squares row
