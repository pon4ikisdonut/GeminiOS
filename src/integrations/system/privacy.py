"""Opt-in Firestore snapshots. No remote SDK, Google account or analytics cookies."""
import datetime
import fcntl
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import urllib.parse
import urllib.request

HOME = Path.home()
DIR = HOME / ".config/geminios"
PREFS = DIR / "sharing.json"
STATE = DIR / "report-state.json"
LIVE = Path("/run/geminios/medium")
INSTALL = HOME / ".geminios-installed"
PROJECT = "geminios-2fe8d"
# Firebase Web application identifier. Authorization is enforced by Firestore rules.
KEY = "AIzaSyApDCdr8AWMBZ0qlQD_SX1L1EDsfGEcFQc"
AUTH = "https://identitytoolkit.googleapis.com/v1/accounts:signUp?key=" + KEY
REFRESH = "https://securetoken.googleapis.com/v1/token?key=" + KEY
DOCS = f"https://firestore.googleapis.com/v1/projects/{PROJECT}/databases/(default)/documents/aurora_reports/"
OPTIONS = ("profile", "installation", "country", "cpu", "ram", "gpu", "errors")
SERVICES = {"NetworkManager.service": "network", "sddm.service": "login", "ufw.service": "firewall",
            "bluetooth.service": "bluetooth", "geminios-keyring.service": "keyring", "geminid.service": "assistant"}


def read(path):
    try:
        obj = json.loads(path.read_text())
        return obj if isinstance(obj, dict) else {}
    except (ValueError, OSError):
        return {}


def write(path, data):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as f:
        json.dump(data, f)
    os.replace(f.name, path)


def enabled(prefs):
    return {k for k in OPTIONS if prefs.get(k) is True}


def configure(prefs):
    selected = enabled(prefs)
    data = {k: True for k in selected}
    if "country" in selected:
        country = prefs.get("code", "")
        if not isinstance(country, str) or not re.fullmatch("[A-Z]{2}", country):
            raise ValueError("Выберите страну")
        data["code"] = country
    write(PREFS, data)
    if not selected:
        STATE.unlink(missing_ok=True)


def cpu():
    text = Path("/proc/cpuinfo").read_text(errors="replace")
    model = re.search(r"^model name\s*:\s*(.*)", text, re.M)
    text = model[1] if model else ""
    # Report a model family, never arbitrary strings supplied by firmware or a hypervisor.
    match = re.search(r"\b(?:Ryzen [3579]|Core(?:\(TM\))? i[3579]|Core(?:\(TM\))? Ultra [3579]|Xeon|EPYC|Celeron|Pentium|Athlon)\b", text, re.I)
    return match[0].replace("(TM)", "") if match else "Other"


def gpu():
    vendors = {"0x10de": "NVIDIA", "0x1002": "AMD", "0x8086": "Intel", "0x1af4": "Virtual"}
    for device in sorted(Path("/sys/bus/pci/devices").glob("*")):
        if (device / "class").read_text().startswith("0x03"):
            vendor = vendors.get((device / "vendor").read_text().strip(), "Other")
            model = (device / "device").read_text().strip()
            if vendor in ("NVIDIA", "AMD", "Intel") and re.fullmatch("0x[0-9a-f]{4}", model):
                return f"{vendor} {model[2:]}"
            return vendor
    return "Other"


def ram():
    kib = int(re.search(r"MemTotal:\s*(\d+)", Path("/proc/meminfo").read_text())[1])
    return next((str(n) for n in (2, 4, 8, 12, 16, 24, 32, 48, 64, 96, 128) if kib <= n * 1048576), "128+")


def failures():
    result = set()
    for flags in ([], ["--user"]):
        out = subprocess.run(["systemctl", *flags, "--failed", "--plain", "--no-pager", "--no-legend"],
                             timeout=4, capture_output=True, text=True)
        for line in out.stdout.splitlines():
            unit = line.split()[0] if line.split() else ""
            if unit in SERVICES:
                result.add(SERVICES[unit])
    return sorted(result)


def snapshot(prefs):
    items = enabled(prefs)
    data = {}
    if "profile" in items:
        data["profile"] = True
    if "installation" in items and INSTALL.exists():
        data["installation"] = True
    if "country" in items and re.fullmatch("[A-Z]{2}", str(prefs.get("code", ""))):
        data["country"] = prefs["code"]
    for key, probe in (("cpu", cpu), ("ram", ram), ("gpu", gpu)):
        if key in items:
            data[key] = probe()
    if "errors" in items:
        data["errors"] = failures()
    return data


def request(url, data, token=None):
    headers = {"Content-Type": "application/json", "User-Agent": "GeminiOS-Statistics"}
    body = json.dumps(data).encode()
    if url == REFRESH:
        headers["Content-Type"] = "application/x-www-form-urlencoded"
        body = urllib.parse.urlencode(data).encode()
    if token:
        headers["Authorization"] = "Bearer " + token
    req = urllib.request.Request(url, data=body, headers=headers, method="PATCH" if token else "POST")
    with urllib.request.urlopen(req, timeout=12) as response:
        return json.load(response)


def field(value):
    if isinstance(value, bool):
        return {"booleanValue": value}
    if isinstance(value, list):
        return {"arrayValue": {"values": [field(x) for x in value]}}
    return {"stringValue": value}


def send(force=False):
    if LIVE.is_mount() or not enabled(read(PREFS)):
        return
    with (DIR / "report.lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        prefs = read(PREFS)
        if not enabled(prefs):
            return
        state = read(STATE)
        today = datetime.date.today().isoformat()
        if not force and state.get("day") == today:
            return
        values = snapshot(prefs)
        if not values or prefs != read(PREFS):
            return
        if state.get("refresh"):
            auth = request(REFRESH, {"grant_type": "refresh_token", "refresh_token": state["refresh"]})
            uid, token, refresh = auth["user_id"], auth["id_token"], auth["refresh_token"]
        else:
            auth = request(AUTH, {"returnSecureToken": True})
            uid, token, refresh = auth["localId"], auth["idToken"], auth["refreshToken"]
        if not re.fullmatch("[a-zA-Z0-9_-]{1,128}", uid) or prefs != read(PREFS):
            return
        write(STATE, {"refresh": refresh})
        if prefs != read(PREFS):
            return
        request(DOCS + uid, {"fields": {k: field(v) for k, v in values.items()}}, token)
        if prefs == read(PREFS):
            write(STATE, {"refresh": refresh, "day": today})


if __name__ == "__main__":
    try:
        send("--now" in sys.argv)
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        sys.exit("Отчёт не отправлен. Проверьте подключение и настройки Firebase.")
