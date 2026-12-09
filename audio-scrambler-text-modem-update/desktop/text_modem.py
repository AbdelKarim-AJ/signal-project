"""Text modem page: exact-waveform local demo and real microphone receiver."""
import time

import numpy as np
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QCheckBox, QLineEdit, QSpinBox, QTextEdit, QVBoxLayout, QWidget, QTabWidget

from scrambler import audio_io, text_modem as modem
from .audio import Recorder
from .charts import Waveform, Spectrogram
from .widgets import PlayBar, Runner, button, card, label, password_field, row


class TextModem(QWidget):
    uses_recording=False

    def __init__(self,window):
        super().__init__()
        self.window_=window
        self.data=None
        self.tx_revision=0
        self.rx_epoch=0
        self.listening=False
        self.busy=False
        self.last_recording=None
        self.recorder=Recorder()
        self.receiver_runner=Runner(window.fail)
        self.timer=QTimer(self,interval=200)
        self.timer.timeout.connect(self.tick)
        layout=QVBoxLayout(self)
        layout.setContentsMargins(0,0,0,0);layout.setSpacing(16)
        title=label('Text Modem','pageTitle')
        self.badge=label('READY','statusBadge')
        layout.addWidget(row(title,None,self.badge))
        layout.addWidget(label('Write a message. Turn it into sound. Recover it with the same password.',
                               'muted',wrap=True))
        self.tabs=QTabWidget()
        sender=QWidget();send_layout=QVBoxLayout(sender)
        receiver=QWidget();receive_layout=QVBoxLayout(receiver)
        details=QWidget();details_layout=QVBoxLayout(details)
        for panel in (send_layout,receive_layout,details_layout):
            panel.setContentsMargins(0,18,0,0);panel.setSpacing(16)
        self.tabs.addTab(sender,'1  Write and send')
        self.tabs.addTab(receiver,'2  Receive')
        self.tabs.addTab(details,'Signal details')
        self.tabs.setTabEnabled(2,False)
        layout.addWidget(self.tabs)
        self.message=QTextEdit()
        self.message.setPlaceholderText('Your message…  Arabic or English')
        self.message.setFixedHeight(125)
        self.counter=label('0 / 128 UTF-8 bytes','muted')
        self.tx_password=password_field(self.build_signal)
        self.tx_password.setPlaceholderText('Choose a password')
        self.build=button('Encrypt and build signal','primary',self.build_signal)
        send_layout.addWidget(card(label('Your message','title'),self.message,self.counter,
            label('Password','muted'),row(self.tx_password,self.build)))
        self.summary=label('Build a signal to choose how to send it.','stat',wrap=True)
        self.send=button('Play / send sound',on_click=self.send_signal)
        self.test=button('Test on this laptop','primary',self.test_local)
        self.test.setToolTip('Decodes the actual waveform without microphone. Uses the sender password if the receiver field is empty.')
        self.signal_card=card(self.summary,
            row(self.test,self.send,button('Stop sound',on_click=lambda:self.play.stop())),
            row(button('Save signal WAV…',on_click=self.save_signal),
                button('View signal',on_click=lambda:self.tabs.setCurrentIndex(2)),None),
            label('This laptop: Test recovers the text without a microphone. Two laptops: start Listen '
                  'on the receiver before Play / send sound on the sender.','muted',wrap=True))
        self.signal_card.hide();send_layout.addWidget(self.signal_card)
        send_layout.addStretch()
        self.rx_password=password_field(self.decode_last)
        self.rx_password.setPlaceholderText('Enter the same password')
        self.listen=button('Listen with microphone','primary',self.start_listening)
        self.stop=button('Stop and decode',on_click=self.stop_and_decode);self.stop.setEnabled(False)
        self.open=button('Open signal WAV…',on_click=self.open_received)
        self.rx_status=label('Ready to receive. Local-test results appear here automatically.','muted',wrap=True)
        self.received=QTextEdit();self.received.setReadOnly(True);self.received.setFixedHeight(170)
        self.received.setPlaceholderText('Your recovered message will appear here…')
        receive_layout.addWidget(card(label('Receive a message','title'),
            row(self.rx_password,button('Use sender password',on_click=lambda:self.rx_password.setText(self.tx_password.text()))),
            row(self.listen,self.stop,self.open),self.rx_status,self.received,
            label('For a second laptop, keep the devices nearby and use moderate speaker volume. '
                  'Listening stops automatically after a valid packet or after 60 seconds.','muted',wrap=True)))
        receive_layout.addStretch()
        self.wave=Waveform();self.spec=Spectrogram()
        self.play=PlayBar(window.player,window.fail)
        self.binary=QLineEdit();self.binary.setReadOnly(True)
        self.binary.setPlaceholderText('Encrypted packet bits')
        self.noise=QCheckBox('Add noise to the local test')
        self.snr=QSpinBox();self.snr.setRange(0,40);self.snr.setValue(15);self.snr.setSuffix(' dB SNR')
        self.tx_status=label('0 = 1200 Hz · 1 = 2200 Hz · 100 coded bits/s','muted',wrap=True)
        details_layout.addWidget(card(label('The audible signal','title'),self.wave,self.play,self.spec,
            self.tx_status,label('Encrypted packet bits (preview)','muted'),self.binary))
        details_layout.addWidget(card(label('Channel experiment','title'),row(self.noise,self.snr,None),
            label('Noise affects Test on this laptop only. Speech-cleanup filters are bypassed. '
                  'For microphone reception, OS echo cancellation/noise suppression can remove the tones.',
                  'muted',wrap=True)))
        details_layout.addStretch();layout.addStretch()
        self.message.textChanged.connect(self.invalidate_tx)
        self.tx_password.textChanged.connect(self.invalidate_tx)
        self.build.setEnabled(False)
        self.rx_password.textChanged.connect(self.invalidate_rx)

    def clear(self):
        # The text modem is independent of the main voice recording.
        pass

    def invalidate_tx(self):
        self.tx_revision+=1
        self.data=None
        self.signal_card.hide()
        self.tabs.setTabEnabled(2,False)
        if self.tabs.currentIndex()==2:self.tabs.setCurrentIndex(0)
        self.badge.setText('READY')
        self.play.stop()
        size=len(self.message.toPlainText().encode('utf-8'))
        self.counter.setText(f'{size} / {modem.MAX_BYTES} UTF-8 bytes (Arabic letters use multiple bytes)')
        self.build.setEnabled(1<=size<=modem.MAX_BYTES)

    def build_signal(self):
        if not self.build.isEnabled():return
        text,password=self.message.toPlainText(),self.tx_password.text()
        if not password:return self.window_.fail('Enter the sender password.')
        revision=self.tx_revision
        def done(result):
            if revision!=self.tx_revision:return
            samples,info=result
            self.data=samples
            self.play.set_audio(samples,modem.RATE)
            self.wave.set_data(samples)
            from scrambler.analysis import spectrogram
            self.spec.set_data(spectrogram(samples,modem.RATE))
            self.binary.setText(info['binary'][:256]+'…')
            self.tx_status.setText(f'AES-256-GCM · {info["bytes"]} UTF-8 bytes · '
                f'{info["packet_bytes"]} packet bytes · {info["coded_bits"]} coded bits · '
                f'{info["duration"]:.1f} s of sound. SECDED correction + interleaving + CRC.')
            self.summary.setText(f'Signal ready · {info["duration"]:.1f} seconds · {info["bytes"]} message bytes')
            self.tabs.setTabEnabled(2,True)
            self.badge.setText('SIGNAL READY')
            self.signal_card.show()
        self.window_.runner.run(self.build,lambda:modem.build_signal(text,password),done)

    def send_signal(self):
        if self.data is None:return
        self.play.at=0
        self.play._start()
        self.play._show()

    def save_signal(self):
        if self.data is not None:
            self.window_.save_file('text-signal.wav',audio_io.write_wav(self.data,modem.RATE))

    def invalidate_rx(self):
        if self.listening:
            self._stop_capture()
            self.rx_status.setText("Listening stopped because the receiver password changed.")
        self.rx_epoch+=1
        self.received.clear()

    def show_received(self,result,source):
        text,stats=result
        self.received.setPlainText(text)
        self.tabs.setCurrentIndex(1)
        self.badge.setText("RECEIVED")
        self.rx_status.setText(f'{source}: authenticated message received. '
            f'{stats["packet_bytes"]} packet bytes; {stats["corrected_bits"]} corrected bit errors; '
            f'sync score {stats["sync_quality"]:.0%}.')

    def run_decode(self,trigger,samples,rate,password,source,epoch):
        def work():
            try:return modem.receive_signal(samples,rate,password),None
            except audio_io.AudioError as e:return None,str(e)
        def done(value):
            if epoch!=self.rx_epoch:return
            result,error=value
            if error:
                self.rx_status.setText('No message decoded: '+error)
                self.window_.fail(error)
            else:self.show_received(result,source)
        self.window_.runner.run(trigger,work,done)

    def test_local(self):
        if self.data is None:return
        if self.listening:self._stop_capture()
        password=self.rx_password.text() or self.tx_password.text()
        if not password:return self.window_.fail('Enter the receiver password, or use Copy sender password.')
        if not self.rx_password.text():self.rx_password.setText(password)
        self.rx_epoch+=1
        epoch=self.rx_epoch
        self.received.clear()
        samples=self.data.copy()
        if self.noise.isChecked():
            noise=np.random.default_rng(0).normal(size=len(samples))
            noise*=np.sqrt(np.mean(samples*samples)/np.mean(noise*noise))*10**(-self.snr.value()/20)
            samples+=noise
        # A non-symbol-aligned delay also exercises synchronization.
        samples=np.pad(samples,(int(.437*modem.RATE),0))
        self.rx_status.setText('Decoding local waveform (no microphone)…')
        self.run_decode(self.test,samples,modem.RATE,password,'Local waveform test (no microphone)',epoch)

    def open_received(self):
        path=self.window_.ask_open('Signal WAV (*.wav);;All files (*)')
        if path:self.load_received(path)

    def load_received(self,path):
        if self.listening:self._stop_capture()
        data=self.window_.read_file(path)
        if data is None:return
        try:
            self.last_recording=audio_io.read_audio(data)
        except audio_io.AudioError as e:
            return self.window_.fail(str(e))
        self.decode_last()

    def decode_last(self):
        if self.last_recording is None:
            return self.window_.fail('Record or open a received signal first.')
        password=self.rx_password.text()
        if not password:return self.window_.fail('Enter the receiver password.')
        samples,rate=self.last_recording
        self.rx_epoch+=1
        epoch=self.rx_epoch
        self.received.clear()
        self.rx_status.setText('Decoding recorded tones…')
        self.run_decode(self.open,samples,rate,password,'Recorded signal',epoch)

    def start_listening(self):
        if self.listening or not self.rx_password.text():
            if not self.rx_password.text():self.window_.fail('Enter the receiver password first.')
            return
        try:modem._aes()
        except audio_io.AudioError as e:return self.window_.fail(str(e))
        if self.window_.recorder.active:
            return self.window_.fail('Stop the voice recording before starting the modem receiver.')
        self.play.stop()
        self.window_.player.stop()
        try:self.recorder.start()
        except Exception as e:return self.window_.fail(f'Microphone unavailable: {e}')
        self.rx_epoch+=1
        self.busy=False
        self.listening=True
        self.listen.setEnabled(False);self.stop.setEnabled(True);self.rx_password.setEnabled(False)
        self.received.clear();self.next_poll=time.monotonic()+1
        self.tabs.setCurrentIndex(1)
        self.badge.setText('LISTENING')
        self.rx_status.setText('Listening… now play the signal from its beginning. Reception is automatic.')
        self.timer.start()

    def _stop_capture(self):
        self.timer.stop();self.rx_epoch+=1;self.listening=False
        self.listen.setEnabled(True);self.stop.setEnabled(False);self.rx_password.setEnabled(True)
        if self.recorder.active:
            self.last_recording=self.recorder.stop()
        self.busy=False

    def stop_and_decode(self):
        self._stop_capture()
        self.decode_last()

    def tick(self):
        if not self.listening:return
        if self.recorder.seconds>=60:
            self.stop_and_decode();return
        if self.busy or time.monotonic()<self.next_poll:return
        self.next_poll=time.monotonic()+1.2
        samples,rate=self.recorder.snapshot()
        if len(samples)<rate:return
        self.busy=True
        epoch=self.rx_epoch;password=self.rx_password.text()
        def work():
            try:return 'ok',modem.receive_signal(samples,rate,password)
            except modem.AuthenticationError as e:return 'auth',str(e)
            except audio_io.AudioError as e:return 'pending',str(e)
        def done(result,error):
            if epoch!=self.rx_epoch:return
            self.busy=False
            if error:
                self.rx_status.setText(error);return
            kind,value=result
            if kind=='ok':
                self._stop_capture();self.show_received(value,'Microphone')
            elif kind=='auth':
                self._stop_capture();self.rx_status.setText(value)
            else:
                self.rx_status.setText(f'Listening ({self.recorder.seconds:.0f}/60 s)… {value}')
        self.receiver_runner.run_quietly(work,done)

    def hideEvent(self,event):
        if self.listening:
            self._stop_capture();self.rx_status.setText('Listening stopped when leaving this page.')
        super().hideEvent(event)

    def shutdown(self):
        if self.listening:self._stop_capture()
        self.receiver_runner.pool.waitForDone()
