"""Controls shared by the main window, welcome flow and strategy picker."""
from PyQt6.QtCore import QEasingCurve, QEvent, QPropertyAnimation, QRectF, QSize, Qt, QTimer
from PyQt6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import (QCheckBox, QComboBox, QDialog, QHBoxLayout, QLabel, QLineEdit,
                            QListWidget, QListWidgetItem, QScrollArea, QStyledItemDelegate,
                            QVBoxLayout, QWidget)
from branding import app_icon, brand_pixmap, set_window_brand
from core import APP_DISPLAY
from motion import SmoothButton


def is_light():
    from PyQt6.QtWidgets import QApplication
    return QApplication.instance().property("theme") == "light"


class ClearCheckBox(QCheckBox):
    """Draw a high-contrast checkmark rather than relying on a native QSS indicator."""
    def __init__(self, text, parent=None):
        super().__init__(text, parent)
        self.setMinimumHeight(26)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        top = (self.height() - 20) / 2
        box = QRectF(1, top, 19, 19)
        painter.setPen(QPen(QColor("#0066ff" if self.isChecked() else ("#94a9c5" if is_light() else "#526b90")), 1.4))
        painter.setBrush(QColor("#0066ff" if self.isChecked() else ("#ffffff" if is_light() else "#0c1525")))
        painter.drawRoundedRect(box, 5, 5)
        if self.isChecked():
            path = QPainterPath()
            path.moveTo(5, top + 10)
            path.lineTo(9, top + 14)
            path.lineTo(16, top + 6)
            painter.setPen(QPen(QColor("white"), 2.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            painter.drawPath(path)
        painter.setPen(QColor("#425a7a" if is_light() else "#bdcde3"))
        painter.setFont(self.font())
        painter.drawText(self.rect().adjusted(30, 0, -3, 0), Qt.AlignmentFlag.AlignVCenter, self.text())
        if self.hasFocus():
            painter.setPen(QPen(QColor("#69abff"), 1, Qt.PenStyle.DotLine))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 5, 5)

    def hitButton(self, position):
        return self.rect().contains(position)


class SmoothScrollArea(QScrollArea):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.motion_enabled = True
        self.target = 0
        self.animation = QPropertyAnimation(self.verticalScrollBar(), b"value", self)
        self.animation.setDuration(240)
        self.animation.setEasingCurve(QEasingCurve.Type.OutCubic)

    def wheelEvent(self, event):
        bar = self.verticalScrollBar()
        if not self.motion_enabled or not event.pixelDelta().isNull():
            # Precision touchpads already supply smooth deltas and momentum.
            self.animation.stop()
            super().wheelEvent(event)
            return
        delta = event.angleDelta().y()
        if not delta:
            super().wheelEvent(event)
            return
        if self.animation.state() != QPropertyAnimation.State.Running:
            self.target = bar.value()
        self.target = max(bar.minimum(), min(bar.maximum(), round(self.target - delta * 1.15)))
        self.animation.stop()
        self.animation.setStartValue(bar.value())
        self.animation.setEndValue(self.target)
        self.animation.start()
        event.accept()


def strategy_title(filename):
    import re
    name = filename.removesuffix(".bat")
    if name == "general":
        return "Основная стратегия"
    extra = name.removeprefix("general").strip(" ()")
    if re.fullmatch(r"ALT\d*", extra):
        return "Альтернатива " + (extra[3:] or "1")
    if extra == "EXP":
        return "Экспериментальная"
    return extra.replace(" ALT", " · Альтернатива ").strip()


class StrategyDelegate(QStyledItemDelegate):
    def sizeHint(self, option, index):
        return QSize(500, 70)

    def paint(self, painter, option, index):
        from PyQt6.QtWidgets import QStyle
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(option.rect).adjusted(2, 3, -2, -3)
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        hovered = bool(option.state & QStyle.StateFlag.State_MouseOver)
        painter.setPen(QPen(QColor("#3287ff" if selected else ("#d8e2f0" if is_light() else "#24354d")), 1))
        painter.setBrush(QColor(("#e6f0ff" if is_light() else "#172f50") if selected else
                                (("#edf2fb" if is_light() else "#1b2b43") if hovered else ("#ffffff" if is_light() else "#101b2c"))))
        painter.drawRoundedRect(rect, 10, 10)
        painter.setFont(QFont("Segoe UI", 11, QFont.Weight.DemiBold))
        painter.setPen(QColor("#17243a" if is_light() else "#e9f0fb"))
        painter.drawText(rect.adjusted(16, 8, -50, -30), Qt.AlignmentFlag.AlignVCenter, index.data())
        painter.setFont(QFont("Segoe UI", 9))
        painter.setPen(QColor("#5c6e86" if is_light() else "#8e9db5"))
        painter.drawText(rect.adjusted(16, 34, -45, -8), Qt.AlignmentFlag.AlignVCenter, index.data(Qt.ItemDataRole.UserRole))
        if selected:
            painter.setBrush(QColor("#0066ff"))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawEllipse(QRectF(rect.right() - 34, rect.center().y() - 10, 20, 20))
            painter.setPen(QPen(QColor("white"), 2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            path = QPainterPath()
            path.moveTo(rect.right() - 29, rect.center().y())
            path.lineTo(rect.right() - 25, rect.center().y() + 4)
            path.lineTo(rect.right() - 19, rect.center().y() - 4)
            painter.drawPath(path)
        painter.restore()


class StrategyDialog(QDialog):
    def __init__(self, entries, current, parent=None):
        super().__init__(parent)
        self.setObjectName("page")
        self.setWindowTitle("Выбор стратегии · " + APP_DISPLAY)
        set_window_brand(self)
        self.resize(650, 650)
        self.selected = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(26, 22, 26, 24)
        layout.setSpacing(14)
        header = QHBoxLayout()
        icon = QLabel()
        icon.setPixmap(brand_pixmap(48, is_light()))
        header.addWidget(icon)
        title = QLabel("Выбери стратегию")
        title.setObjectName("cardTitle")
        header.addWidget(title)
        header.addStretch()
        header.addWidget(QLabel(f"{len(entries)} вариантов"))
        layout.addLayout(header)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Найти по названию: ALT, FAKE TLS, SIMPLE…")
        self.search.setClearButtonEnabled(True)
        self.search.setAccessibleName("Поиск стратегии")
        layout.addWidget(self.search)
        self.list = QListWidget()
        self.list.setObjectName("strategyList")
        self.list.setItemDelegate(StrategyDelegate(self.list))
        self.list.setSpacing(4)
        self.list.setVerticalScrollMode(QListWidget.ScrollMode.ScrollPerPixel)
        self.list.setMouseTracking(True)
        for title, filename in entries:
            item = QListWidgetItem(title)
            item.setData(Qt.ItemDataRole.UserRole, filename)
            self.list.addItem(item)
            if filename == current:
                self.list.setCurrentItem(item)
        layout.addWidget(self.list, 1)
        self.empty = QLabel("Ничего не найдено. Попробуй другое название.")
        self.empty.setObjectName("muted")
        self.empty.hide()
        layout.addWidget(self.empty)
        footer = QHBoxLayout()
        cancel = SmoothButton("Отмена")
        cancel.clicked.connect(self.reject)
        self.choose = SmoothButton("Выбрать стратегию")
        self.choose.setObjectName("primary")
        self.choose.clicked.connect(self.accept_selection)
        footer.addWidget(cancel)
        footer.addStretch()
        footer.addWidget(self.choose)
        layout.addLayout(footer)
        self.search.textChanged.connect(self.filter)
        self.search.returnPressed.connect(self.accept_selection)
        self.list.itemDoubleClicked.connect(lambda _: self.accept_selection())
        self.list.currentItemChanged.connect(lambda *_: self.choose.setEnabled(self.list.currentItem() is not None))

    def filter(self, text):
        first = None
        for i in range(self.list.count()):
            item = self.list.item(i)
            visible = text.casefold() in (item.text() + " " + item.data(Qt.ItemDataRole.UserRole)).casefold()
            item.setHidden(not visible)
            if visible and first is None:
                first = item
        self.empty.setVisible(first is None)
        self.choose.setEnabled(first is not None)
        current = self.list.currentItem()
        if first and (current is None or current.isHidden()):
            self.list.setCurrentItem(first)

    def accept_selection(self):
        item = self.list.currentItem()
        if item and not item.isHidden():
            self.selected = item.data(Qt.ItemDataRole.UserRole)
            self.accept()


class StrategyCombo(QComboBox):
    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor("#5c6e86" if is_light() else "#8e9db5"), 1.8,
                            Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        path = QPainterPath()
        x, y = self.width() - 24, self.height() / 2
        path.moveTo(x - 4, y - 2)
        path.lineTo(x, y + 2)
        path.lineTo(x + 4, y - 2)
        painter.drawPath(path)

    def showPopup(self):
        dialog = StrategyDialog([(self.itemText(i), self.itemData(i)) for i in range(self.count())], self.currentData(), self)
        if dialog.exec() and dialog.selected:
            self.setCurrentIndex(self.findData(dialog.selected))

    def wheelEvent(self, event):
        event.ignore()


class MessageDialog(QDialog):
    def __init__(self, title, message, parent=None, confirm=False):
        super().__init__(parent)
        self.setObjectName("page")
        self.setWindowTitle(APP_DISPLAY)
        set_window_brand(self)
        self.setMinimumWidth(470)
        self.setMaximumWidth(660)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 26, 28, 26)
        layout.setSpacing(20)
        header = QHBoxLayout()
        icon = QLabel()
        icon.setPixmap(brand_pixmap(48, is_light()))
        header.addWidget(icon)
        heading = QLabel(title)
        heading.setObjectName("cardTitle")
        heading.setWordWrap(True)
        header.addWidget(heading, 1)
        layout.addLayout(header)
        body = QLabel(message)
        body.setTextFormat(Qt.TextFormat.PlainText)
        body.setWordWrap(True)
        body.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(body)
        footer = QHBoxLayout()
        footer.addStretch()
        if confirm:
            cancel = SmoothButton("Отмена")
            cancel.clicked.connect(self.reject)
            footer.addWidget(cancel)
        ok = SmoothButton("Выйти" if confirm else "Понятно")
        ok.setObjectName("danger" if confirm else "primary")
        ok.clicked.connect(self.accept)
        footer.addWidget(ok)
        layout.addLayout(footer)


class NoticeCloseButton(SmoothButton):
    def __init__(self):
        super().__init__("")
        self.setObjectName("noticeClose")
        self.setAccessibleName("Закрыть уведомление")
        self.setFixedSize(28, 28)
        self.setStyleSheet("QPushButton#noticeClose { padding: 0; margin: 0; min-width: 26px; max-width: 26px; min-height: 26px; max-height: 26px; }")

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor('#0059cf' if is_light() else '#68aaff'), 1.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.translate(self.width() / 2, self.height() / 2)
        painter.drawLine(-4, -4, 4, 4)
        painter.drawLine(-4, 4, 4, -4)


class TrayNotice(QWidget):
    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor('#ccd8e9' if is_light() else '#30425c'), 1))
        painter.setBrush(QColor('#ffffff' if is_light() else '#101b2c'))
        painter.drawRoundedRect(QRectF(self.rect()).adjusted(.5,.5,-.5,-.5), 14, 14)

    def __init__(self, restore):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)
        self.setObjectName("trayNotice")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setWindowTitle(APP_DISPLAY)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setFixedWidth(390)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(18, 18, 14, 18)
        icon = QLabel()
        icon.setPixmap(brand_pixmap(48, is_light()))
        layout.addWidget(icon)
        text = QVBoxLayout()
        heading = QLabel(APP_DISPLAY)
        heading.setStyleSheet("font-weight:600")
        text.addWidget(heading)
        body = QLabel("Приложение работает в трее.\nНажми на значок, чтобы открыть окно.")
        body.setObjectName("muted")
        text.addWidget(body)
        layout.addLayout(text, 1)
        close = NoticeCloseButton()
        close.clicked.connect(self.close)
        layout.addWidget(close, 0, Qt.AlignmentFlag.AlignTop)
        self.restore = restore
        self.adjustSize()
        from PyQt6.QtWidgets import QApplication
        geometry = QApplication.primaryScreen().availableGeometry()
        self.move(geometry.right() - self.width() - 18, geometry.bottom() - self.height() - 18)
        self.setWindowOpacity(0)
        self.animation = QPropertyAnimation(self, b"windowOpacity", self)
        self.animation.setDuration(220)
        self.animation.setStartValue(0)
        self.animation.setEndValue(1)
        self.show()
        self.animation.start()
        QTimer.singleShot(6500, self.close)

    def mouseReleaseEvent(self, event):
        self.restore()
        self.close()
