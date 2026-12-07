"""Read-only installer checks shared by the wizard and privileged backend."""
import json
from pathlib import Path
import re
import subprocess
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

IMAGE = Path("/run/geminios/medium/live/filesystem.squashfs")
LOCALES = {"English": "en_US.UTF-8", "Русский": "ru_RU.UTF-8", "Українська": "uk_UA.UTF-8"}
GIB = 1024 ** 3


def disks():
    result = subprocess.run(
        ["lsblk", "--json", "--bytes", "--tree", "-o", "NAME,PATH,TYPE,SIZE,MODEL,RO,MOUNTPOINTS"],
        capture_output=True, text=True, check=True, timeout=8)
    devices = json.loads(result.stdout)["blockdevices"]
    for dev in devices:
        try:
            dev["diskseq"] = (Path("/sys/class/block") / dev["name"] / "diskseq").read_text().strip()
        except OSError:
            dev["diskseq"] = None
    return devices


def swap_size(value):
    size = int(value)
    if not 0 <= size <= 2**31 - 1:
        raise ValueError("Invalid swap size")
    return size


def rejection(dev, swap):
    swap_size(swap)
    if dev["type"] != "disk" or not re.fullmatch(r"/dev/(?:[svh]d[a-z]+|nvme\d+n\d+|mmcblk\d+|xvd[a-z]+)", dev["path"]):
        return "Unsupported device"
    if not dev.get("diskseq") or dev["ro"]:
        return "Read-only or unknown disk identity"
    if dev["size"] < (12 + swap) * GIB:
        return f"Requires at least {12 + swap} GiB including swap"
    for node in [dev, *dev.get("children", [])]:
        if any(node["mountpoints"]) or node.get("children") and node is not dev:
            return "Mounted or in use"
        if node is not dev and node["type"] != "part":
            return "In use by another storage device"
    return ""


def validate_user(user, host, password, timezone, key):
    if not re.fullmatch(r"[a-z_][a-z0-9_-]{0,30}", user) or user in {"root", "nobody"}:
        raise ValueError("Use a lowercase login, starting with a letter or underscore.")
    if not re.fullmatch(r"[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?", host):
        raise ValueError("Invalid hostname. Use letters, numbers and internal hyphens.")
    if not isinstance(password, str) or len(password) < 6 or any(c in password for c in "\r\n\0"):
        raise ValueError("Use a password of at least 6 characters without line breaks.")
    if not isinstance(key, str) or not re.fullmatch(r"[\w.-]{0,512}", key, re.ASCII):
        raise ValueError("Invalid API key format")
    if not re.fullmatch(r"[A-Za-z0-9_+/-]+", timezone):
        raise ValueError("Invalid timezone")
    try:
        ZoneInfo(timezone)
    except ZoneInfoNotFoundError as exc:
        raise ValueError("Unknown timezone") from exc


def preflight(args):
    validate_user(args.username, args.hostname, args.password, args.timezone, args.api_key)
    if not IMAGE.is_file() or not IMAGE.parents[1].is_mount():
        raise ValueError("Boot the GeminiOS Live image before installing.")
    if args.username != "gemini" and any(line.split(":")[0] == args.username
                                         for file in ("/etc/passwd", "/etc/group")
                                         for line in Path(file).read_text().splitlines()):
        raise ValueError("This login is reserved by the system.")
    for dev in disks():
        if dev["path"] == args.disk and str(dev["diskseq"]) == args.disk_seq:
            reason = rejection(dev, args.swap_gb)
            if reason:
                raise ValueError(reason)
            return
    raise ValueError("Disk disconnected or replaced. Refresh the disk list.")
