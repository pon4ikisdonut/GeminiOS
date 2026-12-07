#!/usr/bin/env python3
"""Exercise desktop entry points offline, with an isolated home and no disk writes by the installer."""
import json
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
            installer.swap.setValue(8)
            assert installer.disk_combo.count() == 1

            installer.locale_combo.setCurrentIndex(1)
            assert installer.next_btn.text().startswith("Далее")
            assert installer.keymap_combo.currentData() == "ru"
            installer.locale_combo.setCurrentIndex(2)
            assert installer.next_btn.text().startswith("Далі")
            assert installer.keymap_combo.currentData() == "ua"
            installer.swap.setValue(3)
            assert installer.disk_combo.count() == 2
            installer.disk_combo.setCurrentIndex(1)
            installer.go_next()
            installer.user_edit.setText("alice")
            installer.pass_edit.setText("123456")
            installer.pass2_edit.setText("123456")
            installer.go_next()
            assert "3 GiB" in installer.summary_lbl.text()
            assert not installer.next_btn.isEnabled()
            installer.confirm.setText("/dev/vda")
            assert installer.next_btn.isEnabled()
            installer.locale_combo.setCurrentIndex(0)
            assert installer.confirm.text() == ""
            assert installer.user_edit.text() == "alice"
            installer.move_to(3)
            installer._on_progress(38, "raw log")
            assert "Plasma" in installer.status_lbl.text()
            installer._on_done(True, "")
            assert not installer.finish_btn.isHidden() and not installer.reboot_btn.isHidden()
            assert "ISO" in installer.status_lbl.text()
            installer.reset_wizard()

        import key_dialog
        stored = {"ok": True, "active": "Основной", "names": ["Основной"]}
        with patch.object(key_dialog, "request", return_value=stored) as manager:
            dialog = key_dialog.KeyDialog()
            assert "Основной" in dialog.status.text() and not dialog.secret.text()
            dialog.name.setText("Work")
            dialog.secret.setText("test-credential")
            manager.return_value = {"ok": True, "active": "Work", "names": ["Основной", "Work"]}
            dialog.add.click()
            assert manager.call_args.args[1]["action"] == "add"
            assert dialog.saved.currentText() == "Work" and not dialog.secret.text()
            dialog.saved.setCurrentIndex(0)
            assert dialog.activate.isEnabled()
            dialog.activate.click()
            assert manager.call_args.args[1] == {"action": "select", "name": "Основной"}
            dialog.reject()

        oobe = gemini_oobe.GeminiOOBE()
        with patch.object(gemini_oobe, "api_request", return_value=stored):
            oobe.go_next()
            assert "Основной" in oobe.key_status.text() and not hasattr(oobe, "key_input")
            oobe.go_back()
        assert not oobe.gemma_cb.isChecked() and not oobe.aur_cb.isChecked()
        # 2.1.0 stored only a list of chats, without the active ID, mode or model.
        legacy = Path(home) / "legacy.json"
        messages = [{"role": "user", "content": "Привет", "time": "12:00"},
                    {"role": "assistant", "content": "Ответ", "backend": "gemma-local"}]
        legacy.write_text(json.dumps({"chats": [{"id": "chat_1", "title": "Диалог",
                                                "created_at": 123, "messages": messages}]}))
        with patch.object(gemini_overlay, "CHATS_FILE", legacy):
            migrated = gemini_overlay.GeminiSpotlightWindow()
            assert migrated.current_session_id == "chat_1" and migrated.current()["local_context"]
            migrated.pin()
            saved = json.loads(legacy.read_text())
            assert saved["active"] == "chat_1" and saved["chats"][0]["messages"] == messages
            assert saved["chats"][0]["pinned"]
            migrated.deleteLater()
        chat = gemini_overlay.GeminiSpotlightWindow(initial_prompt="clipboard draft")
        assert chat.worker is None and chat.input_edit.toPlainText() == "clipboard draft"
        original = chat.current_session_id
        chat._create_session("Another session")
        chat._on_search_history("Новый")
        chat.history_list.setCurrentRow(0)
        assert chat.current_session_id == original
        assert gemini_overlay.CHATS_FILE.stat().st_mode & 0o777 == 0o600

        from PyQt6.QtWidgets import QMessageBox
        from PyQt6.QtTest import QTest
        chat.search_box.clear()
        chat.config = {"cloud_configured":True, "cloud_model":"gemini-test",
                       "pro_model":"gemini-pro-test", "fallback_model":"gemma3:4b","fallback_enabled":True}
        chat.populate_models()
        chat.choose_model(chat.models.findData("local:gemma3:4b"))
        chat.input_edit.setPlainText("локальный запрос")
        with patch.object(gemini_overlay, "api_request", return_value={
                "ok":True,"backend":"gemma-local","response":"**Приватный ответ**"}) as request:
            chat.on_send()
            for i in range(100):
                if not chat.worker:
                    break
                QTest.qWait(10)
            assert not chat.worker
            payload = request.call_args.args[1]
            assert payload["model"] == "gemma3:4b" and payload["prefer"] == "local"
            assert payload["messages"] == []
            assert len(chat.current()["messages"]) == 2
            chat.choose_model(chat.models.findData("cloud:gemini-test"))
            chat.input_edit.setPlainText("не отправлять")
            with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.No):
                chat.on_send()
            assert request.call_count == 1
            chat.config["cloud_configured"] = False
            with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.No):
                chat.on_send()
            assert request.call_count == 1, "Cached service status must not bypass consent"
            chat.pin()
            assert chat.current()["pinned"]
            chat.on_new_chat()
            chat.search_box.setText("Приватный")
            assert chat.history_list.count() == 1
            chat.history_list.setCurrentRow(0)
            assert chat.current_session_id == original
            assert chat.input_edit.toPlainText() == "не отправлять"
            assert chat.models.currentData() == "cloud:gemini-test"
            with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
                chat.remove("delete")
            assert original not in {s["id"] for s in chat.sessions}
            assert "Приватный ответ" not in gemini_overlay.CHATS_FILE.read_text()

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
