#!/usr/bin/env python3
"""GeminiOS first-run hub and local system monitor for Plasma."""
import json
from pathlib import Path
import shutil
import subprocess
import sys

from PyQt6.QtCore import Qt, QProcess, QTimer, QRectF
from PyQt6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import (QApplication, QCheckBox, QComboBox, QFrame, QGridLayout, QHBoxLayout,
                             QLabel, QMessageBox, QProgressBar, QPushButton, QVBoxLayout, QWidget)

sys.path.insert(0, "/usr/lib/geminios" if Path("/usr/lib/geminios/preferences.py").exists()
                else str(Path(__file__).resolve().parent.parent / "system"))
from preferences import Google, Privacy, Software

MARKER = Path.home() / ".config/geminios/center-autostart"
LIVE = Path("/run/geminios/medium").is_mount()
STYLE = """
QWidget {background:#101319; color:#ecf0fa; font: 14px 'Noto Sans';}
QFrame#card {background:#1c2029; border-radius:18px;}
QLabel, QCheckBox {background:transparent;}
QLabel#title {font: bold 33px 'Noto Sans';}
QLabel#heading {font:bold 17px 'Noto Sans';}
QLabel#caption, QCheckBox {color:#b4bfce; font-size:13px;}
QLabel#eyebrow {font:bold 12px 'Noto Sans'; color:#a7dcf1; letter-spacing:2px;}
QPushButton {background:#282e3a; padding:11px 16px; border:none; border-radius:14px; text-align:left;}
QPushButton:hover {background:#374259;}
QPushButton:focus {border:1px solid #97ceff;}
QPushButton#primary {background:#b2d9ff; color:#102845; font-weight:bold; border-radius:19px;}
QPushButton#primary:hover {background:#daf0ff;}
QPushButton:disabled {color:#89939e;}
QComboBox {background:#282e3a; padding:8px 12px; border:0; border-radius:12px;}
QProgressBar {background:#333b49; border:0; border-radius:4px; max-height:8px;}
QProgressBar::chunk {background:#8ddac9; border-radius:4px;}
"""


def label(text, style="caption"):
    widget = QLabel(text)
    widget.setObjectName(style)
    widget.setTextFormat(Qt.TextFormat.PlainText)
    return widget


class Aurora(QFrame):
    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        area = QRectF(self.rect())
        path = QPainterPath()
        path.addRoundedRect(area, 22, 22)
        p.setClipPath(path)
        w, h = self.width(), self.height()
        gradient = QLinearGradient(0, 0, w, h)
        for offset, color in [(0, "#1c2b43"), (.48, "#233458"), (1, "#48376f")]:
            gradient.setColorAt(offset, QColor(color))
        p.fillRect(area, gradient)
        for i in range(42):
            t = i / 41
            ribbon = QPainterPath()
            ribbon.moveTo(.43*w, h+20)
            ribbon.cubicTo(.68*w, h*(.85-t), .78*w, h*(1.45-t*.4), w+10, h*(.12-t*.55))
            p.setPen(QPen(QColor(125+int(t*75), 210, 255, 40+int(t*100)), 1.2))
            p.drawPath(ribbon)
        for x, y, size in [(.83,.29,17), (.76,.46,6), (.91,.19,4), (.68,.22,3)]:
            p.save()
            p.translate(w*x, h*y)
            star = QPainterPath()
            star.moveTo(0, -size)
            for x2, y2 in [(size, 0), (0, size), (-size, 0), (0, -size)]:
                star.quadTo(x2 * .18 + star.currentPosition().x() * .18, y2 * .18 + star.currentPosition().y() * .18, x2, y2)
            p.fillPath(star, QColor("#defaff"))
            p.restore()


class Center(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Центр GeminiOS")
        self.resize(860, 635)
        self.setStyleSheet(STYLE)
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 24, 24, 20)
        root.setSpacing(11)
        hero = Aurora()
        header = QVBoxLayout(hero)
        header.setContentsMargins(25, 21, 25, 22)
        header.addWidget(label("AURORA   /   " + ("LIVE" if LIVE else "PLASMA"), "eyebrow"))
        import platform
        version = platform.freedesktop_os_release().get("VERSION_ID", "") if Path("/etc/geminios-release").exists() else "2.1.0"
        header.addWidget(label("GeminiOS " + version + "  Aurora", "title"))
        self.details = label("Получаем сведения о системе…")
        header.addWidget(self.details)
        header.addSpacing(8)
        primary = self.button("Установить на диск  →" if LIVE else "Настроить Gemini  →",
                              ["gemini-installer"] if LIVE else ["python3", "/usr/lib/geminios/gemini_oobe.py"])
        primary.setObjectName("primary")
        header.addWidget(primary, 0, Qt.AlignmentFlag.AlignLeft)
        root.addWidget(hero)
        cards = QHBoxLayout()
        self.metrics = {}
        for name, title in [("memory", "Оперативная память"), ("disk", "Live-слой" if LIVE else "Системный раздел")]:
            card = QFrame()
            card.setObjectName("card")
            layout = QVBoxLayout(card)
            layout.setContentsMargins(18, 15, 18, 16)
            layout.addWidget(label(title, "heading"))
            value = label("…")
            bar = QProgressBar()
            bar.setTextVisible(False)
            layout.addWidget(value)
            layout.addSpacing(4)
            layout.addWidget(bar)
            self.metrics[name] = (value, bar)
            cards.addWidget(card)
        root.addLayout(cards)
        root.addWidget(label("Быстрые действия", "heading"))
        actions = QGridLayout()
        actions.setSpacing(9)
        items = [
            ("Параметры Plasma", ["systemsettings"]), ("Файлы", ["dolphin"]),
            ("Браузер", ["firefox"]), ("Gemini   ·   Super + G", ["gemini-overlay"]),
            ("Диагностика", ["konsole", "--hold", "-e", "gemini-doctor"]),
            ("Обновления и приложения", Software),
            ("Google и Диск", Google), ("Приватность", Privacy),
            ("Настроить Gemini", ["python3", "/usr/lib/geminios/gemini_oobe.py"]),
        ]
        for i, (title, cmd) in enumerate(items):
            if LIVE and i == 5:
                title, cmd = "Сеть", ["kcmshell6", "kcm_networkmanagement"]
            actions.addWidget(self.button(title, cmd), i // 3, i % 3)
        root.addLayout(actions)
        self.status = label("")
        self.status.setWordWrap(True)
        root.addWidget(self.status)
        footer = QHBoxLayout()
        self.start = QCheckBox("Открывать при входе")
        self.start.setChecked(MARKER.exists() and MARKER.read_text() == "on")
        self.start.toggled.connect(self.save_preference)
        footer.addWidget(self.start)
        footer.addStretch()
        self.wallpaper = QComboBox()
        self.wallpaper.addItem("Выбрать обои…", None)
        for title, theme in [("Сумерки", "GeminiM3Dark"), ("Chrome Canvas", "GeminiChromeOS"),
                             ("OLED", "GeminiOLEDMinimal")]:
            self.wallpaper.addItem(title, f"/usr/share/wallpapers/{theme}/contents/images/1920x1080.png")
        self.wallpaper.activated.connect(self.apply_wallpaper)
        footer.addWidget(self.wallpaper)
        refresh = QPushButton("Обновить данные")
        refresh.clicked.connect(self.refresh)
        footer.addWidget(refresh)
        root.addLayout(footer)
        self.proc = QProcess(self)
        self.proc.finished.connect(self.show_report)
        self.proc.errorOccurred.connect(self.failed)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(15000)
        self.refresh()
        if "--welcome" in sys.argv and not MARKER.exists():
            self.save_preference(False)
            QTimer.singleShot(1200, lambda: self.apply_wallpaper(1))
            if not LIVE and not Path("/var/lib/gem/desktop-installed").exists():
                QTimer.singleShot(1500, self.first_setup)

    def first_setup(self):
        if self.isVisible() and not QApplication.activeModalWidget():
            Software(self).exec()

    def apply_wallpaper(self, index):
        path = self.wallpaper.itemData(index)
        if path and Path(path).is_file():
            self.launch(["plasma-apply-wallpaperimage", path])

    def save_preference(self, enabled):
        MARKER.parent.mkdir(parents=True, exist_ok=True)
        MARKER.write_text("on" if enabled else "off")

    def button(self, title, cmd):
        btn = QPushButton(title)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        if isinstance(cmd, type):
            btn.clicked.connect(lambda: cmd(self).exec())
        else:
            btn.clicked.connect(lambda: self.launch(cmd))
        return btn

    def launch(self, cmd):
        try:
            subprocess.Popen(cmd)
        except OSError as exc:
            QMessageBox.warning(self, "GeminiOS", str(exc))

    def refresh(self):
        if self.proc.state() == QProcess.ProcessState.NotRunning:
            doctor = shutil.which("gemini-doctor") or str(Path(__file__).resolve().parent.parent / "cli/gemini_doctor.py")
            self.proc.start(sys.executable, [doctor, "--json"])

    def failed(self):
        self.details.setText("Диагностика недоступна. Запустите gemini-doctor в терминале.")

    def show_report(self):
        try:
            data = json.loads(bytes(self.proc.readAllStandardOutput()))
            self.details.setText(f"Linux {data['kernel']}   ·   {data['boot']}   ·   KDE Plasma 6")
            for name, (value, bar) in self.metrics.items():
                d = data[name]
                used = d["total"] - d["available"]
                value.setText(f"Занято {used/2**30:.1f} из {d['total']/2**30:.1f} ГиБ")
                bar.setValue(round(100 * used / d["total"]))
            services = data["services"]
            failed = data["failed_units"]
            self.status.setText("   •   ".join([
                "UFW активен" if services["ufw"] else "Проверьте UFW",
                "ИИ запущен" if services["geminid"] else "ИИ недоступен",
                "Статус служб неизвестен" if failed is None else f"Сбоев служб — {len(failed)}"]))
        except (ValueError, KeyError, ZeroDivisionError):
            self.failed()


if __name__ == "__main__":
    if "--welcome" in sys.argv and MARKER.exists() and MARKER.read_text() == "off":
        sys.exit(0)
    app = QApplication(sys.argv)
    app.setDesktopFileName("gemini-center")
    window = Center()
    window.show()
    sys.exit(app.exec())
