"""Enforce a margin below GitHub's exclusive 2 GiB per-asset limit."""
from pathlib import Path
import sys

MAX_BYTES = 1900 * 1024**2


def check(path):
    size = path.stat().st_size
    if not 0 < size <= MAX_BYTES:
        raise ValueError(f"{path.name}: {size} bytes; expected 1..{MAX_BYTES}. Move packages to the download list.")
    print(f"NetInstall size: {size / 2**20:.1f} MiB / {MAX_BYTES / 2**20:.0f} MiB")


if __name__ == "__main__":
    check(Path(sys.argv[1]))
