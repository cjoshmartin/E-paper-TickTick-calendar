"""Load and save /data/config.json (C-2), /data/secrets.json (C-3) and /data/dev.json.

Missing or broken files give the defaults, so a fresh board always boots.
Writes are atomic (write a temp file, then rename). Never log secret values.
"""

import json
import os

from cal import contracts as C

DEV_DEFAULTS = {"stay_awake": False}


def _read_json(path):
    """The parsed file, or None if it's missing or isn't valid JSON."""
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def _write_json(path, doc):
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(doc, f)
    try:
        os.rename(tmp, path)
    except OSError:
        # FAT won't rename over an existing file
        try:
            os.remove(path)
        except OSError:
            pass
        os.rename(tmp, path)


def _copy(d):
    return json.loads(json.dumps(d))


# ---------------------------------------------------------------- C-2


TASK_SOURCE_DEFAULT = "ticktick"  # T1: C-2's default was "demo" until TickTick landed (D-38)


def default_config():
    cfg = _copy(C.CONFIG_DEFAULTS)
    cfg["task_source"] = TASK_SOURCE_DEFAULT
    return cfg


def load_config(path=C.CONFIG_PATH):
    """The config: the file's values over the defaults. A field that fails C-2
    falls back to its default (so one bad value can't stop the calendar)."""
    cfg = default_config()
    doc = _read_json(path)
    if isinstance(doc, dict):
        for k, v in doc.items():
            if k == "v":
                continue
            trial = dict(cfg)
            trial[k] = v
            if k not in C.CONFIG_DEFAULTS or not C.config_errors(trial):
                cfg[k] = v
    return cfg


def save_config(cfg, path=C.CONFIG_PATH):
    C.validate_config(cfg)
    _write_json(path, cfg)


# ---------------------------------------------------------------- C-3


def default_secrets():
    return _copy(C.SECRETS_DEFAULTS)


def load_secrets(path=C.SECRETS_PATH):
    """The secrets, with defaults for missing fields. A broken file gives the
    defaults (no Wi-Fi saved, so setup runs) rather than an exception."""
    sec = default_secrets()
    doc = _read_json(path)
    if isinstance(doc, dict):
        trial = dict(sec)
        trial.update(doc)
        if not C.secrets_errors(trial):
            sec = trial
    return sec


def save_secrets(sec, path=C.SECRETS_PATH):
    C.validate_secrets(sec)
    _write_json(path, sec)


def new_ap_password():
    """8 random digits for the setup access point (D-12)."""
    raw = os.urandom(C.AP_PASSWORD_DIGITS)
    return "".join(str(b % 10) for b in raw)


def ensure_ap_password(path=C.SECRETS_PATH):
    """The saved AP password, making and saving one on first use."""
    sec = load_secrets(path)
    if not sec.get("ap_password"):
        sec["ap_password"] = new_ap_password()
        save_secrets(sec, path)
    return sec["ap_password"]


def secret_values(sec):
    """Every secret string in a secrets doc, for log masking."""
    out = []

    def walk(x, key=None):
        if isinstance(x, dict):
            for k, v in x.items():
                walk(v, k)
        elif isinstance(x, list):
            for v in x:
                walk(v, key)
        elif isinstance(x, str) and key not in ("ssid", "name"):  # B2: sheet.name isn't secret
            out.append(x)

    walk({k: v for k, v in sec.items() if k != "v"})
    return [s for s in out if s]


def has_wifi(sec):
    return bool(sec.get("wifi"))


# ---------------------------------------------------------------- dev flags


def load_dev(path=C.DEV_PATH):
    """Developer flags. {"stay_awake": true} makes the wake cycle return to the
    REPL instead of sleeping (plan 9.4). I1 adds its test-schedule switches."""
    dev = dict(DEV_DEFAULTS)
    doc = _read_json(path)
    if isinstance(doc, dict):
        dev.update(doc)
    return dev


def save_dev(dev, path=C.DEV_PATH):
    _write_json(path, dev)
