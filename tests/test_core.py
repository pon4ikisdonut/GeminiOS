import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src/integrations/system"))
import privacy
import update


class Consent(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        d = Path(tmp.name)
        paths = patch.multiple(privacy, DIR=d, PREFS=d/'choices', STATE=d/'state',
                               LIVE=d/'live', INSTALL=d/'installation')
        paths.start()
        self.addCleanup(paths.stop)

    def test_no_network_without_consent(self):
        with patch.object(privacy, "request") as req:
            for val in ({}, {"cpu": "true"}, {"cpu": 1}, {"unknown": True}, {"installation": True}):
                privacy.write(privacy.PREFS, val)
                privacy.send()
            privacy.PREFS.write_text("broken")
            privacy.send()
            privacy.configure({"profile": True})
            with patch.object(Path, "is_mount", return_value=True):
                privacy.send(True)
            req.assert_not_called()

    def test_only_selected(self):
        with patch.object(privacy, "cpu") as cpu, patch.object(privacy, "failures") as failures:
            self.assertEqual(privacy.snapshot({"country": True, "code":"UA"}), {"country":"UA"})
            cpu.assert_not_called()
            failures.assert_not_called()
        privacy.INSTALL.touch()
        self.assertEqual(privacy.snapshot({"installation":True}), {"installation":True})
        with self.assertRaises(ValueError):
            privacy.configure({"country":True, "code":"Kyiv"})

    def test_private_daily_and_revocation(self):
        privacy.configure({"profile":True})
        with patch.object(privacy, "request", side_effect=[{"localId":"abc","idToken":"short","refreshToken":"long"},{}]) as req:
            privacy.send()
            self.assertEqual(req.call_args.args, (privacy.DOCS + "abc", {"fields":{"profile":{"booleanValue":True}}}, "short"))
            self.assertEqual(privacy.STATE.stat().st_mode & 0o777, 0o600)
            privacy.send()
            privacy.configure({})
            privacy.send(True)
            self.assertEqual(req.call_count, 2)
            self.assertFalse(privacy.STATE.exists())

    def test_revocation_during_signin(self):
        def revoke(url, payload):
            privacy.configure({})
            return {"localId":"abc","idToken":"short","refreshToken":"long"}
        privacy.configure({"profile":True})
        with patch.object(privacy, "request", side_effect=revoke) as req:
            privacy.send()
            self.assertEqual(req.call_count, 1)
            self.assertFalse(privacy.STATE.exists())


class Upgrade(unittest.TestCase):
    def test_channel_and_package_revision(self):
        self.assertGreater(update.version("2.0.0-2"), update.version("2.0.0"))
        self.assertGreater(update.version("2.1.0"), update.version("2.0.0-2"))
        for bad in ("3.0.0", "1.2.3", "2.1.1/../etc", "2.1.0-x"):
            with self.assertRaises(ValueError):
                update.version(bad)

    def test_rollback(self):
        with tempfile.TemporaryDirectory() as d:
            t=Path(d)
            old, new = t/"old", t/"new"
            old.mkdir()
            new.mkdir()
            (old/"a").write_text("original")
            for name in "abc":
                (new/name).write_text("updated")
            original = update.replace
            def fail(src, dst):
                if src.name == "c":
                    raise OSError("out of space")
                original(src,dst)
            with patch.object(update, "replace", side_effect=fail), self.assertRaises(OSError):
                update.apply(new, t/"backup", old)
            self.assertEqual((old/"a").read_text(), "original")
            self.assertFalse((old/"b").exists())

    def test_complete_upgrade(self):
        version = (ROOT / "config/package-version").read_text().strip()
        archives = ROOT / "out/repo-releases" / version
        if not archives.exists():
            self.skipTest("run bash build.sh --repo-tarballs first")
        def local(url, *args):
            name = url.split("/")[-1]
            if name.endswith(".tar.gz"):
                return (archives / name).read_bytes()
            return (ROOT / "geminios-repo" / ("packages" if name.endswith(".toml") else "") / name).read_bytes()
        with tempfile.TemporaryDirectory() as d, patch.object(update, "fetch", side_effect=local):
            t = Path(d)
            root = update.stage(t, update.latest())
            update.apply(root, t/"backup", t/"dest")
            self.assertEqual((t/"dest/etc/os-release").read_text(), (ROOT/"config/os-release").read_text())
            self.assertEqual(len(list((t/"dest/var/lib/gem/installed").glob("*.json"))), 9)
            self.assertTrue((t/"dest/usr/bin/gemini-update").stat().st_mode & 0o111)

    def test_mixed_release(self):
        index = json.loads((ROOT/"geminios-repo/index.json").read_text())
        index["packages"]["geminid"]["version"] = "2.9.9"
        with patch.object(update, "fetch", return_value=json.dumps(index).encode()), self.assertRaises(ValueError):
            update.latest()
