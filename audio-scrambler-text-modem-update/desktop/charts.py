"""Charts drawn with QPainter."""
import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import QWidget

from .style import ACCENT, BAD, CANVAS, LINE, MUTED, TEXT

MAX_RADIUS = 1.25
PZ_RANGE = 1.35


class Chart(QWidget):
    """A rounded dark panel; subclasses implement draw(painter, w, h)."""

    def __init__(self, height=230):
        super().__init__()
        self.setFixedHeight(height)

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        shape = QPainterPath()
        shape.addRoundedRect(QRectF(self.rect()), 10, 10)
        p.setClipPath(shape)
        p.fillRect(self.rect(), QColor(CANVAS))
        font = p.font()
        font.setPixelSize(12)
        p.setFont(font)
        self.draw(p, self.width(), self.height())
        p.end()

    def draw(self, p, w, h):
        raise NotImplementedError


class Waveform(Chart):
    def __init__(self):
        super().__init__(120)
        self.samples = np.zeros(0)

    def set_data(self, samples):
        self.samples = np.abs(samples)
        self.update()

    def draw(self, p, w, h):
        if not len(self.samples):
            return
        bars = max(1, w // 4)
        starts = np.arange(bars) * len(self.samples) // bars
        peaks = np.maximum.reduceat(self.samples, starts)
        sizes = np.maximum(2, peaks / max(1e-6, peaks.max()) * (h - 20))
        for i, size in enumerate(sizes):
            p.fillRect(QRectF(i * 4 + 1, (h - size) / 2, 2, size), QColor(ACCENT))


# black -> deep orange -> accent -> near white
_STOPS = np.array([[9, 10, 12], [92, 36, 24], [255, 150, 60], [255, 244, 222]])
_COLORS = np.stack([np.interp(np.arange(256), np.linspace(0, 255, 4), _STOPS[:, k])
                    for k in range(3)], axis=1).astype(np.uint8)


class Spectrogram(Chart):
    def __init__(self):
        super().__init__()
        self.info = self.image = None

    def set_data(self, info):
        """Show a spectrogram, or nothing if info is None."""
        if info is None:
            self.info = self.image = None
            self.update()
            return
        rgb = np.ascontiguousarray(_COLORS[info["levels"][::-1]])
        rows, cols = rgb.shape[:2]
        # copy() gives the image its own memory, independent of the array.
        self.image = QImage(rgb.data, cols, rows, 3 * cols, QImage.Format.Format_RGB888).copy()
        self.info = info
        self.update()

    def draw(self, p, w, h):
        if self.image is None:
            return
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.drawImage(self.rect(), self.image)
        self._label(p, f"{self.info['fmax'] / 1000:.1f} kHz", 6, 6)
        self._label(p, f"{self.info['fmin'] / 1000:.1f} kHz", 6, h - 24)
        self._label(p, f"{self.info['duration']:.1f} s", w - 6, h - 24, right=True)

    @staticmethod
    def _label(p, text, x, y, right=False):
        width = p.fontMetrics().horizontalAdvance(text) + 8
        box = QRectF(x - width if right else x, y, width, 18)
        p.fillRect(box, QColor(9, 10, 12, 200))
        p.setPen(QColor(MUTED))
        p.drawText(box, Qt.AlignmentFlag.AlignCenter, text)


FREQ_TICKS = [(0, "0"), (0.5, "half of Nyquist"), (1, "Nyquist")]


class Plot(Chart):
    """Line chart. lines: list of (x array, y array, color, name or None)."""

    def __init__(self, height=230, ticks=FREQ_TICKS, dots=False, y_text=lambda v: str(round(v))):
        super().__init__(height)
        self.lines, self.ticks, self.dots, self.y_text = [], ticks, dots, y_text

    def set_lines(self, lines):
        self.lines = lines
        self.update()

    def draw(self, p, w, h):
        if not self.lines:
            return
        xs = np.concatenate([line[0] for line in self.lines])
        ys = np.concatenate([line[1] for line in self.lines])
        x0, x1, y0, y1 = xs.min(), xs.max(), ys.min(), ys.max()
        pad = max((y1 - y0) * 0.08, 0.5 if y1 - y0 < 1e-9 else 0)
        y0, y1 = y0 - pad, y1 + pad
        left, right, top, bottom = 60, 14, 12, 34

        def X(x):
            return left + (x - x0) / ((x1 - x0) or 1) * (w - left - right)

        def Y(y):
            return h - bottom - (y - y0) / (y1 - y0) * (h - top - bottom)

        for v in np.linspace(y0, y1, 5):
            p.setPen(QColor(LINE))
            p.drawLine(QPointF(left, Y(v)), QPointF(w - right, Y(v)))
            p.setPen(QColor(MUTED))
            p.drawText(QRectF(0, Y(v) - 9, left - 8, 18),
                       Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, self.y_text(v))
        for x, text in self.ticks:
            width = p.fontMetrics().horizontalAdvance(text) + 2
            at = min(max(X(x) - width / 2, left), w - right - width)
            p.drawText(QPointF(at, h - 12), text)
        for x, y, color, name in self.lines:
            points = [QPointF(X(a), Y(b)) for a, b in zip(x, y)]
            p.setPen(QPen(QColor(color), 2))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPolyline(QPolygonF(points))
            if self.dots:
                p.setBrush(QColor(color))
                for point in points:
                    p.drawEllipse(point, 3, 3)
            if name:
                width = p.fontMetrics().horizontalAdvance(name)
                p.drawText(QPointF(points[-1].x() - width - 10, points[-1].y() - 8), name)


class PoleZero(Chart):
    """z-plane. Roots are the upper member of each conjugate pair."""

    changed = Signal()

    def __init__(self, height=230, editable=False):
        super().__init__(height)
        self.zeros, self.poles = [], []
        self.editable = editable
        self.selected = None                    # (list, index)
        self._dragging, self._flip = False, 1
        if editable:
            self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            self.setCursor(Qt.CursorShape.OpenHandCursor)

    def set_roots(self, zeros, poles):
        self.zeros, self.poles = [complex(z) for z in zeros], [complex(p) for p in poles]
        self.selected = None
        self.update()
        self.changed.emit()

    def _scale(self):
        return min(self.width(), self.height()) / 2 / PZ_RANGE

    def to_screen(self, z):
        s = self._scale()
        return QPointF(self.width() / 2 + z.real * s, self.height() / 2 - z.imag * s)

    def _to_plane(self, point):
        s = self._scale()
        return complex((point.x() - self.width() / 2) / s, (self.height() / 2 - point.y()) / s)

    def draw(self, p, w, h):
        p.setPen(QColor(LINE))
        p.drawLine(0, h // 2, w, h // 2)
        p.drawLine(w // 2, 0, w // 2, h)
        p.setPen(QPen(QColor(MUTED), 1, Qt.PenStyle.DashLine))
        p.drawEllipse(QPointF(w / 2, h / 2), self._scale(), self._scale())
        for roots, color in ((self.zeros, TEXT), (self.poles, ACCENT)):
            for i, root in enumerate(roots):
                chosen = self.selected is not None and self.selected[0] is roots and self.selected[1] == i
                pen = QPen(QColor(BAD if abs(root) >= 1 else color), 4 if chosen else 2)
                p.setPen(pen)
                for z, opacity in ((root, 1), (root.conjugate(), 0.5)):
                    c = self.to_screen(z)
                    p.setOpacity(opacity)
                    if roots is self.poles:
                        p.drawLine(c + QPointF(-6, -6), c + QPointF(6, 6))
                        p.drawLine(c + QPointF(-6, 6), c + QPointF(6, -6))
                    else:
                        p.drawEllipse(c, 6, 6)
        p.setOpacity(1)

    def _move(self, z):
        z = complex(z.real, max(0.0, z.imag))   # the conjugate covers the lower half
        if abs(z) > MAX_RADIUS:
            z *= MAX_RADIUS / abs(z)
        roots, i = self.selected
        roots[i] = z
        self.update()
        self.changed.emit()

    def mousePressEvent(self, event):
        if not self.editable or event.button() != Qt.MouseButton.LeftButton:
            return
        at, best = self._to_plane(event.position()), 20 / self._scale()
        self.selected = None
        for roots in (self.zeros, self.poles):
            for i, root in enumerate(roots):
                for flip, z in ((1, root), (-1, root.conjugate())):
                    if abs(z - at) < best:
                        best, self.selected, self._flip = abs(z - at), (roots, i), flip
        self._dragging = self.selected is not None
        self.update()

    def mouseMoveEvent(self, event):
        if self._dragging:
            z = self._to_plane(event.position())
            self._move(complex(z.real, z.imag * self._flip))

    def mouseReleaseEvent(self, _event):
        self._dragging = False

    def keyPressEvent(self, event):
        steps = {Qt.Key.Key_Left: -0.02, Qt.Key.Key_Right: 0.02,
                 Qt.Key.Key_Up: 0.02j, Qt.Key.Key_Down: -0.02j}
        if self.editable and event.key() == Qt.Key.Key_Space:
            every = [(r, i) for r in (self.zeros, self.poles) for i in range(len(r))]
            now = next((k for k, (r, i) in enumerate(every) if self.selected is not None
                        and r is self.selected[0] and i == self.selected[1]), -1)
            self.selected = every[(now + 1) % len(every)]
            self.update()
        elif self.editable and self.selected is not None and event.key() in steps:
            roots, i = self.selected
            self._move(roots[i] + steps[event.key()])
        else:
            super().keyPressEvent(event)
