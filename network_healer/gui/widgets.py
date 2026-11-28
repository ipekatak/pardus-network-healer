"""Küçük, yeniden kullanılan görsel bileşenler."""

from __future__ import annotations

from PyQt5.QtCore import QRectF, QSize, Qt, QTimer
from PyQt5.QtGui import QColor, QFont, QPainter, QPen
from PyQt5.QtWidgets import QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget

# Durum türleri -> (renk, simge). Renk tek başına anlam taşımasın diye
# her durumun ayrıca bir simgesi ve yazılı karşılığı vardır.
OK = "ok"
FAIL = "fail"
SKIPPED = "skipped"
UNKNOWN = "unknown"
PENDING = "pending"
RUNNING = "running"
WAITING = "waiting"

COLORS = {
    OK: "#2e7d32",
    FAIL: "#c62828",
    SKIPPED: "#9e9e9e",
    UNKNOWN: "#e08600",
    PENDING: "#bdbdbd",
    RUNNING: "#1565c0",
    WAITING: "#e08600",
}

TEXT_MUTED = "#5f6368"


class StatusIcon(QWidget):
    """İçinde simge olan renkli daire. RUNNING durumunda döner."""

    def __init__(self, kind: str = PENDING, size: int = 22, parent=None) -> None:
        super().__init__(parent)
        self._kind = kind
        self._size = size
        self._angle = 0
        self._timer = QTimer(self)
        self._timer.setInterval(60)
        self._timer.timeout.connect(self._spin)
        self.setFixedSize(size, size)
        self.set_kind(kind)

    def sizeHint(self) -> QSize:
        return QSize(self._size, self._size)

    def kind(self) -> str:
        return self._kind

    def set_kind(self, kind: str) -> None:
        self._kind = kind
        if kind == RUNNING:
            self._timer.start()
        else:
            self._timer.stop()
        self.update()

    def _spin(self) -> None:
        self._angle = (self._angle + 30) % 360
        self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802 (Qt adı)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        color = QColor(COLORS.get(self._kind, COLORS[PENDING]))
        s = float(self._size)
        rect = QRectF(1, 1, s - 2, s - 2)

        if self._kind == RUNNING:
            pen = QPen(color, max(2.0, s / 9))
            pen.setCapStyle(Qt.RoundCap)
            p.setPen(pen)
            inset = s / 8
            p.drawArc(rect.adjusted(inset, inset, -inset, -inset), -self._angle * 16, 270 * 16)
            return
        if self._kind == PENDING:
            p.setPen(QPen(color, max(1.5, s / 12)))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(rect.adjusted(1, 1, -1, -1))
            return

        p.setPen(Qt.NoPen)
        p.setBrush(color)
        p.drawEllipse(rect)

        pen = QPen(QColor("white"), max(2.0, s / 9))
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        p.setPen(pen)
        if self._kind == OK:
            p.drawPolyline(*_points(s, [(0.28, 0.52), (0.44, 0.68), (0.73, 0.36)]))
        elif self._kind == FAIL:
            p.drawLine(*_points(s, [(0.33, 0.33), (0.67, 0.67)]))
            p.drawLine(*_points(s, [(0.67, 0.33), (0.33, 0.67)]))
        elif self._kind == SKIPPED:
            p.drawLine(*_points(s, [(0.3, 0.5), (0.7, 0.5)]))
        else:  # UNKNOWN / WAITING
            f = QFont(self.font())
            f.setBold(True)
            f.setPixelSize(int(s * 0.62))
            p.setFont(f)
            p.drawText(rect, Qt.AlignCenter, "?" if self._kind == UNKNOWN else "!")


def _points(size: float, rel):
    from PyQt5.QtCore import QPointF
    return [QPointF(x * size, y * size) for x, y in rel]


def muted_label(text: str = "", point_delta: int = -1) -> QLabel:
    label = QLabel(text)
    label.setStyleSheet("color: %s;" % TEXT_MUTED)
    f = label.font()
    f.setPointSize(max(7, f.pointSize() + point_delta))
    label.setFont(f)
    label.setWordWrap(True)
    return label


class StatusRow(QWidget):
    """[simge]  Başlık                         Durum
                açıklama / teknik ayrıntı"""

    def __init__(self, title: str, subtitle: str = "", parent=None) -> None:
        super().__init__(parent)
        self.icon = StatusIcon(PENDING, 22)
        self.title = QLabel(title)
        f = self.title.font()
        f.setBold(True)
        self.title.setFont(f)
        self.subtitle = muted_label(subtitle)
        # Satır içi metinler kırılmasın: kırılan QLabel'lar iç içe yerleşimlerde
        # yükseklik hesabını bozuyor ve satırlar üst üste biniyor.
        self.subtitle.setWordWrap(False)
        self.state = QLabel("")
        self.state.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.state.setSizePolicy(QSizePolicy.Minimum, QSizePolicy.Preferred)

        text = QVBoxLayout()
        text.setSpacing(2)
        text.addWidget(self.title)
        text.addWidget(self.subtitle)

        row = QHBoxLayout(self)
        row.setContentsMargins(4, 6, 4, 6)
        row.setSpacing(12)
        row.addWidget(self.icon, 0, Qt.AlignTop)
        row.addLayout(text, 1)
        row.addWidget(self.state, 0, Qt.AlignVCenter)

    def set_state(self, kind: str, state_text: str) -> None:
        self.icon.set_kind(kind)
        self.state.setText(state_text)
        color = COLORS.get(kind, TEXT_MUTED) if kind in (FAIL, OK, UNKNOWN, WAITING, RUNNING) \
            else TEXT_MUTED
        bold = "font-weight: 600;" if kind in (FAIL, WAITING) else ""
        self.state.setStyleSheet("color: %s; %s" % (color, bold))
        self.setAccessibleName("%s: %s" % (self.title.text(), state_text))
