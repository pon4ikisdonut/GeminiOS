"""Regression coverage for ISO-first boot and account-scoped Gemini credentials."""
from pathlib import Path
import json
import os
import sys
import tempfile
import tomllib
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src/geminid"))
import geminid
import key_store


class Reinstall(unittest.TestCase):
    def test_disk_boot_precedes_install_entry(self):
        script = (ROOT / "build.sh").read_text()
        self.assertIn("--set=gemini_root /etc/geminios-release", script)
        self.assertLess(script.index("set default=gemini-disk"), script.index("Install or reinstall GeminiOS"))
        for part in ("vmlinuz-linux", "initramfs-linux.img", "grub/grub.cfg"):
            self.assertIn("/boot/" + part, script)
        backend = (ROOT / "src/installer/install_backend.py").read_text()
        self.assertIn("--removable --no-nvram", backend)
        self.assertIn("test -s /boot/efi/EFI/BOOT/BOOTX64.EFI", backend)
        self.assertIn("grub-script-check /boot/grub/grub.cfg", backend)


class Keys(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "geminid/geminid.conf"
        self.template = (ROOT / "src/geminid/geminid.conf").read_text()
        env = patch.dict(os.environ, {"GEMINI_API_KEY": ""})
        env.start()
        self.addCleanup(env.stop)

    def test_installer_to_daemon_and_multiple_keys(self):
        key_store.save(self.path, key_store.change(self.template, "add", "Основной", "synthetic-install"))
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.path.parent.stat().st_mode & 0o777, 0o700)
        state = geminid.DaemonState(self.path)
        self.assertEqual(state.backend.get_api_key(), "synthetic-install")
        reply = state.manage_key("add", "Work", "synthetic-second")
        self.assertNotIn("synthetic", json.dumps(reply))
        self.assertEqual(state.backend.get_api_key(), "synthetic-second")
        state.update_config(fallback_enabled=True)
        state.manage_key("select", "Основной")
        state = geminid.DaemonState(self.path)
        self.assertEqual(state.backend.get_api_key(), "synthetic-install")
        self.assertTrue(state.backend.config["fallback"]["enabled"])
        state.update_config(api_key="synthetic-replacement")
        self.assertNotIn("synthetic-install", self.path.read_text())
        state.manage_key("delete", "Основной")
        self.assertEqual(state.backend.get_api_key(), "")
        state.manage_key("select", "Work")
        self.assertEqual(state.backend.get_api_key(), "synthetic-second")
        self.assertNotIn("synthetic-replacement", self.path.read_text())

    def test_legacy_key_and_invalid_edits(self):
        legacy = self.template.replace('api_key = ""', 'api_key = "legacy-token"')
        key_store.save(self.path, legacy)
        state = geminid.DaemonState(self.path)
        self.assertEqual(state.backend.get_api_key(), "legacy-token")
        for op, name, value in [("select", "missing", None), ("add", "Основной", "new"),
                                ("add", "other", 'a"\n[b]'), ("add", "foo\n", "new"),
                                ("add", "AIzaNotAName", "new")]:
            with self.assertRaises(ValueError):
                state.manage_key(op, name, value)
        self.assertEqual(self.path.read_text(), legacy)
        state.manage_key("add", "Work", "another-key")
        self.assertEqual(self.path.read_text().count("legacy-token"), 1)
        state.manage_key("select", "Основной")
        self.assertEqual(key_store.selected(tomllib.loads(self.path.read_text())), "legacy-token")
