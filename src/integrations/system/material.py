"""GeminiOS Material 3 dark surfaces and shared vector artwork."""

from PyQt6.QtCore import Qt, QRectF
from PyQt6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import QWidget, QLabel, QPushButton, QComboBox

STYLE = """
QWidget {color:#e5e6f3; font:14px 'DejaVu Sans'; background:transparent;}
QWidget#window, QDialog, QMessageBox {background:#101118;}
QFrame#surface, QWidget#surface {background:#1a1c26; border-radius:28px;}
QFrame#card, QWidget#card {background:#232634; border-radius:21px;}
QLabel#title, QLabel#Title {font-size:30px; font-weight:600; color:#f2f0ff;}
QLabel#heading {font-size:17px; font-weight:600;}
QLabel#caption, QLabel#Body {font-size:13px; color:#bfc2d6;}
QLabel#eyebrow, QLabel#Accent {color:#b4c6ff; font-weight:600; font-size:12px; letter-spacing:1px;}
QLabel#warning {background:#48272e; color:#ffccd1; padding:14px; border-radius:16px;}
QLabel#step {color:#aeb3ca; padding:14px 16px; border-radius:20px;}
QLabel#active {background:#354268; color:#e2e8ff; font-weight:600; padding:14px 16px; border-radius:20px;}
QLabel#done {color:#93dac9; padding:14px 16px; border-radius:20px;}
QPushButton {border:0; padding:11px 18px; border-radius:19px; color:#dae2ff; background:#31364b; font-weight:500;}
QPushButton:hover, QPushButton:focus {background:#414a67;}
QPushButton:pressed, QPushButton:checked {background:#455b8f; color:white;}
QPushButton#primary {background:#b2c5ff; color:#102751; font-weight:600;}
QPushButton#primary:hover, QPushButton#primary:focus {background:#d6e0ff;}
QPushButton#danger {background:#ffb4ac; color:#5b1618; font-weight:600;}
QPushButton#danger:hover {background:#ffdad5;}
QPushButton#quiet {background:transparent; color:#b9cbff; padding:8px 12px; border-radius:15px;}
QPushButton#quiet:hover, QPushButton#quiet:focus {background:#303748;}
QPushButton:disabled, QPushButton#primary:disabled, QPushButton#danger:disabled {background:#2b2d37; color:#85899c;}
QLineEdit, QComboBox, QSpinBox, QPlainTextEdit, QTextEdit {background:#292d3e; color:#f1f1ff; border:1px solid #41465b;
 padding:10px 13px; border-radius:13px; selection-background-color:#465e96;}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QPlainTextEdit:focus, QTextEdit:focus {border:1px solid #b2c5ff;}
QSpinBox QLineEdit, QComboBox QLineEdit {border:0; padding:0;}
QComboBox::drop-down {border:0; width:29px; background:transparent;}
QSpinBox::up-button, QSpinBox::down-button {width:26px; border:0; background:transparent;}
QComboBox QAbstractItemView, QMenu {background:#2a2e40; color:#e9eaff; selection-background-color:#44547b; border:1px solid #45485c; padding:6px;}
QMenu::item {padding:9px 20px; border-radius:10px;}
QMenu::item:selected {background:#424f72;}
QMenu::separator {height:1px; background:#51566c; margin:5px;}
QCheckBox {spacing:10px; padding:4px 0;}
QCheckBox::indicator {width:18px; height:18px; border:2px solid #9ca6c3; border-radius:6px;}
QCheckBox::indicator:checked {background:#b2c5ff; border:5px solid #506598; width:12px; height:12px;}
QProgressBar {background:#3a4056; border:0; border-radius:5px; max-height:10px; min-height:10px;}
QProgressBar::chunk {background:#a4dcd2; border-radius:5px;}
QScrollArea, QListWidget {border:0; outline:0;}
QScrollBar:vertical {width:8px; background:transparent;}
QScrollBar::handle:vertical {background:#515873; border-radius:4px; min-height:30px;}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {height:0;}
QToolTip {background:#31364b; color:white; padding:5px;}
"""


def label(text="", name="caption", wrap=False):
    w = QLabel(text)
    w.setTextFormat(Qt.TextFormat.PlainText)
    w.setObjectName(name)
    w.setWordWrap(wrap)
    return w


def button(text, slot, name=""):
    b = QPushButton(text)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    b.setObjectName(name)
    b.clicked.connect(slot)
    return b


def role(widget, name):
    widget.setObjectName(name)
    widget.style().unpolish(widget)
    widget.style().polish(widget)
    widget.update()


class Orbit(QWidget):
    """An orbiting four-point star drawn at device resolution."""

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.translate(self.width() / 2, self.height() / 2)
        scale = min(self.width() / 240, self.height() / 170)
        p.scale(scale, scale)
        p.setPen(Qt.PenStyle.NoPen)
        fill = QLinearGradient(-68, -65, 72, 65)
        fill.setColorAt(0, QColor("#839ef2"))
        fill.setColorAt(0.53, QColor("#8870d7"))
        fill.setColorAt(1, QColor("#3b396b"))
        p.setBrush(fill)
        p.drawEllipse(QRectF(-65, -65, 130, 130))
        p.save()
        p.rotate(-24)
        p.setBrush(Qt.BrushStyle.NoBrush)
        for k in range(4):
            p.setPen(QPen(QColor(172, 205, 255, 180 - k * 35), 1.6))
            p.drawArc(QRectF(-95 - 6 * k, -26 - 3 * k, 190 + 12 * k, 52 + 6 * k), 138 * 16, 264 * 16)
        p.restore()
        for x, y, r, c in [
            (0, -7, 37, "#f3f1ff"),
            (84, -41, 9, "#88e2ce"),
            (-77, -48, 5, "#bcd0ff"),
            (-89, 34, 8, "#b6caff"),
            (67, 48, 4, "#a1e1d8"),
        ]:
            path = QPainterPath()
            path.moveTo(x, y - r)
            for dx, dy in ((r, 0), (0, r), (-r, 0), (0, -r)):
                path.quadTo(x, y, x + dx, y + dy)
            p.fillPath(path, QColor(c))


class Choice(QComboBox):
    """Keep the disclosure mark visible with both Breeze and Fusion."""

    def paintEvent(self, event):
        super().paintEvent(event)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor("#c3cfff"), 1.8))
        x, y = self.width() - 17, self.height() // 2
        p.drawLine(x - 4, y - 2, x, y + 2)
        p.drawLine(x, y + 2, x + 4, y - 2)
