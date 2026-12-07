#!/usr/bin/env python3
"""Validate a finished ISO, optionally boot its kernel in an isolated diskless VM."""
import argparse
import hashlib
import os
import select
import time
import sys
from pathlib import Path
import re
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]


sys.path.insert(0, str(ROOT / "tools"))
from check_iso_size import check as check_size


def check_iso(iso, version, directory):
    check_size(iso)
    with iso.open("rb") as fh:
        actual = hashlib.file_digest(fh, "sha256").hexdigest()
    if actual != Path(str(iso) + ".sha256").read_text().split()[0]:
        raise ValueError("Bad ISO digest")
    members = ["boot/grub/grub.cfg", "live/filesystem.sha256", "live/packages.txt",
               "boot/vmlinuz-geminios", "boot/initramfs-geminios.img", "live/target.list"]
    subprocess.run(["bsdtar", "-xf", iso, "-C", directory, *members], check=True)
    label = "GEMINIOS_" + version.replace(".", "_")
    grub = (directory / members[0]).read_text()
    if "set default=gemini-disk" not in grub or "configfile ($gemini_root)/boot/grub/grub.cfg" not in grub:
        raise ValueError("Missing installed-system boot option")
    if grub.count("geminios_label=" + label) != 2:
        raise ValueError("Unexpected GRUB configuration")
    packages = {line.split()[0] for line in (directory / members[2]).read_text().splitlines()}
    required = {"linux", "linux-firmware", "networkmanager", "wpa_supplicant", "python-pyqt6",
                "openbox", "xorg-xinit", "xterm", "arch-install-scripts", "squashfs-tools"}
    if required - packages:
        raise ValueError(f"Missing installer packages: {required - packages}")
    target = set((directory / "live/target.list").read_text().split())
    expected = {w for group in ("default", "desktop")
                for line in (ROOT / f"config/{group}-packages.list").read_text().splitlines()
                for w in line.split("#")[0].split()}
    desktop = {"kio-gdrive", "kaccounts-providers", "sddm", "plasma-desktop", "firefox", "kate", "okular"}
    if target != expected or desktop - target or desktop & packages:
        raise ValueError("Expected a minimal installer and a complete network desktop manifest")
    with subprocess.Popen(["bsdtar", "-xOf", iso, "live/filesystem.squashfs"], stdout=subprocess.PIPE) as proc:
        digest = hashlib.file_digest(proc.stdout, "sha256").hexdigest()
        if proc.wait() or digest != (directory / members[1]).read_text().split()[0]:
            raise ValueError("Bad Live image digest")
    print(f"[PASS] ISO and SquashFS checksums, GRUB menu, {len(packages)} packages")
    return label


def smoke(iso, label, directory, usb=False):
    print("Booting Live system from", "USB" if usb else "DVD", flush=True)
    # The debug shell exists only for this boot. There is no network, host share or writable disk.
    kvm = os.access("/dev/kvm", os.R_OK | os.W_OK)
    media = (["-device", "qemu-xhci", "-drive", f"file={iso},if=none,format=raw,readonly=on,id=stick",
              "-device", "usb-storage,drive=stick"] if usb else ["-cdrom", iso])
    cmd = ["qemu-system-x86_64", "-accel", "kvm" if kvm else "tcg", "-cpu", "host" if kvm else "max",
           "-m", "4096", "-smp", "4", "-display", "none", "-vga", "virtio", "-nic", "none",
           "-monitor", "none", "-serial", "stdio", "-no-reboot", *media,
           "-kernel", directory / "boot/vmlinuz-geminios", "-initrd", directory / "boot/initramfs-geminios.img",
           "-append", f"geminios_label={label} console=ttyS0 systemd.debug_shell=ttyS0 "
                      "systemd.mask=serial-getty@ttyS0.service loglevel=3"]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT) as proc:
        output = bytearray()
        deadline = time.monotonic() + 240
        next_probe = 0
        try:
            while time.monotonic() < deadline and proc.poll() is None:
                if select.select([proc.stdout], [], [], 1)[0]:
                    output.extend(os.read(proc.stdout.fileno(), 8192))
                if b"Permit User Sessions" in output and time.monotonic() >= next_probe:
                    # The serial console can still be changing hands during boot.
                    # Retry a read-only probe instead of relying on a prompt string.
                    probe = (b"pgrep -u gemini -x openbox && pgrep -u gemini -f /usr/bin/gemini-installer && "
                             b"systemctl is-active NetworkManager && test -x /usr/bin/nmtui && "
                             b"grep -q /2.x/index.json /etc/gem/gem.conf && "
                             b"cmp /usr/lib/geminios/target.list /run/geminios/medium/live/target.list && "
                             b"test ! -e /usr/bin/plasmashell && echo SMOKE_OK\n")
                    proc.stdin.write(b"\x03")
                    proc.stdin.flush()
                    for pos in range(0, len(probe), 12):
                        time.sleep(.06)
                        proc.stdin.write(probe[pos:pos + 12])
                        proc.stdin.flush()
                    next_probe = time.monotonic() + 4
                if re.search(rb"\nSMOKE_OK\r*\n", output):
                    print("[PASS] NetInstall wizard, network tools and desktop manifest ready")
                    return
            raise RuntimeError(output[-2000:].decode(errors="replace"))
        finally:
            if proc.poll() is None:
                proc.terminate()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--iso", type=Path, help="Path to a staged image")
    parser.add_argument("--boot", action="store_true", help="Also start diskless QEMU")
    parser.add_argument("--usb", action="store_true", help="Boot ISO as a read-only USB stick")
    args = parser.parse_args()
    version = re.search(r'^VERSION_ID="([^"]+)"', (ROOT / "config/os-release").read_text(), re.M)[1]
    iso = args.iso or ROOT / "out" / f"GeminiOS-{version}-NetInstall-x86_64.iso"
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp)
        label = check_iso(iso, version, path)
        if args.usb:
            smoke(iso, label, path, usb=True)
        if args.boot:
            smoke(iso, label, path)
