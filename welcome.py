"""A calm, animated welcome and one-click strategy setup."""
from PyQt6.QtCore import QEasingCurve, QPropertyAnimation, QRectF, Qt, QTimer, QVariantAnimation, pyqtProperty
from PyQt6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QRadialGradient
from PyQt6.QtWidgets import QDialog, QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget
from branding import brand_pixmap, set_window_brand
from core import APP_DISPLAY
from motion import SmoothButton
from widgets import is_light


class HelloWord(QWidget):
    def __init__(self):
        super().__init__()
        self._progress = 0.0
        # A continuous pen path, rather than a font whose Cyrillic glyphs have gaps.
        path = QPainterPath()
        path.moveTo(15, 110)
        path.cubicTo(20, 85, 25, 50, 28, 25)
        path.cubicTo(49, 18, 78, 18, 101, 16)
        path.cubicTo(100, 47, 86, 89, 84, 111)
        path.cubicTo(94, 103, 105, 88, 118, 70)
        path.cubicTo(112, 90, 106, 126, 104, 145)
        path.cubicTo(109, 119, 111, 87, 118, 70)
        path.cubicTo(135, 45, 158, 51, 149, 77)
        path.cubicTo(142, 96, 125, 111, 116, 103)
        path.cubicTo(137, 113, 157, 93, 169, 76)
        path.cubicTo(161, 99, 156, 116, 174, 112)
        path.cubicTo(189, 111, 201, 83, 205, 73)
        path.cubicTo(202, 87, 190, 114, 203, 113)
        path.cubicTo(215, 113, 229, 99, 238, 78)
        path.cubicTo(268, 50, 279, 26, 266, 21)
        path.cubicTo(248, 17, 235, 67, 232, 91)
        path.cubicTo(228, 117, 246, 121, 263, 105)
        path.cubicTo(276, 92, 274, 78, 258, 81)
        path.cubicTo(248, 83, 241, 91, 238, 100)
        path.cubicTo(247, 119, 278, 114, 290, 96)
        path.cubicTo(323, 83, 323, 64, 310, 65)
        path.cubicTo(293, 67, 275, 110, 294, 114)
        path.cubicTo(315, 120, 337, 100, 347, 83)
        path.cubicTo(343, 95, 336, 111, 338, 113)
        path.cubicTo(349, 81, 371, 58, 377, 72)
        path.cubicTo(380, 82, 365, 111, 367, 113)
        path.cubicTo(380, 79, 401, 56, 406, 73)
        path.cubicTo(410, 85, 392, 112, 405, 113)
        path.cubicTo(421, 114, 432, 101, 443, 91)
        self.ink_points = [path.pointAtPercent(i / 700) for i in range(701)]
        self.setMinimumHeight(210)
        self.animation = QPropertyAnimation(self, b"progress", self)
        self.animation.setDuration(2400)
        self.animation.setStartValue(0)
        self.animation.setEndValue(1)
        self.animation.setEasingCurve(QEasingCurve.Type.InOutCubic)
        QTimer.singleShot(200, self.animation.start)

    @pyqtProperty(float)
    def progress(self):
        return self._progress

    @progress.setter
    def progress(self, value):
        self._progress = value
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        painter.translate((self.width() - 460) / 2, (self.height() - 160) / 2)
        path = QPainterPath()
        path.moveTo(self.ink_points[0])
        for point in self.ink_points[1:max(1, int(self._progress * 700) + 1)]:
            path.lineTo(point)
        gradient = QLinearGradient(10, 0, 450, 0)
        gradient.setColorAt(0, QColor("#17243a" if is_light() else "#f2f6ff"))
        gradient.setColorAt(0.65, QColor("#4d9bff"))
        gradient.setColorAt(1, QColor("#72caff"))
        from PyQt6.QtGui import QPen
        painter.setPen(QPen(gradient, 5.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        painter.drawPath(path)


class WelcomeQuestion(QWidget):
    question = "Подберём для вас лучшую стратегию?"

    def __init__(self):
        super().__init__()
        self.text = ""
        self.alpha = 1.0
        self.setMinimumHeight(48)
        self.timer = QTimer(self)
        self.timer.setInterval(65)
        self.timer.timeout.connect(self.type_next)
        QTimer.singleShot(1500, self.timer.start)
        self.cursor = QVariantAnimation(self)
        self.cursor.setDuration(1100)
        self.cursor.setKeyValueAt(0, 1.0)
        self.cursor.setKeyValueAt(0.5, 0.12)
        self.cursor.setKeyValueAt(1, 1.0)
        self.cursor.setLoopCount(-1)
        self.cursor.valueChanged.connect(self.cursor_changed)
        self.cursor.start()
        self.setAccessibleName(self.question)

    def type_next(self):
        self.text = self.question[:len(self.text) + 1]
        if self.text == self.question:
            self.timer.stop()
        self.update()

    def cursor_changed(self, value):
        self.alpha = value
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        font = QFont("Segoe UI", 17, QFont.Weight.DemiBold)
        font.setPixelSize(23)
        painter.setFont(font)
        # Reserve the full phrase width so the sentence does not jump while typing.
        start = (self.width() - painter.fontMetrics().horizontalAdvance(self.question)) / 2
        baseline = (self.height() + painter.fontMetrics().ascent() - painter.fontMetrics().descent()) / 2
        painter.setPen(QColor("#17243a" if is_light() else "#e9f0fb"))
        painter.drawText(int(start), int(baseline), self.text)
        color = QColor("#3287ff")
        color.setAlphaF(self.alpha)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(color)
        painter.drawRoundedRect(QRectF(start + painter.fontMetrics().horizontalAdvance(self.text) + 4,
                                      baseline - 22, 2, 26), 1, 1)


class WelcomeDialog(QDialog):
    def __init__(self, setup, parent=None, saved_strategy=None):
        super().__init__(parent)
        self.setup = setup
        self.setObjectName("page")
        self.setWindowTitle(APP_DISPLAY)
        set_window_brand(self)
        self.resize(800, 590)
        self.setMinimumSize(740, 560)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(42, 30, 42, 32)
        layout.setSpacing(12)
        brand = QHBoxLayout()
        logo = QLabel()
        logo.setPixmap(brand_pixmap(60, studio=True))
        brand.addWidget(logo)
        wordmark = QLabel("KORSHUN <span style='color:#3287ff'>BOTS</span>")
        wordmark.setStyleSheet("font-size:23px;font-weight:700")
        brand.addWidget(wordmark)
        brand.addStretch()
        version = QLabel("ДОБРО ПОЖАЛОВАТЬ")
        version.setObjectName("eyebrow")
        brand.addWidget(version)
        layout.addLayout(brand)
        layout.addStretch(1)
        self.hello = HelloWord()
        layout.addWidget(self.hello)
        self.question = WelcomeQuestion()
        layout.addWidget(self.question)
        caption = QLabel("Проверим подключение и сохраним подходящую стратегию.")
        caption.setAlignment(Qt.AlignmentFlag.AlignCenter)
        caption.setObjectName("muted")
        layout.addWidget(caption)
        if saved_strategy:
            saved = QLabel("Прошлый выбор уже сохранён — можно сразу продолжить.")
            saved.setObjectName("muted")
            saved.setAlignment(Qt.AlignmentFlag.AlignCenter)
            layout.addWidget(saved)
        layout.addStretch(1)
        actions = QHBoxLayout()
        actions.addStretch()
        self.skip = SmoothButton("Пропустить")
        self.skip.setMinimumWidth(170)
        self.skip.clicked.connect(self.accept)
        self.go = SmoothButton("Поехали")
        self.go.setObjectName("primary")
        self.go.setMinimumWidth(190)
        self.go.clicked.connect(self.begin)
        actions.addWidget(self.skip)
        actions.addWidget(self.go)
        actions.addStretch()
        layout.addLayout(actions)

    def begin(self):
        self.go.setEnabled(False)
        self.skip.setEnabled(False)
        try:
            if self.setup(self):
                self.accept()
        finally:
            self.go.setEnabled(True)
            self.skip.setEnabled(True)
