"""X1: the weather box (cal/screens/wbox.py) in R3's reserved space, and the
weather step in main.py's wake cycle (with I1's faked board)."""

import json
import os

import pytest

from cal import contracts as C
from cal import screens
from cal import weather as W
from cal.screens import month as M
from cal.screens import ops as O
from cal.screens import wbox
from test_i1_main import T0, env  # noqa: F401  (I1's wake-cycle harness, used as a fixture)

WX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "weather")
X0, Y0, BW, BH = M.WEATHER_BOX


def box(**kw):
    b = {"city": "Perth", "now": "86°", "at": "12:00 PM", "high": "93°", "low": "79°", "icon": "sun",
         "unit": "F", "note": None}
    b.update(kw)
    return b


CASES = [
    box(),
    box(city="Chicago", now="-12°", high="102°", low="-5°", icon="snow"),
    box(now="-100°", high="-100°", low="-100°"),
    box(now=None, at=None, high=None, low=None, icon=None),
    box(at="Fri 12:00 PM", high=None, low=None, icon=None),
    box(city="Llanfairpwllgwyngyllgogerychwyrndrobwllllantysiliogogogoch", icon="storm"),
    box(city="Xyzzyqqville" * 5, note="not_found"),
    box(city="Bogotá", icon="fog"),
] + [box(icon=k) for k in ("sun", "cloud", "rain", "fog", "snow", "storm")]


@pytest.mark.parametrize("b", CASES)
def test_box_stays_in_the_reserved_space_black_only(b):
    out = wbox.ops(b)
    assert out
    for op in out:
        x, y, w, h = O.bbox(op)
        assert X0 <= x and x + w <= X0 + BW + 1, op
        assert Y0 <= y and y + h <= Y0 + BH, op
        assert O.color_of(op) == O.BLACK, op


@pytest.mark.parametrize("b", CASES)
def test_box_texts_dont_overlap(b):
    texts = [O.bbox(op) for op in wbox.ops(b) if op[0] == "text"]
    for i, a in enumerate(texts):
        for c in texts[i + 1:]:
            overlap_x = a[0] < c[0] + c[2] and c[0] < a[0] + a[2]
            overlap_y = a[1] < c[1] + c[3] and c[1] < a[1] + a[3]
            assert not (overlap_x and overlap_y), (a, c)


def test_none_draws_nothing_and_keeps_the_pre_x1_hash(fixture):
    st = fixture("status_example")
    dec = fixture("tasks_dec2026")["tasks"]
    a = screens.calendar_ops((2026, 12, 12), 720, dec, st, "updated")
    assert a == screens.calendar_ops((2026, 12, 12), 720, dec, st, "updated", weather=None)
    assert wbox.ops(None) == []


def test_a_new_temperature_changes_the_hash(fixture):
    st = fixture("status_example")
    dec = fixture("tasks_dec2026")["tasks"]
    h = lambda b: O.render_hash(screens.calendar_ops((2026, 12, 12), 720, dec, st, "updated", weather=b))
    assert h(box()) != h(box(now="87°")) != h(None)
    assert h(box()) == h(box())


def test_box_clear_of_the_grid_in_every_month():
    """5- and 6-row months 2026..2031 (R3 checks the space; this checks the box in it)."""
    deepest = max(O.bbox(op)[1] + O.bbox(op)[3] for y in range(2026, 2032) for m in range(1, 13)
                  for op in M.grid_ops(y, m, (y, m, 1), [], 0))
    assert deepest <= M.GRID_BOTTOM < Y0
    top = min(O.bbox(op)[1] for b in CASES for op in wbox.ops(b))
    assert top >= Y0 > deepest


def test_city_with_accents_is_cleaned():
    texts = [op[3] for op in wbox.ops(box(city="Bogotá")) if op[0] == "text"]
    assert "Bogota" in texts


# ---------------------------------------------------------------- the wake (main.py)


def fake_net(monkeypatch, fail=()):
    calls = []

    def get(host, path, *a, **k):
        calls.append(host)
        if host in fail:
            raise W.WeatherError(host + " blocked")
        name = {W.IPWHO_HOST: "ip_ipwho.json", W.GEOCODE_HOST: "geocode_qualified.json",
                W.FORECAST_HOST: "forecast_perth_c.json" if "celsius" in path else "forecast_perth_f.json"}[host]
        with open(os.path.join(WX, name), "rb") as f:
            return 200, f.read()

    monkeypatch.setattr(W, "https_get", get)
    return calls


def weather_ops(e):
    return [op for op in e.drawn[-1]["ops"] if O.bbox(op)[1] >= Y0 and O.bbox(op)[0] >= X0]


def test_first_wake_guesses_the_city_and_draws_the_box(env, monkeypatch):
    calls = fake_net(monkeypatch)
    env.wake("timer")
    assert calls == [W.IPWHO_HOST, W.FORECAST_HOST]
    cfg = json.loads(env.fs[C.CONFIG_PATH])
    assert (cfg["city"], cfg["city_source"], cfg["temp_unit"]) == ("Perth", "ip", "F")
    assert json.loads(env.fs[C.WEATHER_PATH])["now"] == 86
    texts = [op[3] for op in weather_ops(env) if op[0] == "text"]
    assert "Perth" in texts and "86°" in texts and "H 93°" in texts
    line = env.wakes()[-1].split(",")
    assert line[0] == "5" and line[env.main.WAKES_FIELDS.index("weather")] == "located+ok"  # v5: B2


def test_weather_failure_doesnt_fail_the_wake(env, monkeypatch):
    fake_net(monkeypatch)
    env.wake("button")
    n = len(env.drawn)
    calls = fake_net(monkeypatch, fail=(W.FORECAST_HOST,))
    env.now["t"] += 3600
    env.wake("button")
    assert calls == [W.FORECAST_HOST]
    assert env.power.flashes[-1] is True  # still green: the tasks were fetched
    assert env.wakes()[-1].split(",")[9] == "ok" and env.wakes()[-1].split(",")[16] == "stale"
    # the last data stays; nothing changed on the screen, so no refresh
    assert len(env.drawn) == n and [u[2] for u in env.last] in ([], ["none"])
    assert json.loads(env.fs[C.WEATHER_PATH])["fetched_at"] == T0


def test_temperature_change_redraws(env, monkeypatch):
    fake_net(monkeypatch)
    env.wake("timer")
    doc = json.loads(env.fs[C.WEATHER_PATH])
    env.now["t"] += 3600

    def warmer(host, path, *a, **k):
        d = json.load(open(os.path.join(WX, "forecast_perth_f.json")))
        d["current"]["temperature_2m"] = 88.0
        return 200, json.dumps(d).encode()

    monkeypatch.setattr(W, "https_get", warmer)
    (u,) = env.wake("timer")
    assert u[2] == "full" and json.loads(env.fs[C.WEATHER_PATH])["now"] == 88 != doc["now"]


def test_typed_city_and_celsius_from_setup(env, monkeypatch):
    cfg = json.loads(env.fs[C.CONFIG_PATH])
    cfg.update(city="Paris, Texas", city_source="typed", temp_unit="C")
    env.fs[C.CONFIG_PATH] = json.dumps(cfg)
    calls = fake_net(monkeypatch)
    env.wake("timer")
    assert calls == [W.GEOCODE_HOST, W.FORECAST_HOST]  # no IP lookup
    cfg = json.loads(env.fs[C.CONFIG_PATH])
    assert (cfg["city"], cfg["lat"], cfg["lon"], cfg["temp_unit"]) == ("Paris", 33.6609, -95.5555, "C")
    assert json.loads(env.fs[C.WEATHER_PATH])["unit"] == "C"


def test_no_internet_for_the_weather_hides_the_box(env, monkeypatch):
    fake_net(monkeypatch, fail=(W.IPWHO_HOST, W.IPINFO_HOST, W.FORECAST_HOST))
    (u,) = env.wake("timer")
    assert u[2] == "full" and weather_ops(env) == []
    assert env.wakes()[-1].split(",")[16] == "locate_failed"
