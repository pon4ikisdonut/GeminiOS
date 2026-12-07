#!/usr/bin/env python3
"""Local, read-only diagnostics. AI analysis requires an explicit request."""
import argparse
import json
import platform
import shutil
import subprocess
import sys
from pathlib import Path


def probe(cmd):
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=5)
        if proc.returncode:
            return None
        return proc.stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return None


def report():
    disk = shutil.disk_usage("/")
    mem = {}
    for line in Path("/proc/meminfo").read_text().splitlines():
        key, value = line.split(":", 1)
        mem[key] = int(value.split()[0]) * 1024
    failed = probe(["systemctl", "--failed", "--no-pager", "--plain", "--no-legend"])
    services = {name: probe(["systemctl", "is-active", name]) == "active" for name in
                ("NetworkManager", "ufw", "bluetooth")}
    services["geminid"] = probe(["systemctl", "--user", "is-active", "geminid"]) == "active"
    return {"kernel": platform.release(), "live": Path("/run/geminios/medium").is_mount(),
            "boot": "UEFI" if Path("/sys/firmware/efi").exists() else "BIOS",
            "disk": {"total": disk.total, "available": disk.free},
            "memory": {"total": mem["MemTotal"], "available": mem["MemAvailable"]},
            "failed_units": None if failed is None else [line.split()[0] for line in failed.splitlines() if line.strip()],
            "services": services}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--json", action="store_true")
    mode.add_argument("--ai", action="store_true", help="Send report to the configured assistant, possibly cloud")
    mode.add_argument("--fix", action="store_true", help="Ask the configured assistant for a repair plan")
    args = parser.parse_args()
    data = report()
    if args.json:
        print(json.dumps(data))
        return 0
    print(f"GeminiOS · Linux {data['kernel']} · {data['boot']}")
    for name in ("memory", "disk"):
        d = data[name]
        print(f"{name}: {d['available']/2**30:.1f} / {d['total']/2**30:.1f} GiB available")
    for name, active in data["services"].items():
        print(f"{name}: {'active' if active else 'inactive or unavailable'}")
    units = data["failed_units"]
    print("Failed units:", "unknown" if units is None else ", ".join(units) or "none", flush=True)
    if args.ai or args.fix:
        cmd = ["gemini"] + (["--agent"] if args.fix else [])
        return subprocess.run(cmd + ["Analyze this local system report and propose fixes."],
                              input=json.dumps(data), text=True).returncode
    return int(bool(units))


if __name__ == "__main__":
    sys.exit(main())
