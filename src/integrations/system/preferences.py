"""Desktop onboarding, Google services and per-category consent."""
import json
from pathlib import Path
import subprocess
import sys
from PyQt6.QtCore import QLocale, QProcess, Qt
from PyQt6.QtWidgets import (QCheckBox, QDialog, QGridLayout, QHBoxLayout, QLabel,
                             QPushButton, QVBoxLayout)
import privacy
from material import Choice

TITLES = {
    "profile": "Учесть мой профиль",
    "installation": "Учесть эту установку",
    "cpu": "Семейство процессора",
    "ram": "Объём памяти (группа)",
    "gpu": "Модель видеокарты",
    "errors": "Коды сбоев служб",
    "country": "Страна установки",
}


def note(text):
    label = QLabel(text)
    label.setWordWrap(True)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setObjectName("caption")
    return label


class Panel(QDialog):
    def __init__(self, parent, title):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumWidth(580)
        self.box = QVBoxLayout(self)
        self.box.setContentsMargins(24, 22, 24, 22)
        self.box.setSpacing(13)
        header = QLabel(title)
        header.setObjectName("heading")
        self.box.addWidget(header)

    def action(self, text, command):
        return self.parentWidget().button(text, command)


class Google(Panel):
    def __init__(self, parent):
        super().__init__(parent, "Google и рабочий стол")
        self.box.addWidget(note("В разделе «Сетевые учётные записи» выберите Google. Доступ к Диску можно отозвать в тех же настройках. Вход в Google не включает статистику."))
        installed = Path("/usr/share/accounts/providers/kde/google.provider").exists()
        if installed:
            self.box.addWidget(self.action("Добавить аккаунт Google в KDE  →", ["kcmshell6", "kcm_kaccounts"]))
            self.box.addWidget(self.action("Google Диск в Dolphin", ["dolphin", "gdrive:/"]))
        elif not privacy.LIVE.is_mount():
            self.box.addWidget(self.action("Установить интеграцию KDE", ["konsole", "--hold", "-e", "sudo", "gemini-update", "google"]))
        self.box.addWidget(note("В браузере используется сеанс Firefox. Вводите пароль только на странице Google."))
        grid = QGridLayout()
        for i, (text, url) in enumerate([
            ("Войти в Google", "accounts.google.com/"), ("Gmail", "mail.google.com/"),
            ("Диск", "drive.google.com/"), ("Календарь", "calendar.google.com/"),
            ("Документы", "docs.google.com/"), ("Фото", "photos.google.com/"),
            ("Meet", "meet.google.com/"), ("Gemini", "gemini.google.com/")]):
            grid.addWidget(self.action(text, ["firefox", "https://" + url]), i // 2, i % 2)
        self.box.addLayout(grid)


class Privacy(Panel):
    def __init__(self, parent):
        super().__init__(parent, "Добровольная статистика")
        self.box.addWidget(note("По умолчанию ничего не отправляется. Выберите сведения для проекта GeminiOS в Google Firebase. Каждый флажок независим."))
        self.checks = {}
        prefs = privacy.read(privacy.PREFS)
        grid = QGridLayout()
        for i, (key, title) in enumerate(TITLES.items()):
            check = self.checks[key] = QCheckBox(title)
            check.setChecked(prefs.get(key) is True)
            grid.addWidget(check, i // 2, i % 2)
        self.checks["installation"].setEnabled(privacy.INSTALL.exists())
        if not privacy.INSTALL.exists():
            self.checks["installation"].setChecked(False)
        self.country = Choice()
        self.country.addItem("Выберите страну…", "")
        codes = {}
        for loc in QLocale.matchingLocales(QLocale.Language.AnyLanguage, QLocale.Script.AnyScript, QLocale.Country.AnyCountry):
            code = QLocale.territoryToCode(loc.territory())
            if len(code) == 2:
                codes[code] = QLocale.territoryToString(loc.territory())
        for code, name in sorted(codes.items(), key=lambda pair: pair[1]):
            self.country.addItem(f"{name} ({code})", code)
        self.country.setCurrentIndex(max(0, self.country.findData(prefs.get("code", ""))))
        self.country.setEnabled(self.checks["country"].isChecked())
        self.checks["country"].toggled.connect(self.country.setEnabled)
        grid.addWidget(self.country, 3, 1)
        self.box.addLayout(grid)
        self.box.addWidget(note("При согласии Firebase создаёт отдельный случайный ID профиля и видит сетевой IP. Без адреса почты, Google-аккаунта, серийных номеров, IP в отчёте и текстов журналов. Страна указывается вручную."))
        self.box.addWidget(note("Отправка при сохранении и при входе в систему не чаще раза в день. Отключение останавливает будущие отправки. Ранее отправленные сведения остаются в Firebase."))
        self.message = note("")
        self.box.addWidget(self.message)
        buttons = QHBoxLayout()
        for text, slot in [("Ничего не отправлять", self.disable), ("Предпросмотр", self.preview), ("Сохранить", self.save)]:
            btn = QPushButton(text)
            btn.clicked.connect(slot)
            buttons.addWidget(btn)
        self.box.addLayout(buttons)
        self.worker = QProcess(self)
        self.worker.finished.connect(self.finished)
        self.worker.errorOccurred.connect(lambda _: self.message.setText("Не удалось запустить отправку."))
        if privacy.LIVE.is_mount():
            self.message.setText("В Live-сеансе отправка отключена. Выбор доступен после установки.")

    def selection(self):
        return {k: c.isChecked() for k, c in self.checks.items()} | {"code": self.country.currentData()}

    def preview(self):
        try:
            data = privacy.snapshot(self.selection())
            self.message.setText(json.dumps(data, ensure_ascii=False) if data else "Нет данных для отправки.")
        except (OSError, subprocess.SubprocessError):
            self.message.setText("Не удалось получить сведения.")

    def disable(self):
        for check in self.checks.values():
            check.setChecked(False)
        self.save()

    def save(self):
        if privacy.LIVE.is_mount():
            self.message.setText("В Live-сеансе статистика отключена.")
            return
        if self.worker.state() != QProcess.ProcessState.NotRunning:
            self.worker.kill()
            self.worker.waitForFinished(1500)
        try:
            privacy.configure(self.selection())
        except (OSError, ValueError) as exc:
            self.message.setText(str(exc))
            return
        if privacy.enabled(self.selection()):
            self.message.setText("Настройки сохранены. Отправка…")
            self.worker.start(sys.executable, ["-I", str(Path(privacy.__file__).resolve()), "--now"])
        else:
            self.message.setText("Статистика отключена.")

    def finished(self, code, status):
        self.message.setText("Отчёт отправлен." if code == 0 else "Настройки сохранены. Отчёт не отправлен.")

    def done(self, result):
        if self.worker.state() != QProcess.ProcessState.NotRunning:
            self.worker.kill()
            self.worker.waitForFinished(1500)
        super().done(result)


class Software(Panel):
    def __init__(self, parent):
        super().__init__(parent, "Обновления и приложения")
        self.box.addWidget(note("GeminiOS 2.x • Обновление системы проверит пакеты Aurora и обновит Arch Linux вместе с ядром. Сохраните документы и сделайте резервную копию перед началом."))
        terminal = ["konsole", "--hold", "-e"]
        self.box.addWidget(self.action("Проверить доступную версию", terminal + ["gemini-update", "check"]))
        self.box.addWidget(self.action("Обновить GeminiOS и Arch Linux", terminal + ["sudo", "gemini-update", "upgrade"]))
        self.box.addWidget(note("NetInstall устанавливает полный набор автоматически. Здесь можно восстановить программы или добавить их в прежнюю установку Core. В набор входят Kate, Ark, Okular, Gwenview, Spectacle, Haruna, языковые пакеты, шрифты, драйверы Vulkan и инструменты разработки. Размер загрузки покажет pacman перед подтверждением."))
        self.box.addWidget(self.action("Установить или восстановить приложения", terminal + ["sudo", "gemini-update", "desktop"]))
