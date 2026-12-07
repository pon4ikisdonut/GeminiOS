#!/usr/bin/env python3
"""Exercise desktop entry points offline, with an isolated home and no disk writes by the installer."""
import os
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
for d in ("installer", "integrations/center", "integrations/overlay", "integrations/oobe"):
    sys.path.insert(0, str(ROOT / "src" / d))


def main():
    with tempfile.TemporaryDirectory() as home:
        os.environ.update(HOME=home, XDG_RUNTIME_DIR=home, QT_QPA_PLATFORM="offscreen", QT_STYLE_OVERRIDE="Fusion")
        from PyQt6.QtWidgets import QApplication
        import center
        import gemini_installer
        import gemini_oobe
        import gemini_overlay

        app = QApplication([])
        dev = dict(name="vda", model="Test", type="disk", path="/dev/vda", diskseq="3",
                   ro=False, size=16 * 2**30, mountpoints=[None])
        with patch.object(gemini_installer, "disks", return_value=[dev]):
            installer = gemini_installer.GeminiInstaller()
            assert installer.disk_combo.currentData() is None
            installer.disk_combo.setCurrentIndex(1)
            installer.go_next()
            installer.user_edit.setText("alice")
            for field in (installer.pass_edit, installer.pass2_edit):
                field.setText("test password")
            installer.go_next()
            assert installer.stack.currentIndex() == 2
            assert "/dev/vda" in installer.confirm.placeholderText()
            assert "test password" not in installer.summary_lbl.text()
            installer.go_back()
            installer.go_back()
            installer.swap_combo.setCurrentIndex(1)
            assert installer.disk_combo.count() == 1

        oobe = gemini_oobe.GeminiOOBE()
        assert not oobe.gemma_cb.isChecked() and not oobe.aur_cb.isChecked()
        chat = gemini_overlay.GeminiSpotlightWindow(initial_prompt="clipboard draft")
        assert chat.worker is None and chat.input_edit.toPlainText() == "clipboard draft"
        original = chat.current_session_id
        chat._create_session("Another session")
        chat._on_search_history("Новый")
        chat.history_list.setCurrentRow(0)
        assert chat.current_session_id == original
        assert gemini_overlay.CHATS_FILE.stat().st_mode & 0o777 == 0o600

        dashboard = center.Center()
        from preferences import Google, Privacy, Software
        consent, google, software = Privacy(dashboard), Google(dashboard), Software(dashboard)
        assert not any(c.isChecked() for c in consent.checks.values())
        assert consent.country.findData("UA") >= 0
        consent.preview()
        consent.disable()
        dashboard.save_preference(False)
        assert center.MARKER.read_text() == "off"
        dashboard.save_preference(True)
        assert center.MARKER.read_text() == "on"
        for window in (installer, dashboard, oobe, chat, consent, google, software):
            window.show()
            app.processEvents()
            assert not window.grab().isNull()
        dashboard.proc.waitForFinished(30000)
        app.processEvents()
        assert "Linux" in dashboard.details.text()
        print("[PASS] Center, installer, first-run setup and Spotlight")


if __name__ == "__main__":
    main()
