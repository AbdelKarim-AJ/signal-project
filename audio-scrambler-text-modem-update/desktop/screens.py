"""The six screens. Each gets the window, which holds the current recording."""
import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QButtonGroup, QGridLayout, QHeaderView, QLineEdit, QTableWidget,
                               QTableWidgetItem, QVBoxLayout, QWidget)

from scrambler import analysis, audio_io, keys, pipeline, watermark, zfilter

from .charts import Plot, PoleZero, Spectrogram, Waveform
from .style import ACCENT, TEXT
from .widgets import (PlayBar, button, card, column, equal_row, label, password_field, row,
                      slider)

PREVIEW_SECONDS = 10


class Screen(QWidget):
    uses_recording = True

    def __init__(self, window):
        super().__init__()
        self.window_ = window
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(16)
        self.build(layout)
        layout.addStretch()

    def bar(self):
        return PlayBar(self.window_.player, self.window_.fail)

    def password(self, field):
        if not field.text():
            self.window_.fail("Enter a password.")
            return None
        return field.text()

    def recording(self):
        """Current (samples, rate), or None after telling the user."""
        if self.window_.recording is None:
            self.window_.fail("Record or open an audio file first.")
        return self.window_.recording

    def run(self, trigger, work, done):
        """Background work whose result is dropped if the recording changed."""
        version = self.window_.version
        self.window_.runner.run(trigger, work,
                                lambda r: done(r) if version == self.window_.version else None)

    def build(self, layout):
        raise NotImplementedError

    def clear(self):
        """The recording was replaced."""


class Encrypt(Screen):
    def build(self, layout):
        self.field = password_field(self.start)
        self.go = button("Encrypt", "primary", self.start)
        layout.addWidget(card(row(self.field, self.go)))
        self.before, self.after, self.play = Spectrogram(), Spectrogram(), self.bar()
        self.pz, self.response = PoleZero(), Plot()
        self.result = column(
            equal_row(card(label("Original", "title"), self.before),
                      card(label("Encrypted", "title"), self.after, self.play)),
            equal_row(card(label("This key's poles and zeros", "title"), self.pz),
                      card(label("Filter response |H|, dB", "title"), self.response)),
            row(button("Save encrypted WAV…", on_click=self.save),
                button("Decrypt it", on_click=lambda: self.window_.show_screen("Decrypt")), None))
        layout.addWidget(self.result)
        self.data = None
        self.clear()

    def clear(self):
        self.play.stop()
        self.result.hide()

    def start(self):
        password, recording = self.password(self.field), self.recording()
        if password is None or recording is None or not self.go.isEnabled():
            return
        x, rate = recording

        def work():
            y, meta = pipeline.encrypt(x, rate, password)
            key = keys.derive_key(password, bytes.fromhex(meta["salt"]))
            zeros, poles = zfilter.design(key)
            return (audio_io.write_wav(y, rate, meta), y, analysis.spectrogram(x, rate),
                    analysis.spectrogram(y, rate), zeros, poles,
                    analysis.frequency_response(zeros, poles))
        self.run(self.go, work, lambda r: self.show_result(r, recording))

    def show_result(self, r, recording):
        self.data, y, before, after, zeros, poles, response = r
        self.before.set_data(before)
        self.after.set_data(after)
        self.play.set_audio(y, recording[1])
        self.pz.set_roots(zeros, poles)
        self.response.set_lines([(np.linspace(0, 1, len(response)), response, ACCENT, None)])
        self.result.show()
        self.window_.encrypted_ready(self.data, recording, zeros, poles)

    def save(self):
        self.window_.save_file("encrypted.wav", self.data)


class Decrypt(Screen):
    uses_recording = False

    def build(self, layout):
        self.field = password_field(self.start)
        self.go = button("Decrypt", "primary", self.start)
        self.last_button = button("Use last result", on_click=lambda: self.choose(*self.last))
        self.last_button.setEnabled(False)
        self.name = label("No file chosen", "muted", wrap=True)
        layout.addWidget(card(
            row(button("Open encrypted WAV…", on_click=self.open), self.last_button, self.name, None),
            row(self.field, self.go),
            label("A wrong password isn't rejected. It produces noise.", "muted", wrap=True)))
        self.before, self.after, self.play = Spectrogram(), Spectrogram(), self.bar()
        self.snr = label("", "stat")
        self.result = column(
            equal_row(card(label("Encrypted", "title"), self.before),
                      card(label("Decrypted", "title"), self.after, self.play)),
            row(button("Save WAV…", on_click=self.save), self.snr, None))
        layout.addWidget(self.result)
        self.result.hide()
        self.last = self.data = None
        self.chosen = None                      # (bytes, name, original recording or None)

    def set_last(self, data, recording):
        self.last = (data, "Last result", recording)
        self.last_button.setEnabled(True)
        self.choose(*self.last)

    def choose(self, data, name, original=None):
        self.chosen = (data, name, original)
        self.name.setText(name)
        self.play.stop()
        self.result.hide()

    def open(self):
        path = self.window_.ask_open("Encrypted audio (*.wav)")
        if path:
            self.open_path(path)

    def open_path(self, path):
        data = self.window_.read_file(path)
        if data is not None:
            self.choose(data, path.name)

    def start(self):
        chosen = self.chosen
        if chosen is None:
            return self.window_.fail("Open an encrypted WAV first.")
        password = self.password(self.field)
        if password is None or not self.go.isEnabled():
            return
        data, _, original = chosen

        def work():
            y, rate, meta = audio_io.read_encrypted(data)
            x = pipeline.decrypt(y, meta, password)
            return (x, rate, analysis.spectrogram(y, rate), analysis.spectrogram(x, rate),
                    analysis.snr(original[0], x) if original else None)

        def done(r):
            if self.chosen is chosen:
                self.show_result(r)
        self.window_.runner.run(self.go, work, done)

    def show_result(self, r):
        x, rate, before, after, snr = r
        self.data = audio_io.write_wav(x, rate)
        self.before.set_data(before)
        self.after.set_data(after)
        self.play.set_audio(x, rate)
        self.snr.setText("" if snr is None else f"SNR {snr:.1f} dB: "
                         + ("recovered" if snr > 60 else "noise, wrong password"))
        self.result.show()

    def save(self):
        self.window_.save_file("decrypted.wav", self.data)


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


class Filter(Screen):
    def build(self, layout):
        self.pz, self.response = PoleZero(420, editable=True), Plot()
        self.h_badge, self.inv_badge = label(wrap=True), label(wrap=True)
        self.go = button("Hear it", "primary", self.start)
        self.filtered, self.recovered = self.bar(), self.bar()
        self.note = label("", "muted", wrap=True)
        self.result = column(label("After H(z)", "muted"), self.filtered,
                             label("After 1/H(z)", "muted"), self.recovered, self.note)
        self.result.layout().setSpacing(8)
        key = label(f'<span style="color:{ACCENT}">━</span> H(z) encrypts &nbsp;&nbsp;'
                    f'<span style="color:{TEXT}">━</span> 1/H(z) decrypts')
        layout.addWidget(equal_row(
            card(label("z-plane", "title"), self.pz,
                 label("Drag an × (pole) or ○ (zero). Its conjugate follows. "
                       "Or press Space to select one and move it with the arrow keys.", "muted", wrap=True),
                 row(button("Reset to key's filter", on_click=self.reset), None)),
            card(label("Response, dB", "title"), self.response, key, self.h_badge, self.inv_badge,
                 row(self.go, None), self.result)))
        layout.addWidget(label("A sandbox: changes here never affect how files are encrypted.",
                               "muted", wrap=True))
        self.pz.changed.connect(self.refresh)
        self.edits = 0
        self.set_key_filter([0.3 + 0.5j, -0.5 + 0.3j], [0.5 + 0.45j, -0.2 + 0.6j])

    def set_key_filter(self, zeros, poles):
        self.key_roots = (zeros, poles)
        self.reset()

    def reset(self):
        self.pz.set_roots(*self.key_roots)

    def clear(self):
        self.edits += 1
        self.filtered.stop()
        self.recovered.stop()
        self.result.hide()

    def refresh(self):
        h = analysis.frequency_response(self.pz.zeros, self.pz.poles)
        x = np.linspace(0, 1, len(h))
        self.response.set_lines([(x, h, ACCENT, None), (x, -h, TEXT, None)])
        stable = zfilter.stability(self.pz.zeros, self.pz.poles)
        for badge, ok, good, bad in (
                (self.h_badge, stable["filter"], "H(z) is stable: all poles inside the circle",
                 "H(z) is unstable: a pole is on or outside the circle"),
                (self.inv_badge, stable["inverse"], "1/H(z) is stable: all zeros inside the circle",
                 "1/H(z) is unstable: a zero is on or outside, so decryption fails")):
            badge.setText(good if ok else bad)
            badge.setObjectName("ok" if ok else "bad")
            badge.style().polish(badge)
        self.clear()

    def start(self):
        recording = self.recording()
        if recording is None:
            return
        x, rate = recording
        x = x[:PREVIEW_SECONDS * rate]
        b, a = zfilter.from_roots(self.pz.zeros, self.pz.poles)
        edits = self.edits

        def work():
            y, stop_h = zfilter.apply_guarded(b, a, x)
            back, stop_inv = zfilter.apply_guarded(a, b, y)
            return y, back, stop_h, stop_inv, analysis.snr(x, back)

        def done(r):
            if edits != self.edits:             # moved while working
                return
            y, back, stop_h, stop_inv, snr = r
            self.filtered.set_audio(y, rate)
            self.recovered.set_audio(back, rate)
            if stop_h is not None:
                text = f"H(z) blew up after {stop_h / rate:.3f} s."
            elif stop_inv is not None:
                text = f"1/H(z) blew up after {stop_inv / rate:.3f} s, so the recording can't be recovered."
            else:
                text = "" if snr is None else f"Recovered with an SNR of {snr:.0f} dB."
            self.note.setText(text)
            self.result.show()
        self.run(self.go, work, done)


class Hidden(Screen):
    NAMES = ["With hidden message", "Encrypted", "Decrypted, right password", "Decrypted, wrong password"]
    BAND = {"fmin": 14000, "fmax": 19000}
    WEAKEST, STRONGEST = -50, -10

    def build(self, layout):
        self.text = QLineEdit("HELLO")
        self.text.setMaxLength(watermark.MAX_CHARS)
        self.text.setPlaceholderText("Message")
        self.level, self.level_text = slider(self.WEAKEST, self.STRONGEST, -30), label("Strength -30 dB", "muted")
        self.level.valueChanged.connect(lambda v: self.level_text.setText(f"Strength {v} dB"))
        self.level.valueChanged.connect(self.edited)
        self.text.textChanged.connect(self.edited)
        self.go = button("Hide message", "primary", lambda: self.start(self.go, False))
        self.test = button("Test through encryption", on_click=lambda: self.start(self.test, True))
        layout.addWidget(card(
            equal_row(self.text, row(self.level_text, self.level)), row(self.go, self.test, None),
            label("Drawn between 15 and 18 kHz. Needs at least 2 seconds at 44.1 kHz or more.",
                  "muted", wrap=True)))
        self.preview, self.preview_note = Spectrogram(), label("", "muted", wrap=True)
        layout.addWidget(card(label("Live preview", "title"), self.preview, self.preview_note))
        self.previewing = self.outdated = False
        self.tones = None                       # (recording, text, tones, brightness reference)
        grid_widget = QWidget()
        grid = QGridLayout(grid_widget)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(16)
        self.cards = []
        for i, name in enumerate(self.NAMES):
            spec, play = Spectrogram(), self.bar()
            c = card(label(name, "title"), spec, play)
            grid.addWidget(c, i // 2, i % 2)
            grid.setColumnStretch(i % 2, 1)
            self.cards.append((c, spec, play))
        self.result = column(grid_widget, row(button("Save WAV with message…", on_click=self.save), None))
        layout.addWidget(self.result)
        self.data, self.latest = None, 0
        self.result.hide()

    def clear(self):
        for _, _, play in self.cards:
            play.stop()
        self.result.hide()
        self.refresh()

    def edited(self):
        self.latest += 1                        # an unfinished result is out of date
        self.clear()

    def showEvent(self, event):
        super().showEvent(event)
        self.refresh()

    def refresh(self):
        """Redraw the preview. Changes made while one is being drawn share the next."""
        if not self.isVisible():
            return
        recording = self.window_.recording
        if recording is None:
            self.preview.set_data(None)
            self.preview_note.setText("Record or open an audio file to see the message.")
            return
        if self.previewing:
            self.outdated = True
            return
        self.previewing, self.outdated = True, False
        text, level = self.text.text(), self.level.value()

        def done(result, error):
            self.previewing = False
            if recording is self.window_.recording:
                self.preview.set_data(result)
                self.preview_note.setText(error or "Brightness shows how strong the message is.")
            if self.outdated:
                self.refresh()
        self.window_.preview_runner.run_quietly(lambda: self.draw(recording, text, level), done)

    def draw(self, recording, text, level):
        """Spectrogram of the message band. Runs on the preview thread."""
        x, rate = recording
        if self.tones is None or self.tones[0] is not recording or self.tones[1] != text:
            tones, _ = watermark.message_tones(x, rate, text)
            self.tones = (recording, text, tones, self.reference(x, rate, tones))
        _, _, tones, top = self.tones
        return analysis.spectrogram(watermark.mix(x, tones, level), rate, **self.BAND, top=top)

    def reference(self, x, rate, tones):
        """Brightest point at full strength, so that a weaker message looks dimmer."""
        return analysis.spectrogram(watermark.mix(x, tones, self.STRONGEST), rate, **self.BAND)["top"]

    def start(self, trigger, through):
        recording = self.recording()
        if recording is None:
            return
        x, rate = recording
        text, level = self.text.text(), self.level.value()
        self.latest += 1
        mine = self.latest

        def work():
            tones, _ = watermark.message_tones(x, rate, text)
            top = self.reference(x, rate, tones)
            marked = watermark.mix(x, tones, level)
            versions = [marked]
            if through:
                y, meta = pipeline.encrypt(marked, rate, "right password")
                versions += [y, pipeline.decrypt(y, meta, "right password"),
                             pipeline.decrypt(y, meta, "wrong password")]
            # The readable versions share the preview's scale. The scrambled ones use
            # their own, since the voice is spread into this band and is far louder.
            scales = (top, None, top, None)
            return [(v, analysis.spectrogram(v, rate, **self.BAND, top=t))
                    for v, t in zip(versions, scales)]

        def done(versions):
            if mine != self.latest:
                return
            self.data = audio_io.write_wav(versions[0][0], rate)
            for i, (c, spec, play) in enumerate(self.cards):
                play.stop()
                c.setVisible(i < len(versions))
                if i < len(versions):
                    spec.set_data(versions[i][1])
                    play.set_audio(versions[i][0], rate)
            self.result.show()
        self.run(trigger, work, done)

    def save(self):
        self.window_.save_file("hidden_message.wav", self.data)


class Analysis(Screen):
    uses_recording = False

    def build(self, layout):
        self.go = button("Run benchmark", "primary", self.start)

        def y_text(v):
            us = 10 ** v
            return f"{us / 1000:.3g} ms" if us >= 1000 else f"{us:.3g} µs"
        self.plot = Plot(340, ticks=[], dots=True, y_text=y_text)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["N", "DFT (µs)", "FFT (µs)", "DFT / FFT"])
        self.table.verticalHeader().hide()
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionMode(QTableWidget.SelectionMode.NoSelection)
        self.table.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.table.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.plot.hide()
        self.table.hide()
        layout.addWidget(card(
            row(label("DFT and FFT time per transform", "title"), None, self.go), self.plot,
            label("Times the handwritten O(N²) DFT and O(N log N) FFT on this computer. "
                  "Both axes are logarithmic.", "muted", wrap=True), self.table))

    def start(self):
        self.window_.runner.run(self.go, analysis.benchmark, self.show_result)

    def show_result(self, rows):
        x = np.log2([r["n"] for r in rows])
        self.plot.ticks = [(v, str(r["n"])) for v, r in zip(x, rows)]
        self.plot.set_lines([(x, np.log10([r[k] * 1e6 for r in rows]), color, k.upper())
                             for k, color in (("dft", TEXT), ("fft", ACCENT))])
        self.table.setRowCount(len(rows))
        for i, r in enumerate(rows):
            cells = [r["n"], f"{r['dft'] * 1e6:.1f}", f"{r['fft'] * 1e6:.1f}", f"{r['dft'] / r['fft']:.2f}×"]
            for j, value in enumerate(cells):
                item = QTableWidgetItem(str(value))
                item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.table.setItem(i, j, item)
        self.table.setFixedHeight(self.table.horizontalHeader().sizeHint().height()
                                  + sum(self.table.rowHeight(i) for i in range(len(rows))) + 4)
        self.plot.show()
        self.table.show()


class Cleanup(Screen):
    """Compare a source, optionally corrupted input and an offline filter."""
    def build(self, layout):
        from PySide6.QtWidgets import QCheckBox, QComboBox, QSpinBox
        from scrambler import cleanup
        self.revision = 0
        self.mode = QComboBox()
        self.mode.addItems(cleanup.MODES)
        self.mode.addItem("AI Strong v2 — DeepFilterNet3")
        self.mode.setCurrentIndex(1)
        self.notch = QCheckBox('Remove 50 Hz hum')
        self.white = QCheckBox('Add white noise')
        self.hum = QCheckBox('Add 50 Hz hum')
        self.noise_snr = QSpinBox()
        self.noise_snr.setRange(-5, 40)
        self.noise_snr.setValue(10)
        self.noise_snr.setSuffix(' dB SNR')
        self.hum_level = QSpinBox()
        self.hum_level.setRange(-40, 0)
        self.hum_level.setValue(-15)
        self.hum_level.setSuffix(' dB vs source RMS')
        self.ai_strength = QSpinBox()
        self.ai_strength.setRange(0, 100)
        self.ai_strength.setValue(100)
        self.ai_strength.setSuffix('% AI / original mix')
        self.ai_strength.setEnabled(False)
        self.extra = QCheckBox('Extra suppression + pause stability (may affect voice)')
        self.extra.setChecked(True)
        self.extra.setEnabled(False)
        self.engine_note = label('Select a filter or an AI model.', 'muted', wrap=True)
        self.go = button('Apply / compare', 'primary', self.start)
        layout.addWidget(card(label('Clean audio before scrambling', 'title'),
            label('The original Filter page demonstrates reversible scrambling filters. '
                  'This page separately reduces selected noise frequencies. Speech filtering '
                  'also removes some wanted sound. Auto Denoise uses a pretrained speech model '
                  'locally: no noise sample required, no audio upload. It reduces background '
                  'noise but does not select your voice over other speakers. AI Strong uses '
                  'DeepFilterNet3 at 48 kHz and can change voice quality.', 'muted', wrap=True),
            row(self.mode, self.notch, None), self.engine_note,
            row(self.ai_strength, self.extra, None),
            row(self.white, self.noise_snr, None), row(self.hum, self.hum_level, None), self.go))
        self.cards = []
        for title in ('Source / reference', 'Input (with optional simulated noise)', 'Filtered output'):
            wave, spec, play = Waveform(), Spectrogram(), self.bar()
            self.cards.append((wave, spec, play))
        self.stats = label('', 'stat', wrap=True)
        self.response_plot = Plot()
        self.response_card = card(label("Effective offline filter response (dB)", "title"),
            self.response_plot, label("Forward/backward filtering: zero phase, magnitude |H|². "
            "The frequency axis runs from 0 to the Nyquist frequency.", "muted", wrap=True))
        self.use = button('Use filtered audio → Encrypt', 'primary', self.use_result)
        self.result = column(
            equal_row(*[card(label(title, 'title'), wave, play)
                        for title, (wave, _, play) in zip(('Source', 'Input', 'Filtered'), self.cards)]),
            equal_row(*[card(label(title + ' spectrogram', 'title'), spec)
                        for title, (_, spec, _) in zip(('Source', 'Input', 'Filtered'), self.cards)]),
            self.response_card,
            self.stats, row(self.use, button('Save filtered WAV…', on_click=self.save), None))
        self.result.setMinimumHeight(1150)
        layout.addWidget(self.result)
        self.clear()
        self.mode.currentIndexChanged.connect(self.options_changed)
        self.ai_strength.valueChanged.connect(self.clear)
        self.extra.toggled.connect(self.clear)
        for check in (self.notch, self.white, self.hum):
            check.toggled.connect(self.clear)
        self.noise_snr.valueChanged.connect(self.clear)
        self.hum_level.valueChanged.connect(self.clear)
        self.mode.setCurrentIndex(4)

    def options_changed(self, *_):
        ai = self.mode.currentIndex() == 4
        self.ai_strength.setEnabled(ai)
        self.notch.setEnabled(not ai)
        self.extra.setEnabled(self.mode.currentIndex() == 4)
        if self.mode.currentIndex() == 4:
            self.engine_note.setText('AI Strong v2 · DeepFilterNet3 + stable pause-based noise suppression · 48 kHz. '
                'Use a speech recording; leave Add noise options off for real background noise.')
            self.go.setText('Clean voice — AI Strong')
        else:
            self.engine_note.setText('Manual frequency filter. This is not the AI speech enhancer.')
            self.go.setText('Apply / compare')
        self.clear()

    def clear(self, *_):
        self.revision += 1
        self.output = None
        self.result.hide()
        for _, _, play in self.cards:
            play.stop()

    def start(self):
        from scrambler import cleanup
        recording = self.recording()
        if recording is None or not self.go.isEnabled():
            return
        x, rate = recording
        mode, notch = self.mode.currentIndex(), self.notch.isChecked()
        white, hum = self.white.isChecked(), self.hum.isChecked()
        snr_db, hum_db = self.noise_snr.value(), self.hum_level.value()
        revision = self.revision
        strength = self.ai_strength.value() / 100
        postfilter = self.extra.isChecked()

        def work():
            import time
            started = time.perf_counter()
            noisy = cleanup.add_noise(x, rate, snr_db, hum_db, white, hum)
            if mode == 4:
                from scrambler import strong_denoise
                out = strong_denoise.enhance(noisy, rate, strength, postfilter=postfilter)
            else:
                out = cleanup.apply(noisy, rate, mode, notch)
            signals = (x, noisy, out)
            infos = [analysis.spectrogram(s, rate) for s in signals]
            top = max(info['top'] for info in infos)
            infos = [analysis.spectrogram(s, rate, top=top) for s in signals]
            return signals, infos, (None if mode == 4 else cleanup.response(rate, mode, notch)), (
                cleanup.metrics(x, noisy), cleanup.metrics(x, out)), time.perf_counter()-started

        def done(r):
            if revision != self.revision:
                return
            signals, infos, response, (before, after), elapsed = r
            self.output = (signals[-1], rate)
            for (wave, spec, play), signal, info in zip(self.cards, signals, infos):
                wave.set_data(signal)
                spec.set_data(info)
                play.set_audio(signal, rate)
            self.response_card.setVisible(mode != 4)
            if response is not None:
                f, db = response
                self.response_plot.set_lines([(f/(rate/2), db, ACCENT, None)])
            def value(v):
                return 'undefined (silent source)' if v is None else f'{v:.1f} dB'
            if white or hum:
                self.stats.setText('Synthetic experiment — error relative to source: '
                    f'Input SNR {value(before["snr"])}; output SNR {value(after["snr"])}. '
                    f'MSE {before["mse"]:.3g} → {after["mse"]:.3g}. '
                    'Higher output SNR means less total error; improvement is not guaranteed.')
            else:
                self.stats.setText('No synthetic noise: true denoising SNR is unknown. '
                    f'Change from source, MSE: {after["mse"]:.3g}. '
                    'Listen to the source and output to assess clarity.')
            if mode == 4:
                self.stats.setText(self.stats.text() + f' AI Strong v2 / DeepFilterNet3, {strength:.0%} mix; '
                    f'extra suppression {"ON" if postfilter else "OFF"}; processed in {elapsed:.2f} s. '
                    '48 kHz internal processing. No fixed H(z) response. '
                    'This reduces noise, not a selected speaker identity.')
            peak = max(float(np.max(np.abs(s))) for s in signals)
            if peak > 1:
                self.stats.setText(self.stats.text() + ' Playback normalizes clips exceeding full scale; '
                                   'metrics and saved float WAV use unscaled samples.')
            self.result.show()
        self.run(self.go, work, done)

    def use_result(self):
        if self.output is None:
            return
        x, rate = self.output
        self.window_.set_recording(x.copy(), rate, 'Filtered audio')
        self.window_.show_screen('Encrypt')

    def save(self):
        if self.output is not None:
            self.window_.save_file('filtered.wav', audio_io.write_wav(*self.output))
