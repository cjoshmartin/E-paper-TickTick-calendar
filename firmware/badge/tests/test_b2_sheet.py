"""B2: the battery Sheet client (cal/sheet.py, D-57), against a local HTTP
server that answers like Apps Script (302 to script.googleusercontent.com),
like a deployment that isn't "Anyone" (302 to accounts.google.com), 404, 500,
200, too slowly, or not at all."""

import json
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from cal import config, log
from cal import sheet as S

URL = "https://script.google.com/macros/s/AKfycbz" + "x" * 50 + "/exec"
SECRET = "s3cret-" + "k" * 25
ROW = S.reading({"mv": 3912, "pct": 65, "usb": False}, 65, "timer", "badge-5", 1797300000, "2026-12-20 07:00",
                rssi=-61, temp=31)


class Handler(BaseHTTPRequestHandler):
    got = []

    def log_message(self, *a):
        pass

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(n)
        Handler.got.append({"path": self.path, "body": body, "ctype": self.headers.get("Content-Type"),
                            "version": self.request_version})
        p = self.path.split("/")[1]
        if p == "slow":
            time.sleep(1.5)
        if p in ("ok302", "slow"):
            self.send_response(302)
            self.send_header("Location", "https://script.googleusercontent.com/macros/echo?user_content_key=ONE-TIME")
        elif p == "login":
            self.send_response(302)
            self.send_header("Location", "https://accounts.google.com/ServiceLogin?continue=x")
        elif p == "elsewhere":
            self.send_response(302)
            self.send_header("Location", "https://example.com/")
        elif p == "ok200":
            self.send_response(200)
        elif p == "gone":
            self.send_response(404)
        else:
            self.send_response(500)
        self.send_header("Content-Length", "0")
        self.end_headers()


@pytest.fixture(scope="module")
def server():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    srv.daemon_threads = True
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    yield "http://127.0.0.1:%d" % srv.server_address[1]
    srv.shutdown()
    srv.server_close()


@pytest.fixture(autouse=True)
def quiet(monkeypatch, tmp_path):
    monkeypatch.setattr(log, "echo", False)
    monkeypatch.setattr(log, "path", str(tmp_path / "log.txt"))
    Handler.got.clear()


# ---------------------------------------------------------------- pure


def test_clean_url():
    assert S.clean_url(URL) == URL
    assert S.clean_url("  " + URL + "?x=1\n") == URL
    ws = "https://script.google.com/a/macros/example.com/s/AKfycbz" + "x" * 50 + "/exec"
    assert S.clean_url(ws) == ws
    for bad in (URL.replace("/exec", "/dev"), URL.replace("https", "http"), "https://example.com/macros/s/x/exec",
                URL.replace("AKfycbz", "AK<fy"), "https://script.google.com/macros/s/short/exec", None, 5,
                "https://docs.google.com/spreadsheets/d/abc/edit"):
        assert S.clean_url(bad) is None


def test_errors_and_connected():
    sh = {"url": URL, "secret": SECRET, "name": "desk", "saved_at": 1797000000}
    assert S.errors(sh) == [] and S.connected({"sheet": sh})
    assert not S.connected({}) and not S.connected({"sheet": dict(sh, url="https://example.com")})
    for bad in (dict(sh, secret="short"), dict(sh, secret="x" * 20 + "'"), dict(sh, name="a" * 17),
                dict(sh, name="no/slash"), dict(sh, saved_at="now"), "x"):
        assert S.errors(bad)
    errs = " ".join(S.errors(dict(sh, url="https://script.google.com/macros/s/SECRETID/exec", secret="QQQQ")))
    assert "SECRETID" not in errs and "QQQQ" not in errs  # never the values


def test_reading_and_body():
    assert ROW == {"t": 1797300000, "lt": "2026-12-20 07:00", "mv": 3912, "p": 65, "s": 65, "u": 0, "w": "timer",
                   "fw": "badge-5", "r": -61, "c": 31}
    assert S.reading(None, None, "timer", None, None, None)["mv"] is None
    assert S.reading({"mv": 4330, "pct": 100, "usb": True}, 100, "button", "b", 1, "x")["u"] == 1
    doc = json.loads(S.body([ROW], SECRET, "a1b2c3", "desk"))
    assert doc == {"v": 1, "k": SECRET, "id": "a1b2c3", "n": "desk", "rows": [ROW]}
    assert "n" not in json.loads(S.body([ROW], SECRET, "a1b2c3"))


def test_badge_id_is_the_last_three_bytes():
    assert S.badge_id(b"\x10\x20\x30\xa1\xb2\xc3") == "a1b2c3"


def test_classify():
    gu = "https://script.googleusercontent.com/macros/echo?user_content_key=k"
    assert S.classify(302, gu) == "ok" and S.classify(303, gu) == "ok" and S.classify(200) == "ok"
    assert S.classify(302, "https://accounts.google.com/ServiceLogin") == "denied"
    assert S.classify(403) == "denied" and S.classify(404) == "gone"
    assert S.classify(302, "https://example.com/") == "http" and S.classify(500) == "http"
    assert S.classify(302, "") == "http"


def test_push_caps_the_queue():
    q = []
    for i in range(S.QUEUE_MAX + 10):
        q = S.push(q, {"t": i})
    assert len(q) == S.QUEUE_MAX and q[0]["t"] == 10 and q[-1]["t"] == S.QUEUE_MAX + 9


# ---------------------------------------------------------------- the client against a local server


def test_302_to_googleusercontent_is_success_and_not_followed(server):
    r = S.send(server + "/ok302/macros/s/x/exec", SECRET, [ROW], "a1b2c3", "desk")
    assert r["did"] == "ok" and r["status"] == 302 and r["to"] == "script.googleusercontent.com"
    (g,) = Handler.got  # one request: the redirect wasn't followed
    assert g["path"] == "/ok302/macros/s/x/exec" and g["ctype"] == "application/json" and g["version"] == "HTTP/1.0"
    assert json.loads(g["body"]) == {"v": 1, "k": SECRET, "id": "a1b2c3", "n": "desk", "rows": [ROW]}


def test_200_is_success(server):
    assert S.send(server + "/ok200", SECRET, [ROW], "a1b2c3")["did"] == "ok"


def test_a_sign_in_redirect_is_denied(server):
    r = S.send(server + "/login", SECRET, [ROW], "a1b2c3")
    assert r["did"] == "denied" and r["to"] == "accounts.google.com"


@pytest.mark.parametrize("path,did,status", [("/gone", "gone", 404), ("/boom", "http", 500),
                                             ("/elsewhere", "http", 302)])
def test_errors(server, path, did, status):
    r = S.send(server + path, SECRET, [ROW], "a1b2c3")
    assert (r["did"], r["status"]) == (did, status)


def test_a_slow_reply_times_out_within_the_budget(server):
    t0 = time.monotonic()
    r = S.send(server + "/slow", SECRET, [ROW], "a1b2c3", budget_ms=400)
    took = time.monotonic() - t0
    assert r["did"] == "timeout" and took < 1.2 and r["ms"] < 1200


def test_nobody_listening_fails_quickly():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    r = S.send("http://127.0.0.1:%d/x" % port, SECRET, [ROW], "a1b2c3", budget_ms=2000)
    assert r["did"] == "failed" and r["ms"] < 2000 and SECRET not in r.get("err", "")


def test_not_http_fails():
    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen(1)
    port = srv.getsockname()[1]

    def answer():
        c, _ = srv.accept()
        c.recv(4096)
        c.sendall(b"hello there\r\n\r\n")
        c.close()

    threading.Thread(target=answer, daemon=True).start()
    r = S.send("http://127.0.0.1:%d/x" % port, SECRET, [ROW], "a1b2c3", budget_ms=2000)
    srv.close()
    assert r["did"] == "failed" and "not an HTTP reply" in r["err"]


# ---------------------------------------------------------------- the wake's step and the queue


@pytest.fixture
def fs(monkeypatch):
    files = {}

    def read_json(path):
        v = files.get(path)
        return None if v is None else json.loads(v)

    def write_json(path, doc):
        files[path] = json.dumps(doc)

    monkeypatch.setattr(config, "_read_json", read_json)
    monkeypatch.setattr(config, "_write_json", write_json)
    return files


SEC = {"v": 1, "wifi": [], "sheet": {"url": URL, "secret": SECRET, "name": "desk", "saved_at": None}}


def poster_for(*results):
    calls = []
    res = list(results)

    def poster(url, data, budget_ms, cas):
        calls.append({"url": url, "doc": json.loads(data), "budget_ms": budget_ms})
        r = res.pop(0)
        if isinstance(r, Exception):
            raise r
        return r

    poster.calls = calls
    return poster


def test_no_link_does_nothing(fs):
    p = poster_for()
    assert S.step(ROW, sec={"v": 1, "wifi": []}, poster=p)["did"] == "none"
    assert p.calls == [] and S.QUEUE_PATH not in fs
    assert S.enqueue(ROW, sec={"v": 1}) is False and S.QUEUE_PATH not in fs


def test_sent_empties_the_queue(fs):
    S.enqueue(dict(ROW, t=1), sec=SEC)
    S.enqueue(dict(ROW, t=2), sec=SEC)
    p = poster_for((302, "https://script.googleusercontent.com/macros/echo?k=1"))
    r = S.step(dict(ROW, t=3), sec=SEC, poster=p)
    assert r["did"] == "ok" and r["n"] == 3
    (c,) = p.calls
    assert [row["t"] for row in c["doc"]["rows"]] == [1, 2, 3] and c["doc"]["n"] == "desk"
    assert c["budget_ms"] == S.BUDGET_MS and c["url"] == URL
    assert json.loads(fs[S.QUEUE_PATH])["rows"] == []


def test_a_failure_keeps_everything_queued_and_the_next_wake_sends_it(fs):
    p = poster_for(OSError(116, "ETIMEDOUT"), (404, ""), (302, "https://script.googleusercontent.com/x"))
    assert S.step(dict(ROW, t=1), sec=SEC, poster=p)["did"] == "timeout"
    assert S.step(dict(ROW, t=2), sec=SEC, poster=p)["did"] == "gone"
    assert [r["t"] for r in json.loads(fs[S.QUEUE_PATH])["rows"]] == [1, 2]
    assert S.step(dict(ROW, t=3), sec=SEC, poster=p)["did"] == "ok"
    assert [r["t"] for r in p.calls[-1]["doc"]["rows"]] == [1, 2, 3]
    assert json.loads(fs[S.QUEUE_PATH])["rows"] == []


def test_the_queue_is_capped_while_offline(fs):
    for i in range(S.QUEUE_MAX + 5):
        S.enqueue(dict(ROW, t=i), sec=SEC)
    rows = json.loads(fs[S.QUEUE_PATH])["rows"]
    assert len(rows) == S.QUEUE_MAX and rows[0]["t"] == 5


def test_step_never_raises_and_masks_the_secrets(fs, tmp_path):
    def boom(url, data, budget_ms, cas):
        raise RuntimeError("failed for " + url + " with " + SECRET)

    r = S.step(ROW, sec=SEC, poster=boom)
    assert r["did"] == "failed"
    log.flush()
    text = (tmp_path / "log.txt").read_text()
    assert "sheet: not sent" in text and URL not in text and SECRET not in text and "AKfycbz" not in text
    fs[S.QUEUE_PATH] = "not json"  # a broken queue file
    assert S.step(ROW, sec=SEC, poster=poster_for((302, "https://script.googleusercontent.com/x")))["did"] in (
        "ok", "error")


def test_no_tuple_startswith_or_fstrings():
    src = open(S.__file__).read()
    assert ".startswith((" not in src and 'f"' not in src


def test_the_micropython_tls_socket_path():
    """MicroPython's TLS socket has write/readline but no sendall/recv (and its
    read(n) waits for all n bytes), so the headers are read line by line."""

    class MPSocket:
        def __init__(self, reply):
            self.lines = reply.split(b"\n")
            self.lines = [ln + b"\n" for ln in self.lines[:-1]] + [self.lines[-1]]
            self.sent = b""

        def write(self, b):
            n = min(len(b), 100)  # partial writes
            self.sent += bytes(b[:n])
            return n

        def readline(self):
            return self.lines.pop(0) if self.lines else b""

    class Raw:
        def settimeout(self, t):
            assert t > 0

    c = MPSocket(b"HTTP/1.1 302 Found\r\nLocation: https://script.googleusercontent.com/x\r\n\r\nbody never read")
    S._send(c, b"x" * 250)
    assert c.sent == b"x" * 250
    head = S._head(c, Raw(), S._ticks() + 1000)
    assert head == [b"HTTP/1.1 302 Found", b"Location: https://script.googleusercontent.com/x"]
    assert c.lines == [b"body never read"]
