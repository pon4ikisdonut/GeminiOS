#!/usr/bin/env python3
"""Produce deterministic gem update payloads from the ISO staging tree."""
import gzip
import hashlib
import json
from pathlib import Path
import re
import sys
import tarfile
import tomllib

REPO = Path(__file__).resolve().parents[1] / "geminios-repo"

# Only managed files are updated. Never redistribute Live credentials, the package
# database, first-boot state, local user settings, or machine-specific boot files.
PAYLOADS = {
    "geminios-core": ["usr/lib/gem", "usr/lib/geminios/material.py", "usr/lib/geminios/key_dialog.py", "usr/bin/gemini-update", "usr/share/geminios/release",
                      "usr/share/geminios/desktop-packages.list", "usr/share/bash-completion/completions/gem",
                      "etc/sysctl.d", "etc/systemd/system.conf.d", "etc/systemd/user.conf.d",
                      "boot/grub/themes/geminios"],
    "geminid": ["usr/lib/geminid", "usr/lib/systemd/user/geminid.service",
                "etc/xdg/autostart/geminios-watcher.desktop"],
    "gemini-cli": ["usr/bin/gemini", "usr/bin/gemini-doctor", "etc/profile.d"],
    "gemini-overlay": ["usr/bin/gemini-overlay", "usr/bin/gemini-clip", "usr/share/kio",
                       "usr/share/applications/geminios-overlay.desktop", "usr/share/applications/geminios-clip.desktop"],
    "gemini-oobe": ["usr/lib/geminios/gemini_oobe.py", "usr/lib/geminios/privacy.py",
                    "usr/lib/geminios/preferences.py", "etc/xdg/autostart/gemini-privacy.desktop", "usr/bin/gemini-center",
                    "usr/share/applications/gemini-oobe.desktop", "usr/share/applications/gemini-center.desktop",
                    "etc/xdg/autostart/gemini-center.desktop"],
    "geminios-plasma-m3": ["usr/share/" + x for x in ("color-schemes", "plasma", "wallpapers", "konsole", "icons")],
    "geminios-plymouth": ["usr/share/plymouth/themes/geminios"],
    "geminios-sddm": ["usr/share/sddm/themes/geminios"],
    "ollama-gemma": ["usr/share/geminios/ollama-gemma.info"],
}


def package(root, paths, output):
    files = []
    for name in paths:
        path = root / name
        if not path.exists():
            raise FileNotFoundError(path)
        files.extend(path.rglob("*") if path.is_dir() else [path])
    with output.open("wb") as raw, gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as gz:
        with tarfile.open(mode="w", fileobj=gz, format=tarfile.GNU_FORMAT) as archive:
            for path in sorted(files):
                if not path.is_file() or path.is_symlink():
                    continue
                name = path.relative_to(root).as_posix()
                info = tarfile.TarInfo(name)
                info.size = path.stat().st_size
                info.mode = 0o755 if name.startswith("usr/bin/") or name == "usr/lib/gem/gem.py" else 0o644
                with path.open("rb") as fh:
                    archive.addfile(info, fh)
    return hashlib.sha256(output.read_bytes()).hexdigest()


def main(root, version, out):
    out.mkdir(parents=True, exist_ok=True)
    checksums = []
    index = json.loads((REPO / "index.json").read_text())
    if set(index["packages"]) != set(PAYLOADS) or index["version"] != version:
        raise ValueError("Outdated gem index")
    for name, paths in PAYLOADS.items():
        meta = index["packages"][name]
        manifest = REPO / meta["manifest"]
        text = manifest.read_text()
        data = tomllib.loads(text)
        archive = out / f"{name}-{version}.tar.gz"
        if (data["package"]["name"] != name or data["package"]["version"] != version
                or meta["version"] != version or not data["source"]["url"].endswith(f"/v{version}/{archive.name}")):
            raise ValueError(f"Unexpected package identity: {name}")
        digest = package(root, paths, archive)
        checksums.append(f"{digest}  {archive.name}\n")
        text = re.sub(r'^sha256 = ".*"$', f'sha256 = "{digest}"', text, flags=re.M)
        manifest.write_text(text.rstrip() + "\n")
        meta["description"] = data["package"]["description"]
    (out / "SHA256SUMS.txt").write_text("".join(sorted(checksums)))
    (REPO / "index.json").write_text(json.dumps(index, ensure_ascii=False, indent=2) + "\n")
    print(f"Built {len(checksums)} packages in {out}")


if __name__ == "__main__":
    main(Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3]))
