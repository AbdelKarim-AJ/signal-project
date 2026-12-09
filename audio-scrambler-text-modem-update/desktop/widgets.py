"""Building blocks shared by the screens."""
import traceback

from PySide6.QtCore import QObject, QRunnable, Qt, QThreadPool, QTimer, Signal, Slot
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton, QSlider,
                               QVBoxLayout, QWidget)

from scrambler.audio_io import AudioError


def label(text="", name="", wrap=False):
    w = QLabel(text)
    w.setObjectName(name)
    w.setWordWrap(wrap)
    return w


def button(text, name="", on_click=None):
    w = QPushButton(text)
    w.setObjectName(name)
    w.setCursor(Qt.CursorShape.PointingHandCursor)
    if on_click:
        w.clicked.connect(lambda _checked=False: on_click())
    return w


def row(*items):
    """Widgets side by side; None is a stretch."""
    w = QWidget()
    layout = QHBoxLayout(w)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(10)
    for item in items:
        layout.addStretch() if item is None else layout.addWidget(item)
    return w


def equal_row(*items):
    w = row(*items)
    w.layout().setSpacing(16)
    for i in range(len(items)):
        w.layout().setStretch(i, 1)
    return w


def column(*items):
    w = QWidget()
    layout = QVBoxLayout(w)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(16)
    for item in items:
        layout.addWidget(item)
    return w


def card(*items):
    w = QFrame()
    w.setObjectName("card")
    layout = QVBoxLayout(w)
    layout.setContentsMargins(18, 16, 18, 16)
    layout.setSpacing(12)
    for item in items:
        layout.addWidget(item)
    layout.addStretch()
    return w


def slider(low, high, value):
    w = QSlider(Qt.Orientation.Horizontal)
    w.setRange(low, high)
    w.setValue(value)
    return w


def password_field(on_enter):
    w = QLineEdit()
    w.setPlaceholderText("Password")
    w.setEchoMode(QLineEdit.EchoMode.Password)
    w.setMaxLength(256)
    w.returnPressed.connect(on_enter)
    return w


class PlayBar(QWidget):
    """Play/pause, seek bar and time for one clip."""

    def __init__(self, player, fail):
        super().__init__()
        self.player, self.fail = player, fail
        self.samples, self.rate, self.at = None, 1, 0
        self.button = button("▶", on_click=self.toggle)
        self.button.setFixedWidth(48)
        self.button.setAccessibleName("Play or pause")
        self.seek = slider(0, 1000, 0)
        self.time = label("0:00 / 0:00", "muted")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        for w in (self.button, self.seek, self.time):
            layout.addWidget(w)
        self.seek.sliderReleased.connect(self._jump)
        self.timer = QTimer(self, interval=50)
        self.timer.timeout.connect(self._tick)
        self.setEnabled(False)

    @property
    def playing(self):
        return self.player.owner is self

    def set_audio(self, samples, rate):
        self.stop()
        self.samples, self.rate, self.at = samples, rate, 0
        self.setEnabled(True)
        self._show()

    def toggle(self):
        if self.playing:
            at = self.player.position
            self.stop()
            self.at = 0 if at >= len(self.samples) else at
        else:
            self._start()
        self._show()

    def stop(self):
        if self.playing:
            self.player.stop()
        self.timer.stop()
        self.button.setText("▶")

    def _start(self):
        try:
            self.player.play(self, self.samples, self.rate, self.at)
        except Exception as e:                  # PortAudio raises several types
            self.player.stop()
            self.fail(f"The speakers aren't available. {e}")
            return
        self.button.setText("❚❚")
        self.timer.start()

    def _jump(self):
        self.at = min(int(self.seek.value() / 1000 * len(self.samples)), len(self.samples) - 1)
        if self.playing:
            self._start()
        self._show()

    def _tick(self):
        if not self.playing:                    # another bar took over
            self.stop()
        elif self.player.done:
            self.stop()
            self.at = 0
        else:
            self.at = self.player.position
        self._show()

    def _show(self):
        total = len(self.samples)
        if not self.seek.isSliderDown():
            self.seek.setValue(round(self.at / total * 1000))

        def text(n):
            return f"{int(n / self.rate) // 60}:{int(n / self.rate) % 60:02d}"
        self.time.setText(f"{text(self.at)} / {text(total)}")


class _Task(QRunnable):
    def __init__(self, runner, work, finish):
        super().__init__()
        self.runner, self.work, self.finish = runner, work, finish

    def run(self):
        try:
            result, error = self.work(), None
        except AudioError as e:
            result, error = None, str(e)
        except Exception as e:
            traceback.print_exc()
            result, error = None, f"Something went wrong: {e}"
        self.runner.finished.emit((self.finish, result, error))


class Runner(QObject):
    """Runs slow work on a background thread, and its result on the UI thread."""

    finished = Signal(object)

    def __init__(self, fail):
        super().__init__()
        self.fail = fail
        self.pool = QThreadPool()
        self.pool.setMaxThreadCount(1)
        self.finished.connect(self._finish, Qt.ConnectionType.QueuedConnection)

    def run(self, trigger, work, done):
        text = trigger.text()
        trigger.setEnabled(False)
        trigger.setText("Working…")

        def finish(result, error):
            trigger.setEnabled(True)
            trigger.setText(text)
            if error:
                self.fail(error)
            else:
                done(result)
        self.pool.start(_Task(self, work, finish))

    def run_quietly(self, work, finish):
        """Like run, without a button; finish gets (result, error message)."""
        self.pool.start(_Task(self, work, finish))

    @Slot(object)
    def _finish(self, message):
        finish, result, error = message
        finish(result, error)
