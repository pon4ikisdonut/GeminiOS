#!/usr/bin/python3 -I
"""Update Arch and apply one complete, verified GeminiOS 2.x component set."""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
import urllib.request

sys.path.insert(0, "/usr/lib/gem" if Path("/usr/lib/gem/gem.py").is_file() else str(Path(__file__).resolve().parents[2]/"gem"))
from gem import SYSTEM_COMPONENTS, unpack_archive, safe_path

REPO = "pon4ikisdonut/geminios-repo"
BASE = f"https://raw.githubusercontent.com/{REPO}/2.x"
DB = Path("/var/lib/gem/installed")
SHARE = Path("/usr/share/geminios")
LIVE = Path("/run/geminios/medium")
GOOGLE = ["kaccounts-integration", "kaccounts-providers", "kio-gdrive"]


def version(value):
    if not re.fullmatch(r"2\.\d+\.\d+(?:-\d+)?", value):
        raise ValueError("Ожидается выпуск из ветки 2.x")
    base, _, rev = value.partition("-")
    return (*map(int, base.split(".")), int(rev or 1))


def fetch(url, limit=4 << 20):
    req = urllib.request.Request(url, headers={"User-Agent": "GeminiOS-Updater/2"})
    with urllib.request.urlopen(req, timeout=45) as r:
        data = r.read(limit + 1)
        if not r.url.startswith("https://") or len(data) > limit:
            raise ValueError("Недопустимый ответ сервера")
        return data


def latest():
    packages = json.loads(fetch(BASE + "/index.json"))["packages"]
    versions = {packages[k]["version"] for k in SYSTEM_COMPONENTS}
    if len(versions) != 1:
        raise ValueError("Публикация обновления ещё не завершена")
    target = versions.pop()
    version(target)
    return target


def stage(tmp, target):
    version(target)
    root = tmp / "new"
    root.mkdir()
    seen = set()
    for name in SYSTEM_COMPONENTS:
        print("Проверка", name, flush=True)
        meta = tomllib.loads(fetch(f"{BASE}/packages/{name}.gem.toml").decode())
        source = meta["source"]
        url = f"https://github.com/{REPO}/releases/download/v{target}/{name}-{target}.tar.gz"
        if (meta["package"]["name"], meta["package"]["version"], source["url"]) != (name, target, url):
            raise ValueError("Несогласованный манифест " + name)
        payload = fetch(url, 128 << 20)
        if hashlib.sha256(payload).hexdigest() != source["sha256"]:
            raise ValueError("Ошибка SHA-256 " + name)
        archive = tmp / name
        archive.write_bytes(payload)
        files = unpack_archive(archive, root)
        if seen.intersection(files) or any(not f.startswith(("/usr/", "/etc/", "/boot/grub/themes/")) for f in files):
            raise ValueError("Конфликт путей в " + name)
        seen.update(files)
        record = dict(name=name, version=target, description=meta["package"]["description"],
                      depends=meta["package"].get("depends", []), files=files, repo="geminios-main", is_system=True)
        db = root / "var/lib/gem/installed"
        db.mkdir(parents=True, exist_ok=True)
        (db / (name + ".json")).write_text(json.dumps(record, ensure_ascii=False))
    release = root / "usr/share/geminios/release"
    if (release / "package-version").read_text().strip() != target:
        raise ValueError("Неверная версия сборки")
    if f'VERSION_ID="{target.split("-")[0]}"' not in (release / "os-release").read_text().splitlines():
        raise ValueError("Неверная версия системы")
    for name in ("os-release", "geminios-release"):
        shutil.copyfile(release / name, root / "etc" / name)
    return root


def replace(src, dst):
    dst.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=dst.parent, delete=False) as f:
        tmp = Path(f.name)
    try:
        shutil.copy2(src, tmp)
        os.replace(tmp, dst)
    finally:
        tmp.unlink(missing_ok=True)


def apply(root, backup, dest=Path("/")):
    changes = []
    for src in sorted(root.rglob("*")):
        if src.is_dir():
            continue
        name = str(src.relative_to(root))
        if name in ("etc/os-release", "etc/geminios-release"):
            dst = dest / name
            if dst.resolve() != dst.absolute():
                raise ValueError("Недопустимая ссылка " + name)
        else:
            dst = safe_path(dest, name)
        old = None
        if dst.exists():
            if not dst.is_file():
                raise ValueError(name)
            old = backup / name
            old.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(dst, old)
        changes.append((src, dst, old))
    done = []
    try:
        for src, dst, old in changes:
            replace(src, dst)
            done.append((dst, old))
    except BaseException:
        for dst, old in reversed(done):
            if old is None:
                dst.unlink(missing_ok=True)
            else:
                replace(old, dst)
        raise


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["check", "upgrade", "desktop", "google"], default="upgrade", nargs="?")
    action = parser.parse_args().action
    if action == "check":
        print("GeminiOS 2.x ·", latest())
        return
    if os.geteuid() or LIVE.is_mount():
        raise SystemExit("Запустите через sudo в установленной GeminiOS.")
    os.environ["PATH"] = "/usr/bin:/usr/sbin"
    with open("/run/gemini-update.lock", "w") as lock, tempfile.TemporaryDirectory(dir="/var/tmp") as folder:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        tmp = Path(folder)
        update = None
        extras = []
        if action == "upgrade":
            target = latest()
            installed = [version(json.loads((DB / (k + ".json")).read_text())["version"]) for k in SYSTEM_COMPONENTS]
            if max(installed) > version(target):
                raise ValueError("Сервер предлагает более старую сборку")
            print("GeminiOS · доступная сборка", target)
            if min(installed) < version(target):
                update = stage(tmp, target)
        elif action == "desktop":
            extras = (SHARE / "desktop-packages.list").read_text().split()
        elif action == "google":
            extras = GOOGLE
        if extras:
            print("Дополнительные пакеты:", " ".join(extras))
        if input("Обновить пакеты Arch и применить выбранные изменения? [y/N] ").strip().lower() not in ("y", "yes", "д", "да"):
            return
        subprocess.run(["pacman", "-Syu", "--needed", *extras], check=True)
        if update:
            apply(update, tmp / "backup")
        if action == "desktop":
            (Path("/var/lib/gem") / "desktop-installed").touch()
        print("Готово. После обновления ядра или компонентов перезагрузите компьютер.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError, EOFError) as error:
        sys.exit(f"Обновление не завершено: {error}")
