"""B2: tools/sheet_link.py (the Mac side of the battery Sheet link), the Apps
Script (tools/sheet/battery_log.gs) and readlog's battery history and cycles."""

import json
import os
import re
import socket
import stat
import sys
import threading
import time
import types
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

TOOLS = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))),
                     "tools")
sys.path.insert(0, TOOLS)

import readlog  # noqa: E402
import sheet_link as L  # noqa: E402

from cal import battlog as B  # noqa: E402
from cal.power import pct_from_mv  # noqa: E402

URL = "https://script.google.com/macros/s/AKfycbz" + "x" * 50 + "/exec"
GS = os.path.join(TOOLS, "sheet", "battery_log.gs")


@pytest.fixture
def envfile(tmp_path, monkeypatch):
    p = tmp_path / "sheet.env"
    monkeypatch.setenv("SHEET_ENV", str(p))
    return p


# ---------------------------------------------------------------- sheet_link.py


def test_clean_url_explains_the_usual_mistakes():
    assert L.clean_url(URL) == (URL, None)
    assert "test URL" in L.clean_url(URL.replace("/exec", "/dev"))[1]
    assert "Sheet's own link" in L.clean_url("https://docs.google.com/spreadsheets/d/abc/edit")[1]
    assert "editor" in L.clean_url("https://script.google.com/home/projects/abc/edit")[1]
    assert L.clean_url("")[0] is None and L.clean_url("hello")[0] is None
    assert URL not in (L.clean_url(URL + "x y")[1] or "")


def test_env_file_is_private_and_the_secret_is_kept(envfile):
    s1 = L.ensure_secret()
    assert stat.S_IMODE(os.stat(envfile).st_mode) == 0o600 and len(s1) >= 30
    assert L.ensure_secret() == s1  # paste again: the same script
    L.save_env({"SHEET_URL": URL, "SHEET_SECRET": s1})
    os.chmod(envfile, 0o644)
    assert L.load_env()["SHEET_URL"] == URL
    assert stat.S_IMODE(os.stat(envfile).st_mode) == 0o600
    s2 = L.ensure_secret(new=True)
    assert s2 != s1 and "SHEET_URL" not in L.load_env()  # a new secret needs a new deployment


def test_status_masks(envfile, capsys):
    L.save_env({"SHEET_URL": URL, "SHEET_SECRET": "k" * 32, "SHEET_SAVED_AT": "2026-12-20T00:00:00+00:00"})
    L.cmd_status(None)
    out = capsys.readouterr().out
    assert "saved (32 chars)" in out and "AKfycbz" not in out and "k" * 32 not in out


def test_the_script_in_git_has_only_the_placeholder_and_gets_the_secret():
    src = open(GS).read()
    assert src.count(L.PLACEHOLDER) == 1 and "const SECRET = '%s'" % L.PLACEHOLDER in src
    out = L.filled_script("abc_DEF-123" * 3)
    assert L.PLACEHOLDER not in out and "const SECRET = '%s'" % ("abc_DEF-123" * 3) in out


def test_the_script_matches_the_badge():
    src = open(GS).read()
    header = re.search(r"const HEADER = \[(.*?)\];", src, re.S).group(1)
    assert len(re.findall(r"'[^']*'", header)) == 13
    for k in ("r.lt", "r.mv", "r.p", "r.s", "r.u", "r.w", "r.fw", "r.r", "r.c", "req.n", "req.id", "req.k", "req.ping"):
        assert k in src
    from cal import sheet

    row = sheet.reading({"mv": 1, "pct": 2, "usb": False}, 3, "timer", "x", 4, "y", 5, 6)
    assert sorted(row) == sorted(["t", "lt", "mv", "p", "s", "u", "w", "fw", "r", "c"])
    assert "function doPost(e)" in src and "LockService" in src and "seen[key]" in src
    assert "'" + L.TEST_ID + "'" in src  # test rows get no chart tab


def test_merge_secrets_keeps_the_rest(envfile):
    L.save_env({"SHEET_URL": URL, "SHEET_SECRET": "k" * 32, "SHEET_SAVED_AT": "2026-12-20T00:00:00+00:00"})
    sh = L.sheet_object(L.load_env(), "desk")
    assert sh == {"url": URL, "secret": "k" * 32, "saved_at": 1797724800, "name": "desk"}
    raw = json.dumps({"v": 1, "wifi": [{"ssid": "Home", "psk": "pw123456"}], "ap_password": "12345678",
                      "gcal": {"urls": [], "saved_at": None}}).encode()
    out = json.loads(L.merge_secrets(raw, sh))
    assert out["sheet"] == sh and out["wifi"][0]["ssid"] == "Home" and "gcal" in out
    assert "sheet" not in json.loads(L.merge_secrets(json.dumps(out).encode(), None))
    assert "name" not in L.sheet_object(L.load_env())
    with pytest.raises(SystemExit):
        L.sheet_object(L.load_env(), "no/slashes")
    with pytest.raises(SystemExit):
        L.sheet_object({})


def test_the_badge_masks_the_link_but_not_the_name():
    from cal import config

    vals = config.secret_values({"v": 1, "wifi": [], "sheet": {"url": URL, "secret": "k" * 32, "name": "desk"}})
    assert URL in vals and "k" * 32 in vals and "desk" not in vals


class Script(BaseHTTPRequestHandler):
    """Apps Script's dance: a POST runs doPost and answers 302 to a one-time
    GET URL that returns the JSON."""
    reply = {"ok": True, "ping": True}

    def log_message(self, *a):
        pass

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        Script.got = json.loads(self.rfile.read(n))
        if self.path.startswith("/gone"):
            self.send_response(404)
            self.end_headers()
            return
        self.send_response(302)
        self.send_header("Location", "/echo" + ("html" if self.path.startswith("/html") else ""))
        self.end_headers()

    def do_GET(self):
        body = b"<html>sign in</html>" if self.path == "/echohtml" else json.dumps(Script.reply).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


@pytest.fixture(scope="module")
def script_server():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), Script)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield "http://127.0.0.1:%d" % srv.server_address[1]
    srv.shutdown()
    srv.server_close()


def test_ping_follows_the_redirect_and_reads_the_answer(script_server):
    Script.reply = {"ok": True, "ping": True}
    assert L.ping(script_server + "/exec", "k" * 32)[0] == "ok"
    assert Script.got == {"v": 1, "k": "k" * 32, "ping": 1}
    Script.reply = {"ok": False, "error": "bad secret"}
    kind, msg = L.ping(script_server + "/exec", "k" * 32)
    assert kind == "bad" and "doesn't match" in msg
    Script.reply = {"ok": False, "error": "SECRET not set in the script"}
    assert "placeholder" in L.ping(script_server + "/exec", "k" * 32)[1]
    assert "not JSON" in L.ping(script_server + "/html", "k" * 32)[1]
    assert "404" in L.ping(script_server + "/gone", "k" * 32)[1]


def _free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def test_the_paste_page(envfile, tmp_path):
    port = _free_port()
    seen = []

    def checker(u, secret):
        seen.append((u, secret))
        return ("bad", "The script's secret doesn't match.") if len(seen) == 1 else ("ok", "The secret matches.")

    args = types.SimpleNamespace(port=port, minutes=1, url_file=str(tmp_path / "url"), key="k3y", new_secret=False,
                                 checker=checker)
    t = threading.Thread(target=L.cmd_paste, args=(args,), daemon=True)
    t.start()
    for _ in range(50):
        if (tmp_path / "url").exists():
            break
        time.sleep(0.05)
    base = "http://127.0.0.1:%d" % port
    page = urllib.request.urlopen(base + "/s/k3y").read().decode()
    secret = L.load_env()["SHEET_SECRET"]
    assert "const SECRET = &#x27;%s&#x27;" % secret in page and "Copy the script" in page
    with pytest.raises(urllib.error.HTTPError) as e:
        urllib.request.urlopen(base + "/s/wrong")
    assert e.value.code == 404

    def post(url):
        data = urllib.parse.urlencode({"url": url}).encode()
        try:
            r = urllib.request.urlopen(urllib.request.Request(base + "/s/k3y", data=data))
            return r.status, r.read().decode()
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode()

    code, body = post(URL.replace("/exec", "/dev"))
    assert code == 400 and "test URL" in body and seen == []
    code, body = post(URL)  # the checker says the secret doesn't match: not saved
    assert code == 400 and "doesn't match" in body and "SHEET_URL" not in L.load_env()
    code, body = post(URL)
    assert code == 200 and "Saved" in body
    t.join(5)
    env = L.load_env()
    assert env["SHEET_URL"] == URL and env["SHEET_SECRET"] == secret and env["SHEET_SAVED_AT"]
    assert seen[-1] == (URL, secret)


def test_test_row_is_marked():
    r = L.test_row(1797724800)
    assert r["w"] == "test" and r["t"] == 1797724800 and len(r["lt"]) == 16


# ---------------------------------------------------------------- readlog: v5 lines, the history, the cycles


def test_readlog_reads_v4_and_v5():
    v4 = "4," + ",".join([""] * 15) + ",,,same,800,badge-3,ok,2100"
    v5 = v4.replace("4,", "5,", 1) + ",65,ok,2300"
    a, b = readlog.parse_wakes("\n".join([v4, v5]))
    assert a["sheet"] == "" and a["shown"] is None
    assert b["sheet"] == "ok" and b["sh_ms"] == 2300 and b["shown"] == 65 and b["events"] == "ok"


def day(date, mvs=(), usb_at=None, shown=None, carry=None):
    d = B.new_day(date, carry)
    for i, mv in enumerate(mvs):
        if usb_at == i:
            B.update(d, {"mv": 4330, "pct": 100, "usb": True})
        B.update(d, {"mv": mv, "pct": pct_from_mv(mv), "usb": False}, shown)
    if usb_at is not None and usb_at >= len(mvs):
        B.update(d, {"mv": 4330, "pct": 100, "usb": True})
    return d


def history(days):
    """Day states -> battery.csv text (all but the last) + the day file's JSON (the last)."""
    csv = B.HEADER + "\n" + "".join(B.line(d) + "\n" for d in days[:-1])
    return csv, json.dumps(days[-1])


def test_cycles_from_usb_charges():
    import datetime as dt

    days, prev = [], None
    start = dt.date(2027, 1, 1)
    # 20 days from a full charge to ~20 %, plugged in on day 20, then 5 more days
    for i in range(25):
        date = (start + dt.timedelta(days=i)).isoformat()
        if i < 20:
            mvs = (4190 - i * 23, 4185 - i * 23)
            d = day(date, mvs, carry=prev)
        elif i == 20:
            d = day(date, (3720,), usb_at=1, carry=prev)  # a reading, then USB for the rest of the day
        else:
            d = day(date, (4190 - (i - 21) * 20,), carry=prev)
        days.append(d)
        prev = d
    parsed = readlog.parse_history(*history(days))
    assert len(parsed) == 25 and parsed[-1]["date"] == "2027-01-25"
    c1, c2 = readlog.battery_cycles(parsed)
    assert c1["start"] == "log" and c1["end"] == "charge"
    assert (c1["start_date"], c1["start_mv"]) == ("2027-01-01", 4190)
    assert (c1["end_date"], c1["end_mv"]) == ("2027-01-21", 3720)  # the reading before USB on the 21st
    assert c1["days"] == 20 and c1["pct_per_day"] == pytest.approx((pct_from_mv(4190) - pct_from_mv(3720)) / 20)
    assert c1["full_days"] == pytest.approx(90 / c1["pct_per_day"])
    assert c2["start"] == "charge" and c2["end"] == "now" and c2["start_date"] == "2027-01-22"
    assert c2["start_mv"] == 4190 and c2["end_date"] == "2027-01-25"


def test_a_charge_while_asleep_and_a_reading_after_usb_the_same_day():
    d1 = day("2027-02-01", (3750, 3740))
    d2 = day("2027-02-02", (3730, 4180, 4170), carry=d1)  # charged between two wakes: "up"
    d3 = day("2027-02-03", (4160,), carry=d2)
    d4 = day("2027-02-05", (4100,), carry=d3)
    d5 = day("2027-02-06", (3980,), usb_at=0, carry=d4)  # USB at the first wake, then unplugged
    cs = readlog.battery_cycles(readlog.parse_history(*history([d1, d2, d3, d4, d5])))
    assert [(c["start_date"], c["start_mv"], c["end_date"], c["end_mv"]) for c in cs] == [
        ("2027-02-01", 3750, "2027-02-02", 3730),
        ("2027-02-02", 4180, "2027-02-05", 4100),
        ("2027-02-06", 3980, "2027-02-06", 3980)]
    assert cs[1]["charge"] == "up" and cs[2]["charge"] == "usb" and cs[1]["days"] == 3
    assert "pct_per_day" not in cs[0]  # too short for a rate


def test_history_report_prints_cycles(capsys):
    d1 = day("2027-03-01", (4190,))
    d2 = day("2027-03-11", (3900,), carry=d1)
    cycles = readlog.history_report(readlog.parse_history(*history([d1, d2])))
    out = capsys.readouterr().out
    assert "battery history: 2 days, 2027-03-01 to 2027-03-11" in out
    assert len(cycles) == 1 and "started before the log, ongoing" in out and "days" in out
    readlog.history_report([])
    assert "none yet" in capsys.readouterr().out


def test_parse_history_tolerates_junk_and_missing_files():
    assert readlog.parse_history("") == [] and readlog.parse_history(None, None) == []
    assert readlog.parse_history("junk\n" + B.HEADER, "not json") == []


def test_readlog_main_reads_the_saved_history(tmp_path, capsys):
    d1 = day("2027-03-01", (4190,))
    d2 = day("2027-03-11", (3900,), carry=d1)
    csv, today = history([d1, d2])
    (tmp_path / "battery.csv").write_text(csv)
    (tmp_path / "battery_day.json").write_text(today)
    (tmp_path / "wakes.txt").write_text("")
    readlog.main(["--dir", str(tmp_path)])
    assert "battery history: 2 days" in capsys.readouterr().out
