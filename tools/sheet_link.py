#!/usr/bin/env python3
"""The battery Sheet's link (B2, D-57): Josh's Apps Script web app URL and its
shared secret, from his phone onto this Mac and the badges. Both are
credentials (with them anyone could add rows to the Sheet). This script never
prints either.

    tools/sheet_link.py paste      serve a one-time page on the home Wi-Fi: step 1 copies the
                                   Apps Script (tools/sheet/battery_log.gs with the secret
                                   filled in), step 2 takes the web app URL. Checks the URL
                                   with a "ping" (no row), saves sheet.env, then exits
    tools/sheet_link.py install    put the URL and secret on the badge over USB
                                   (/data/secrets.json "sheet"), then restart it;
                                   --name NAME labels this badge in the Sheet
    tools/sheet_link.py test       from this Mac: the ping (shows the script's answer),
                                   then one test row sent by the badge's own code
                                   (cal/sheet.py: pinned TLS roots, no redirect followed)
    tools/sheet_link.py status     what's saved here (masked)
    tools/sheet_link.py script --out FILE   the filled-in script to a file (chmod 600)
    tools/sheet_link.py forget     remove the link and secret from this Mac

Where they're kept:
* this Mac: sheet.env in the main checkout (next to gcal.env), chmod 600,
  git-ignored (override with SHEET_ENV);
* each badge: /data/secrets.json, key "sheet" (masked in its log).

The paste page is on a random path, answers only addresses on the local
network, and stops after one good Save (or --minutes). Nothing goes to git or
the chat. The secret is made here, once, and kept in sheet.env, so running
paste again serves the same script unless you pass --new-secret.
"""

import argparse
import html
import json
import os
import secrets as pysecrets
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(REPO / "firmware" / "badge"))

import gcal_link as G  # noqa: E402  (the LAN check, the page style, the main checkout)

PORT = 8767
WHO = os.environ.get("BADGE_WHO") or "sheet-link"
SECRETS = "/data/secrets.json"
SCRIPT = HERE / "sheet" / "battery_log.gs"
PLACEHOLDER = "__BADGE_SHEET_SECRET__"
ENV_KEYS = ("SHEET_URL", "SHEET_SECRET", "SHEET_SAVED_AT")
TEST_ID = "test"


# ---------------------------------------------------------------- the env file (this Mac)


def env_path():
    o = os.environ.get("SHEET_ENV")
    return Path(o) if o else G.main_checkout() / "sheet.env"


def load_env():
    path = env_path()
    out = {}
    if not path.exists():
        return out
    if path.stat().st_mode & 0o077:
        os.chmod(path, 0o600)
    for line in path.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            out[k.strip()] = v.strip()
    return out


def save_env(data):
    path = env_path()
    lines = ["# The badge battery Sheet (B2): Apps Script web app URL + shared secret. Git-ignored, chmod 600.",
             "# Credentials: with both, anyone can add rows to the Sheet. Never paste them into chat or git.",
             "# Written by tools/sheet_link.py."]
    for k in ENV_KEYS:
        if data.get(k):
            lines.append("%s=%s" % (k, data[k]))
    tmp = path.with_name(path.name + ".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write("\n".join(lines) + "\n")
    os.replace(tmp, path)
    os.chmod(path, 0o600)
    return path


def ensure_secret(new=False):
    """The shared secret (made once and kept in sheet.env). A new one drops the
    saved URL: the script must be pasted and deployed again to match."""
    env = load_env()
    if env.get("SHEET_SECRET") and not new:
        return env["SHEET_SECRET"]
    env = {"SHEET_SECRET": pysecrets.token_urlsafe(24)}
    save_env(env)
    return env["SHEET_SECRET"]


def mask(url):
    if not url:
        return "(none)"
    return "script.google.com/…/exec"


def filled_script(secret):
    text = SCRIPT.read_text()
    if PLACEHOLDER not in text:
        raise SystemExit("tools/sheet/battery_log.gs has no %s line" % PLACEHOLDER)
    return text.replace(PLACEHOLDER, secret, 1)


def clean_url(s):
    """What was pasted -> (the /exec URL, None) or (None, why). Never echoes it."""
    from cal import sheet

    s = (s or "").strip()
    if not s:
        return None, "Paste the Web app URL (it ends in /exec)."
    if "/macros/" in s and s.rstrip("/").endswith("/dev"):
        return None, "That's the test URL (ends in /dev). Use the Web app URL from Deploy, which ends in /exec."
    if "docs.google.com/spreadsheets" in s:
        return None, "That's the Sheet's own link. Use the Web app URL from Deploy -> New deployment (ends in /exec)."
    if "script.google.com/home" in s or "/edit" in s:
        return None, "That's the script editor's link. Use the Web app URL from Deploy (ends in /exec)."
    u = sheet.clean_url(s)
    if u is None:
        return None, "That isn't an Apps Script Web app URL (https://script.google.com/macros/s/…/exec)."
    return u, None


# ---------------------------------------------------------------- talking to the script (from this Mac)


def ping(url, secret, timeout=30):
    """POST {"k", "ping"} and follow Google's redirect to read the script's
    answer: ("ok" | "bad" | "unknown", message). No row is written."""
    data = json.dumps({"v": 1, "k": secret, "ping": 1}).encode()
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json",
                                                          "User-Agent": "badge-calendar/1"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = r.read(65536)
            final = r.geturl()
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return "bad", "Google says there's no web app at that URL (HTTP 404). Copy the Web app URL again."
        return "bad", "Google answered HTTP %d. Check the deployment (Web app, Execute as Me, Anyone)." % e.code
    except Exception as e:
        return "unknown", "Couldn't reach Google from the Mac (%s). Saved; check later with sheet_link.py test." % (
            type(e).__name__)
    host = urllib.parse.urlsplit(final).hostname or ""
    if host.endswith("accounts.google.com"):
        return "bad", ("Google asked for a sign-in: the deployment's Who has access must be Anyone "
                       "(Deploy -> Manage deployments -> pencil).")
    try:
        doc = json.loads(body.decode("utf-8", "replace"))
    except ValueError:
        return "bad", "The answer wasn't the script's (not JSON). Check it's this script, deployed as a Web app."
    if doc.get("ok"):
        return "ok", "The script answered: the secret matches."
    err = str(doc.get("error") or "")
    if err == "bad secret":
        return "bad", ("The script's secret doesn't match. Copy the script again (step 1), paste it over everything, "
                       "then Deploy -> Manage deployments -> pencil -> Version: New version -> Deploy.")
    if "SECRET not set" in err:
        return "bad", "The script still has the placeholder secret. Copy the script from step 1, not from GitHub."
    return "bad", "The script answered: %s" % html.escape(err[:120])


# ---------------------------------------------------------------- paste (the one-time page)

FORM = """<p class="h">This page runs on your Mac ({host}). It saves the link to a private file there.
Nothing goes to git or the chat. Easiest on a computer; a phone works too (Desktop site).</p>
<h3>1. The script</h3>
<ol class="h"><li>Make a new Google Sheet (sheets.new). <b>Extensions &rarr; Apps Script</b></li>
<li>Copy this, select everything in <b>Code.gs</b>, paste over it, save (&#8984;S)</li></ol>
<textarea id="gs" readonly rows="6" style="width:100%;box-sizing:border-box;font:12px ui-monospace,monospace">{script}</textarea>
<button type="button" onclick="cp()">Copy the script</button><p id="cpd" class="h"></p>
<h3>2. Deploy</h3>
<ol class="h"><li><b>Deploy &rarr; New deployment</b> &rarr; gear &rarr; <b>Web app</b></li>
<li>Execute as: <b>Me</b>. Who has access: <b>Anyone</b>. <b>Deploy</b> &rarr; <b>Authorize access</b>
(pick your account; "Google hasn't verified this app" &rarr; Advanced &rarr; Go to &hellip;)</li>
<li>Copy the <b>Web app URL</b> (ends in /exec)</li></ol>
{errors}
<form method="post" autocomplete="off">
<label for="u">Web app URL</label>
<input id="u" name="url" type="text" required autocapitalize="off" autocorrect="off" spellcheck="false" value="">
<button type="submit">Save</button></form>
<script>function cp(){{var t=document.getElementById('gs');t.focus();t.select();t.setSelectionRange(0,1e6);
var ok=false;try{{ok=document.execCommand('copy')}}catch(e){{}}
if(!ok&&navigator.clipboard){{navigator.clipboard.writeText(t.value);ok=true}}
document.getElementById('cpd').textContent=ok?'Copied.':'Select the text above and copy it.'}}</script>"""


def cmd_paste(args):
    secret = ensure_secret(new=args.new_secret)
    script = filled_script(secret)
    key = args.key or pysecrets.token_urlsafe(12)
    ip = G.lan_ip()
    host = "%s:%d" % (ip, args.port)
    url = "http://%s/s/%s" % (host, key)
    state = {"done": False}
    checker = args.checker or ping

    class H(BaseHTTPRequestHandler):
        def log_message(self, fmt, *a):  # method, masked path and status only
            sys.stderr.write("%s %s %s\n" % (self.command, "/s/…" if self.path.startswith("/s/") else "/…",
                                             a[1] if len(a) > 1 else ""))

        def _send(self, code, title, body):
            b = G.PAGE.format(title=title, body=body).replace("CALENDAR", "BADGE BATTERY", 1).encode()
            self.send_response(code)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            self.wfile.write(b)

        def _form(self, code, errors=""):
            self._send(code, "Battery Sheet", FORM.format(host=html.escape(host), script=html.escape(script),
                                                          errors=errors))

        def _allowed(self):
            if not G.on_lan(self.client_address[0]):
                self._send(403, "Not here", "<p>Only on the home network.</p>")
                return False
            if urllib.parse.urlsplit(self.path).path.rstrip("/") != "/s/" + key:
                self._send(404, "Not found", "<p>Nothing here.</p>")
                return False
            return True

        def do_GET(self):
            if self._allowed():
                self._form(200)

        def do_POST(self):
            if not self._allowed():
                return
            n = int(self.headers.get("Content-Length") or 0)
            form = urllib.parse.parse_qs(self.rfile.read(min(n, 20000)).decode("utf-8", "replace"))
            u, why = clean_url((form.get("url") or [""])[0])
            if why:
                print("URL refused: %s" % why[:60], flush=True)
                return self._form(400, '<div class="e">%s</div>' % html.escape(why))
            kind, msg = checker(u, secret)
            if kind == "bad":
                print("not saved: %s" % msg[:80], flush=True)
                return self._form(400, '<div class="e">%s</div>' % msg)
            path = save_env({"SHEET_URL": u, "SHEET_SECRET": secret,
                             "SHEET_SAVED_AT": datetime.now(timezone.utc).isoformat(timespec="seconds")})
            self._send(200, "Saved. Thank you!", '<div class="%s">%s</div>' % ("ok" if kind == "ok" else "e", msg) +
                       "<p>You can close this page. Claude puts it on the badges.</p>")
            print("saved the web app URL to %s (chmod 600): %s" % (path, msg), flush=True)
            state["done"] = True

    srv = ThreadingHTTPServer(("0.0.0.0", args.port), H)
    srv.timeout = 1
    srv.daemon_threads = False
    print("Open this on a phone on the same Wi-Fi, or on this Mac:\n  %s" % url)
    print("Waiting up to %d min for one Save; then this exits." % args.minutes, flush=True)
    if args.url_file:
        fd = os.open(args.url_file, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(url + "\n")
    deadline = time.monotonic() + args.minutes * 60
    try:
        while not state["done"] and time.monotonic() < deadline:
            srv.handle_request()
    finally:
        srv.server_close()
    if not state["done"]:
        sys.exit("timed out: nothing saved")


# ---------------------------------------------------------------- the badge (USB)


def saved_at_epoch(env):
    try:
        return int(datetime.fromisoformat(env["SHEET_SAVED_AT"]).timestamp())
    except (KeyError, ValueError):
        return None


def sheet_object(env, name=None):
    from cal import sheet

    if not env.get("SHEET_URL") or not env.get("SHEET_SECRET"):
        raise SystemExit("No web app URL saved on this Mac: run tools/sheet_link.py paste first.")
    sh = {"url": env["SHEET_URL"], "secret": env["SHEET_SECRET"], "saved_at": saved_at_epoch(env)}
    if name is not None:
        n = sheet.clean_name(name)
        if n is None:
            raise SystemExit("--name: 1 to %d letters, digits, spaces, - or _" % sheet.NAME_MAX)
        sh["name"] = n
    errs = sheet.errors(sh)
    if errs:
        raise SystemExit("the saved link doesn't fit: " + "; ".join(errs))
    return sh


def merge_secrets(raw, sh):
    """secrets.json bytes from the badge + the sheet object (None removes it) -> new bytes."""
    from cal import contracts as C

    try:
        sec = json.loads(raw.decode()) if raw else {}
    except ValueError:
        sec = {}
    if not isinstance(sec, dict):
        sec = {}
    sec.setdefault("v", C.SECRETS_VERSION)
    sec.setdefault("wifi", [])
    if sh is None:
        sec.pop("sheet", None)
    else:
        sec["sheet"] = sh
    C.validate_secrets(sec)  # raises without showing values
    return json.dumps(sec).encode()


def install_usb(sh, wait_min=10, reset=True):
    import badge

    lk = badge.read_lock()
    had = bool(lk and lk.get("who") == WHO and lk.get("until", 0) > time.time() + 300)
    ok, msg = (True, "") if had else badge.take_lock(WHO, 15, "sheet_link install", wait_s=120)
    if not ok:
        print("The badge is in use by another tool (%s). Try again later." % msg)
        return False
    try:
        ports = badge.glob.glob(badge.PORT_GLOB)
        if len(ports) > 1:
            print("More than one badge is plugged in: plug in only the one to set up.")
            return False
        if not ports:
            print("Plug the badge into this Mac and press its update button (Menu -) to wake it.")
            print("Waiting up to %d min." % wait_min, flush=True)
        port = badge.wait_port(wait_min * 60)
        with badge.Board(port) as b:
            b.enter_raw()
            try:
                raw = b.fs_read(SECRETS)
            except badge.BadgeError:
                raw = b""
            b.fs_write(SECRETS, merge_secrets(raw, sh))
            check = json.loads(b.fs_read(SECRETS).decode())
            if (check.get("sheet") or None) != sh:
                print("The link didn't stick on the badge. Try again.")
                return False
            if reset:
                b.hard_reset(wait=False)
        what = "removed" if sh is None else ("installed, named %r" % sh["name"] if sh.get("name") else
                                             "installed (named by its chip id)")
        print("Battery Sheet link %s. %s" % (what, "The badge restarts and sends at that wake." if reset else ""))
        return True
    except badge.BadgeError as e:
        print("USB copy failed: %s" % e)
        return False
    finally:
        if not had:
            try:
                badge.release_lock(WHO)
            except Exception:
                pass


def cmd_install(args):
    sh = None if args.remove else sheet_object(load_env(), args.name)
    sys.exit(0 if install_usb(sh, args.wait, reset=not args.no_reset) else 1)


# ---------------------------------------------------------------- test / status / script / forget


def test_row(now=None):
    now = int(time.time() if now is None else now)
    return {"t": now, "lt": time.strftime("%Y-%m-%d %H:%M", time.localtime(now)), "mv": 3900, "p": 63, "s": 60,
            "u": 0, "w": "test", "fw": "sheet_link", "r": None, "c": None}


def cmd_test(args):
    from cal import log, sheet

    log.echo = False
    env = load_env()
    if not env.get("SHEET_URL") or not env.get("SHEET_SECRET"):
        sys.exit("No web app URL saved on this Mac: run tools/sheet_link.py paste first.")
    url, secret = env["SHEET_URL"], env["SHEET_SECRET"]
    t0 = time.monotonic()
    kind, msg = ping(url, secret)
    print("ping: %s (%.1f s): %s" % (kind, time.monotonic() - t0, msg))
    if args.ping or kind == "bad":
        sys.exit(0 if kind == "ok" else 1)
    r = sheet.send(url, secret, [test_row()], TEST_ID, "test", budget_ms=args.budget * 1000)
    print("badge client: %s, HTTP %s%s, %.1f s (budget %d s); a row with Badge 'test' (no chart tab)"
          % (r["did"], r["status"], " to " + r["to"] if r.get("to") else "", r["ms"] / 1000, args.budget))
    if r.get("err"):
        print("  error: %s" % r["err"].replace(url, mask(url)).replace(secret, "***"))
    sys.exit(0 if r["did"] == "ok" else 1)


def cmd_status(args):
    env = load_env()
    print("%s: web app URL %s, secret %s%s" % (
        env_path(), mask(env.get("SHEET_URL")) if env.get("SHEET_URL") else "not saved",
        "saved (%d chars)" % len(env["SHEET_SECRET"]) if env.get("SHEET_SECRET") else "not made yet",
        (", saved " + env["SHEET_SAVED_AT"]) if env.get("SHEET_SAVED_AT") else ""))


def cmd_script(args):
    secret = ensure_secret()
    fd = os.open(args.out, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(filled_script(secret))
    print("wrote the script with its secret to %s (chmod 600); delete it after pasting" % args.out)


def cmd_forget(args):
    p = env_path()
    if p.exists():
        p.unlink()
        print("removed %s" % p)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("paste")
    p.add_argument("--port", type=int, default=PORT)
    p.add_argument("--minutes", type=int, default=240)
    p.add_argument("--url-file", help="also write the page's URL here (chmod 600), for an agent to relay")
    p.add_argument("--key", help="reuse this random path (keeps a link already sent working)")
    p.add_argument("--new-secret", action="store_true", help="make a new shared secret (the script must be "
                                                             "pasted and deployed again)")
    p.set_defaults(fn=cmd_paste, checker=None)
    p = sub.add_parser("install")
    p.add_argument("--name", help="this badge's name in the Sheet (default: its chip id)")
    p.add_argument("--wait", type=int, default=10, help="minutes to wait for the badge on USB")
    p.add_argument("--remove", action="store_true", help="take the link off the badge")
    p.add_argument("--no-reset", action="store_true")
    p.set_defaults(fn=cmd_install)
    p = sub.add_parser("test")
    p.add_argument("--ping", action="store_true", help="only check the secret (no row)")
    p.add_argument("--budget", type=int, default=15, help="seconds for the badge client's POST (the badge uses 6)")
    p.set_defaults(fn=cmd_test)
    sub.add_parser("status").set_defaults(fn=cmd_status)
    p = sub.add_parser("script")
    p.add_argument("--out", required=True)
    p.set_defaults(fn=cmd_script)
    sub.add_parser("forget").set_defaults(fn=cmd_forget)
    args = ap.parse_args(argv)
    args.fn(args)


if __name__ == "__main__":
    main()
