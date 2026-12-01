from __future__ import annotations

import json
import threading
from PyQt6.QtCore import QObject, QThread, Qt, QTimer, pyqtSignal
from PyQt6.QtWidgets import (QDialog, QHBoxLayout, QHeaderView, QLabel, QProgressBar,
                            QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout)
from calibration import calibrate
from core import APP_DISPLAY, DATA_DIR, SERVICE, Controller, run_command
from branding import brand_pixmap, set_window_brand
from widgets import is_light, strategy_title


class CalibrationWorker(QObject):
    row = pyqtSignal(object)
    progress = pyqtSignal(int, int, str)
    success = pyqtSignal(object)
    error = pyqtSignal(str)
    done = pyqtSignal()

    def __init__(self, root):
        super().__init__()
        self.root = root
        self.cancelled = threading.Event()

    def run(self):
        controller = Controller(DATA_DIR / "calibration")
        paused_service = None
        result = []
        try:
            state = controller.snapshot()
            if state["service"] and state["service"]["status"] == "running":
                controller._require_admin()
                controller._check_service_owner(str(self.root / "bin" / "winws.exe"))
                paused_service = state["service"]["binpath"]
                self.progress.emit(0, 22, "Приостанавливаем текущую службу на время подбора…")
            try:
                if paused_service:
                    controller.stop(self.root)
                result = calibrate(self.root, controller, self.cancelled, self.row.emit, self.progress.emit)
            finally:
                if paused_service:
                    self.progress.emit(22, 22, "Восстанавливаем службу…")
                    best = next((row for row in result if row["score"] > 0), None)
                    from core import service_info
                    current = service_info()
                    if current and current["status"] == "running":
                        pass
                    elif best and not self.cancelled.is_set():
                        controller.start(self.root, self.root / best["file"], True)
                    else:
                        run_command(["sc.exe", "config", SERVICE, "binPath=", paused_service, "start=", "auto"])
                        run_command(["sc.exe", "start", SERVICE])
                        controller._wait_service("running")
            self.success.emit(result)
        except Exception as exc:
            self.error.emit(str(exc))
        finally:
            self.done.emit()


class CalibrationDialog(QDialog):
    recommended = pyqtSignal(str)

    def __init__(self, root, parent=None, auto_select=False):
        super().__init__(parent)
        self.root = root
        self.thread = None
        self.worker = None
        self.running = False
        self.selected_strategy = None
        self.rows = []
        self.auto_select = auto_select
        self.setWindowTitle("Подбор стратегии · " + APP_DISPLAY)
        set_window_brand(self)
        self.setObjectName("page")
        self.resize(900, 660)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(14)
        header = QHBoxLayout()
        icon = QLabel()
        icon.setPixmap(brand_pixmap(52, is_light()))
        header.addWidget(icon)
        title = QLabel("Подбор под твоё подключение")
        title.setObjectName("cardTitle")
        header.addWidget(title)
        header.addStretch()
        layout.addLayout(header)
        hint = QLabel("Проверим YouTube, Discord и Telegram, затем предложим лучший результат. "
                      "Это займёт несколько минут. Текущая служба приостановится на время подбора и восстановится после. "
                      "Проверяем доступность сайтов; видео и звонки стоит проверить отдельно.")
        hint.setWordWrap(True)
        hint.setObjectName("muted")
        layout.addWidget(hint)
        self.best_label = QLabel("Рекомендация появится после проверки")
        self.best_label.setObjectName("recommendation")
        self.best_label.setWordWrap(True)
        layout.addWidget(self.best_label)
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["Стратегия", "YouTube", "Discord", "Telegram", "Среднее время"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(46)
        self.table.setShowGrid(False)
        self.table.setAlternatingRowColors(True)
        for column in (1, 2, 3):
            self.table.horizontalHeader().setSectionResizeMode(column, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        self.table.itemSelectionChanged.connect(self.update_apply)
        layout.addWidget(self.table, 1)
        self.status = QLabel("Нажми «Начать подбор». Текущая стратегия должна быть остановлена.")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.progress = QProgressBar()
        self.progress.setRange(0, 22)
        self.progress.setValue(0)
        layout.addWidget(self.progress)
        controls = QHBoxLayout()
        self.start = QPushButton("Начать подбор")
        self.start.setObjectName("primary")
        self.start.clicked.connect(self.begin)
        self.cancel = QPushButton("Отменить")
        self.cancel.setEnabled(False)
        self.cancel.clicked.connect(self.cancel_run)
        self.apply = QPushButton("Использовать и продолжить" if auto_select else "Использовать стратегию")
        self.apply.setObjectName("primary")
        self.apply.setEnabled(False)
        self.apply.clicked.connect(self.accept_selection)
        close = QPushButton("Закрыть")
        close.clicked.connect(self.reject)
        for widget in (self.start, self.cancel, self.apply, close):
            controls.addWidget(widget)
        layout.addLayout(controls)

    def begin(self):
        if self.running:
            return
        self.rows.clear()
        self.table.setRowCount(0)
        self.running = True
        self.start.setEnabled(False)
        self.apply.setEnabled(False)
        self.cancel.setEnabled(True)
        self.thread = QThread(self)
        self.worker = CalibrationWorker(self.root)
        self.worker.moveToThread(self.thread)
        self.thread.started.connect(self.worker.run)
        self.worker.row.connect(self.add_row)
        self.worker.progress.connect(self.update_progress)
        self.worker.success.connect(self.completed)
        self.worker.error.connect(lambda message: self.status.setText("Ошибка: " + message))
        self.worker.done.connect(self.thread.quit)
        self.worker.done.connect(self.worker.deleteLater)
        self.thread.finished.connect(self.finished_run)
        self.thread.start()

    def update_progress(self, current, total, text):
        self.progress.setRange(0, total)
        self.progress.setValue(current)
        self.status.setText(text)

    def add_row(self, result):
        self.rows.append(result)
        row = self.table.rowCount()
        self.table.insertRow(row)
        checks = {item["target"]: item for item in result["checks"]}
        values = [strategy_title(result["file"]) if result["file"] else "Без обхода · для сравнения"]
        for name in ("YouTube", "Discord", "Telegram"):
            check = checks.get(name)
            values.append(f"Доступен · {check['ms']} мс" if check and check["ok"] else "Нет ответа")
        values.append(f"{result['ms']} мс" if result["ms"] is not None else "—")
        details = result.get("error") or "\n".join(f"{item['target']}: {item['detail']}" for item in result["checks"])
        for col, value in enumerate(values):
            item = QTableWidgetItem(value)
            item.setToolTip(details)
            if col in (1, 2, 3):
                from PyQt6.QtGui import QColor
                good = checks.get(("YouTube", "Discord", "Telegram")[col - 1], {}).get("ok", False)
                item.setForeground(QColor(("#147654" if is_light() else "#6be0b5") if good else ("#ac4c45" if is_light() else "#e7a097")))
            self.table.setItem(row, col, item)

    def completed(self, results):
        cancelled = bool(self.worker and self.worker.cancelled.is_set())
        self.status.setText("Подбор отменён. Все тестовые процессы остановлены." if cancelled else "Подбор завершён. Выбери подходящую стратегию в таблице.")
        best = next((row for row in results if row["score"] > 0), None)
        if best and not cancelled:
            index = next(i for i, row in enumerate(self.rows) if row["file"] == best["file"])
            self.table.selectRow(index)
            self.best_label.setText(f"Лучшая стратегия: {strategy_title(best['file'])}  ·  {best['score']} из {best['total']} сервисов  ·  {best['ms']} мс")
            self.status.setText("Подбор завершён. Можно использовать рекомендацию или выбрать другую строку.")
            if self.auto_select:
                self.selected_strategy = best["file"]
                self.recommended.emit(best["file"])
                self.status.setText("Лучшая стратегия уже сохранена. Нажми «Использовать и продолжить».")
        elif not cancelled:
            self.status.setText("Подбор завершён. Подходящая стратегия не найдена; проверь подключение и журнал.")
        try:
            DATA_DIR.mkdir(parents=True, exist_ok=True)
            (DATA_DIR / "calibration-results.json").write_text(json.dumps(self.rows, ensure_ascii=False, indent=2), encoding="utf-8")
        except OSError:
            pass

    def finished_run(self):
        self.running = False
        self.thread.deleteLater()
        self.thread = None
        self.worker = None
        self.start.setEnabled(True)
        self.cancel.setEnabled(False)
        self.update_apply()

    def update_apply(self):
        index = self.table.currentRow()
        self.apply.setEnabled(not self.running and 0 <= index < len(self.rows) and
                              bool(self.rows[index]["file"]) and self.rows[index]["score"] > 0)

    def accept_selection(self):
        if self.apply.isEnabled():
            self.selected_strategy = self.rows[self.table.currentRow()]["file"]
            self.accept()

    def cancel_run(self):
        if self.worker and self.running:
            self.worker.cancelled.set()
            self.cancel.setEnabled(False)
            self.status.setText("Завершаем текущую проверку и останавливаем тестовый процесс…")

    def reject(self):
        if self.running:
            self.cancel_run()
            return
        super().reject()

    def closeEvent(self, event):
        if self.running:
            self.cancel_run()
            event.ignore()
        else:
            event.accept()
