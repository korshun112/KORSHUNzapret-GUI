"""Lightweight Qt animations: no web view or blocking timers."""
from __future__ import annotations

from PyQt6.QtCore import QEasingCurve, QPropertyAnimation, QRectF, QSize, Qt, QTimer, QVariantAnimation, pyqtProperty
from PyQt6.QtGui import QColor, QFont, QPainter, QPen
from PyQt6.QtWidgets import QAbstractButton, QGraphicsOpacityEffect, QPushButton, QSizePolicy, QWidget


class TypingSequence:
    phrases = ("Снимаем блокировки?", "Снимаем ограничения?", "Снимаем запреты?",
               "KORSHUN ZAPRET", "korshunbots.ru")
    holds = (1700, 1700, 1700, 5500, 30000)

    def __init__(self):
        self.index = 0
        self.text = ""
        self.deleting = False

    def step(self):
        target = self.phrases[self.index]
        if not self.deleting:
            self.text = target[:len(self.text) + 1]
            if self.text == target:
                self.deleting = True
                return self.holds[self.index]
            return 82
        # Preserve «Снимаем » while replacing only the first two nouns.
        keep = len("Снимаем ") if self.index in (0, 1) else 0
        if len(self.text) > keep:
            self.text = self.text[:-1]
            return 34
        self.index = (self.index + 1) % len(self.phrases)
        self.deleting = False
        return 320


class TypingTitle(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.sequence = TypingSequence()
        self.cursor_alpha = 1.0
        self.enabled = True
        self.light = False
        self.setMinimumSize(320, 44)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.tick)
        self.timer.start(350)
        self.cursor = QVariantAnimation(self)
        self.cursor.setDuration(1100)
        self.cursor.setKeyValueAt(0, 1.0)
        self.cursor.setKeyValueAt(0.5, 0.1)
        self.cursor.setKeyValueAt(1, 1.0)
        self.cursor.setEasingCurve(QEasingCurve.Type.InOutSine)
        self.cursor.setLoopCount(-1)
        self.cursor.valueChanged.connect(self.cursor_changed)
        self.cursor.start()
        self.setAccessibleName("Снимаем блокировки? KORSHUN ZAPRET — korshunbots.ru")

    def sizeHint(self):
        return QSize(500, 44)

    def cursor_changed(self, value):
        self.cursor_alpha = value
        self.update()

    def tick(self):
        self.timer.start(self.sequence.step())
        self.update()

    def set_motion(self, enabled):
        self.enabled = enabled
        if enabled:
            self.cursor.start()
            self.timer.start(350)
        else:
            self.timer.stop()
            self.cursor.stop()
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        font = QFont("Segoe UI", 20, QFont.Weight.Bold)
        font.setPixelSize(28 if self.width() >= 410 else 23)
        painter.setFont(font)
        text = self.sequence.text if self.enabled else "KORSHUN ZAPRET"
        baseline = (self.height() + painter.fontMetrics().ascent() - painter.fontMetrics().descent()) // 2
        prefix = "KORSHUN "
        if text.startswith(prefix):
            painter.setPen(QColor("#17243a" if self.light else "#e9f0fb"))
            painter.drawText(0, baseline, prefix)
            painter.setPen(QColor("#3287ff"))
            painter.drawText(painter.fontMetrics().horizontalAdvance(prefix), baseline, text[len(prefix):])
        else:
            painter.setPen(QColor(("#0059cf" if self.light else "#68aaff") if text.startswith("korshun")
                                  else ("#17243a" if self.light else "#e9f0fb")))
            painter.drawText(0, baseline, text)
        if self.enabled:
            color = QColor("#4d9bff")
            color.setAlphaF(float(self.cursor_alpha))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(color)
            x = painter.fontMetrics().horizontalAdvance(text) + 6
            painter.drawRoundedRect(QRectF(x, baseline - 25, 2.5, 30), 1.2, 1.2)


class SmoothButton(QPushButton):
    def __init__(self, text, parent=None):
        super().__init__(text, parent)
        self._hover = 0.0
        self.motion_enabled = True
        self.transition = QPropertyAnimation(self, b"hoverAmount", self)
        self.transition.setDuration(190)
        self.transition.setEasingCurve(QEasingCurve.Type.OutCubic)

    @pyqtProperty(float)
    def hoverAmount(self):
        return self._hover

    @hoverAmount.setter
    def hoverAmount(self, value):
        self._hover = value
        self.update()

    def animate(self, value):
        self.transition.stop()
        if not self.motion_enabled:
            self.hoverAmount = value
            return
        self.transition.setStartValue(self._hover)
        self.transition.setEndValue(value)
        self.transition.start()

    def enterEvent(self, event):
        self.animate(1.0)
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.animate(0.0)
        super().leaveEvent(event)

    def paintEvent(self, event):
        super().paintEvent(event)
        if self._hover <= 0 or not self.isEnabled():
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setBrush(QColor(125, 185, 255, int(22 * self._hover)))
        painter.setPen(QPen(QColor(116, 179, 255, int(90 * self._hover)), 1))
        painter.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 9, 9)


def reveal(widget, delay=0):
    effect = QGraphicsOpacityEffect(widget)
    effect.setOpacity(0)
    widget.setGraphicsEffect(effect)
    animation = QPropertyAnimation(effect, b"opacity", widget)
    animation.setDuration(650)
    animation.setStartValue(0)
    animation.setEndValue(1)
    animation.setEasingCurve(QEasingCurve.Type.OutCubic)
    widget._reveal_animation = animation
    # Release the full-widget compositing buffer once the entrance completes.
    animation.finished.connect(lambda: widget.setGraphicsEffect(None))
    QTimer.singleShot(delay, animation.start)


class ThemeSwitch(QAbstractButton):
    """Paint sun/moon vectors so the toggle never depends on emoji fonts."""
    def __init__(self, dark=True, parent=None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setChecked(dark)
        self.setFixedSize(78, 36)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAccessibleName("Тёмная тема")
        self.setToolTip("Сменить светлую / тёмную тему")
        self._position = 1.0 if dark else 0.0
        self.transition = QPropertyAnimation(self, b"position", self)
        self.transition.setDuration(300)
        self.transition.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self.toggled.connect(self.slide)

    @pyqtProperty(float)
    def position(self):
        return self._position

    @position.setter
    def position(self, value):
        self._position = value
        self.update()

    def slide(self, checked):
        self.transition.stop()
        self.transition.setStartValue(self._position)
        self.transition.setEndValue(1.0 if checked else 0.0)
        self.transition.start()

    def paintEvent(self, event):
        import math
        from PyQt6.QtCore import QPointF
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        track = QColor("#1b2b43" if self.isChecked() else "#e2eaf7")
        painter.setBrush(track)
        painter.drawRoundedRect(QRectF(0, 0, 78, 36), 18, 18)
        painter.setBrush(QColor("#0066ff"))
        painter.drawEllipse(QRectF(4 + 42 * self._position, 4, 28, 28))
        # Sun, left.
        painter.setPen(QPen(QColor("white" if not self.isChecked() else "#91a7c7"), 1.5))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawEllipse(QRectF(14, 14, 8, 8))
        for angle in range(0, 360, 45):
            a = math.radians(angle)
            painter.drawLine(QPointF(18 + math.cos(a) * 6, 18 + math.sin(a) * 6),
                             QPointF(18 + math.cos(a) * 8, 18 + math.sin(a) * 8))
        # Crescent moon, right.
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("white" if self.isChecked() else "#687e9d"))
        painter.drawEllipse(QRectF(54, 11, 13, 14))
        painter.setBrush(QColor("#0066ff") if self.isChecked() else track)
        painter.drawEllipse(QRectF(58, 8, 12, 14))
        if self.hasFocus():
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor("#69abff"), 1.5))
            painter.drawRoundedRect(QRectF(1, 1, 76, 34), 17, 17)


class ToggleSwitch(ThemeSwitch):
    def __init__(self, parent=None):
        super().__init__(False, parent)
        self.setFixedSize(44, 26)
        self.setToolTip("")
        self.setAccessibleName("Переключатель")

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#0066ff" if self.isChecked() else "#71829a"))
        painter.setOpacity(1 if self.isEnabled() else 0.4)
        painter.drawRoundedRect(QRectF(0, 0, 44, 26), 13, 13)
        painter.setBrush(QColor("white"))
        painter.drawEllipse(QRectF(3 + 18 * self._position, 3, 20, 20))
        if self.hasFocus():
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor("#69abff"), 1.5))
            painter.drawRoundedRect(QRectF(1, 1, 42, 24), 12, 12)
