#!/usr/bin/env python3
"""
GeminiOS First-Boot Setup Wizard (`gemini-oobe`)
Material Design 3 Dark PyQt6 wizard:
1. Welcome to GeminiOS (With Love, With Gemini)
2. Google Gemini API Key configuration
3. Hardware check + optional automatic local Gemma fallback download
4. Optional Arch Linux & AUR repository bridge toggle
"""

import subprocess
import sys
from pathlib import Path

from PyQt6.QtCore import QThread, pyqtSignal
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QProgressBar,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

sys.path.insert(0, "/usr/lib/geminid" if Path("/usr/lib/geminid/gemini_client.py").exists()
                else str(Path(__file__).resolve().parents[2] / "geminid"))
from gemini_client import request as api_request
MARKER_FILE = Path.home() / ".config/geminios-oobe-done"

sys.path.insert(0, "/usr/lib/geminios" if Path("/usr/lib/geminios/material.py").exists()
                else str(Path(__file__).resolve().parent.parent / "system"))
from material import STYLE, Orbit


class SetupApplyWorker(QThread):
    status = pyqtSignal(str)
    done = pyqtSignal(bool)

    def __init__(self, api_key: str, install_gemma: bool, enable_arch: bool, enable_aur: bool):
        super().__init__()
        self.api_key = api_key
        self.install_gemma = install_gemma
        self.enable_arch = enable_arch
        self.enable_aur = enable_aur

    def _post(self, path: str, payload: dict):
        result = api_request(path, payload, timeout=1800)
        if not result.get("ok"):
            raise RuntimeError(result.get("response", "Operation failed"))

    def run(self):
        try:
            if self.api_key:
                self.status.emit("Saving Google Gemini API key...")
                self._post("/v1/config", {"api_key": self.api_key})

            if self.install_gemma:
                if not api_request("/v1/hwcheck").get("ollama_installed"):
                    self.status.emit("Installing Ollama via pacman...")
                    subprocess.run(["pkexec", "/usr/bin/pacman", "-Syu", "--needed", "--noconfirm", "ollama"], check=True)
                subprocess.run(["pkexec", "/usr/bin/systemctl", "enable", "--now", "ollama.service"], check=True)
                self.status.emit("Downloading local Gemma fallback via Ollama (this may take a few minutes)...")
                self._post("/v1/gemma/install", {"model": "auto"})

            if self.enable_arch:
                self.status.emit("Enabling Arch Linux official repository bridge...")
                subprocess.run(["pkexec", "gem", "repo", "enable", "arch"], check=True)

            if self.enable_aur:
                self.status.emit("Enabling AUR bridge (yay)...")
                subprocess.run(["pkexec", "gem", "repo", "enable", "aur"], check=True)

            MARKER_FILE.parent.mkdir(parents=True, exist_ok=True)
            MARKER_FILE.write_text("completed\n", encoding="utf-8")
            self.status.emit("All set! Welcome to GeminiOS.")
            self.done.emit(True)
        except Exception as exc:
            self.status.emit(f"Finished with warning: {exc}")
            self.done.emit(False)


class GeminiOOBE(QWidget):
    def closeEvent(self, event):
        if hasattr(self, "worker") and self.worker.isRunning():
            event.ignore()
        else:
            super().closeEvent(event)

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Welcome to GeminiOS 2.2.0")
        self.resize(790, 540)
        self.setObjectName("window")
        self.setStyleSheet(STYLE)

        self.hw = self._fetch_hw()

        root = QVBoxLayout(self)
        root.setContentsMargins(36, 32, 36, 28)

        self.stack = QStackedWidget()
        root.addWidget(self.stack, 1)

        # Page 0: Welcome
        p0 = QWidget()
        l0 = QVBoxLayout(p0)
        t0 = QLabel("✦ Welcome to GeminiOS 2.2.0")
        t0.setObjectName("Title")
        a0 = QLabel("Independent fan project. Not a Google product.")
        a0.setObjectName("Accent")
        b0 = QLabel(
            "Let's configure your Gemini API key, check whether your hardware supports "
            "automatic offline Gemma fallback, and optionally enable the Arch Linux & AUR bridge."
        )
        b0.setObjectName("Body")
        b0.setWordWrap(True)
        l0.addStretch()
        art = Orbit()
        art.setFixedHeight(152)
        l0.addWidget(art)
        l0.addWidget(t0)
        l0.addWidget(a0)
        l0.addSpacing(12)
        l0.addWidget(b0)
        l0.addSpacing(14)
        l0.addStretch()
        self.stack.addWidget(p0)

        # Page 1: Gemini API + Local Gemma Fallback
        p1 = QWidget()
        l1 = QVBoxLayout(p1)
        t1 = QLabel("Configure Gemini AI")
        t1.setObjectName("Title")
        l1.addWidget(t1)
        l1.addSpacing(8)
        self.key_input = QLineEdit()
        self.key_input.setPlaceholderText("Paste your Google Gemini API Key (AIza...)")
        self.key_input.setEchoMode(QLineEdit.EchoMode.Password)
        l1.addWidget(self.key_input)
        l1.addSpacing(16)

        hw_text = (
            f"Detected Hardware: {self.hw.get('ram_gb', '?')} GB RAM · "
            f"{self.hw.get('cpu', {}).get('cores', '?')} CPU cores · "
            f"GPU: {self.hw.get('gpu', {}).get('name', 'CPU')} ({self.hw.get('gpu', {}).get('vram_gb', 0)} GB VRAM)\n"
            f"Recommendation: {self.hw.get('recommended_model') or 'Cloud only'} — {self.hw.get('note', '')}"
        )
        hw_label = QLabel(hw_text)
        hw_label.setObjectName("Body")
        hw_label.setWordWrap(True)
        l1.addWidget(hw_label)

        self.gemma_cb = QCheckBox(
            f"Update system packages, install Ollama and download Gemma ({self.hw.get('recommended_model') or 'N/A'})"
        )
        self.gemma_cb.setEnabled(bool(self.hw.get("capable", False)))
        self.gemma_cb.setChecked(False)
        l1.addWidget(self.gemma_cb)
        l1.addStretch()
        self.stack.addWidget(p1)

        # Page 2: Package Bridges (Arch + AUR)
        p2 = QWidget()
        l2 = QVBoxLayout(p2)
        t2 = QLabel("Software Repositories")
        t2.setObjectName("Title")
        b2 = QLabel(
            "GeminiOS uses the independent `gem` package manager backed by GitHub manifests. "
            "You can also toggle native Arch Linux & AUR (`yay`) bridges right now:"
        )
        b2.setObjectName("Body")
        b2.setWordWrap(True)
        self.arch_cb = QCheckBox("Enable Arch Linux Official Repositories (core, extra, multilib)")
        self.aur_cb = QCheckBox("Enable AUR Bridge (via yay / makepkg)")
        l2.addWidget(t2)
        l2.addSpacing(8)
        l2.addWidget(b2)
        l2.addSpacing(14)
        l2.addWidget(self.arch_cb)
        l2.addWidget(self.aur_cb)
        l2.addStretch()
        self.stack.addWidget(p2)

        # Page 3: Applying
        p3 = QWidget()
        l3 = QVBoxLayout(p3)
        t3 = QLabel("Setting up GeminiOS 2.2.0...")
        t3.setObjectName("Title")
        self.status_lbl = QLabel("Ready to apply settings.")
        self.status_lbl.setWordWrap(True)
        self.status_lbl.setObjectName("Body")
        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setTextVisible(False)
        l3.addStretch()
        l3.addWidget(t3)
        l3.addWidget(self.status_lbl)
        l3.addWidget(self.progress)
        l3.addSpacing(16)
        l3.addStretch()
        self.stack.addWidget(p3)

        # Navigation buttons
        nav = QHBoxLayout()
        self.back_btn = QPushButton("Back")
        self.back_btn.setObjectName("Secondary")
        self.back_btn.clicked.connect(self.go_back)
        self.next_btn = QPushButton("Next")
        self.next_btn.setObjectName("primary")
        self.next_btn.clicked.connect(self.go_next)
        nav.addWidget(self.back_btn)
        nav.addStretch()
        nav.addWidget(self.next_btn)
        root.addLayout(nav)
        self._refresh_nav()

    def _fetch_hw(self) -> dict:
        return api_request("/v1/hwcheck", timeout=5)

    def _refresh_nav(self):
        idx = self.stack.currentIndex()
        self.back_btn.setVisible(idx in (1, 2))
        if idx == 2:
            self.next_btn.setText("Apply & Finish")
        elif idx == 3:
            self.next_btn.setVisible(False)
        else:
            self.next_btn.setText("Next")

    def go_back(self):
        self.stack.setCurrentIndex(max(0, self.stack.currentIndex() - 1))
        self._refresh_nav()

    def go_next(self):
        idx = self.stack.currentIndex()
        if idx < 2:
            self.stack.setCurrentIndex(idx + 1)
            self._refresh_nav()
        elif idx == 2:
            self.stack.setCurrentIndex(3)
            self._refresh_nav()
            self.worker = SetupApplyWorker(
                api_key=self.key_input.text().strip(),
                install_gemma=self.gemma_cb.isChecked(),
                enable_arch=self.arch_cb.isChecked(),
                enable_aur=self.aur_cb.isChecked(),
            )
            self.worker.status.connect(self.status_lbl.setText)
            self.worker.done.connect(self._on_finished)
            self.worker.start()

    def _on_finished(self, ok: bool):
        self.progress.setRange(0, 1)
        self.progress.setValue(1)
        if ok:
            self.status_lbl.setText("✦ Настройка GeminiOS успешно завершена!")
        self.next_btn.setText("Close")
        self.next_btn.setVisible(True)
        self.next_btn.clicked.disconnect()
        self.next_btn.clicked.connect(self.close)


def main() -> int:
    # Only suppress if invoked with --autostart and live/marker conditions are met
    if "--autostart" in sys.argv:
        if (
            Path("/run/archiso").exists()
            or Path("/run/geminios-live").exists()
            or Path("/bootmnt").exists()
            or Path("/run/geminios/medium").is_mount()
            or MARKER_FILE.exists()
        ):
            return 0

    app = QApplication(sys.argv)
    app.setDesktopFileName("gemini-oobe")
    w = GeminiOOBE()
    w.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
