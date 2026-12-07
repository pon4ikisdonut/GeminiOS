#!/usr/bin/env python3
"""GeminiOS 2.2.2 NetInstall wizard."""

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from zoneinfo import available_timezones

from PyQt6.QtCore import Qt, QThread, pyqtSignal
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

BACKEND_PATH = "/usr/lib/geminios/install_backend.py"
sys.path.insert(0, str(Path(BACKEND_PATH).parent))
if not Path(BACKEND_PATH).exists():
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "integrations/system"))
from install_checks import GIB, LOCALES, disks, rejection, validate_user
from languages import STRINGS
from material import Choice, STYLE, Orbit, button, label, role


class InstallWorker(QThread):
    progress_sig = pyqtSignal(int, str)
    log_sig = pyqtSignal(str)
    done_sig = pyqtSignal(bool, str)

    def __init__(self, cmd, secrets):
        super().__init__()
        self.cmd = cmd
        self.secrets = secrets

    def run(self):
        try:
            proc = subprocess.Popen(
                self.cmd,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
            )
            proc.stdin.write(json.dumps(self.secrets) + "\n")
            proc.stdin.close()
            self.secrets.clear()
            assert proc.stdout is not None
            for line in proc.stdout:
                s = line.rstrip()
                if s.startswith("PROGRESS:"):
                    parts = s.split(":", 2)
                    if len(parts) == 3:
                        self.progress_sig.emit(int(parts[1]), parts[2])
                else:
                    self.log_sig.emit(s)
            rc = proc.wait()
            if rc == 0:
                self.done_sig.emit(True, "GeminiOS 2.2.2 has been installed successfully!")
            else:
                self.done_sig.emit(False, f"Installer exited with code {rc}. Check log above.")
        except Exception as exc:
            self.done_sig.emit(False, f"Installation failed: {exc}")


class GeminiInstaller(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("GeminiOS 2.2.2   /   NetInstall")
        self.setObjectName("window")
        self.setWindowFlag(Qt.WindowType.FramelessWindowHint)
        self.setStyleSheet(STYLE)
        self.resize(1280, 800)
        self.bindings = []
        self.lang = 0
        self.stage = 0
        self.failed = False
        outer = QVBoxLayout(self)
        outer.setContentsMargins(22, 14, 22, 20)
        top = QHBoxLayout()
        top.addWidget(label("✦   GeminiOS", "heading"))
        top.addWidget(label("    2.2.2    /    NETINSTALL", "eyebrow"))
        top.addStretch()
        self.locale_combo = Choice()
        self.locale_combo.addItems(LOCALES)
        top.addWidget(self.locale_combo)
        self.power = self.action("power", self.shutdown, "quiet")
        top.addWidget(self.power)
        outer.addLayout(top)
        body = QHBoxLayout()
        body.setSpacing(16)
        outer.addLayout(body, 1)
        self.rail = QFrame()
        self.rail.setObjectName("surface")
        self.rail.setFixedWidth(270)
        rail = QVBoxLayout(self.rail)
        rail.setContentsMargins(18, 20, 18, 24)
        rail.addWidget(Orbit(), 2)
        self.steps = [label("", "step") for _ in range(4)]
        for step in self.steps:
            rail.addWidget(step)
        rail.addStretch(1)
        rail.addWidget(self.text("fan", wrap=True))
        body.addStretch(1)
        body.addWidget(self.rail)
        panel = QFrame()
        panel.setObjectName("surface")
        panel.setMaximumWidth(960)
        body.addWidget(panel, 100)
        body.addStretch(1)
        self.content = QVBoxLayout(panel)
        self.content.setContentsMargins(34, 26, 34, 24)
        self.count = label("", "eyebrow")
        self.content.addWidget(self.count)
        self.heading = label("", "title", True)
        self.content.addWidget(self.heading)
        self.stack = QStackedWidget()
        self.content.addWidget(self.stack, 1)
        self.disk_page()
        self.account_page()
        self.review_page()
        self.progress_page()
        nav = QHBoxLayout()
        self.back_btn = self.action("back", self.go_back, "quiet")
        self.next_btn = button("", self.go_next, "primary")
        self.retry_btn = self.action("retry", self.reset_wizard)
        self.finish_btn = self.action("power", self.shutdown, "primary")
        self.reboot_btn = self.action("reboot", self.restart)
        nav.addWidget(self.back_btn)
        nav.addStretch()
        for b in (self.retry_btn, self.reboot_btn, self.finish_btn, self.next_btn):
            nav.addWidget(b)
        self.content.addLayout(nav)
        self.locale_combo.currentIndexChanged.connect(self.language_changed)
        self.keymap_combo.activated.connect(lambda _: setattr(self, "explicit_layout", True))
        self.language_changed(0)
        self.refresh_disks()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.rail.setVisible(self.width() >= 990)
        m = 32 if self.width() >= 980 else 16
        self.content.setContentsMargins(m, m // 2, m, m // 2)

    def tr_key(self, key):
        return STRINGS[key][self.lang]

    def text(self, key, name="caption", wrap=False):
        w = label("", name, wrap)
        self.bindings.append((w, key))
        return w

    def action(self, key, callback, name=""):
        b = button("", callback, name)
        self.bindings.append((b, key))
        return b

    def page(self):
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        view = QWidget()
        layout = QVBoxLayout(view)
        layout.setContentsMargins(0, 12, 12, 12)
        layout.setSpacing(16)
        area.setWidget(view)
        self.stack.addWidget(area)
        return layout

    def field(self, key, widget):
        box = QVBoxLayout()
        box.setSpacing(7)
        title = self.text(key)
        title.setBuddy(widget)
        box.addWidget(title)
        box.addWidget(widget)
        return box

    def disk_page(self):
        page = self.page()
        card = QFrame()
        card.setObjectName("card")
        row = QHBoxLayout(card)
        row.setContentsMargins(20, 17, 18, 17)
        info = QVBoxLayout()
        info.addWidget(self.text("net", "heading"))
        info.addWidget(self.text("netnote", wrap=True))
        row.addLayout(info, 1)
        row.addWidget(self.action("network", self.network))
        page.addWidget(card)
        self.disk_combo = Choice()
        self.disk_combo.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.refresh = self.action("refresh", self.refresh_disks)
        drives = QHBoxLayout()
        drives.addLayout(self.field("disk", self.disk_combo), 1)
        drives.addWidget(self.refresh, 0, Qt.AlignmentFlag.AlignBottom)
        page.addLayout(drives)
        self.disk_hint = label("", "caption", True)
        page.addWidget(self.disk_hint)
        self.fs_combo = Choice()
        self.fs_combo.addItems(["ext4", "btrfs"])
        self.swap = QSpinBox()
        self.swap.setRange(0, 2**31 - 1)
        self.swap.setValue(4)
        self.swap.setAccelerated(True)
        self.swap.setKeyboardTracking(False)
        self.swap.valueChanged.connect(self.update_disks)
        options = QHBoxLayout()
        options.setSpacing(16)
        options.addLayout(self.field("fs", self.fs_combo))
        self.swap.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
        sizing = QVBoxLayout()
        sizing.addWidget(self.text("swap"))
        adjust = QHBoxLayout()
        adjust.addWidget(button("−", self.swap.stepDown))
        adjust.addWidget(self.swap, 1)
        adjust.addWidget(button("+", self.swap.stepUp))
        sizing.addLayout(adjust)
        options.addLayout(sizing)
        page.addLayout(options)
        self.swap_help = label("", "caption", True)
        page.addWidget(self.swap_help)
        page.addStretch()

    def account_page(self):
        page = self.page()
        page.addWidget(self.text("local", wrap=True))
        self.user_edit = QLineEdit()
        self.host_edit = QLineEdit("geminios")
        self.pass_edit, self.pass2_edit = QLineEdit(), QLineEdit()
        self.tz_combo = Choice()
        self.tz_combo.addItems(sorted(available_timezones() | {"Europe/Kyiv", "UTC"}))
        self.tz_combo.setCurrentText("Europe/Kyiv")
        self.keymap_combo = Choice()
        for layout, code in [("US", "us"), ("US + RU", "ru"), ("US + UA", "ua")]:
            self.keymap_combo.addItem(layout, code)
        grid = QGridLayout()
        grid.setSpacing(16)
        for i, (key, w) in enumerate(
            [
                ("user", self.user_edit),
                ("host", self.host_edit),
                ("pass", self.pass_edit),
                ("again", self.pass2_edit),
                ("tz", self.tz_combo),
                ("layout", self.keymap_combo),
            ]
        ):
            grid.addLayout(self.field(key, w), i // 2, i % 2)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        page.addLayout(grid)
        self.reveal = QCheckBox()
        self.bindings.append((self.reveal, "show"))
        self.reveal.toggled.connect(self.show_passwords)
        self.show_passwords(False)
        page.addWidget(self.reveal)
        page.addStretch()

    def review_page(self):
        page = self.page()
        self.summary_lbl = label("", "heading", True)
        page.addWidget(self.summary_lbl)
        self.api_edit = QLineEdit()
        self.api_edit.setEchoMode(QLineEdit.EchoMode.Password)
        page.addLayout(self.field("key", self.api_edit))
        page.addWidget(self.text("keynote", wrap=True))
        self.arch_cb, self.aur_cb = QCheckBox(), QCheckBox()
        self.arch_cb.setChecked(True)
        self.aur_cb.toggled.connect(self.aur_changed)
        self.bindings.extend([(self.arch_cb, "arch"), (self.aur_cb, "aur")])
        page.addWidget(self.arch_cb)
        page.addWidget(self.aur_cb)
        self.warn_lbl = label("", "warning", True)
        page.addWidget(self.warn_lbl)
        self.confirm = QLineEdit()
        self.confirm.textChanged.connect(self.check_confirm)
        page.addWidget(self.confirm)
        page.addStretch()

    def progress_page(self):
        page = self.page()
        self.status_lbl = label("", "heading", True)
        self.pbar = QProgressBar()
        self.pbar.setTextVisible(False)
        self.log_box = QPlainTextEdit()
        self.log_box.setReadOnly(True)
        self.log_box.document().setMaximumBlockCount(1200)
        page.addWidget(self.status_lbl)
        page.addWidget(self.pbar)
        page.addWidget(self.text("log"))
        page.addWidget(self.log_box, 1)

    def language_changed(self, index):
        self.lang = index
        for widget, key in self.bindings:
            widget.setText(self.tr_key(key))
        self.locale_combo.setAccessibleName(self.tr_key("lang"))
        self.locale_combo.setToolTip(self.tr_key("lang"))
        if not getattr(self, "explicit_layout", False):
            self.keymap_combo.setCurrentIndex(index)
        self.pass_edit.setPlaceholderText(self.tr_key("min"))
        self.pass2_edit.setPlaceholderText(self.tr_key("again"))
        self.update_disks()
        self._refresh_nav()

    def show_passwords(self, visible):
        for field in (self.pass_edit, self.pass2_edit):
            field.setEchoMode(QLineEdit.EchoMode.Normal if visible else QLineEdit.EchoMode.Password)

    def aur_changed(self, active):
        if active:
            self.arch_cb.setChecked(True)
        self.arch_cb.setEnabled(not active)

    def network(self):
        subprocess.Popen(["xterm", "-fa", "DejaVu Sans Mono", "-fs", "12", "-e", "sudo", "-n", "nmtui"])

    def ask(self, message, action):
        dialog = QMessageBox(self)
        dialog.setWindowTitle("GeminiOS")
        dialog.setTextFormat(Qt.TextFormat.PlainText)
        dialog.setText(message)
        cancel = dialog.addButton(self.tr_key("cancel"), QMessageBox.ButtonRole.RejectRole)
        yes = dialog.addButton(self.tr_key(action), QMessageBox.ButtonRole.AcceptRole)
        dialog.setDefaultButton(cancel)
        dialog.exec()
        return dialog.clickedButton() is yes

    def restart(self):
        if self.ask(self.tr_key("media"), "reboot"):
            subprocess.Popen(["systemctl", "reboot"])

    def shutdown(self):
        if self.ask(self.tr_key("power") + "?", "power"):
            subprocess.Popen(["systemctl", "poweroff"])

    def closeEvent(self, event):
        event.ignore()

    def refresh_disks(self):
        try:
            self.devices = disks()
        except (OSError, ValueError, subprocess.SubprocessError):
            self.devices = []
        self.update_disks()

    def update_disks(self):
        selected = self.disk_combo.currentData()
        old = getattr(self, "identities", {}).get(selected)
        self.disk_combo.clear()
        self.disk_combo.addItem(self.tr_key("choose"), None)
        self.identities = {}
        for dev in getattr(self, "devices", []):
            if rejection(dev, self.swap.value()):
                continue
            path = dev["path"]
            self.identities[path] = str(dev["diskseq"])
            self.disk_combo.addItem(
                f"{path}  ·  {dev['size'] / GIB:.1f} GiB  ·  {dev.get('model') or 'Disk'}", path
            )
            if selected == path and old == self.identities[path]:
                self.disk_combo.setCurrentIndex(self.disk_combo.count() - 1)
        required = 12 + self.swap.value()
        self.disk_hint.setText(self.tr_key("empty").format(required))
        self.disk_hint.setVisible(not self.identities)
        self.swap_help.setText(self.tr_key("swapnote").format(required))

    def check_confirm(self):
        if self.stack.currentIndex() == 2:
            self.next_btn.setEnabled(self.confirm.text() == self.disk_combo.currentData())

    def _refresh_nav(self):
        i = self.stack.currentIndex()
        self.count.setText(
            f"{i + 1:02}   /   04     ·     "
            + ("UEFI" if Path("/sys/firmware/efi").exists() else "BIOS")
            + "   /   GPT"
        )
        self.heading.setText(self.tr_key(("intro", "profile", "check", "working")[i]))
        for j, key in enumerate(("drive", "account", "review", "install")):
            step = self.steps[j]
            role(step, "active" if i == j else "done" if i > j else "step")
            step.setText(("✓" if j < i else f"{j + 1:02}") + "    " + self.tr_key(key))
        self.power.setEnabled(i != 3 or self.failed or self.stage == 100)
        self.locale_combo.setEnabled(i != 3)
        self.back_btn.setVisible(i in (1, 2))
        self.next_btn.setVisible(i != 3)
        self.next_btn.setEnabled(True)
        self.retry_btn.setVisible(self.failed)
        complete = i == 3 and self.stage == 100 and not self.failed
        self.finish_btn.setVisible(complete)
        self.reboot_btn.setVisible(complete)
        if complete:
            self.heading.setText(self.tr_key("ready"))
        self.next_btn.setText(self.tr_key("go") if i == 2 else self.tr_key("next") + "   →")
        role(self.next_btn, "danger" if i == 2 else "primary")
        if i == 2:
            disk = self.disk_combo.currentData()
            self.confirm.clear()
            self.confirm.setPlaceholderText(self.tr_key("type").format(disk))
            self.warn_lbl.setText(self.tr_key("erase").format(disk))
            self.summary_lbl.setText(
                f"{self.disk_combo.currentText()}  ·  {self.fs_combo.currentText()}  ·  Swap {self.swap.value()} GiB\n"
                f"{self.user_edit.text()} @ {self.host_edit.text()}  ·  {self.tz_combo.currentText()}  ·  {self.locale_combo.currentText()}"
            )
            self.check_confirm()

    def reset_wizard(self):
        self.failed = False
        self.stage = 0
        self.log_box.clear()
        self.pbar.setValue(0)
        self.refresh_disks()
        self.move_to(0)

    def move_to(self, i):
        self.stack.setCurrentIndex(i)
        self.stack.currentWidget().verticalScrollBar().setValue(0)
        self.reveal.setChecked(False)
        self._refresh_nav()

    def go_back(self):
        self.move_to(max(0, self.stack.currentIndex() - 1))

    def warn(self, key):
        QMessageBox.warning(self, "GeminiOS", self.tr_key(key))

    def go_next(self):
        i = self.stack.currentIndex()
        if i == 0:
            self.swap.interpretText()
            if not self.disk_combo.currentData():
                return self.warn("choose")
            self.move_to(1)
        elif i == 1:
            password = self.pass_edit.text()
            if len(password) < 6:
                return self.warn("min")
            if password != self.pass2_edit.text():
                return self.warn("mismatch")
            try:
                validate_user(
                    self.user_edit.text().strip(),
                    self.host_edit.text().strip(),
                    password,
                    self.tz_combo.currentText(),
                    "",
                )
            except ValueError:
                return self.warn("invalid")
            self.move_to(2)
        elif i == 2:
            disk = self.disk_combo.currentData()
            if not disk or self.confirm.text() != disk:
                return
            if not re.fullmatch(r"[\w.-]{0,512}", self.api_edit.text().strip(), re.ASCII):
                return self.warn("badkey")
            if self.ask(self.tr_key("erase").format(disk), "go"):
                self.start_install()

    def start_install(self):
        try:
            target_disk = self.disk_combo.currentData()
            if not target_disk:
                self.warn("choose")
                return

            self.move_to(3)
            self._on_progress(0, "")
            self._refresh_nav()

            backend = BACKEND_PATH
            if not Path(backend).exists():
                local_backend = Path(__file__).resolve().parent / "install_backend.py"
                if local_backend.exists():
                    backend = str(local_backend)

            py_bin = sys.executable if sys.executable else "/usr/bin/python3"
            base_cmd = [
                py_bin,
                backend,
                "--disk",
                target_disk,
                "--fs",
                self.fs_combo.currentText(),
                "--swap-gb",
                str(self.swap.value()),
                "--username",
                self.user_edit.text().strip(),
                "--disk-seq",
                self.identities[target_disk],
                "--locale",
                LOCALES[self.locale_combo.currentText()],
                "--hostname",
                self.host_edit.text().strip() or "geminios",
                "--timezone",
                self.tz_combo.currentText(),
                "--keymap",
                self.keymap_combo.currentData(),
            ]
            secrets = {"password": self.pass_edit.text(), "api_key": self.api_edit.text().strip()}
            for field in (self.pass_edit, self.pass2_edit, self.api_edit):
                field.clear()
            if self.arch_cb.isChecked():
                base_cmd.append("--enable-arch")
            if self.aur_cb.isChecked():
                base_cmd.append("--enable-aur")

            # Choose elevated executor: direct root > passwordless sudo (live session) > pkexec > sudo
            if hasattr(os, "geteuid") and os.geteuid() == 0:
                cmd = base_cmd
            elif (
                shutil.which("sudo")
                and subprocess.run(["sudo", "-n", "true"], capture_output=True).returncode == 0
            ):
                cmd = ["sudo", "-n"] + base_cmd
            elif shutil.which("pkexec"):
                cmd = ["pkexec"] + base_cmd
            else:
                cmd = ["sudo", "-n"] + base_cmd

            self.worker = InstallWorker(cmd, secrets)
            self.worker.progress_sig.connect(self._on_progress)
            self.worker.log_sig.connect(self.log_box.appendPlainText)
            self.worker.done_sig.connect(self._on_done)
            self.worker.start()
        except Exception as exc:
            self._on_done(False, str(exc))

    def _on_progress(self, pct, msg):
        self.stage = pct
        self.pbar.setValue(pct)
        detail = re.search(r"\(\d+ MiB\)", msg)
        text = self.tr_key(pct) if pct in STRINGS else msg
        self.status_lbl.setText(f"{pct}%    {text}" + ("  " + detail[0] if detail else ""))

    def _on_done(self, ok, msg):
        self.failed = not ok
        if ok:
            self._on_progress(100, "")
        else:
            self.status_lbl.setText(self.tr_key("fail"))
            self.log_box.appendPlainText(msg)
        self._refresh_nav()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setDesktopFileName("geminios-installer")
    win = GeminiInstaller()
    win.showFullScreen()
    sys.exit(app.exec())
