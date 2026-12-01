from __future__ import annotations

import argparse
import ctypes
import datetime
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from PyQt6.QtCore import QEasingCurve, QLockFile, QObject, QPropertyAnimation, QRectF, QSize, Qt, QThread, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import QAction, QColor, QDesktopServices, QFont, QFontDatabase, QIcon, QLinearGradient, QMovie, QPainter, QPainterPath, QPixmap
from PyQt6.QtWidgets import (QApplication, QCheckBox, QComboBox, QFileDialog, QFrame, QGraphicsOpacityEffect, QHBoxLayout, QWidgetAction,
                            QLabel, QMainWindow, QMenu, QMessageBox, QPushButton, QScrollArea,
                            QSizePolicy, QSystemTrayIcon, QTextEdit, QVBoxLayout, QWidget)

from core import (APP_DIR, APP_NAME, APP_DISPLAY, BOT_URL, DATA_DIR, RESOURCE_DIR, SITE_URL, VERSION, AppError,
                  Controller, Settings, create_shortcut, default_zapret, is_admin, strategies,
                  strategy_command)
from motion import SmoothButton, ThemeSwitch, ToggleSwitch, TypingTitle, reveal
from themes import LIGHT_COLORS, stylesheet
from calibration_ui import CalibrationDialog
from branding import app_icon, brand_pixmap, configure_windows_identity, set_window_brand
from widgets import ClearCheckBox, MessageDialog, SmoothScrollArea, StrategyCombo, TrayNotice, strategy_title
from welcome import WelcomeDialog
from core import find_zapret


STYLE = """
QMainWindow, QWidget#page { background: #080f1c; color: #e9f0fb; }
QWidget { font-family: 'Segoe UI'; font-size: 13px; color: #e9f0fb; }
QLabel { background: transparent; }
QLabel#muted { color: #8e9db5; }
QLabel#eyebrow { color: #7195cb; font-size: 11px; font-weight: 700; }
QLabel#title { font-size: 26px; font-weight: 700; }
QLabel#cardTitle { font-size: 17px; font-weight: 600; }
QLabel#status { background: #192535; color: #b7c8e0; border-radius: 12px; padding: 6px 12px; font-size: 12px; }
QFrame#card { background: #101b2c; border: 1px solid #22314a; border-radius: 16px; }
QPushButton { background: #1b2b43; border: 1px solid #2a405e; border-radius: 9px; padding: 11px 16px; font-weight: 600; }
QPushButton:pressed { background: #16263e; }
QPushButton:focus, QComboBox:focus { border: 1px solid #69abff; }
QPushButton:disabled { background: #142034; border-color: #21304a; color: #53647d; }
QPushButton#primary { background: #0066ff; border: 1px solid #3287ff; color: white; }
QPushButton#primary:disabled { background: #163964; border-color: #244a78; color: #758da9; }
QPushButton#danger { color: #ffabb7; background: #302234; border-color: #563144; }
QPushButton#link { background: transparent; border: none; padding: 5px 0; color: #68aaff; text-align: left; }
QPushButton#trayExit { background: transparent; border: none; color: #ff727f; text-align: left; padding: 8px 18px; font-weight: 600; }
QComboBox { background: #0c1525; border: 1px solid #30445e; border-radius: 9px; padding: 10px 12px; min-height: 20px; }
QComboBox:hover { border-color: #5783bb; }
QComboBox::drop-down { border: none; width: 30px; }
QComboBox QAbstractItemView { background: #152238; color: #e9f0fb; selection-background-color: #155fc5; padding: 4px; }
QLineEdit { background:#0c1525; border:1px solid #30445e; border-radius:10px; padding:12px 14px; }
QLineEdit:focus { border-color:#3287ff; }
QListWidget#strategyList { background:transparent; border:none; outline:none; }
QWidget#trayNotice { background:#101b2c; border:1px solid #30425c; border-radius:14px; }
QCheckBox { color: #a5b4ca; spacing: 9px; }
QCheckBox::indicator { width: 17px; height: 17px; }
QTextEdit { background: #0a1322; border: 1px solid #24354d; border-radius: 9px; color: #afc0d8; font-family: Consolas; font-size: 12px; padding: 9px; }
QScrollArea { border: none; background: #080f1c; }
QScrollBar:vertical { background: #0d1728; width: 10px; }
QScrollBar::handle:vertical { background: #30425c; min-height: 30px; border-radius: 5px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QMenu { background: #142239; border: 1px solid #30425c; padding: 6px; }
QMenu::item { padding: 8px 18px; }
QMenu::item:selected { background: #20508a; }
QTableWidget { background: #0a1322; alternate-background-color: #101b2c; color: #e9f0fb; border: 1px solid #24354d; gridline-color: #24354d; selection-background-color: #20508a; }
QHeaderView::section { background: #1b2b43; color: #e9f0fb; border: none; padding: 9px; }
QProgressBar { background: #1b2b43; border: none; border-radius: 6px; height: 18px; text-align: center; }
QProgressBar::chunk { background: #0066ff; border-radius: 6px; }
QLabel#recommendation { background:#12352f; color:#6be0b5; border-radius:10px; padding:14px 16px; font-size:14px; font-weight:600; }
QMessageBox { background: #101b2c; }
"""


def label(text, name=None, wrap=False):
    widget = QLabel(text)
    if name:
        widget.setObjectName(name)
    widget.setWordWrap(wrap)
    return widget


def button(text, callback, name=None):
    widget = SmoothButton(text)
    if name:
        widget.setObjectName(name)
    widget.setCursor(Qt.CursorShape.PointingHandCursor)
    widget.clicked.connect(callback)
    return widget


def open_url(url):
    QDesktopServices.openUrl(QUrl(url))


class AnimatedBanner(QWidget):
    """The owner's original KORSHUN BOTS advertising GIF, at its original aspect ratio."""
    def __init__(self):
        super().__init__()
        self.setMinimumHeight(155)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.movie = QMovie(str(RESOURCE_DIR / "assets" / "banner.gif"))
        # Stream frames: caching all 192 full-size RGBA frames would cost ~270 MB.
        self.movie.setCacheMode(QMovie.CacheMode.CacheNone)
        self.movie.frameChanged.connect(lambda _: self.update())
        # Also restart finite-loop GIFs if a replacement asset is supplied later.
        self.movie.finished.connect(self.movie.start)
        self.movie.start()
        self.setToolTip("korshunbots.ru — открыть сайт")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAccessibleName("Анимированный рекламный баннер KORSHUN BOTS. Открыть сайт.")
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def heightForWidth(self, width):
        return int(width * 360 / 1020)

    def sizeHint(self):
        return QSize(920, 325)

    def resizeEvent(self, event):
        # One scale factor for both axes: no stretched GIF frames or typography.
        height = round(self.width() * 360 / 1020)
        if self.height() != height:
            self.setFixedHeight(height)
        super().resizeEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        clip = QPainterPath()
        clip.addRoundedRect(QRectF(self.rect()), 15, 15)
        painter.setClipPath(clip)
        painter.fillRect(self.rect(), QColor("#061123"))
        scale = min(self.width() / 1020, self.height() / 360)
        painter.translate((self.width() - 1020 * scale) / 2, (self.height() - 360 * scale) / 2)
        painter.scale(scale, scale)
        frame = self.movie.currentPixmap()
        if not frame.isNull():
            painter.drawPixmap(0, 0, 1020, 360, frame)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            open_url(SITE_URL)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Space):
            open_url(SITE_URL)
        else:
            super().keyPressEvent(event)


class Job(QObject):
    succeeded = pyqtSignal(object)
    failed = pyqtSignal(str)
    done = pyqtSignal()

    def __init__(self, callback):
        super().__init__()
        self.callback = callback

    def run(self):
        try:
            self.succeeded.emit(self.callback())
        except Exception as exc:
            self.failed.emit(str(exc))
        finally:
            self.done.emit()


class Window(QMainWindow):
    def __init__(self, preview=False):
        super().__init__()
        self.preview = preview
        self.preview_dir = tempfile.TemporaryDirectory(prefix="KORSHUNZapret-preview-") if preview else None
        preview_path = Path(self.preview_dir.name) if self.preview_dir else None
        self.settings = Settings(preview_path / "settings.json" if preview_path else None)
        self.theme = self.settings.get("theme", "dark")
        self.controller = Controller(preview_path / "logs" if preview_path else None)
        self.root = Path(self.settings.get("zapret_path", str(default_zapret())))
        self.root = find_zapret(self.root) or default_zapret()
        self.busy = False
        self.polling = False
        self.jobs = []
        self.quitting = False
        self.testing = None
        self.state = {"running": False, "proxy": False, "service": None, "legacy": None, "external": []}
        self.setWindowTitle(APP_DISPLAY)
        set_window_brand(self)
        self.resize(1060, 1080)
        self.setMinimumSize(780, 650)
        self.build_ui()
        self.build_tray()
        self.apply_theme(self.theme, save=False)
        self.reload_strategies()
        if self.settings.warning:
            self.log(self.settings.warning)
        self.log("Интерфейс готов. Выбери стратегию и режим запуска.")
        self.poll_timer = QTimer(self)
        self.poll_timer.timeout.connect(self.poll)
        self.poll_timer.start(2500)
        QTimer.singleShot(0, self.poll)
        if not preview:
            QTimer.singleShot(1000, self.first_run_shortcut)
        self.remember_timer = QTimer(self)
        self.remember_timer.setSingleShot(True)
        self.remember_timer.timeout.connect(self.remember)
        self.strategy.currentIndexChanged.connect(lambda _: self.remember_timer.start(350))
        self.mode.currentIndexChanged.connect(lambda _: self.remember_timer.start(350))
        self.minimize_tray.toggled.connect(lambda _: self.remember_timer.start(350))
        self.motion_toggle.toggled.connect(lambda _: self.remember_timer.start(350))

    def card(self, title, caption):
        frame = QFrame()
        frame.setObjectName("card")
        box = QVBoxLayout(frame)
        box.setContentsMargins(22, 19, 22, 21)
        box.setSpacing(12)
        box.addWidget(label(title, "cardTitle"))
        box.addWidget(label(caption, "muted", True))
        return frame, box

    def build_ui(self):
        area = SmoothScrollArea()
        self.scroll_area = area
        area.setWidgetResizable(True)
        page = QWidget()
        page.setObjectName("page")
        content = QVBoxLayout(page)
        content.setContentsMargins(30, 26, 30, 24)
        content.setSpacing(18)
        header = QHBoxLayout()
        self.avatar = QLabel()
        self.avatar.setPixmap(QPixmap(str(RESOURCE_DIR / "assets" / "avatar.png")).scaled(
            66, 66, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
        header.addWidget(self.avatar)
        heading = QVBoxLayout()
        heading.setSpacing(2)
        self.typing_title = TypingTitle()
        heading.addWidget(self.typing_title)
        heading.addWidget(label("KORSHUN ZAPRET  /  Управление подключением", "muted"))
        header.addLayout(heading)
        header.addStretch()
        self.theme_switch = ThemeSwitch(self.theme != "light")
        self.theme_switch.toggled.connect(lambda dark: self.apply_theme("dark" if dark else "light"))
        header.addWidget(self.theme_switch)
        header.addSpacing(12)
        self.badge = label("●  Проверка статуса…", "status")
        header.addWidget(self.badge, 0, Qt.AlignmentFlag.AlignVCenter)
        content.addLayout(header)
        self.banner = AnimatedBanner()
        content.addWidget(self.banner)
        row = QHBoxLayout()
        row.setSpacing(18)
        strategy_card, strategy_box = self.card("Подключение", "Выбери стратегию, которая работает у твоего провайдера.")
        strategy_box.addWidget(label("СТРАТЕГИЯ", "eyebrow"))
        self.strategy = StrategyCombo()
        self.strategy.setAccessibleName("Стратегия zapret")
        strategy_box.addWidget(self.strategy)
        strategy_box.addWidget(label("РЕЖИМ ЗАПУСКА", "eyebrow"))
        self.mode = QComboBox()
        self.mode.addItem("Обычный — до выхода из приложения", False)
        self.mode.addItem("Служба Windows — с автозапуском", True)
        self.mode.setCurrentIndex(1 if self.settings.get("service_mode", False) else 0)
        self.mode.setAccessibleName("Режим запуска")
        strategy_box.addWidget(self.mode)
        controls = QHBoxLayout()
        self.start_button = button("Включить обход", self.start_bypass, "primary")
        self.stop_button = button("Отключить", self.stop_bypass, "danger")
        controls.addWidget(self.start_button, 3)
        controls.addWidget(self.stop_button, 2)
        strategy_box.addLayout(controls)
        self.connection_hint = label("Состояние процесса не гарантирует доступность сайтов.", "muted", True)
        strategy_box.addWidget(self.connection_hint)
        row.addWidget(strategy_card, 3)
        proxy_card, proxy_box = self.card("Telegram", "Локальный прокси из комплекта TgWsProxy.")
        self.proxy_status = label("●  Прокси выключен", "muted")
        proxy_box.addWidget(self.proxy_status)
        proxy_box.addWidget(label("После запуска параметры подключения доступны в журнале прокси.", "muted", True))
        self.proxy_button = button("Включить прокси", self.toggle_proxy)
        proxy_box.addWidget(self.proxy_button)
        proxy_box.addWidget(button("Открыть журнал прокси", self.open_proxy_log, "link"))
        proxy_box.addStretch()
        proxy_box.addWidget(button("@korshunbotsBOT", lambda: open_url(BOT_URL), "link"))
        proxy_box.addWidget(button("korshunbots.ru", lambda: open_url(SITE_URL), "link"))
        row.addWidget(proxy_card, 2)
        content.addLayout(row)
        tools_card, tools_box = self.card("Инструменты", "Тестирование, расположение zapret и настройки приложения.")
        tools_row = QHBoxLayout()
        self.test_button = button("Подобрать стратегию", self.run_tests)
        self.folder_button = button("Папка zapret", self.choose_folder)
        self.remove_button = button("Удалить службу", lambda: self.stop_bypass(True))
        self.services_button = button("Службы Windows", self.open_services)
        self.shortcut_button = button("Создать ярлык", lambda: self.action(create_shortcut))
        for item in (self.test_button, self.folder_button, self.remove_button, self.services_button):
            tools_row.addWidget(item)
        tools_box.addLayout(tools_row)
        tools_box.addWidget(self.shortcut_button)
        self.path_label = label(str(self.root), "muted", True)
        self.path_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        tools_box.addWidget(self.path_label)
        self.minimize_tray = ClearCheckBox("При закрытии окна сворачивать в трей")
        self.minimize_tray.setChecked(self.settings.get("minimize_tray", True))
        tools_box.addWidget(self.minimize_tray)
        self.motion_toggle = ClearCheckBox("Плавные анимации интерфейса")
        self.motion_toggle.setChecked(self.settings.get("motion", True))
        tools_box.addWidget(self.motion_toggle)
        self.motion_toggle.toggled.connect(self.set_motion)
        content.addWidget(tools_card)
        journal_row = QHBoxLayout()
        journal_row.addWidget(label("Журнал событий", "cardTitle"))
        journal_row.addStretch()
        journal_row.addWidget(button("Открыть файлы журнала", self.open_logs, "link"))
        content.addLayout(journal_row)
        self.journal = QTextEdit()
        self.journal.setReadOnly(True)
        self.journal.setMinimumHeight(105)
        self.journal.setMaximumHeight(150)
        self.journal.document().setMaximumBlockCount(300)
        content.addWidget(self.journal)
        footer = QHBoxLayout()
        footer.addWidget(label("KORSHUN ZAPRET", "eyebrow"))
        footer.addStretch()
        admin = "Администратор" if is_admin() else "Без прав администратора"
        footer.addWidget(label("Предпросмотр  ·  " + admin if self.preview else admin, "muted"))
        content.addLayout(footer)
        area.setWidget(page)
        self.setCentralWidget(area)
        self.mutation_buttons = [self.start_button, self.stop_button, self.proxy_button, self.test_button,
                                 self.folder_button, self.remove_button, self.shortcut_button]
        self.set_motion(self.motion_toggle.isChecked())
        if self.motion_toggle.isChecked():
            for index, widget in enumerate((self.banner, strategy_card, proxy_card, tools_card, self.journal)):
                reveal(widget, 80 + index * 75)

    def set_motion(self, enabled):
        self.typing_title.set_motion(enabled)
        self.scroll_area.motion_enabled = enabled
        for child in self.findChildren(SmoothButton):
            child.motion_enabled = enabled

    def apply_theme(self, theme, save=True):
        overlay = None
        if save and self.isVisible() and self.motion_toggle.isChecked():
            surface = self.centralWidget()
            previous = surface.grab()
            overlay = QLabel(surface)
            overlay.setPixmap(previous)
            overlay.setGeometry(surface.rect())
            overlay.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.theme = theme
        light = theme == "light"
        if self.theme_switch.isChecked() != (not light):
            self.theme_switch.blockSignals(True)
            self.theme_switch.setChecked(not light)
            self.theme_switch.position = 0.0 if light else 1.0
            self.theme_switch.blockSignals(False)
        QApplication.instance().setStyleSheet(stylesheet(STYLE, light))
        QApplication.instance().setProperty("theme", theme)
        self.typing_title.light = light
        self.typing_title.update()
        asset = "avatar.png" if light else "avatar-dark.png"
        pixmap = QPixmap(str(RESOURCE_DIR / "assets" / asset))
        self.avatar.setPixmap(pixmap.scaled(66, 66, Qt.AspectRatioMode.KeepAspectRatio,
                                           Qt.TransformationMode.SmoothTransformation))
        icon = app_icon()
        set_window_brand(self)
        QApplication.instance().setWindowIcon(icon)
        if self.tray:
            self.tray.setIcon(icon)
        if hasattr(self, "tray_avatar"):
            self.tray_avatar.setPixmap(pixmap.scaled(44, 44, Qt.AspectRatioMode.KeepAspectRatio,
                                                    Qt.TransformationMode.SmoothTransformation))
        self.apply_state(self.state)
        if overlay:
            overlay.show()
            overlay.raise_()
            effect = QGraphicsOpacityEffect(overlay)
            overlay.setGraphicsEffect(effect)
            animation = QPropertyAnimation(effect, b"opacity", overlay)
            animation.setDuration(300)
            animation.setStartValue(1)
            animation.setEndValue(0)
            animation.setEasingCurve(QEasingCurve.Type.OutCubic)
            animation.finished.connect(overlay.deleteLater)
            overlay._animation = animation
            animation.start()
        if save:
            try:
                self.save_settings()
            except OSError as exc:
                self.log(str(exc))

    def build_tray(self):
        self.tray = None
        self.tray_switches = {}
        menu = QMenu(self)
        self.tray_menu = menu
        header_action = QWidgetAction(menu)
        header = QWidget()
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(12, 8, 12, 10)
        self.tray_avatar = QLabel()
        header_layout.addWidget(self.tray_avatar)
        title_box = QVBoxLayout()
        title_box.addWidget(label("KORSHUN <span style='color:#3287ff'>ZAPRET</span>", "cardTitle"))
        title_box.addWidget(label("Управление подключением", "muted"))
        header_layout.addLayout(title_box)
        header_action.setDefaultWidget(header)
        menu.addAction(header_action)
        menu.addSeparator()
        def add_toggle(key, title, callback):
            action = QWidgetAction(menu)
            widget = QWidget()
            layout = QHBoxLayout(widget)
            layout.setContentsMargins(14, 6, 14, 6)
            layout.addWidget(label(title))
            layout.addStretch()
            switch = ToggleSwitch()
            switch.setAccessibleName(title)
            switch.clicked.connect(callback)
            layout.addWidget(switch)
            action.setDefaultWidget(widget)
            menu.addAction(action)
            self.tray_switches[key] = switch
        add_toggle("bypass", "Обход блокировок", self.tray_bypass)
        add_toggle("proxy", "Telegram-прокси", lambda _: self.toggle_proxy())
        add_toggle("service", "Служба с автозапуском", self.tray_service)
        menu.addSeparator()
        show = menu.addAction("Открыть KORSHUN ZAPRET")
        show.triggered.connect(self.restore)
        menu.addAction("korshunbots.ru", lambda: open_url(SITE_URL))
        menu.addSeparator()
        exit_action = QWidgetAction(menu)
        def exit_from_tray():
            menu.hide()
            self.request_quit()
        self.tray_exit = button("Выйти", exit_from_tray, "trayExit")
        exit_action.setDefaultWidget(self.tray_exit)
        menu.addAction(exit_action)
        if self.preview or not QSystemTrayIcon.isSystemTrayAvailable():
            return
        self.tray = QSystemTrayIcon(self.windowIcon(), self)
        self.tray.setToolTip("KORSHUN ZAPRET")
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(lambda reason: self.restore() if reason in (
            QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick) else None)
        self.tray.show()

    def restore(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def log(self, message):
        line = f"{datetime.datetime.now():%H:%M:%S}  {message}"
        # Append as plain text, so errors and paths cannot inject rich-text markup.
        cursor = self.journal.textCursor()
        cursor.movePosition(cursor.MoveOperation.End)
        cursor.insertText(line + "\n")
        self.journal.setTextCursor(cursor)
        try:
            folder = self.controller.log_dir
            folder.mkdir(parents=True, exist_ok=True)
            path = folder / "app.log"
            if path.exists() and path.stat().st_size > 1_000_000:
                path.replace(folder / "app.previous.log")
            with path.open("a", encoding="utf-8") as stream:
                stream.write(line + "\n")
        except OSError:
            pass

    def save_settings(self):
        self.settings.save(zapret_path=str(self.root), strategy=self.strategy.currentData(),
                           service_mode=bool(self.mode.currentData()), minimize_tray=self.minimize_tray.isChecked(),
                           motion=self.motion_toggle.isChecked(), theme=self.theme)

    def remember(self):
        try:
            self.save_settings()
        except OSError as exc:
            self.log("Не удалось сохранить настройки: " + str(exc))

    def first_run_shortcut(self):
        if not getattr(sys, "frozen", False) or self.settings.get("shortcut_version") == VERSION:
            return
        def success(message):
            self.log(message)
            try:
                self.settings.save(desktop_shortcut_created=True, shortcut_version=VERSION)
            except OSError as exc:
                self.log(str(exc))
        self.worker(create_shortcut, success, self.log)

    def reload_strategies(self):
        chosen = self.strategy.currentData() or self.settings.get("strategy", "general.bat")
        self.strategy.clear()
        for path in strategies(self.root):
            self.strategy.addItem(strategy_title(path.name), path.name)
        index = self.strategy.findData(chosen)
        self.strategy.setCurrentIndex(max(0, index))
        self.path_label.setText(str(self.root))
        self.update_controls()
        if not self.strategy.count():
            self.log("В выбранной папке нет стратегий general*.bat. Укажи папку zapret.")

    def worker(self, callback, success, failure, finished=None):
        thread = QThread(self)
        job = Job(callback)
        job.moveToThread(thread)
        thread.started.connect(job.run)
        job.succeeded.connect(success)
        job.failed.connect(failure)
        job.done.connect(thread.quit)
        job.done.connect(job.deleteLater)
        pair = (thread, job)
        self.jobs.append(pair)
        def cleanup():
            self.jobs.remove(pair)
            thread.deleteLater()
            if finished:
                finished()
        thread.finished.connect(cleanup)
        thread.start()

    def action(self, callback):
        if self.busy:
            return
        if self.preview:
            self.log("Предпросмотр: запуск процессов и изменение системы отключены.")
            return
        try:
            self.save_settings()
        except OSError as exc:
            self.error(str(exc))
            return
        self.busy = True
        self.update_controls()
        self.badge.setText("●  Выполняется…")
        def done():
            self.busy = False
            self.update_controls()
            self.poll()
        self.worker(callback, self.log, self.error, done)

    def error(self, message):
        self.log("Ошибка: " + message)
        MessageDialog("Не удалось выполнить действие", message, self).exec()

    def poll(self):
        if self.polling or self.busy or self.quitting:
            return
        self.polling = True
        def failed(message):
            self.badge.setText("●  Статус недоступен")
            if getattr(self, "last_poll_error", None) != message:
                self.log("Не удалось обновить статус: " + message)
                self.last_poll_error = message
        def done():
            self.polling = False
        self.worker(self.controller.snapshot, self.apply_state, failed, done)

    def apply_state(self, state):
        previous = self.state
        self.state = state
        service_on = bool(state["service"] and state["service"]["status"] == "running")
        active = state["running"] or service_on
        external = bool(state["external"] and not service_on)
        if active:
            self.badge.setText("●  Служба запущена" if service_on else "●  Стратегия запущена")
            self.badge.setStyleSheet("background:#e2f6ec;color:#147654" if self.theme == "light" else "background:#12352f;color:#6be0b5")
        elif external:
            self.badge.setText("●  Другой zapret активен")
            self.badge.setStyleSheet("background:#fff2d6;color:#8e5d09" if self.theme == "light" else "background:#3a3020;color:#f0c77e")
        else:
            self.badge.setText("●  Обход выключен")
            self.badge.setStyleSheet("")
        self.proxy_status.setText("●  Прокси запущен" if state["proxy"] else "●  Прокси выключен")
        self.proxy_status.setStyleSheet(("color:#147654" if self.theme == "light" else "color:#6be0b5") if state["proxy"] else "")
        self.proxy_button.setText("Выключить прокси" if state["proxy"] else "Включить прокси")
        if previous["running"] and not state["running"]:
            self.log("Процесс winws завершился. Проверь журнал, если это произошло неожиданно.")
        if previous["proxy"] and not state["proxy"]:
            self.log("Процесс Telegram-прокси завершился.")
        self.update_controls()

    def update_controls(self):
        service = self.state["service"]
        service_active = bool(service and service["status"] != "stopped")
        active = self.state["running"] or service_active
        external = bool(self.state["external"])
        testing = self.testing is not None and self.testing.poll() is None
        for item in self.mutation_buttons:
            item.setEnabled(not self.busy and not testing)
        self.strategy.setEnabled(not self.busy and not active and not testing)
        self.mode.setEnabled(not self.busy and not active and not testing)
        self.start_button.setEnabled(not self.busy and not active and not external and not testing and self.strategy.count() > 0)
        self.stop_button.setEnabled(not self.busy and not testing and (active or bool(service)))
        self.remove_button.setEnabled(not self.busy and not testing and bool(service))
        self.folder_button.setEnabled(not self.busy and not active and not service and not testing)
        self.test_button.setEnabled(not self.busy and not self.state["running"] and
                                    (not external or service_active) and not testing)
        if hasattr(self, "tray_switches"):
            states = {"bypass": active, "proxy": self.state["proxy"], "service": service_active}
            for key, switch in self.tray_switches.items():
                switch.blockSignals(True)
                switch.setChecked(states[key])
                switch.position = 1.0 if states[key] else 0.0
                switch.blockSignals(False)
                switch.setEnabled(not self.busy and not testing and not self.quitting)
            if external and not service_active:
                self.tray_switches["bypass"].setEnabled(False)
                self.tray_switches["service"].setEnabled(False)

    def tray_bypass(self, checked):
        self.update_controls()
        if checked:
            self.start_bypass()
        else:
            self.stop_bypass()

    def tray_service(self, checked):
        self.update_controls()
        if not checked:
            self.stop_bypass()
            return
        if not self.strategy.currentData():
            return
        root, strategy = self.root, self.root / self.strategy.currentData()
        self.mode.setCurrentIndex(1)
        def install():
            if self.controller.process is not None and self.controller.process.poll() is None:
                self.controller.stop(root)
            return self.controller.start(root, strategy, True)
        self.action(install)

    def start_bypass(self):
        if not self.strategy.currentData():
            return
        root, strategy = self.root, self.root / self.strategy.currentData()
        mode = bool(self.mode.currentData())
        self.action(lambda: self.controller.start(root, strategy, mode))

    def stop_bypass(self, remove=False):
        root = self.root
        self.action(lambda: self.controller.stop(root, bool(remove)))

    def toggle_proxy(self):
        self.action(self.controller.toggle_proxy)

    def choose_folder(self):
        path = QFileDialog.getExistingDirectory(self, "Выбери папку приложения или распакованного zapret", str(self.root))
        if path:
            candidate = find_zapret(Path(path))
            if candidate is None:
                self.error("В выбранной папке и вложенных папках приложения не найден zapret: нужны bin/winws.exe и general*.bat. Сначала распакуй ZIP полностью.")
                return
            self.root = candidate
            self.reload_strategies()
            try:
                self.save_settings()
            except OSError as exc:
                self.error(str(exc))

    def open_logs(self):
        folder = self.controller.log_dir
        folder.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))

    def open_proxy_log(self):
        path = self.controller.log_dir / "telegram-proxy.log"
        if path.exists():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))
        else:
            self.log("Журнал прокси появится после его первого запуска.")

    def open_services(self):
        if self.preview:
            self.log("Предпросмотр: оснастка служб не запускается.")
            return
        subprocess.Popen(["mmc.exe", "services.msc"])

    def run_tests(self):
        if self.preview:
            self.log("Предпросмотр: сетевой подбор стратегий отключён.")
            return
        if self.busy:
            return
        self.busy = True
        self.update_controls()
        dialog = CalibrationDialog(self.root, self)
        try:
            dialog.exec()
            if dialog.selected_strategy:
                index = self.strategy.findData(dialog.selected_strategy)
                if index >= 0:
                    self.strategy.setCurrentIndex(index)
                    self.remember()
                    self.log("Выбрана стратегия: " + dialog.selected_strategy)
        finally:
            self.busy = False
            self.update_controls()
            self.poll()

    def choose_strategy(self, filename):
        index = self.strategy.findData(filename)
        if index < 0:
            return False
        self.strategy.setCurrentIndex(index)
        self.settings.save(best_strategy=filename)
        self.remember()
        self.log("Подобрана и сохранена стратегия: " + filename)
        return True

    def welcome_setup(self, parent):
        if self.preview:
            self.log("Предпросмотр: запуск подбора отключён.")
            return False
        self.busy = True
        self.update_controls()
        dialog = CalibrationDialog(self.root, parent, auto_select=True)
        dialog.recommended.connect(self.choose_strategy)
        try:
            QTimer.singleShot(150, dialog.begin)
            dialog.exec()
            return bool(dialog.selected_strategy)
        finally:
            self.busy = False
            self.update_controls()
            self.poll()

    def closeEvent(self, event):
        if self.quitting:
            event.accept()
            return
        event.ignore()
        if self.tray and self.minimize_tray.isChecked():
            try:
                self.save_settings()
            except OSError as exc:
                self.log(str(exc))
            self.hide()
            if not getattr(self, "tray_hint_shown", False):
                self.tray_notice = TrayNotice(self.restore)
                self.tray_hint_shown = True
        else:
            self.request_quit()

    def request_quit(self):
        if self.busy or self.polling or self.jobs:
            self.log("Подожди завершения текущей операции перед выходом.")
            return
        testing = self.testing is not None and self.testing.poll() is None
        if testing:
            self.error("Сначала заверши тест стратегий в окне PowerShell.")
            return
        if self.state["running"] or self.state["proxy"]:
            choice = MessageDialog("Выйти из приложения?",
                "Обычный запуск zapret и Telegram-прокси будут остановлены. Служба Windows продолжит работать.", self, confirm=True).exec()
            if not choice:
                return
        try:
            self.save_settings()
        except OSError as exc:
            self.log(str(exc))
        self.quitting = True
        self.poll_timer.stop()
        self.setEnabled(False)
        self.worker(self.controller.cleanup, lambda _: None, self.log, self.finish_quit)

    def finish_quit(self):
        if self.tray:
            self.tray.hide()
        QApplication.instance().quit()


def elevate():
    args = sys.argv[1:] if getattr(sys, "frozen", False) else [str(Path(__file__).resolve()), *sys.argv[1:]]
    result = ctypes.windll.shell32.ShellExecuteW(None, "runas", sys.executable,
                                               subprocess.list2cmdline(args), str(APP_DIR), 1)
    return result > 32


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--preview", action="store_true", help="Safe UI preview without system changes")
    parser.add_argument("--screenshot", type=Path, help="Capture UI and exit (implies preview)")
    parser.add_argument("--theme", choices=("dark", "light"), help="Select the startup theme")
    parser.add_argument("--smoke-test", type=Path, help="Validate assets and strategies without launching them")
    parser.add_argument("--network-report", type=Path, help=argparse.SUPPRESS)
    parser.add_argument("--welcome-preview", action="store_true", help="Preview the welcome without changing the system")
    args = parser.parse_args()
    preview = args.preview or args.welcome_preview or args.screenshot is not None or args.smoke_test is not None or args.network_report is not None
    if args.screenshot or args.smoke_test or args.network_report:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication(sys.argv[:1])
    # The offscreen Qt plugin does not enumerate Windows' installed font registry.
    if app.platformName() == "offscreen":
        fonts = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
        for name in ("segoeui.ttf", "segoeuib.ttf", "arial.ttf", "arialbd.ttf", "consola.ttf", "segoesc.ttf", "segoepr.ttf"):
            QFontDatabase.addApplicationFont(str(fonts / name))
    app.setApplicationName(APP_NAME)
    app.setApplicationDisplayName(APP_DISPLAY)
    app.setApplicationVersion(VERSION)
    app.setWindowIcon(app_icon())
    app.setOrganizationName("KORSHUN BOTS")
    app.setFont(QFont("Segoe UI", 10))
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)
    app.setQuitOnLastWindowClosed(False)
    if not preview and not is_admin():
        if not elevate():
            MessageDialog("Запуск отменён", "Не удалось получить права администратора.").exec()
        return 0
    configure_windows_identity(register=not preview)
    instance_lock = None
    if not preview:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        instance_lock = QLockFile(str(DATA_DIR / "application.lock"))
        if not instance_lock.tryLock(100):
            MessageDialog("Приложение уже запущено", "Открой KORSHUN ZAPRET через значок в трее.").exec()
            return 0
    window = Window(preview)
    if args.theme:
        window.theme_switch.setChecked(args.theme == "dark")
        window.apply_theme(args.theme, save=False)
    if not preview or args.welcome_preview:
        welcome = WelcomeDialog(window.welcome_setup, saved_strategy=window.settings.get("best_strategy"))
        welcome.exec()
    window.show()
    if args.screenshot:
        def capture():
            args.screenshot.parent.mkdir(parents=True, exist_ok=True)
            window.grab().save(str(args.screenshot))
            finish_preview()
        QTimer.singleShot(1800, capture)
    if args.smoke_test:
        def smoke():
            try:
                import ssl
                https_context = ssl.create_default_context()
                validated = [p.name for p in strategies(window.root) if strategy_command(window.root, p)]
                result = {"version": VERSION, "strategies": validated,
                          "runtime_root": str(window.root),
                          "gif_valid": window.banner.movie.isValid(), "gif_frames": window.banner.movie.frameCount(),
                          "gif_loop": window.banner.movie.loopCount(),
                          "icon_valid": not window.windowIcon().isNull(), "bot": BOT_URL, "site": SITE_URL,
                          "https_ready": https_context.check_hostname and https_context.verify_mode == ssl.CERT_REQUIRED}
                args.smoke_test.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
            finally:
                finish_preview()
        QTimer.singleShot(500, smoke)
    if args.network_report:
        def network_diagnostic():
            import ssl, traceback, urllib.request
            from calibration import measure
            reports = []
            for label, action in (("ssl_context", ssl.create_default_context),
                                  ("calibration_probes", lambda: measure("Проверка HTTPS"))):
                try:
                    result = action()
                    report = {"stage": label, "ok": True, "status": getattr(result, "status", None)}
                    if isinstance(result, dict):
                        report["result"] = result
                    reports.append(report)
                    if hasattr(result, "close"):
                        result.close()
                except Exception:
                    reports.append({"stage": label, "ok": False, "traceback": traceback.format_exc()})
            reports.append({"ssl_keylog_configured": bool(os.environ.get("SSLKEYLOGFILE"))})
            args.network_report.write_text(json.dumps(reports, ensure_ascii=False, indent=2), encoding="utf-8")
            return True
        QTimer.singleShot(100, lambda: window.worker(network_diagnostic, lambda _: None, window.log, finish_preview))
    def finish_preview():
        window.poll_timer.stop()
        if window.jobs:
            QTimer.singleShot(50, finish_preview)
        else:
            app.quit()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
