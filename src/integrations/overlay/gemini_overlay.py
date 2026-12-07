#!/usr/bin/env python3
"""Spotlight — per-chat model and mode, local history, no automatic sends."""

import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from uuid import uuid4

from PyQt6.QtCore import QEvent, Qt, QThread, QTimer
from PyQt6.QtGui import QIcon, QKeySequence, QShortcut, QTextDocument
from PyQt6.QtNetwork import QLocalServer, QLocalSocket
from PyQt6.QtWidgets import (
    QApplication,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QScrollArea,
    QSizePolicy,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

if Path("/usr/lib/geminid/gemini_client.py").exists():
    sys.path[:0] = ["/usr/lib/geminid", "/usr/lib/geminios"]
else:
    sys.path[:0] = [
        str(Path(__file__).resolve().parents[2] / "geminid"),
        str(Path(__file__).resolve().parents[1] / "system"),
    ]
from gemini_client import request as api_request
from material import Choice, STYLE, Orbit, button, label

SOCKET_NAME = f"geminios-overlay-{os.getuid()}"
STORAGE_DIR = Path.home() / ".local/share/geminios"
CHATS_FILE = STORAGE_DIR / "chats.json"
MODES = {
    "chat": ("Чат", "Напишите сообщение"),
    "code": ("Код", "Опишите задачу или вставьте код"),
    "agent": ("План", "Что нужно сделать? Команды не выполняются автоматически"),
    "search": ("Пакеты", "Поиск по репозиториям gem"),
}
QSS = (
    STYLE
    + """
QListWidget::item {padding:11px 9px; border-radius:13px; margin:2px 0; color:#c6cce2;}
QListWidget::item:hover {background:#2b3042;}
QListWidget::item:selected {background:#384975; color:#ecf1ff;}
QLabel#hero {font-size:28px; font-weight:600; color:#dfe6ff;}
QPushButton#suggestion {padding:15px 18px; text-align:left; background:#282d40; border-radius:18px;}
QPushButton#suggestion:hover {background:#394665;}
QFrame#mine {background:#30426a; border-radius:19px; border-bottom-right-radius:4px;}
QFrame#answer {background:#212433; border-radius:19px; border-bottom-left-radius:4px;}
QTextBrowser, QPlainTextEdit#input {background:transparent; padding:0; border:0; font-size:15px;}
QPushButton#mode {border-radius:13px; font-size:13px; padding:7px 12px; background:transparent; color:#c8cee8;}
QPushButton#mode:hover {background:#34394e;}
QPushButton#mode:checked {background:#435783; color:#f6f7ff;}
"""
)


class Request(QThread):
    def __init__(self, endpoint, payload=None):
        super().__init__()
        self.endpoint, self.payload = endpoint, payload
        self.result = {"ok": False, "response": "Не удалось получить ответ."}

    def run(self):
        if self.endpoint == "search":
            try:
                proc = subprocess.run(
                    ["gem", "search", "--", self.payload["prompt"]],
                    capture_output=True,
                    text=True,
                    timeout=25,
                )
                self.result = {
                    "ok": proc.returncode == 0,
                    "backend": "gem",
                    "response": proc.stdout or proc.stderr or "Ничего не найдено.",
                }
            except (OSError, subprocess.TimeoutExpired) as exc:
                self.result["response"] = str(exc)
        else:
            self.result = api_request(self.endpoint, self.payload, timeout=200)


class MessageText(QTextBrowser):
    """Reflow on resizing. Do not load images or files referenced by model output."""

    def loadResource(self, kind, url):
        return None

    def __init__(self, message):
        super().__init__()
        self.setOpenLinks(False)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.document().documentLayout().documentSizeChanged.connect(
            lambda size: self.setFixedHeight(int(size.height()) + 4)
        )
        if message["role"] == "user" or message.get("backend") == "gem":
            self.setPlainText(message["content"])
        else:
            self.document().setMarkdown(
                message["content"],
                QTextDocument.MarkdownFeature.MarkdownDialectGitHub
                | QTextDocument.MarkdownFeature.MarkdownNoHTML,
            )


class GeminiSpotlightWindow(QWidget):
    def __init__(self, initial_prompt=""):
        super().__init__()
        self.setObjectName("window")
        self.setWindowTitle("Gemini Spotlight")
        icon = Path("/usr/share/icons/hicolor/scalable/apps/gemini-spotlight.svg")
        if icon.is_file():
            self.setWindowIcon(QIcon(str(icon)))
        self.resize(1120, 740)
        self.setMinimumSize(760, 520)
        self.setStyleSheet(QSS)
        self.sessions = []
        self.current_session_id = None
        self.worker = self.model_worker = None
        self.drafts = {}
        self.catalog = {}
        self.jobs = set()
        self._init_ui()
        self._load_history()
        self.refresh_status()
        for key, action in [
            ("Ctrl+N", self.on_new_chat),
            ("Ctrl+F", self.find_chat),
            ("Ctrl+S", self.on_export_chat),
            ("F2", self.rename_chat),
            ("Ctrl+W", self.hide),
            ("Ctrl+Q", self.full_quit),
            ("Escape", self.on_escape),
        ]:
            QShortcut(QKeySequence(key), self, action)
        if initial_prompt:
            self.input_edit.setPlainText(initial_prompt)

    def _init_ui(self):
        root = QHBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(14)
        self.side = QFrame()
        self.side.setObjectName("surface")
        self.side.setFixedWidth(252)
        side = QVBoxLayout(self.side)
        side.setContentsMargins(14, 22, 14, 16)
        side.setSpacing(12)
        side.addWidget(label("  ✦   Gemini Spotlight", "heading"))
        side.addSpacing(6)
        side.addWidget(button("+   Новый чат", self.on_new_chat, "primary"))
        self.search_box = QLineEdit()
        self.search_box.setPlaceholderText("Поиск по чатам")
        self.search_box.setClearButtonEnabled(True)
        self.search_box.textChanged.connect(self._on_search_history)
        side.addWidget(self.search_box)
        self.list_title = label("", "eyebrow")
        side.addWidget(self.list_title)
        self.history_list = QListWidget()
        self.history_list.currentRowChanged.connect(self._on_session_selected)
        self.history_list.itemDoubleClicked.connect(lambda _: self.rename_chat())
        self.history_list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.history_list.customContextMenuRequested.connect(self.context_menu)
        side.addWidget(self.history_list, 1)
        side.addWidget(button("Настройки и инструменты", self.tools_menu, "quiet"))
        root.addWidget(self.side)
        main = QVBoxLayout()
        main.setSpacing(12)
        main.setContentsMargins(4, 6, 8, 6)
        root.addLayout(main, 1)
        header = QHBoxLayout()
        header.addWidget(button("☰", lambda: self.side.setVisible(self.side.isHidden()), "quiet"))
        self.title = label("", "heading")
        self.title.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        header.addWidget(self.title, 1)
        self.models = Choice()
        self.models.setAccessibleName("Модель для этого чата")
        self.models.setMinimumContentsLength(17)
        self.models.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.models.setMaximumWidth(360)
        self.models.setMinimumWidth(225)
        self.models.activated.connect(self.choose_model)
        header.addWidget(self.models)
        self.more = button("•••", self.chat_menu, "quiet")
        self.more.setAccessibleName("Управление чатом")
        header.addWidget(self.more)
        main.addLayout(header)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.feed = QWidget()
        self.msg_layout = QVBoxLayout(self.feed)
        self.msg_layout.setContentsMargins(4, 4, 10, 4)
        self.msg_layout.setSpacing(14)
        self.scroll.setWidget(self.feed)
        main.addWidget(self.scroll, 1)
        self.backend_badge = label("", "caption", True)
        main.addWidget(self.backend_badge)
        box = QFrame()
        box.setObjectName("card")
        layout = QVBoxLayout(box)
        layout.setContentsMargins(14, 14, 14, 12)
        self.input_edit = QPlainTextEdit()
        self.input_edit.setObjectName("input")
        self.input_edit.setFixedHeight(64)
        self.input_edit.installEventFilter(self)
        layout.addWidget(self.input_edit)
        actions = QHBoxLayout()
        actions.setSpacing(2)
        self.modes = {}
        for key, (name, _) in MODES.items():
            b = button(name, lambda _, k=key: self._set_mode(k), "mode")
            b.setCheckable(True)
            self.modes[key] = b
            actions.addWidget(b)
        actions.addStretch()
        self.send_btn = button("Отправить  ↑", self.on_send, "primary")
        self.stop_btn = button("Стоп", self.on_escape, "danger")
        self.stop_btn.hide()
        actions.addWidget(self.stop_btn)
        actions.addWidget(self.send_btn)
        layout.addLayout(actions)
        main.addWidget(box)
        main.addWidget(
            label("Enter  ·  отправить       Shift + Enter  ·  новая строка       Ctrl + N  ·  новый чат"),
            0,
            Qt.AlignmentFlag.AlignCenter,
        )

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.width() < 895:
            self.side.hide()

    def closeEvent(self, event):
        self.hide()
        event.ignore()

    def full_quit(self):
        self.hide()
        if self.jobs:
            self.quitting = True
        else:
            QApplication.quit()

    def eventFilter(self, obj, event):
        if (
            obj is self.input_edit
            and event.type() == QEvent.Type.KeyPress
            and event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter)
            and not event.modifiers() & Qt.KeyboardModifier.ShiftModifier
        ):
            self.on_send()
            return True
        return super().eventFilter(obj, event)

    def _load_history(self):
        STORAGE_DIR.mkdir(mode=0o700, parents=True, exist_ok=True)
        if CHATS_FILE.exists():
            try:
                data = json.loads(CHATS_FILE.read_text())
                sessions = data["chats"]
                if not isinstance(sessions, list) or not all(
                    isinstance(s, dict)
                    and isinstance(s.get("id"), str)
                    and isinstance(s.get("title"), str)
                    and isinstance(s.get("messages"), list)
                    and all(
                        isinstance(m, dict)
                        and isinstance(m.get("content"), str)
                        and m.get("role") in ("user", "assistant", "model")
                        for m in s["messages"]
                    )
                    for s in sessions
                ):
                    raise ValueError
                for s in sessions:
                    if s.get("mode") not in MODES:
                        s["mode"] = "chat"
                    if any(str(m.get("backend", "")).startswith("gemma-local") for m in s["messages"]):
                        s["local_context"] = True
                self.sessions = sessions
                self.current_session_id = data.get("active")
            except (KeyError, TypeError, ValueError):
                CHATS_FILE.rename(STORAGE_DIR / f"chats-{uuid4().hex}.bak")
                QMessageBox.warning(self, "История", "Повреждённая история сохранена отдельным файлом .bak.")
        if not self.sessions:
            self._create_session()
        if not self.current():
            self.current_session_id = self.sessions[0]["id"]
        self._refresh_history_list()
        self._load_session_messages(self.current())

    def current(self):
        return next((s for s in self.sessions if s["id"] == self.current_session_id), None)

    def _save_history(self):
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=STORAGE_DIR, delete=False) as f:
            json.dump({"chats": self.sessions, "active": self.current_session_id}, f, ensure_ascii=False)
        os.replace(f.name, CHATS_FILE)

    def _create_session(self, title="Новый диалог"):
        s = dict(id=uuid4().hex, title=title, created_at=time.time(), messages=[], mode="chat", model="auto")
        self.sessions.insert(0, s)
        self.current_session_id = s["id"]
        self._save_history()
        return s

    def find_chat(self):
        self.side.show()
        self.search_box.setFocus()
        self.search_box.selectAll()

    def _on_search_history(self, query):
        query = query.casefold().strip()
        view = self.history_list
        view.blockSignals(True)
        view.clear()
        for s in sorted(
            self.sessions,
            key=lambda s: (s.get("pinned", False), s.get("updated", s.get("created_at", 0))),
            reverse=True,
        ):
            if (
                query
                and query not in s["title"].casefold()
                and not any(query in m["content"].casefold() for m in s["messages"])
            ):
                continue
            item = QListWidgetItem(("★   " if s.get("pinned") else "") + s["title"])
            item.setData(Qt.ItemDataRole.UserRole, s["id"])
            item.setToolTip(f"{s['title']}  ·  {len(s['messages'])}")
            view.addItem(item)
            if s["id"] == self.current_session_id:
                view.setCurrentItem(item)
        view.blockSignals(False)
        self.list_title.setText(("  НАЙДЕНО" if query else "  ИСТОРИЯ") + f"    {view.count()}")

    def _refresh_history_list(self):
        self._on_search_history(self.search_box.text())
        self.title.setText(self.current()["title"])
        self.title.setToolTip(self.current()["title"])

    def _on_session_selected(self, row):
        item = self.history_list.item(row)
        if item:
            self.drafts[self.current_session_id] = self.input_edit.toPlainText()
            self.current_session_id = item.data(Qt.ItemDataRole.UserRole)
            self._save_history()
            self._load_session_messages(self.current())

    def on_new_chat(self):
        self.drafts[self.current_session_id] = self.input_edit.toPlainText()
        self._create_session()
        self.search_box.clear()
        self._refresh_history_list()
        self._load_session_messages(self.current())
        self.input_edit.setFocus()

    def rename_chat(self):
        s = self.current()
        text, ok = QInputDialog.getText(self, "Название чата", "Новое название", text=s["title"])
        if ok and text.strip():
            s["title"] = text.strip()[:100]
            self._save_history()
            self._refresh_history_list()

    def pin(self):
        s = self.current()
        s["pinned"] = not s.get("pinned")
        self._save_history()
        self._refresh_history_list()

    def remove(self, kind):
        s = self.current()
        prompt = {
            "clear": "Очистить сообщения в этом чате?",
            "delete": "Удалить этот чат?",
            "all": "Удалить все чаты, включая закреплённые?",
        }[kind]
        if (
            QMessageBox.question(
                self,
                "История",
                prompt,
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            != QMessageBox.StandardButton.Yes
        ):
            return
        if self.worker and (kind == "all" or self.worker.sid == s["id"]):
            self.on_escape()
        if kind == "all":
            self.sessions.clear()
            self.drafts.clear()
        elif kind == "delete":
            self.sessions.remove(s)
        else:
            s["messages"].clear()
        self.drafts.pop(s["id"], None)
        if not self.sessions:
            self._create_session()
        elif not self.current():
            self.current_session_id = self.sessions[0]["id"]
        self._save_history()
        self._refresh_history_list()
        self._load_session_messages(self.current())

    def context_menu(self, pos):
        item = self.history_list.itemAt(pos)
        if item:
            self.history_list.setCurrentItem(item)
            self.chat_menu(self.history_list.viewport().mapToGlobal(pos))

    def chat_menu(self, pos=None):
        m = QMenu(self)
        m.addAction("Открепить" if self.current().get("pinned") else "Закрепить", self.pin)
        m.addAction("Переименовать", self.rename_chat)
        m.addAction("Сохранить как…", self.on_export_chat)
        m.addSeparator()
        m.addAction("Очистить сообщения", lambda: self.remove("clear"))
        m.addAction("Удалить чат", lambda: self.remove("delete"))
        m.exec(pos or self.more.mapToGlobal(self.more.rect().bottomLeft()))
        m.deleteLater()

    def tools_menu(self):
        m = QMenu(self)
        for text, callback in [
            ("Обновить список моделей", self.discover),
            ("Ключ Gemini API", self.on_set_api_key),
            ("Настроить локальную Gemma", self.on_enable_gemma),
            ("Вставить из буфера", self.on_analyze_clipboard),
            ("Диагностика системы", self.on_run_doctor),
            ("Центр GeminiOS", lambda: subprocess.Popen(["gemini-center"])),
        ]:
            m.addAction(text, callback)
        m.addSeparator()
        m.addAction("Удалить всю историю", lambda: self.remove("all"))
        m.exec(self.sender().mapToGlobal(self.sender().rect().topLeft()))
        m.deleteLater()

    def _set_mode(self, mode, save=True):
        self.active_mode = mode
        self.current()["mode"] = mode
        for key, b in self.modes.items():
            b.setChecked(mode == key)
        self.input_edit.setPlaceholderText(MODES[mode][1])
        self.models.setEnabled(mode != "search")
        if save:
            self._save_history()
        self.status()

    def _load_session_messages(self, s):
        self.title.setText(s["title"])
        self.title.setToolTip(s["title"])
        self.input_edit.setPlainText(self.drafts.get(s["id"], ""))
        self._set_mode(s.get("mode", "chat"), False)
        self.populate_models()
        self.render()

    def render(self):
        while self.msg_layout.count():
            child = self.msg_layout.takeAt(0)
            if child.widget():
                child.widget().hide()
                child.widget().deleteLater()
        messages = self.current()["messages"]
        if not messages:
            self.msg_layout.addStretch()
            art = Orbit()
            art.setMaximumHeight(160)
            art.setMinimumHeight(82)
            self.msg_layout.addWidget(art)
            self.msg_layout.addWidget(label("Чем помочь?", "hero"), 0, Qt.AlignmentFlag.AlignCenter)
            self.msg_layout.addSpacing(6)
            for title, prompt, mode in [
                ("✦    Проверить систему", "Как проверить состояние системы и свободное место?", "chat"),
                ("⌘    Разобрать код", "Объясни, как работает этот код и что можно улучшить.\n", "code"),
                ("+    Найти пакет", "", "search"),
            ]:
                b = button(title, lambda _, p=prompt, k=mode: self.suggest(p, k), "suggestion")
                b.setMinimumWidth(310)
                self.msg_layout.addWidget(b, 0, Qt.AlignmentFlag.AlignCenter)
            self.msg_layout.addStretch()
        else:
            for i, m in enumerate(messages):
                self.message(m, i == len(messages) - 1)
            self.msg_layout.addStretch()
            QTimer.singleShot(0, self.bottom)

    def message(self, m, last):
        mine = m["role"] == "user"
        row = QWidget()
        h = QHBoxLayout(row)
        h.setContentsMargins(0, 0, 0, 0)
        card = QFrame()
        card.setObjectName("mine" if mine else "answer")
        v = QVBoxLayout(card)
        v.setContentsMargins(17, 10, 17, 14)
        head = QHBoxLayout()
        head.addWidget(
            label(("Вы" if mine else m.get("backend", "Spotlight")) + "   " + m.get("time", ""), "eyebrow")
        )
        head.addStretch()
        if mine:
            head.addWidget(
                button("В черновик", lambda: self.suggest(m["content"], m.get("mode", "chat")), "quiet")
            )
        elif last:
            head.addWidget(button("Повторить", self.retry, "quiet"))
        head.addWidget(button("Копировать", lambda: QApplication.clipboard().setText(m["content"]), "quiet"))
        v.addLayout(head)
        v.addWidget(MessageText(m))
        if mine:
            h.addStretch(1)
        h.addWidget(card, 6)
        if not mine:
            h.addStretch(1)
        self.msg_layout.addWidget(row)

    def bottom(self):
        bar = self.scroll.verticalScrollBar()
        bar.setValue(bar.maximum())

    def suggest(self, prompt, mode):
        self._set_mode(mode)
        self.input_edit.setPlainText(prompt)
        self.input_edit.setFocus()

    def refresh_status(self):
        self.config = api_request("/v1/status", timeout=2)
        self.populate_models()
        self.status()

    def status(self):
        if not hasattr(self, "config"):
            return
        if self.worker:
            text = "Получаем ответ…"
        elif self.active_mode == "search":
            text = "Поиск через gem • без отправки в ИИ"
        elif self.current().get("model", "auto").startswith("local:"):
            text = (
                "Только Ollama • без облака"
                if self.config.get("fallback_enabled")
                else "Включите Gemma в настройках"
            )
        elif self.config.get("cloud_configured"):
            text = "Gemini API • запрос и контекст чата отправляются в Google"
        elif self.config.get("fallback_enabled") and self.current().get("model", "auto") == "auto":
            text = "Локальная Gemma • ключ Gemini не задан"
        elif self.config.get("ok") is False:
            text = "Служба geminid недоступна"
        else:
            text = "Выберите ключ Gemini API или настройте Gemma в меню инструментов"
        self.backend_badge.setText(text)

    def populate_models(self):
        cfg = getattr(self, "config", {})
        selected = self.current().get("model", "auto")
        self.models.clear()
        self.models.addItem("Авто · Gemini / Gemma", "auto")
        for kind, names in [
            ("cloud", [cfg.get("cloud_model"), cfg.get("pro_model")]),
            ("local", [cfg.get("fallback_model")]),
        ]:
            for name in names + self.catalog.get(kind, []):
                if not name:
                    continue
                key = kind + ":" + name
                if self.models.findData(key) < 0:
                    self.models.addItem(("Облако" if kind == "cloud" else "Локально") + " · " + name, key)
        if self.models.findData(selected) < 0:
            self.models.addItem(selected, selected)
        self.models.addItem("Обновить список моделей…", "refresh")
        self.models.setCurrentIndex(self.models.findData(selected))
        self.models.setToolTip(self.models.currentText())

    def discover(self):
        if self.model_worker:
            return
        self.refresh_status()
        if not self.config.get("cloud_configured") and not self.config.get("fallback_enabled"):
            return
        self.backend_badge.setText("Проверяем доступные модели…")
        self.model_worker = Request("/v1/models")
        self.run_job(self.model_worker, self.catalog_ready)

    def catalog_ready(self, job):
        self.model_worker = None
        self.catalog = job.result
        self.populate_models()
        self.status()
        if self.catalog.get("failed") or self.catalog.get("ok") is False:
            self.backend_badge.setText("Часть моделей недоступна. Проверьте ключ и подключение.")

    def choose_model(self, index):
        key = self.models.itemData(index)
        if key == "refresh":
            self.populate_models()
            self.discover()
            return
        self.current()["model"] = key
        self.models.setToolTip(self.models.currentText())
        self._save_history()
        self.status()

    def run_job(self, job, complete):
        self.jobs.add(job)

        def finish():
            self.jobs.discard(job)
            if not job.isInterruptionRequested():
                complete(job)
            job.deleteLater()
            if getattr(self, "quitting", False) and not self.jobs:
                QApplication.quit()

        job.finished.connect(finish)
        job.start()

    def on_escape(self):
        if self.worker:
            self.worker.requestInterruption()
            self.worker = None
            self.busy(False)
            self.backend_badge.setText(
                "Ожидание отменено. Уже отправленный запрос может завершиться на сервере."
            )
        else:
            self.input_edit.clear()

    def busy(self, active):
        self.send_btn.setVisible(not active)
        self.stop_btn.setVisible(active)
        self.status()

    def retry(self):
        messages = self.current()["messages"]
        if self.worker or len(messages) < 2 or messages[-2]["role"] != "user":
            return
        self.on_send(retry=True)

    def on_send(self, checked=False, *, retry=False):
        s = self.current()
        messages = s["messages"]
        prompt = messages[-2]["content"] if retry else self.input_edit.toPlainText().strip()
        if self.worker or not prompt:
            return
        if len(self.jobs) >= 4:
            return self.backend_badge.setText("Дождитесь завершения предыдущих запросов.")
        mode = messages[-2].get("mode", "chat") if retry else self.active_mode
        model = s.get("model", "auto")
        prefer, _, identifier = model.partition(":")
        history = messages[:-2] if retry else messages
        if (
            mode != "search"
            and prefer != "local"
            and self.config.get("cloud_configured")
            and s.get("local_context")
        ):
            if (
                QMessageBox.question(
                    self,
                    "Облачная модель",
                    "В этом чате есть локальные сообщения. Отправить запрос и контекст в Google?",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No,
                )
                != QMessageBox.StandardButton.Yes
            ):
                return
        if mode != "search" and (
            prefer == "local" or (prefer == "auto" and not self.config.get("cloud_configured"))
        ):
            s["local_context"] = True
        payload = {
            "prefer": prefer,
            "messages": [
                {"role": m["role"], "content": m["content"]}
                for m in history[-40:]
                if not m.get("error") and m.get("mode") != "search"
            ],
        }
        if identifier and identifier != "auto":
            payload["model"] = identifier
        if mode == "agent":
            endpoint = "/v1/agent/plan"
            payload["goal"] = prompt
        elif mode == "search":
            endpoint = "search"
            payload = {"prompt": prompt}
        else:
            endpoint = "/v1/chat"
            payload["prompt"] = (
                "Review or write code. Include verification steps.\n" if mode == "code" else ""
            ) + prompt
        if not messages and s["title"] in ("Новый диалог", "New Conversation", ""):
            s["title"] = " ".join(prompt.split())[:56]
        if retry:
            messages.pop()
        else:
            messages.append(
                {"role": "user", "content": prompt, "time": datetime.now().strftime("%H:%M"), "mode": mode}
            )
            self.input_edit.clear()
            self.drafts.pop(s["id"], None)
        s["updated"] = time.time()
        self._save_history()
        self._refresh_history_list()
        self.render()
        job = self.worker = Request(endpoint, payload)
        job.sid, job.mode, job.model = s["id"], mode, identifier
        self.busy(True)
        self.run_job(job, self.reply)

    def reply(self, job):
        self.worker = None
        self.busy(False)
        s = next((s for s in self.sessions if s["id"] == job.sid), None)
        if not s:
            return
        data = job.result
        text = data.get("response", "")
        backend = data.get("backend", "Spotlight")
        if backend.startswith("gemma-local"):
            s["local_context"] = True
        if not data.get("ok"):
            text = "Не удалось получить ответ.\n\n" + text
            backend = "Ошибка"
        elif "plan" in data:
            plan = data["plan"]
            lines = [plan.get("summary", "")]
            for i, step in enumerate(plan["steps"], 1):
                lines.append(f"{i}. **{step['risk']}**  `{step['cmd']}`  {step['reason']}")
            text = "\n\n".join(lines) + "\n\nКоманды не запускались. Проверьте их перед выполнением."
        elif job.model and job.model != "auto" and job.mode != "search":
            backend = job.model
        s["messages"].append(
            {
                "role": "assistant",
                "content": text or "Пустой ответ.",
                "time": datetime.now().strftime("%H:%M"),
                "mode": job.mode,
                "backend": backend,
                "error": not data.get("ok"),
            }
        )
        s["updated"] = time.time()
        self._save_history()
        self._refresh_history_list()
        if job.sid == self.current_session_id:
            self.render()

    def on_set_api_key(self):
        key, ok = QInputDialog.getText(
            self,
            "Google Gemini API Key",
            "Введите ваш ключ Google Gemini API (AIza...):",
            QLineEdit.EchoMode.Password,
        )
        if ok and key.strip():
            result = api_request("/v1/config", {"api_key": key.strip()}, timeout=5)
            if result.get("ok"):
                self.refresh_status()
            else:
                QMessageBox.warning(self, "Ошибка", result["response"])

    def on_run_doctor(self):
        subprocess.Popen(["konsole", "--hold", "-e", "gemini-doctor"])

    def on_analyze_clipboard(self):
        clip = QApplication.clipboard().text().strip()
        if not clip:
            QMessageBox.information(self, "Буфер обмена", "Буфер обмена в данный момент пуст.")
            return
        if self.input_edit.toPlainText().strip():
            self.on_new_chat()
        self.input_edit.setPlainText(f"Объясни или исправь содержимое буфера обмена:\n{clip[:4000]}")
        self.input_edit.setFocus()

    def on_enable_gemma(self):
        subprocess.Popen(["konsole", "--hold", "-e", "gemini", "enable-gemma"])

    def on_export_chat(self):
        current_sess = None
        for s in self.sessions:
            if s.get("id") == self.current_session_id:
                current_sess = s
                break
        if not current_sess or not current_sess.get("messages"):
            QMessageBox.information(self, "Экспорт", "В текущем диалоге пока нет сообщений для экспорта.")
            return

        filename, _ = QFileDialog.getSaveFileName(
            self,
            "Экспортировать диалог",
            str(Path.home() / "Spotlight.md"),
            "Markdown (*.md);;Text (*.txt)",
        )
        if filename:
            content = [f"# {current_sess.get('title', 'Диалог с Gemini')}\n\n"]
            for m in current_sess.get("messages", []):
                role = "Пользователь" if m.get("role") == "user" else "Gemini"
                content.append(f"### {role} ({m.get('time', '')})\n{m.get('content', '')}\n\n")
            try:
                with tempfile.NamedTemporaryFile(
                    mode="w", encoding="utf-8", dir=Path(filename).parent, delete=False
                ) as output:
                    output.writelines(content)
                os.replace(output.name, filename)
            except OSError as error:
                QMessageBox.warning(self, "Экспорт", str(error))
                return
            QMessageBox.information(self, "Экспорт завершен", f"Диалог успешно сохранен в:\n{filename}")

    def toggle_window(self):
        if self.isVisible() and not self.isMinimized() and self.isActiveWindow():
            self.hide()
        else:
            self.show()
            self.setWindowState(
                self.windowState() & ~Qt.WindowState.WindowMinimized | Qt.WindowState.WindowActive
            )
            self.raise_()
            self.activateWindow()
            self.input_edit.setFocus()


def main() -> int:
    parser = argparse.ArgumentParser(description="Gemini Spotlight Application")
    parser.add_argument("--prompt", default="", help="Draft for review")
    parser.add_argument("--clipboard", action="store_true")
    parser.add_argument("--toggle", action="store_true", help="Toggle existing window")
    args, qt_args = parser.parse_known_args()

    app = QApplication([sys.argv[0]] + qt_args)
    if args.clipboard:
        args.prompt = "Объясни текст из буфера обмена.\n" + app.clipboard().text()[:4000]
    app.setApplicationName("Gemini Spotlight")
    app.setDesktopFileName("geminios-overlay.desktop")

    # Single-instance handling via QLocalSocket
    test_socket = QLocalSocket()
    test_socket.connectToServer(SOCKET_NAME)
    if test_socket.waitForConnected(300):
        msg = json.dumps({"action": "toggle", "prompt": args.prompt})
        test_socket.write(msg.encode("utf-8"))
        test_socket.flush()
        test_socket.waitForBytesWritten(500)
        test_socket.disconnectFromServer()
        return 0

    # Start primary application instance
    win = GeminiSpotlightWindow(initial_prompt=args.prompt)

    server = QLocalServer()
    server.removeServer(SOCKET_NAME)
    server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
    if server.listen(SOCKET_NAME):

        def handle_client():
            client = server.nextPendingConnection()
            if client and client.waitForReadyRead(500):
                try:
                    payload = json.loads(client.readAll().data().decode("utf-8"))
                    prompt = payload.get("prompt", "")
                    if prompt:
                        if win.input_edit.toPlainText().strip():
                            win.on_new_chat()
                        win.input_edit.setPlainText(prompt)
                        win.show()
                        win.raise_()
                        win.activateWindow()
                    else:
                        win.toggle_window()
                except Exception:
                    win.toggle_window()
                client.disconnectFromServer()

        server.newConnection.connect(handle_client)

    screen = app.primaryScreen().availableGeometry()
    win.resize(min(win.width(), screen.width()), min(win.height(), screen.height()))
    win.move(
        screen.center().x() - win.width() // 2,
        screen.top() + (screen.height() - win.height()) // 2,
    )
    win.show()
    win.input_edit.setFocus()

    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
