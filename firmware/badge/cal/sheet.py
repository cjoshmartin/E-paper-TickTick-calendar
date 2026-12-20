"""Battery readings to a Google Sheet (B2, D-57), through Josh's Apps Script
web app (tools/sheet/battery_log.gs: "Execute as: me", "Who has access:
Anyone"). Every wake with Wi-Fi POSTs its reading, plus any queued ones.

    sheet.step(row)      after the events step (Wi-Fi up, clock set); never raises
    sheet.enqueue(row)   a wake without Wi-Fi: keep the reading for the next send
    sheet.reading(...)   this wake's row (pure)

The link: secrets.json "sheet" = {"url": "https://script.google.com/macros/s/<id>/exec",
"secret": "<shared secret the script checks>", "name": "<badge name>"|absent,
"saved_at": epoch|null}, put there by tools/sheet_link.py install over USB. The
URL and the secret are credentials (anyone with both can add rows): masked in
the log like every secrets.json string (the name isn't secret: config.py skips
"name").

Apps Script answers a POST with a 302 to script.googleusercontent.com, and
doPost has already run by then, so 302 (or 200) to there is success and the
redirect is never followed. A 302 to accounts.google.com means the deployment
isn't "Anyone" (denied). Rows the script already has (same badge id and epoch,
e.g. a reply that timed out after the script ran) are skipped by the script.

Time-bounded: BUDGET_MS for the whole request (connect, TLS, send, the reply's
headers; DNS can't be bounded). A failure keeps the rows queued (at most
QUEUE_MAX, the newest) and never fails or reddens the wake.
"""

import json
import time

from cal import log

HOST = "script.google.com"
PORT = 443
QUEUE_PATH = "/data/sheet_queue.json"
QUEUE_MAX = 48  # rows kept while sends fail (~2 days of hourly charge-me wakes, 12 of 4 a day)
BUDGET_MS = 6000  # the whole POST; a typical one is ~2-3 s (TLS ~1 s + the script ~1-2 s)
USER_AGENT = "badge-calendar/1"
NAME_MAX = 16
OK_HOSTS = ("script.googleusercontent.com",)
LOGIN_HOSTS = ("accounts.google.com",)

_SAFE = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-"


def _ticks():
    try:
        return time.ticks_ms()
    except AttributeError:
        return int(time.monotonic() * 1000)


# ---------------------------------------------------------------- the link (secrets.json "sheet")


def clean_url(s):
    """The web app's /exec URL, or None. Personal accounts:
    https://script.google.com/macros/s/<id>/exec; Workspace:
    https://script.google.com/a/macros/<domain>/s/<id>/exec."""
    if not isinstance(s, str):
        return None
    s = s.strip().strip("\"'<>").strip()
    if "?" in s:
        s = s.split("?", 1)[0]
    pre = "https://" + HOST + "/"
    if not s.startswith(pre) or len(s) > 300:
        return None
    parts = s[len(pre):].split("/")
    if parts[:1] == ["a"] and len(parts) == 6 and parts[1] == "macros" and parts[3] == "s":
        sid, end = parts[4], parts[5]
    elif len(parts) == 4 and parts[0] == "macros" and parts[1] == "s":
        sid, end = parts[2], parts[3]
    else:
        return None
    if end != "exec" or len(sid) < 20 or any(c not in _SAFE for c in sid):
        return None
    return s


def clean_name(s):
    """A badge name for the Sheet ('desk', 'Badge 2'): letters, digits, space,
    - and _, at most NAME_MAX; else None."""
    if not isinstance(s, str):
        return None
    s = s.strip()
    if not s or len(s) > NAME_MAX or any(c not in _SAFE + " " for c in s):
        return None
    return s


def errors(sh):
    """What's wrong with secrets.json's "sheet" object ([] = fine). Never
    shows the values."""
    if not isinstance(sh, dict):
        return ["sheet must be an object"]
    errs = []
    if clean_url(sh.get("url")) != sh.get("url"):
        errs.append("sheet.url must be the web app's https://script.google.com/.../exec link")
    sec = sh.get("secret")
    if not isinstance(sec, str) or not 16 <= len(sec) <= 128 or any(c not in _SAFE for c in sec):
        errs.append("sheet.secret must be 16..128 letters, digits, - or _")
    if "name" in sh and sh["name"] is not None and clean_name(sh["name"]) != sh["name"]:
        errs.append("sheet.name must be 1..%d letters, digits, spaces, - or _" % NAME_MAX)
    sa = sh.get("saved_at")
    if sa is not None and (not isinstance(sa, int) or isinstance(sa, bool)):
        errs.append("sheet.saved_at must be an int (UTC epoch) or null")
    return errs


def link_info(sec=None):
    if sec is None:
        from cal import config

        sec = config.load_secrets()
    sh = sec.get("sheet")
    return sh if isinstance(sh, dict) and not errors(sh) else None


def connected(sec=None):
    return link_info(sec) is not None


# ---------------------------------------------------------------- the reading (pure)


def badge_id(uid=None):
    """A short id that tells Josh's badges apart: the last 3 bytes of the chip's
    id (its MAC) in hex. Not secret; not committed anywhere."""
    if uid is None:
        try:
            import machine

            uid = machine.unique_id()
        except Exception:
            return "000000"
    return "".join("%02x" % b for b in bytes(uid)[-3:])


def reading(bat, shown, wake, fw, t, local, rssi=None, temp=None):
    """One row: t (UTC epoch or None if the clock isn't set), local
    ("YYYY-MM-DD HH:MM"), the battery, the wake and what's cheap to add."""
    bat = bat or {}
    return {"t": t, "lt": local, "mv": bat.get("mv"), "p": bat.get("pct"), "s": shown,
            "u": 1 if bat.get("usb") else 0, "w": wake, "fw": fw, "r": rssi, "c": temp}


def body(rows, secret, bid, name=None):
    doc = {"v": 1, "k": secret, "id": bid, "rows": rows}
    if name:
        doc["n"] = name
    return json.dumps(doc).encode()


def push(queue, row, cap=QUEUE_MAX):
    """queue + row, keeping the newest `cap` (pure)."""
    q = list(queue or []) + [row]
    return q[-cap:]


def classify(status, location=""):
    """The reply -> "ok" | "denied" | "gone" | "http". Only the redirect's host
    matters (its path is a one-time key: never logged)."""
    loc_host = _host_of(location or "")
    if status in (301, 302, 303, 307, 308):
        if loc_host in OK_HOSTS:
            return "ok"
        if loc_host in LOGIN_HOSTS:
            return "denied"
        return "http"
    if status == 200:
        return "ok"
    if status in (401, 403):
        return "denied"
    if status in (404, 410):
        return "gone"
    return "http"


def _host_of(url):
    if "://" not in url:
        return ""
    rest = url.split("://", 1)[1]
    for sep in "/?#":
        rest = rest.split(sep, 1)[0]
    return rest.split(":", 1)[0].lower()


def _split(url):
    """'https://h[:p]/path' -> (tls, host, port, path)."""
    tls = url.startswith("https://")
    rest = url.split("://", 1)[1]
    k = rest.find("/")
    hostport, path = (rest, "/") if k < 0 else (rest[:k], rest[k:])
    if ":" in hostport:
        host, port = hostport.split(":", 1)
        port = int(port)
    else:
        host, port = hostport, (443 if tls else 80)
    return tls, host, port, path


# ---------------------------------------------------------------- HTTP(S), time-bounded


class Timeout(Exception):
    pass


def _is_timeout(e):
    if isinstance(e, Timeout):
        return True
    n = getattr(e, "errno", None)
    if n is None and getattr(e, "args", None):
        n = e.args[0]
    return n in (110, 116, 11) or "timed out" in repr(e).lower() or "timeout" in type(e).__name__.lower()


def _left(deadline):
    ms = deadline - _ticks()
    if ms <= 0:
        raise Timeout("budget used up")
    return ms / 1000


def _connect(tls, host, port, deadline, cas):
    import socket

    ai = socket.getaddrinfo(host, port, 0, socket.SOCK_STREAM)[0]
    if not tls:
        s = socket.socket(ai[0], ai[1], ai[2])
        s.settimeout(_left(deadline))
        s.connect(ai[-1])
        return s, s
    import ssl

    err = None
    for ca in cas:
        s = socket.socket(ai[0], ai[1], ai[2])
        try:
            s.settimeout(_left(deadline))
            s.connect(ai[-1])
            ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
            ctx.verify_mode = ssl.CERT_REQUIRED
            ctx.load_verify_locations(cadata=ca)
            return ctx.wrap_socket(s, server_hostname=host), s
        except Exception as e:
            s.close()
            s_err = repr(e).lower()
            if not ("certificate" in s_err or "verify" in s_err or "x509" in s_err):
                raise
            err = e
    raise OSError("TLS: Google's certificate didn't verify (%s)" % (repr(err)[:40],))


def _timeout(conn, raw, deadline):
    """The time left, on the TLS socket if it takes one (CPython), else on the
    plain socket under it (MicroPython's TLS reads through it)."""
    t = _left(deadline)
    if hasattr(conn, "settimeout"):
        conn.settimeout(t)
    else:
        raw.settimeout(t)


def _send(conn, data):
    if hasattr(conn, "sendall"):
        conn.sendall(data)
    else:
        mv = memoryview(data)
        while len(mv):
            n = conn.write(mv)
            if n is None:
                n = 0
            mv = mv[n:]


def _head(conn, raw, deadline):
    """The reply's status line and headers, as a list of lines. recv() where
    there is one (it returns what has arrived); else readline() (MicroPython's
    TLS socket, whose read(n) would wait for all n bytes)."""
    if hasattr(conn, "recv"):
        buf = b""
        while b"\r\n\r\n" not in buf and len(buf) < 8192:
            _timeout(conn, raw, deadline)
            chunk = conn.recv(512)
            if not chunk:
                break
            buf += chunk
        return buf.split(b"\r\n\r\n", 1)[0].split(b"\r\n")
    lines = []
    while len(lines) < 64:
        _timeout(conn, raw, deadline)
        ln = conn.readline()
        if not ln or ln in (b"\r\n", b"\n"):
            break
        lines.append(ln.rstrip(b"\r\n"))
    return lines


def post(url, data, budget_ms=BUDGET_MS, cas=None):
    """POST `data` (JSON bytes); read only the status line and headers.
    -> (status, location). Raises Timeout (or an OSError) past the budget."""
    deadline = _ticks() + budget_ms
    tls, host, port, path = _split(url)
    if tls and cas is None:
        from cal import events

        cas = events._load_cas()  # GTS Root R4 and R1: script.google.com is *.google.com
    conn, raw = _connect(tls, host, port, deadline, cas)
    try:
        head = ("POST %s HTTP/1.0\r\nHost: %s\r\nUser-Agent: %s\r\nContent-Type: application/json\r\n"
                "Content-Length: %d\r\nConnection: close\r\n\r\n" % (path, host, USER_AGENT, len(data)))
        _timeout(conn, raw, deadline)
        _send(conn, head.encode() + data)
        head = _head(conn, raw, deadline)
        first = head[0].split(b" ", 2) if head else []
        if len(first) < 2 or not first[0].startswith(b"HTTP/"):
            raise OSError("not an HTTP reply")
        try:
            status = int(first[1])
        except ValueError:
            raise OSError("bad HTTP status")
        loc = ""
        for ln in head[1:]:
            k, _, v = ln.partition(b":")
            if k.strip().lower() == b"location":
                loc = v.strip().decode()
        return status, loc
    finally:
        try:
            conn.close()
        except Exception:
            pass
        if raw is not conn:
            try:
                raw.close()
            except Exception:
                pass


def send(url, secret, rows, bid, name=None, budget_ms=BUDGET_MS, poster=None, cas=None):
    """POST the rows. -> {"did": ok|denied|gone|http|timeout|failed, "status", "ms", "n"}.
    Never raises."""
    t0 = _ticks()
    res = {"did": "failed", "status": None, "ms": 0, "n": len(rows)}
    try:
        data = body(rows, secret, bid, name)
        st, loc = (poster or post)(url, data, budget_ms, cas)
        res["status"] = st
        res["did"] = classify(st, loc)
        res["to"] = _host_of(loc) or None
    except Exception as e:
        res["did"] = "timeout" if _is_timeout(e) else "failed"
        res["err"] = log.mask(repr(e))[:80]
    res["ms"] = _ticks() - t0
    return res


# ---------------------------------------------------------------- the queue and the wake's step


def load_queue(path=QUEUE_PATH):
    from cal import config

    doc = config._read_json(path)
    rows = doc.get("rows") if isinstance(doc, dict) else None
    return [r for r in rows if isinstance(r, dict)] if isinstance(rows, list) else []


def save_queue(rows, path=QUEUE_PATH):
    from cal import config

    config._write_json(path, {"v": 1, "rows": rows[-QUEUE_MAX:]})


def enqueue(row, sec=None, path=QUEUE_PATH):
    """A wake that didn't send (no Wi-Fi, no clock, charge-me): keep its row
    for the next send. Nothing when no link is saved. Never raises. -> queued?"""
    try:
        if not connected(sec):
            return False
        save_queue(push(load_queue(path), row), path)
        return True
    except Exception as e:
        log.warn("sheet", "reading not queued", err=repr(e)[:60])
        return False


def step(row, sec=None, path=QUEUE_PATH, poster=None, budget_ms=BUDGET_MS):
    """This wake's row plus the queued ones, in one POST. Sent: the queue is
    emptied; not sent: everything stays queued (the newest QUEUE_MAX). Never
    raises. -> {"did": none|ok|denied|gone|http|timeout|failed|error, "ms", "n"}."""
    t0 = _ticks()
    res = {"did": "none", "ms": 0, "n": 0}
    try:
        sh = link_info(sec)
        if sh is None:
            return res
        log.add_secret(sh["url"])
        log.add_secret(sh["secret"])
        rows = push(load_queue(path), row)
        r = send(sh["url"], sh["secret"], rows, badge_id(), sh.get("name"), budget_ms, poster)
        res.update(did=r["did"], n=len(rows))
        if r["did"] == "ok":
            save_queue([], path)
            log.info("sheet", "sent", rows=len(rows), status=r["status"], ms=r["ms"])
        else:
            save_queue(rows, path)
            log.warn("sheet", "not sent: kept for the next wake", did=r["did"], status=r["status"],
                     to=r.get("to"), err=r.get("err"), queued=len(rows[-QUEUE_MAX:]), ms=r["ms"])
        return res
    except Exception as e:
        res["did"] = "error"
        try:
            log.warn("sheet", "error", err=log.mask(repr(e))[:80])
        except Exception:
            pass
        return res
    finally:
        res["ms"] = _ticks() - t0


def rssi():
    """The Wi-Fi signal now (dBm), or None."""
    try:
        import network

        v = network.WLAN(network.STA_IF).status("rssi")
        return v if isinstance(v, int) and not isinstance(v, bool) else None
    except Exception:
        return None


def chip_temp():
    """The chip's own temperature (C, whole degrees; the cell's is close after
    a sleep), or None."""
    try:
        import esp32

        v = esp32.mcu_temperature()
        return int(round(v)) if isinstance(v, (int, float)) and not isinstance(v, bool) else None
    except Exception:
        return None
