"""One Gemini API key manager for Center, Spotlight and first-run setup."""
from pathlib import Path
import sys

from PyQt6.QtWidgets import QDialog, QFrame, QHBoxLayout, QLineEdit, QMessageBox, QVBoxLayout

from material import Choice, STYLE, button, label

sys.path.insert(0, "/usr/lib/geminid" if Path("/usr/lib/geminid/gemini_client.py").exists()
                else str(Path(__file__).resolve().parents[2] / "geminid"))
from gemini_client import request


def active_label(data):
    if not data.get("ok"):
        return "Служба geminid недоступна. Проверьте её состояние или перезапустите сеанс."
    if data.get("active"):
        return "Активный ключ — " + data["active"]
    if data.get("environment"):
        return "Используется GEMINI_API_KEY из окружения службы."
    return "Выберите активный ключ." if data.get("names") else "Ключи ещё не добавлены."


class KeyDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Ключи Gemini API")
        self.setStyleSheet(STYLE)
        self.resize(580, 490)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(26, 24, 26, 22)
        layout.setSpacing(14)
        layout.addWidget(label("Ключи Gemini API", "title"))
        layout.addWidget(label("Spotlight, терминал, агент и диагностика используют один активный ключ "
                               "вашей учётной записи. Сохранённые значения скрыты.", wrap=True))
        card = QFrame()
        card.setObjectName("card")
        box = QVBoxLayout(card)
        box.setContentsMargins(18, 16, 18, 16)
        self.status = label("", "heading", True)
        box.addWidget(self.status)
        self.saved = Choice()
        box.addWidget(self.saved)
        actions = QHBoxLayout()
        self.activate = button("Использовать", lambda: self.apply("select"))
        self.delete = button("Удалить", lambda: self.apply("delete"), "quiet")
        actions.addWidget(self.activate)
        actions.addWidget(self.delete)
        box.addLayout(actions)
        layout.addWidget(card)
        layout.addWidget(label("Добавить или заменить ключ", "heading"))
        self.name = QLineEdit()
        self.name.setMaxLength(32)
        self.name.setPlaceholderText("Название, например Личный или Работа")
        layout.addWidget(self.name)
        self.secret = QLineEdit()
        self.secret.setEchoMode(QLineEdit.EchoMode.Password)
        self.secret.setPlaceholderText("Новый ключ Gemini API")
        layout.addWidget(self.secret)
        footer = QHBoxLayout()
        footer.addWidget(button("Готово", self.accept, "quiet"))
        footer.addStretch()
        self.add = button("Сохранить и использовать", lambda: self.apply("add"), "primary")
        footer.addWidget(self.add)
        layout.addLayout(footer)
        for btn in self.findChildren(type(self.add)):
            btn.setAutoDefault(False)
        self.saved.currentIndexChanged.connect(self.update_buttons)
        self.load(request("/v1/keys", timeout=3))

    def load(self, data):
        self.data = data
        self.status.setText(active_label(data))
        self.saved.clear()
        self.saved.addItems(data.get("names", []))
        if data.get("active"):
            self.saved.setCurrentText(data["active"])
        self.add.setEnabled(bool(data.get("ok")))
        self.update_buttons()

    def update_buttons(self):
        name = self.saved.currentText()
        self.saved.setEnabled(bool(name))
        self.activate.setEnabled(bool(name) and self.data.get("active") != name)
        self.delete.setEnabled(bool(name))

    def apply(self, action):
        name = self.name.text().strip() if action == "add" else self.saved.currentText()
        payload = {"action": action, "name": name}
        if action == "add":
            value = self.secret.text().strip()
            if not name or not value or name.startswith("AIza") or name == value:
                QMessageBox.warning(self, "GeminiOS", "Укажите название и ключ в разных полях.")
                return
            payload["api_key"] = value
            if name in self.data["names"]:
                payload["action"] = "replace"
        if payload["action"] in ("replace", "delete"):
            verb = "Удалить" if action == "delete" else "Заменить"
            if QMessageBox.question(self, "Ключи Gemini API", f"{verb} ключ «{name}»?",
                                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                    QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
                return
        result = request("/v1/keys", payload, timeout=5)
        if not result.get("ok"):
            QMessageBox.warning(self, "GeminiOS", "Не удалось сохранить изменение. Проверьте название, "
                                "формат ключа и доступность службы. Можно хранить до 32 ключей.")
            return
        if action == "add":
            self.secret.clear()
            self.name.clear()
        self.load(result)

    def done(self, code):
        self.secret.clear()
        super().done(code)
