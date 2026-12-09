"""Start the Steps app: the encryption pipeline, one stage at a time."""
import sys

import numpy as np
from PySide6.QtWidgets import QApplication, QButtonGroup

from desktop.charts import Plot, Spectrogram, Waveform
from desktop.screens import Screen
from desktop.style import ACCENT
from desktop.widgets import button, card, column, equal_row, label, password_field, row, slider
from desktop.window import Window
from scrambler import analysis, pipeline

PREVIEW_SECONDS = 10


class Steps(Screen):
    TEXT = [
        "The recording before any processing.",
        "Cut into blocks of 1024 samples. The FFT turns each block into 513 frequency bins.",
        "The key reorders the bins in every frame, so each frequency lands somewhere else.",
        "The key rotates the phase of each bin. The magnitudes don't change, but the waveform does.",
        "The key reorders whole frames, which hides the rhythm of speech.",
        "H(z) reshapes the spectrum. This is what gets saved.",
    ]
    NAMES = ["Original", "Framed", "Bins shuffled", "Phase changed", "Time shuffled", "Filtered"]

    def build(self, layout):
        self.field = password_field(self.start)
        self.go = button("Show steps", "primary", self.start)
        layout.addWidget(card(row(self.field, self.go)))
        self.group = QButtonGroup(self)
        names = []
        for i, name in enumerate(self.NAMES):
            b = button(name, "stage")
            b.setCheckable(True)
            self.group.addButton(b, i)
            names.append(b)
        self.stage = slider(0, 5, 0)
        self.group.idClicked.connect(self.stage.setValue)
        self.title, self.text = label("", "title"), label("", "muted", wrap=True)
        self.wave, self.play, self.spec, self.bins = Waveform(), self.bar(), Spectrogram(), Plot()
        self.frame, self.frame_text = slider(0, 0, 0), label("Frame 0", "muted")
        self.result = column(
            card(equal_row(*names), self.stage, self.title, self.text, self.wave, self.play),
            equal_row(card(label("Spectrogram", "title"), self.spec),
                      card(label("Spectrum of one frame, dB", "title"), self.bins,
                           row(self.frame_text, self.frame))),
            label("Shows the first 10 seconds.", "muted"))
        layout.addWidget(self.result)
        self.stages, self.rate = None, 1
        self.stage.valueChanged.connect(self.show_stage)
        self.frame.valueChanged.connect(self.show_bins)
        self.clear()

    def clear(self):
        self.play.stop()
        self.stages = None
        self.result.hide()

    def start(self):
        password, recording = self.password(self.field), self.recording()
        if password is None or recording is None or not self.go.isEnabled():
            return
        x, rate = recording
        x = x[:PREVIEW_SECONDS * rate]

        def work():
            stages = pipeline.encrypt_stages(x, rate, password)
            for s in stages:
                s["spectrogram"] = analysis.spectrogram(s["signal"], rate)
            return stages

        def done(stages):
            self.stages, self.rate = stages, rate
            self.frame.setRange(0, len(stages[0]["spectra"]) - 1)
            self.frame.setValue(0)
            self.stage.setValue(0)
            self.show_stage()
            self.result.show()
        self.run(self.go, work, done)

    def show_stage(self):
        if self.stages is None:
            return
        i = self.stage.value()
        s = self.stages[i]
        self.group.button(i).setChecked(True)
        self.title.setText(f"{i + 1}. {s['name']}")
        self.text.setText(self.TEXT[i])
        self.wave.set_data(s["signal"])
        self.play.set_audio(s["signal"], self.rate)
        self.spec.set_data(s["spectrogram"])
        self.show_bins()

    def show_bins(self):
        if self.stages is None:
            return
        k = self.frame.value()
        self.frame_text.setText(f"Frame {k}")
        m = self.stages[self.stage.value()]["spectra"][k]
        self.bins.set_lines([(np.linspace(0, 1, len(m)), 20 * np.log10(np.maximum(m, 1e-4)),
                              ACCENT, None)])


def steps_window():
    return Window({"Steps": Steps}, "Steps", "Encryption Steps")


def main():
    app = QApplication([])
    app.setStyle("Fusion")
    window = steps_window()
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
