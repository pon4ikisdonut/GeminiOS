import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile
import threading
import tomllib
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
for directory in ("gem", "geminid", "installer"):
    sys.path.insert(0, str(ROOT / "src" / directory))

import gem
import geminid
import gemini_client
import install_checks as checks
import install_backend as installer
from agent import extract_json_plan


class InstallerTests(unittest.TestCase):
    def setUp(self):
        self.disk = dict(type="disk", path="/dev/vda", diskseq="42", ro=False,
                         size=16 * checks.GIB, mountpoints=[None])

    def test_disk_eligibility(self):
        self.assertFalse(checks.rejection(self.disk, 4))
        self.assertTrue(checks.rejection(self.disk, 8))
        for fields in (dict(ro=True), dict(path="/dev/vda1"), dict(diskseq=None),
                       dict(mountpoints=["/"]), dict(children=[dict(type="part", mountpoints=["[SWAP]"])]),
                       dict(children=[dict(type="part", mountpoints=["/run/geminios/medium"])]),
                       dict(children=[dict(type="part", mountpoints=[None], children=[{"type": "lvm"}])])):
            with self.subTest(fields=fields):
                self.assertTrue(checks.rejection(self.disk | fields, 0))

    def test_changed_device_is_rejected(self):
        from types import SimpleNamespace
        args = SimpleNamespace(username="gemini", hostname="pc", timezone="UTC", password="my password",
                               api_key="", disk="/dev/vda", disk_seq="43", swap_gb=4)
        with patch.object(checks, "IMAGE") as medium, patch.object(checks, "disks", return_value=[self.disk]):
            medium.is_file.return_value = True
            medium.parents[1].is_mount.return_value = True
            with self.assertRaisesRegex(ValueError, "replaced"):
                checks.preflight(args)
            args.disk_seq = "42"
            checks.preflight(args)

    def test_partition_naming(self):
        for disk, part in [("sda", "sda2"), ("nvme0n1", "nvme0n1p2"), ("mmcblk0", "mmcblk0p2")]:
            self.assertEqual(installer.partition_path("/dev/" + disk, 2), "/dev/" + part)

    def test_input_validation(self):
        valid = ["alice", "aurora-pc", "long password", "Europe/Kyiv", "key_123"]
        checks.validate_user(*valid)
        for i, bad in [(0, "root"), (0, "../bad"), (1, "-pc"), (2, "short"), (2, "longname\nroot:x"),
                       (3, "UTC; reboot"), (3, "Europe/Unknown"), (4, 'x"\n[daemon]')]:
            with self.subTest(value=bad), self.assertRaises(ValueError):
                args = valid.copy()
                args[i] = bad
                checks.validate_user(*args)

    def test_fstab_swap_and_efi(self):
        with tempfile.TemporaryDirectory() as d, patch.object(installer, "TARGET", Path(d)), \
             patch.object(installer, "run") as run, patch.object(installer, "get_uuid", side_effect=["ROOT", "EFI"]):
            (Path(d) / "etc").mkdir()
            installer.write_fstab("a", "b", "btrfs", True, 4)
            self.assertEqual(run.call_args.args[0][:3], ["btrfs", "filesystem", "mkswapfile"])
            text = (Path(d) / "etc/fstab").read_text()
            self.assertIn("UUID=EFI  /boot/efi", text)
            self.assertIn("UUID=ROOT  /  btrfs", text)
            self.assertIn("/swapfile", text)

    def test_reinstall_removes_old_signatures_before_format(self):
        for uefi, fs in ((True, "btrfs"), (False, "ext4")):
            with self.subTest(uefi=uefi, fs=fs), patch.object(installer, "run") as run, \
                    patch.object(installer, "get_uuid", return_value="fresh") as uuid:
                disk = "/dev/nvme0n1"
                p1, p2 = installer.partition_and_format(disk, fs, uefi)
                commands = [call.args[0] for call in run.call_args_list]
                clean = commands.index(["wipefs", "--all", p1, p2])
                self.assertGreater(clean, commands.index(["partprobe", disk]))
                self.assertTrue(all(i > clean for i, cmd in enumerate(commands)
                                    if cmd[0].startswith("mkfs.")))
                self.assertEqual([c.args[0] for c in uuid.call_args_list], [p2, p1] if uefi else [p2])

    def test_reinstall_rejects_ambiguous_uuid(self):
        with patch.object(installer, "run"), patch.object(installer.subprocess, "run") as probe:
            probe.return_value.returncode = 8
            with self.assertRaisesRegex(RuntimeError, "No filesystem UUID"):
                installer.partition_and_format("/dev/vda", "btrfs", False)
            self.assertIn("-p", probe.call_args.args[0])

    def test_no_live_privilege_policy_or_secret_arguments(self):
        gui = (ROOT / "src/installer/gemini_installer.py").read_text()
        for flag in ("--password", "--api-key"):
            self.assertNotIn(flag, gui)
        build = (ROOT / "build.sh").read_text()
        for name in ("panic-guard", "activation_watermark", "org.geminios.installer.policy", "IgnorePkg"):
            self.assertNotIn(name, build)


class AssistantTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.path = Path(cls.tmp.name) / "config"
        shutil.copy(ROOT / "src/geminid/geminid.conf", cls.path)
        cls.state = geminid.DaemonState(cls.path)
        cls.env = patch.dict(os.environ, {"XDG_RUNTIME_DIR": cls.tmp.name, "GEMINI_API_KEY": ""})
        cls.env.start()
        sock = Path(gemini_client.socket_path())
        sock.parent.mkdir()
        cls.server = geminid.Server(str(sock), geminid.make_handler(cls.state))
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()
        cls.env.stop()
        cls.tmp.cleanup()

    def test_config_is_private_and_validated(self):
        request = gemini_client.request
        self.assertTrue(request("/v1/config", {"api_key": "example-key"})["ok"])
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)
        self.assertNotIn("example-key", str(request("/v1/status")))
        before = self.path.read_bytes()
        self.assertFalse(request("/v1/config", {"api_key": 'a"\n[x]'})["ok"])
        self.assertEqual(before, self.path.read_bytes())
        self.assertTrue(request("/v1/config", {"api_key": ""})["ok"])

    def test_no_execution_route(self):
        result = gemini_client.request("/v1/agent/execute", {"cmd": "true", "confirmed": True})
        self.assertEqual(result["response"], "Unknown endpoint")

    def test_bad_chat_and_local_only(self):
        for body in ([], {"prompt": "hello", "messages": [1]}, {"prompt": "x", "prefer": "bad"}):
            self.assertFalse(gemini_client.request("/v1/chat", body)["ok"])
        with patch.object(self.state.backend, "call_gemini_api") as cloud:
            result = gemini_client.request("/v1/chat", {"prompt": "hello", "prefer": "local"})
            self.assertFalse(result["ok"])
            cloud.assert_not_called()

    def test_plan_limits(self):
        self.assertEqual(extract_json_plan("unreadable {broken}")["steps"], [])
        self.assertEqual(extract_json_plan("null")["steps"], [])
        steps = [{"cmd": "uname"}] * 12
        with patch.object(self.state.backend, "generate", return_value={
                "ok": True, "response": json.dumps({"steps": steps})}):
            result = gemini_client.request("/v1/agent/plan", {"goal": "diagnose"})
            self.assertEqual(len(result["plan"]["steps"]), 8)

    def test_cli_health(self):
        result = subprocess.run([sys.executable, ROOT / "src/integrations/cli/gemini_cli.py", "status"],
                                capture_output=True, text=True, check=True)
        self.assertIn("agent_enabled", json.loads(result.stdout))


class PackageTests(unittest.TestCase):
    def test_invalid_archives_rejected_before_write(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "link").symlink_to(root)
            for name in ("../escape", "/tmp/absolute", "./etc/passwd", "etc/sudoers.d/file", "link/bad", "symlink"):
                path = root / "test.tar"
                with tarfile.open(path, "w") as tf:
                    tf.addfile(tarfile.TarInfo("early"))
                    info = tarfile.TarInfo(name)
                    if name == "symlink":
                        info.type = tarfile.SYMTYPE
                        info.linkname = "/etc"
                    tf.addfile(info)
                with self.subTest(name=name), self.assertRaises(ValueError):
                    gem.unpack_archive(path, root)
                self.assertFalse((root / "early").exists())

    def test_local_repository_install_and_digest_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config = root / "gem.conf"
            config.write_text(f'[core]\ndb_dir = "{root}/db"\ncache_dir = "{root}/cache"\nroot_dir = "{root}"\n')
            pm = gem.GemPackageManager(config)
            pm._ensure_dirs()
            archive = root / "demo.tar"
            with tarfile.open(archive, "w") as tf:
                tf.addfile(tarfile.TarInfo("usr/share/demo"))
            package = {"name": "demo", "version": "2.0.0", "url": archive.as_uri(), "sha256": "0" * 64}
            with patch.object(pm, "_load_index", return_value={"packages": {"demo": package}}):
                self.assertEqual(pm._install_native_package("demo"), 1)
                self.assertFalse((root / "usr/share/demo").exists())
                package["sha256"] = hashlib.sha256(archive.read_bytes()).hexdigest()
                self.assertEqual(pm._install_native_package("demo"), 0)
                self.assertTrue((root / "usr/share/demo").exists())
                self.assertEqual(pm.get_installed_package("demo")["files"], ["/usr/share/demo"])

    def test_regular_file(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            path = root / "test.tar"
            with tarfile.open(path, "w") as tf:
                info = tarfile.TarInfo("usr/bin/test")
                info.mode = 0o4777
                info.size = 4
                tf.addfile(info, io.BytesIO(b"test"))
            self.assertEqual(gem.unpack_archive(path, root), ["/usr/bin/test"])
            self.assertEqual((root / "usr/bin/test").read_bytes(), b"test")
            self.assertEqual((root / "usr/bin/test").stat().st_mode & 0o7777, 0o755)

    def test_versions(self):
        self.assertTrue(gem.newer("2.0.10", "2.0.9"))
        self.assertFalse(gem.newer("1.0.1", "2.0.0"))
        self.assertFalse(gem.newer("2.0.0", "2.0.0"))

    def test_manifests(self):
        repo = ROOT / "geminios-repo"
        index = json.loads((repo / "index.json").read_text())
        version = index["version"]
        self.assertIn('VERSION_ID="' + version.split("-")[0] + '"', (ROOT / "config/os-release").read_text())
        self.assertEqual(set(index["packages"]), set(gem.SYSTEM_COMPONENTS))
        for name, meta in index["packages"].items():
            manifest = tomllib.loads((repo / meta["manifest"]).read_text())
            self.assertEqual(manifest["package"]["version"], version)
            self.assertEqual(meta["version"], version)
            archive = f"{name}-{version}.tar.gz"
            self.assertTrue(manifest["source"]["url"].endswith("/" + archive))
            path = ROOT / "out/repo-releases" / version / archive
            if path.exists():
                self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), manifest["source"]["sha256"])
                with tempfile.TemporaryDirectory() as d:
                    files = gem.unpack_archive(path, Path(d))
                    self.assertTrue(all(f.startswith(("/usr/", "/boot/", "/etc/")) for f in files))
