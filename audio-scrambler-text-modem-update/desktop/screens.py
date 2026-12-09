"""The audio screens. Each gets the window, which holds the current recording."""
import numpy as np
from PySide6.QtWidgets import QVBoxLayout, QWidget

from scrambler import analysis, audio_io, keys, pipeline, zfilter

from .charts import Plot, PoleZero, Spectrogram, Waveform
from .style import ACCENT
from .widgets import (PlayBar, button, card, column, equal_row, label, password_field, row)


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
        self.window_.encrypted_ready(self.data, recording)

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
            label('Reduces selected noise frequencies. Speech filtering '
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
