import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src/installer"))
sys.path.insert(0, str(ROOT / "tools"))

import install_backend as backend
from check_iso_size import MAX_BYTES, check


class NetInstallTests(unittest.TestCase):
    def test_size_limit(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "test.iso"
            with path.open("wb") as f:
                for size in (0, MAX_BYTES + 1, 2**31):
                    f.truncate(size)
                    with self.assertRaises(ValueError):
                        check(path)
                f.truncate(MAX_BYTES)
                check(path)
        self.assertLess(MAX_BYTES, 2**31)

    def test_network_failure_and_swapped_disk_stop_before_partitioning(self):
        with tempfile.TemporaryDirectory() as tmp:
            image = Path(tmp) / "filesystem.squashfs"
            image.write_bytes(b"fixture")
            image.with_suffix(".sha256").write_text(backend.hashlib.sha256(b"fixture").hexdigest())
            for swapped in (False, True):
                with self.subTest(swapped=swapped), patch.object(backend, "IMAGE", image), \
                     patch.object(backend, "TARGET", Path(tmp)/"target"), patch.object(backend.os, "geteuid", return_value=0), \
                     patch.object(backend, "preflight", side_effect=[None, ValueError("disk changed")]) as preflight, \
                     patch.object(backend, "prepare_packages", side_effect=None if swapped else OSError("offline")) as prepare, \
                     patch.object(backend, "partition_and_format") as partition, \
                     patch.object(sys, "argv", ["install", "--disk", "/dev/vda", "--disk-seq", "5", "--username", "alice"]), \
                     patch.object(sys, "stdin") as stdin, patch.object(backend, "open", create=True) as lock:
                    stdin.buffer = io.BytesIO(json.dumps({"password":"test-only"}).encode())
                    with tempfile.TemporaryFile() as fd:
                        lock.return_value = fd
                        self.assertEqual(backend.main(), 1)
                    prepare.assert_called_once()
                    self.assertEqual(preflight.call_count, 2 if swapped else 1)
                    partition.assert_not_called()

    def test_package_cache_required(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(backend, "CACHE", Path(tmp)), \
             patch.object(backend, "LIST", Path(tmp)/"packages"), patch.object(backend, "run") as run, \
             patch.object(backend.subprocess, "check_output", return_value="test.pkg.tar.zst 10\n"):
            backend.LIST.write_text("plasma-desktop sddm firefox kio-gdrive kate")
            with self.assertRaisesRegex(ValueError, "Missing package"):
                backend.prepare_packages()
            (Path(tmp)/"test.pkg.tar.zst").write_bytes(b"test")
            self.assertIn("kate", backend.prepare_packages())
            self.assertEqual(run.call_args.args[0][:2], ["pacman", "-Suw"])
