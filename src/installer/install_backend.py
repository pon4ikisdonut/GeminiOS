#!/usr/bin/env python3
"""
GeminiOS 2.2.2 Disk Installation Backend (`install_backend.py`)
Runs as root (via pkexec from gemini_installer.py or standalone CLI) to install
GeminiOS from the Live SquashFS onto a target block device (UEFI or BIOS).
"""

import argparse
import fcntl
import hashlib
from install_checks import IMAGE, LOCALES, preflight, swap_size
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

TARGET = Path("/mnt/geminios-target")


def run(cmd, check=True, env=None):
    print(f"[installer] $ {' '.join(str(c) for c in cmd)}", flush=True)
    return subprocess.run(cmd, check=check, env=env)


def progress(pct: int, msg: str):
    print(f"PROGRESS:{pct}:{msg}", flush=True)


def partition_path(disk: str, part_num: int) -> str:
    if any(disk.endswith(d) for d in "0123456789"):
        return f"{disk}p{part_num}"
    return f"{disk}{part_num}"


def get_uuid(dev: str) -> str:
    proc = subprocess.run(["blkid", "-p", "-s", "UUID", "-o", "value", dev], capture_output=True, text=True)
    if proc.returncode or not proc.stdout.strip():
        raise RuntimeError(f"No filesystem UUID on {dev}")
    return proc.stdout.strip()


def detect_uefi() -> bool:
    return Path("/sys/firmware/efi").exists()


def partition_and_format(disk: str, fs: str, uefi: bool):
    progress(10, f"Partitioning {disk} ({'UEFI/GPT' if uefi else 'BIOS/GPT'})...")
    run(["wipefs", "-af", disk])
    run(["parted", "-s", disk, "mklabel", "gpt"])

    if uefi:
        run(["parted", "-s", disk, "mkpart", "ESP", "fat32", "1MiB", "513MiB"])
        run(["parted", "-s", disk, "set", "1", "esp", "on"])
        run(["parted", "-s", disk, "mkpart", "GeminiRoot", fs, "513MiB", "100%"])
    else:
        run(["parted", "-s", disk, "mkpart", "BIOSBOOT", "1MiB", "3MiB"])
        run(["parted", "-s", disk, "set", "1", "bios_grub", "on"])
        run(["parted", "-s", disk, "mkpart", "GeminiRoot", fs, "3MiB", "100%"])

    run(["partprobe", disk])
    run(["udevadm", "settle"])

    p1 = partition_path(disk, 1)
    p2 = partition_path(disk, 2)

    progress(18, f"Formatting partitions ({fs})...")
    # Erasing the GPT alone leaves signatures at the old partition offsets.
    # Work only on the newly created partitions of the confirmed target.
    run(["wipefs", "--all", p1, p2])
    run(["udevadm", "settle"])
    if uefi:
        run(["mkfs.fat", "-F32", "-n", "GEMINIEFI", p1])

    if fs == "btrfs":
        run(["mkfs.btrfs", "-f", "-L", "GeminiOS", p2])
    else:
        run(["mkfs.ext4", "-F", "-L", "GeminiOS", p2])

    # Catch a missing or ambiguous UUID before copying the desktop.
    run(["udevadm", "settle"])
    get_uuid(p2)
    if uefi:
        get_uuid(p1)
    return p1, p2


def mount_target(p1: str, p2: str, uefi: bool):
    TARGET.mkdir(parents=True, exist_ok=True)
    run(["mount", p2, str(TARGET)])
    if uefi:
        (TARGET / "boot/efi").mkdir(parents=True, exist_ok=True)
        run(["mount", p1, str(TARGET / "boot/efi")])


def copy_rootfs():
    progress(30, "Extracting GeminiOS system image to disk (this may take 1-3 minutes)...")
    run(["unsquashfs", "-no-progress", "-f", "-d", str(TARGET), str(IMAGE)])

    for d in ("dev", "proc", "sys", "run", "tmp"):
        (TARGET / d).mkdir(parents=True, exist_ok=True)


# The Live overlay is tmpfs. Keep downloads across retries, never on the target disk.
CACHE = Path("/var/cache/pacman/pkg")
LIST = Path("/usr/lib/geminios/target.list")


def prepare_packages():
    progress(6, "Checking mirrors and package signatures before erasing anything…")
    packages = LIST.read_text().split()
    if not {"plasma-desktop", "sddm", "firefox", "kio-gdrive", "kate"} <= set(packages):
        raise ValueError("Incomplete desktop manifest")
    run(["systemctl", "start", "geminios-keyring.service"])
    run(["pacman", "-Sy", "--noconfirm"])
    flags = ["--needed", "--noconfirm", *packages]
    plan = subprocess.check_output(
        ["pacman", "-Sup", "--print-format", "%f %s", *flags], text=True)
    total = 0
    for line in plan.splitlines():
        filename, size = line.rsplit(" ", 1)
        if not (CACHE / filename).is_file():
            total += int(size)
    available = int(next(line.split()[1] for line in Path("/proc/meminfo").read_text().splitlines()
                         if line.startswith("MemAvailable:"))) * 1024
    if total + 256 * 2**20 > shutil.disk_usage(CACHE).free or total + 1024**3 > available:
        raise ValueError("Not enough free RAM to stage the desktop safely. Try at least 4 GiB RAM.")
    progress(8, f"Downloading and verifying {len(plan.splitlines())} packages ({total / 2**20:.0f} MiB) in RAM…")
    run(["pacman", "-Suw", *flags])
    for line in plan.splitlines():
        filename, _ = line.rsplit(" ", 1)
        if not (CACHE / filename).is_file():
            raise ValueError("Missing package in download cache: " + filename)
    return packages


def install_desktop(packages):
    progress(38, "Installing KDE Plasma, applications, firmware and Google integration…")
    for name in ("etc/profile.d/geminios-live.sh", "etc/systemd/system/getty@tty1.service.d/netinstall.conf",
                 "etc/sddm.conf.d/20-autologin.conf", "usr/lib/geminios/live-session",
                 "usr/lib/geminios/target.list"):
        (TARGET / name).unlink(missing_ok=True)
    (TARGET / "etc/sudoers.d/10-wheel").write_text("%wheel ALL=(ALL:ALL) ALL\n")
    run(["chroot", str(TARGET), "passwd", "-l", "gemini"])
    # Freeze the resolved database. Never refresh it between download and install.
    sync = TARGET / "var/lib/pacman/sync"
    for db in ("core.db", "extra.db"):
        shutil.copy2(Path("/var/lib/pacman/sync") / db, sync / db)
    dest = TARGET / CACHE.relative_to("/")
    run(["mount", "--bind", str(CACHE), str(dest)])
    try:
        chroot = ["arch-chroot", str(TARGET)]
        run([*chroot, "pacman-key", "--init"])
        run([*chroot, "pacman-key", "--populate", "archlinux"])
        run([*chroot, "pacman", "-Su", "--needed", "--noconfirm", *packages])
        run([*chroot, "pacman", "-Q", *packages])
    finally:
        run(["umount", str(dest)])
    run(["chroot", str(TARGET), "usermod", "-s", "/bin/zsh", "gemini"])
    run(["systemctl", "--root", str(TARGET), "enable", "sddm", "bluetooth", "ufw"])
    run(["sed", "-i", "s/^ENABLED=no/ENABLED=yes/", str(TARGET / "etc/ufw/ufw.conf")])
    (TARGET / "var/lib/gem/desktop-installed").touch()
    (TARGET / "etc/pacman.d/gnupg/.geminios-ready").touch()


def write_fstab(p1: str, p2: str, fs: str, uefi: bool, swap_gb: int):
    progress(62, "Generating /etc/fstab and swap...")
    lines = ["# /etc/fstab: generated by GeminiOS Installer"]
    root_uuid = get_uuid(p2)
    root_opts = "defaults,noatime" if fs == "ext4" else "defaults,noatime,compress=zstd"
    lines.append(f"UUID={root_uuid}  /  {fs}  {root_opts}  0  1")

    if uefi:
        efi_uuid = get_uuid(p1)
        lines.append(f"UUID={efi_uuid}  /boot/efi  vfat  umask=0077  0  2")

    if swap_gb > 0:
        swapfile = TARGET / "swapfile"
        if fs == "btrfs":
            run(["btrfs", "filesystem", "mkswapfile", "--size", f"{swap_gb}G", str(swapfile)])
        else:
            run(["fallocate", "-l", f"{swap_gb}G", str(swapfile)])
            os.chmod(swapfile, 0o600)
            run(["mkswap", str(swapfile)])
        lines.append("/swapfile  none  swap  defaults  0  0")

    (TARGET / "etc/fstab").write_text("\n".join(lines) + "\n", encoding="utf-8")


def configure_system(args, disk: str, uefi: bool):
    progress(72, "Configuring user account, locale, Gemini AI, and bootloader...")

    (TARGET / "etc/hostname").write_text(f"{args.hostname}\n", encoding="utf-8")
    (TARGET / "etc/hosts").write_text(
        f"127.0.0.1 localhost\n::1 localhost\n127.0.1.1 {args.hostname}.localdomain {args.hostname}\n",
        encoding="utf-8",
    )
    (TARGET / "etc/vconsole.conf").write_text(f"KEYMAP={args.keymap}\n", encoding="utf-8")

    layouts = "us" if args.keymap == "us" else "us," + args.keymap
    # Keep US available for login when adding a non-Latin layout.
    xorg_kb_dir = TARGET / "etc/X11/xorg.conf.d"
    xorg_kb_dir.mkdir(parents=True, exist_ok=True)
    (xorg_kb_dir / "00-keyboard.conf").write_text(
        'Section "InputClass"\n'
        '        Identifier "system-keyboard"\n'
        '        MatchIsKeyboard "on"\n'
        f'        Option "XkbLayout" "{layouts}"\n'
        '        Option "XkbModel" "pc105"\n'
        '        Option "XkbOptions" "grp:alt_shift_toggle"\n'
        'EndSection\n',
        encoding="utf-8",
    )
    skel_cfg = TARGET / "etc/skel/.config"
    skel_cfg.mkdir(parents=True, exist_ok=True)
    language = args.locale.split("_")[0]
    (skel_cfg / "plasma-localerc").write_text(
        f"[Formats]\nLANG={args.locale}\n\n[Translations]\nLANGUAGE={language}\n")
    (skel_cfg / "kxkbrc").write_text(
        "[Layout]\n"
        "DisplayNames=,\n"
        f"LayoutList={layouts}\n"
        "LayoutLoopCount=-1\n"
        "Model=pc105\n"
        "Options=grp:alt_shift_toggle,grp_led:scroll\n"
        "ResetOldOptions=true\n"
        "SwitchMode=Global\n"
        "Use=true\n"
        f"VariantList={',' if args.keymap != 'us' else ''}\n",
        encoding="utf-8",
    )

    # Ensure system-wide zsh and inputrc navigation
    if (TARGET / "etc/skel/.zshrc").exists():
        (TARGET / "etc/zsh").mkdir(parents=True, exist_ok=True)
        shutil.copy2(TARGET / "etc/skel/.zshrc", TARGET / "etc/zsh/zshrc")

    for rel in ("home/gemini/Desktop/geminios-installer.desktop", "etc/skel/Desktop/geminios-installer.desktop",
                "usr/share/applications/geminios-installer.desktop", "usr/bin/gemini-installer",
                "usr/lib/geminios/install_backend.py", "usr/lib/geminios/install_checks.py", "usr/lib/geminios/languages.py",
                "etc/sddm.conf.d/20-autologin.conf", "etc/machine-id", "var/lib/dbus/machine-id"):
        (TARGET / rel).unlink(missing_ok=True)
    (TARGET / "etc/machine-id").touch()
    run(["chroot", str(TARGET), "passwd", "-l", "root"])

    grub_modules = "part_gpt part_msdos all_video png gfxterm video_fb"
    if uefi:
        # Firmware variables may be read-only or reset between VM boots.
        efi = f"grub-install --target=x86_64-efi --efi-directory=/boot/efi --modules='{grub_modules}' --recheck"
        grub_install_cmd = f"""{efi} --removable --no-nvram
test -s /boot/efi/EFI/BOOT/BOOTX64.EFI
{efi} --bootloader-id=GeminiOS || {efi} --bootloader-id=GeminiOS --no-nvram"""
    else:
        grub_install_cmd = f"grub-install --target=i386-pc --modules='{grub_modules}' --recheck {disk}"

    # Configure bridges offline. AUR builds only start on explicit package requests.
    sys.path.insert(0, str(TARGET / "usr/lib/gem"))
    from gem import set_repo_enabled
    from arch_bridge import ARCH_PACMAN_CONF_TEMPLATE
    conf = TARGET / "etc/gem/gem.conf"
    set_repo_enabled(conf, "arch", args.enable_arch or args.enable_aur)
    set_repo_enabled(conf, "aur", args.enable_aur)
    (conf.parent / "arch-pacman.conf").write_text(
        ARCH_PACMAN_CONF_TEMPLATE.format(mirror="https://geo.mirror.pkgbuild.com/$repo/os/$arch"))

    if args.username != "gemini":
        run(["chroot", str(TARGET), "userdel", "-r", "gemini"])
        run(["chroot", str(TARGET), "useradd", "-m", "-G", "wheel,audio,video,storage", "-s", "/bin/zsh", args.username])

    home_dir = TARGET / f"home/{args.username}"
    skel_dir = TARGET / "etc/skel"
    if skel_dir.exists() and home_dir.exists():
        run(["rsync", "-a", f"{skel_dir}/", f"{home_dir}/"])
        run(["chroot", str(TARGET), "chown", "-R", f"{args.username}:{args.username}", f"/home/{args.username}"])

    # Only the account created by this installation can opt into the installation count.
    (home_dir / ".geminios-installed").touch(mode=0o644)

    if args.api_key:
        sys.path.insert(0, "/usr/lib/geminid" if Path("/usr/lib/geminid/key_store.py").exists()
                           else str(Path(__file__).resolve().parents[1] / "geminid"))
        import key_store
        template = (TARGET / "etc/geminid/geminid.conf").read_text()
        profile = key_store.change(template, "add", "Основной", args.api_key)
        keyfile = home_dir / ".config/geminid/geminid.conf"
        user = home_dir.stat()
        key_store.save(keyfile, profile, owner=(user.st_uid, user.st_gid))
        if keyfile.stat().st_uid != user.st_uid or keyfile.stat().st_mode & 0o077:
            raise RuntimeError("Failed to protect the Gemini configuration")
        args.api_key = ""
    subprocess.run(["chroot", str(TARGET), "chpasswd"],
                   input=f"{args.username}:{args.password}\n", text=True, check=True)

    sddm_state_dir = TARGET / "var/lib/sddm"
    sddm_state_dir.mkdir(parents=True, exist_ok=True)
    state_file = sddm_state_dir / "state.conf"
    state_file.write_text(f"[Last]\nUser={args.username}\nSession=plasma.desktop\n")
    run(["chroot", str(TARGET), "chown", "sddm:sddm", "/var/lib/sddm", "/var/lib/sddm/state.conf"])
    theme = TARGET / "usr/share/sddm/themes/geminios/theme.conf.user"
    theme.write_text(f"[General]\ninitialUser={args.username}\n")

    chroot_script = f"""set -euo pipefail
ln -sf /usr/share/zoneinfo/{args.timezone} /etc/localtime
hwclock --systohc || true
sed -i 's/^#en_US.UTF-8/en_US.UTF-8/' /etc/locale.gen
sed -i 's/^#ru_RU.UTF-8/ru_RU.UTF-8/' /etc/locale.gen
sed -i 's/^#uk_UA.UTF-8/uk_UA.UTF-8/' /etc/locale.gen
locale-gen
echo "LANG={args.locale}" > /etc/locale.conf
systemctl enable systemd-timesyncd.service

# Standard disk initramfs with Plymouth OLED boot splash (removes geminios-live hook)
cat > /etc/mkinitcpio.conf <<'MKCONF'
MODULES=()
BINARIES=()
FILES=()
HOOKS=(base udev plymouth autodetect microcode modconf kms keyboard keymap consolefont block filesystems fsck)
MKCONF
mkinitcpio -P

# Configure GRUB2 with GeminiOS Dark theme + quiet splash and PNG module preloading
cat > /etc/default/grub <<'GRUBDEF'
GRUB_DEFAULT=0
GRUB_TIMEOUT=4
GRUB_DISTRIBUTOR="GeminiOS"
GRUB_CMDLINE_LINUX_DEFAULT="quiet splash loglevel=3 rd.udev.log_priority=3 vt.global_cursor_default=0"
GRUB_CMDLINE_LINUX=""
GRUB_GFXMODE=auto
GRUB_THEME="/boot/grub/themes/geminios/theme.txt"
GRUB_PRELOAD_MODULES="part_gpt part_msdos all_video png gfxterm"
GRUBDEF

rm -f /etc/grub.d/01_geminios_header
cat > /etc/grub.d/00_0_geminios_preloads <<'GRUBHEADER'
#!/bin/sh
cat <<'EOF'
insmod part_gpt
insmod part_msdos
insmod all_video
insmod gfxterm
insmod png
insmod jpeg
EOF
GRUBHEADER
chmod +x /etc/grub.d/00_0_geminios_preloads

{grub_install_cmd}
grub-mkconfig -o /boot/grub/grub.cfg
grub-script-check /boot/grub/grub.cfg
test -s /boot/vmlinuz-linux
test -s /boot/initramfs-linux.img
grep -q 'vmlinuz-linux' /boot/grub/grub.cfg
sync

"""
    progress(82, "Building disk initramfs & installing GRUB2 bootloader...")
    run(["arch-chroot", str(TARGET), "/bin/bash", "-c", chroot_script])


def cleanup_mounts():
    progress(96, "Unmounting target filesystems...")
    if TARGET.is_mount():
        run(["umount", "-R", str(TARGET)])


def main() -> int:
    parser = argparse.ArgumentParser(description="GeminiOS Disk Installation Backend")
    parser.add_argument("--disk", required=True, help="Target block device, e.g. /dev/vda or /dev/nvme0n1")
    parser.add_argument("--fs", choices=["ext4", "btrfs"], default="ext4")
    parser.add_argument("--swap-gb", type=swap_size, default=4)
    parser.add_argument("--username", required=True)
    parser.add_argument("--disk-seq", required=True)
    parser.add_argument("--locale", choices=LOCALES.values(), default="en_US.UTF-8")
    parser.add_argument("--hostname", default="geminios")
    parser.add_argument("--timezone", default="Europe/Kyiv")
    parser.add_argument("--keymap", choices=("us", "ru", "ua"), default="us")
    parser.add_argument("--enable-arch", action="store_true")
    parser.add_argument("--enable-aur", action="store_true")
    args = parser.parse_args()

    if os.geteuid() != 0:
        print("ERROR: install_backend.py must run as root.", file=sys.stderr)
        return 1

    lock = open("/run/geminios-installer.lock", "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        secrets = json.loads(sys.stdin.buffer.readline(8192))
        args.password, args.api_key = secrets["password"], secrets.get("api_key", "")
        if TARGET.is_mount() or TARGET.is_symlink():
            raise ValueError("Installation directory already in use")
        preflight(args)
        progress(4, "Verifying Live image before writing to disk...")
        digest = IMAGE.with_suffix(".sha256").read_text().split()[0]
        with IMAGE.open("rb") as fh:
            if hashlib.file_digest(fh, "sha256").hexdigest() != digest:
                raise ValueError("Damaged Live image. Check your installation media.")
        packages = prepare_packages()
        preflight(args)
    except (OSError, ValueError, KeyError, TypeError, IndexError, subprocess.SubprocessError) as exc:
        print(f"Preflight failed: {exc}", file=sys.stderr)
        return 1

    uefi = detect_uefi()
    try:
        p1, p2 = partition_and_format(args.disk, args.fs, uefi)
        mount_target(p1, p2, uefi)
        copy_rootfs()
        install_desktop(packages)
        write_fstab(p1, p2, args.fs, uefi, args.swap_gb)
        configure_system(args, args.disk, uefi)
    finally:
        cleanup_mounts()

    progress(100, "GeminiOS 2.2.2 installation complete!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
