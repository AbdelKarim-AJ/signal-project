"""The main window: navigation, the current recording, files and messages."""
from pathlib import Path

import numpy as np
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QApplication, QButtonGroup, QFileDialog, QHBoxLayout, QLabel,
                               QMainWindow, QScrollArea, QVBoxLayout, QWidget)

from scrambler import audio_io

from . import screens
from .text_modem import TextModem
from .images import Images
from .audio import Player, Recorder
from .charts import Waveform
from .style import SHEET
from .widgets import PlayBar, Runner, button, card, label, row

MAX_FILE = 50 * 1024 * 1024
NAMES = ["Cleanup", "Encrypt", "Decrypt", "Steps", "Filter", "Hidden", "Analysis", "TextModem", "Images"]


def demo_sound(rate=44100):
    t = np.arange(4 * rate) / rate
    k = (t * 2).astype(int)
    u = t * 2 - k
    notes = np.array([262, 330, 392, 523, 392, 330, 294, 262])[k]
    envelope = np.where(u < 0.75, np.sin(np.pi * u / 0.75), 0)
    return 0.25 * envelope * sum(np.sin(2 * np.pi * notes * h * t) / h for h in range(1, 9)), rate


class Window(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Audio Scrambler")
        self.resize(1200, 860)
        self.setMinimumSize(880, 560)
        self.setAcceptDrops(True)
        self.setStyleSheet(SHEET)
        self.player, self.recorder = Player(), Recorder()
        self.runner = Runner(self.fail)
        self.preview_runner = Runner(self.fail)     # never waits behind slow jobs
        self.recording, self.version = None, 0      # (samples, rate)
        self.folder = str(Path.home())

        sidebar = QWidget()
        sidebar.setObjectName("sidebar")
        sidebar.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        sidebar.setFixedWidth(180)
        side = QVBoxLayout(sidebar)
        side.setContentsMargins(12, 18, 12, 18)
        side.setSpacing(4)
        side.addWidget(label("Scrambler", "brand"))
        self.nav = QButtonGroup(self)
        for name in NAMES:
            b = button("Text Modem" if name == "TextModem" else name, "nav", lambda n=name: self.show_screen(n))
            b.setProperty("screen_name", name)
            b.setCheckable(True)
            self.nav.addButton(b)
            side.addWidget(b)
        side.addStretch()

        page = QWidget()
        page.setObjectName("page")
        page.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        content = QVBoxLayout(page)
        content.setContentsMargins(24, 24, 24, 24)
        content.setSpacing(16)
        self.source = self._build_source()
        content.addWidget(self.source)
        self.screens = {name: (TextModem if name == "TextModem" else Images if name == "Images" else getattr(screens, name))(self) for name in NAMES}
        for screen in self.screens.values():
            content.addWidget(screen)
        content.addStretch()
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setWidget(page)

        body = QWidget()
        layout = QHBoxLayout(body)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(sidebar)
        layout.addWidget(self.scroll)
        self.setCentralWidget(body)

        self.toast = QLabel(self)
        self.toast.setObjectName("toast")
        self.toast.setWordWrap(True)
        self.toast.hide()
        self.toast_timer = QTimer(self, singleShot=True, interval=5000)
        self.toast_timer.timeout.connect(self.toast.hide)
        self.record_timer = QTimer(self, interval=200)
        self.record_timer.timeout.connect(self._recording_tick)
        self.show_screen("Encrypt")

    def _build_source(self):
        self.record_button = button("●  Record", on_click=self.toggle_recording)
        self.source_name = label("or drop an audio file here", "muted")
        self.wave = Waveform()
        self.source_play = PlayBar(self.player, self.fail)
        self.open_button = button("Open file…", on_click=self.open_audio)
        return card(row(self.record_button, self.open_button,
                        button("Use demo sound", on_click=self.use_demo), None, self.source_name),
                    self.wave, self.source_play)

    # ---------- navigation and messages
    def show_screen(self, name):
        self.current = name
        if self.player.owner is not None:
            self.player.owner.stop()
        for b in self.nav.buttons():
            b.setChecked(b.property("screen_name") == name)
        for key, screen in self.screens.items():
            screen.setVisible(key == name)
        self.source.setVisible(self.screens[name].uses_recording)
        self.scroll.verticalScrollBar().setValue(0)

    def fail(self, message):
        self.toast.setText(message)
        self.toast.setMaximumWidth(self.width() - 80)
        self.toast.setFixedWidth(min(self.toast.fontMetrics().horizontalAdvance(message) + 48,
                                     self.width() - 80))
        self.toast.adjustSize()
        self._place_toast()
        self.toast.show()
        self.toast.raise_()
        self.toast_timer.start()

    def _place_toast(self):
        self.toast.move((self.width() - self.toast.width()) // 2,
                        self.height() - self.toast.height() - 24)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._place_toast()

    # ---------- the recording
    def set_recording(self, samples, rate, name):
        self.recording = (samples, rate)
        self.version += 1
        self.source_name.setText(name)
        self.wave.set_data(samples)
        self.source_play.set_audio(samples, rate)
        for screen in self.screens.values():
            screen.clear()

    def use_demo(self):
        self.set_recording(*demo_sound(), "Demo sound")

    def toggle_recording(self):
        if self.recorder.active:
            self.record_timer.stop()
            self.record_button.setText("●  Record")
            samples, rate = self.recorder.stop()
            if not len(samples):
                return self.fail("Nothing was recorded.")
            return self.set_recording(samples, rate, "Recording")
        if self.player.owner is not None:
            self.player.owner.stop()
        try:
            self.recorder.start()
        except Exception as e:                  # PortAudio raises several types
            return self.fail(f"The microphone isn't available. {e}")
        self._recording_tick()
        self.record_timer.start()

    def _recording_tick(self):
        s = int(self.recorder.seconds)
        self.record_button.setText(f"■  Stop {s // 60}:{s % 60:02d}")
        if s >= audio_io.MAX_SECONDS:
            self.toggle_recording()

    def open_audio(self):
        path = self.ask_open("Audio (*.wav *.flac *.ogg *.mp3 *.m4a *.mp4 *.aac);;All files (*)")
        if path:
            self.load_audio(path)

    def load_audio(self, path):
        data = self.read_file(path)
        if data is None:
            return
        name = path.name if len(path.name) <= 40 else path.name[:37] + "…"
        from scrambler.m4a_io import is_m4a
        if is_m4a(data):
            # Keep the interface responsive while an external codec decodes.
            version = self.version
            self.runner.run(self.open_button, lambda: audio_io.read_audio(data),
                lambda result: self.set_recording(*result, name)
                if self.version == version else None)
            return
        try:
            samples, rate = audio_io.read_audio(data)
        except audio_io.AudioError as e:
            return self.fail(str(e))
        self.set_recording(samples, rate, name)

    def encrypted_ready(self, data, recording, zeros, poles):
        self.screens["Decrypt"].set_last(data, recording)
        self.screens["Filter"].set_key_filter(zeros, poles)

    # ---------- files
    def ask_open(self, kinds):
        path, _ = QFileDialog.getOpenFileName(self, "Open", self.folder, kinds)
        if not path:
            return None
        self.folder = str(Path(path).parent)
        return Path(path)

    def read_file(self, path):
        try:
            if path.stat().st_size > MAX_FILE:
                return self.fail("The file is larger than 50 MB.")
            return path.read_bytes()
        except OSError as e:
            return self.fail(f"The file can't be opened. {e.strerror or e}")

    def save_file(self, name, data):
        path, _ = QFileDialog.getSaveFileName(self, "Save", str(Path(self.folder) / name), "WAV (*.wav)")
        if not path:
            return
        self.folder = str(Path(path).parent)
        try:
            Path(path).write_bytes(data)
        except OSError as e:
            self.fail(f"The file can't be saved. {e.strerror or e}")

    def dragEnterEvent(self, event):
        if any(u.isLocalFile() for u in event.mimeData().urls()):
            event.acceptProposedAction()

    def dropEvent(self, event):
        paths = [Path(u.toLocalFile()) for u in event.mimeData().urls() if u.isLocalFile()]
        if not paths:
            return
        if self.current == "Images":
            if self.screens["Images"].tabs.currentIndex() == 1:
                self.screens["Images"].load_encrypted(paths[0])
            else:
                self.screens["Images"].load_image(paths[0])
        elif self.current == "TextModem":
            self.screens["TextModem"].load_received(paths[0])
        elif self.current == "Decrypt":
            self.screens["Decrypt"].open_path(paths[0])
        else:
            self.load_audio(paths[0])

    def closeEvent(self, event):
        self.screens["TextModem"].shutdown()
        self.player.stop()
        if self.recorder.active:
            self.record_timer.stop()
            self.recorder.stop()
        self.runner.pool.waitForDone()
        self.preview_runner.pool.waitForDone()
        super().closeEvent(event)


def main():
    app = QApplication([])
    app.setStyle("Fusion")
    window = Window()
    window.show()
    return app.exec()
