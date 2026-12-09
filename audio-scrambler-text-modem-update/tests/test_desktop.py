"""Drives the real window, off screen and without sound hardware."""
import os
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
import pytest
from PySide6.QtCore import QEventLoop, Qt, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from desktop import audio
from desktop import window as window_module
from scrambler import audio_io


class FakeStream:
    """Stands in for both sounddevice streams; tests call its callback."""
    last = None

    def __init__(self, callback, finished_callback=None, **_):
        self.callback, self.finished = callback, finished_callback
        FakeStream.last = self

    def start(self):
        pass

    stop = abort = close = start


@pytest.fixture
def win(monkeypatch):
    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(audio.sd, "OutputStream", FakeStream)
    monkeypatch.setattr(audio.sd, "InputStream", FakeStream)
    w = window_module.Window()
    w.show()
    app.processEvents()
    yield w
    w.close()


def wait(condition):
    # A real event loop: QTest.qWait keeps Python's lock and starves the worker thread.
    loop, deadline = QEventLoop(), time.monotonic() + 30
    timer = QTimer(interval=10)
    timer.timeout.connect(lambda: loop.quit() if condition() or time.monotonic() > deadline else None)
    timer.start()
    loop.exec()
    timer.stop()
    assert condition(), "timed out"


def click(b):
    QTest.qWait(1)
    QTest.mouseClick(b, Qt.MouseButton.LeftButton)


def encrypt(win, password="pw"):
    win.show_screen("Encrypt")
    s = win.screens["Encrypt"]
    s.field.setText(password)
    click(s.go)
    wait(lambda: s.result.isVisible() and s.go.isEnabled())
    return s


def decrypt(win, password):
    win.show_screen("Decrypt")
    s = win.screens["Decrypt"]
    s.result.hide()
    s.field.setText(password)
    click(s.go)
    wait(lambda: s.result.isVisible() and s.go.isEnabled())
    return s


def test_encrypt_and_decrypt(win, tmp_path, monkeypatch):
    win.use_demo()
    s = encrypt(win)
    path = tmp_path / "e.wav"
    monkeypatch.setattr(window_module.QFileDialog, "getSaveFileName", lambda *a: (str(path), ""))
    s.save()
    assert "recovered" in decrypt(win, "pw").snr.text()
    assert "noise" in decrypt(win, "pW").snr.text()
    win.screens["Decrypt"].open_path(path)          # from disk: no original to compare
    d = decrypt(win, "pw")
    assert d.snr.text() == ""
    x, _ = audio_io.read_audio(d.data)
    assert np.allclose(x, win.recording[0], atol=1e-4)


def test_messages(win, tmp_path):
    s = win.screens["Encrypt"]
    s.field.setText("x")
    click(s.go)
    assert win.toast.isVisible() and "audio file first" in win.toast.text()
    win.use_demo()
    s.field.clear()
    click(s.go)
    assert win.toast.text() == "Enter a password."
    bad = tmp_path / "bad.wav"
    bad.write_bytes(b"junk")
    win.load_audio(bad)
    assert "readable audio" in win.toast.text()
    win.load_audio(tmp_path / "missing.wav")
    assert "can't be opened" in win.toast.text()
    d = win.screens["Decrypt"]
    win.show_screen("Decrypt")
    d.open_path(bad)
    d.field.setText("x")
    click(d.go)
    wait(d.go.isEnabled)
    assert "wasn't encrypted" in win.toast.text()


def test_stale_results_are_dropped(win):
    win.use_demo()
    s = win.screens["Encrypt"]
    s.field.setText("pw")
    click(s.go)
    win.use_demo()                                  # replaced before it finishes
    wait(s.go.isEnabled)
    assert s.result.isHidden()


def test_steps(win):
    win.use_demo()
    win.show_screen("Steps")
    s = win.screens["Steps"]
    s.field.setText("pw")
    click(s.go)
    wait(s.result.isVisible)
    for i in range(6):
        click(s.group.button(i))
        assert s.stage.value() == i and s.title.text().endswith(s.NAMES[i])
        assert s.stages[i]["name"] == s.NAMES[i]
    s.frame.setValue(20)
    assert s.frame_text.text() == "Frame 20"
    win.use_demo()
    assert s.result.isHidden()


def drag(pz, start, end):
    a, b = (pz.to_screen(z).toPoint() for z in (start, end))
    QTest.mousePress(pz, Qt.MouseButton.LeftButton, pos=a)
    QTest.mouseMove(pz, b)
    QTest.mouseRelease(pz, Qt.MouseButton.LeftButton, pos=b)


def test_filter_editor(win):
    win.use_demo()
    win.show_screen("Filter")
    QTest.qWait(50)
    s = win.screens["Filter"]
    click(s.go)
    wait(s.result.isVisible)
    assert "Recovered" in s.note.text()
    drag(s.pz, s.pz.zeros[0], 0.8 + 0.85j)
    assert s.inv_badge.objectName() == "bad" and s.h_badge.objectName() == "ok"
    assert s.result.isHidden()
    click(s.go)
    wait(s.result.isVisible)
    assert "1/H(z) blew up" in s.note.text()
    s.reset()
    assert s.inv_badge.objectName() == "ok"
    drag(s.pz, s.pz.poles[0].conjugate(), 0.8 - 0.85j)      # by its conjugate
    assert s.h_badge.objectName() == "bad" and s.pz.poles[0].imag > 0
    drag(s.pz, s.pz.zeros[0], 1.2 + 1.2j)
    assert 1.2 < abs(s.pz.zeros[0]) <= 1.2501
    s.reset()
    QTest.keyClick(s.pz, Qt.Key.Key_Space)
    before = s.pz.zeros[0]
    QTest.keyClick(s.pz, Qt.Key.Key_Up)
    assert s.pz.zeros[0].imag > before.imag
    s.pz.set_roots([1j], [1j])                              # exactly on the circle
    assert np.all(np.isfinite(s.response.lines[0][1]))


def test_reset_does_not_keep_edits(win):
    s = win.screens["Filter"]
    first = list(s.pz.zeros)
    s.pz.selected = (s.pz.zeros, 0)
    s.pz._move(0.1 + 0.1j)
    s.reset()
    assert s.pz.zeros == first


def test_hidden(win):
    win.use_demo()
    win.show_screen("Hidden")
    s = win.screens["Hidden"]
    click(s.go)
    wait(s.result.isVisible)
    assert [c.isVisible() for c, _, _ in s.cards] == [True, False, False, False]
    click(s.test)
    wait(lambda: s.cards[3][0].isVisible())
    s.text.setText("")
    click(s.go)
    wait(s.go.isEnabled)
    assert win.toast.text() == "Enter a message to hide."


def settled(s):
    wait(lambda: not s.previewing)


def brightness(s):
    return s.preview.info["levels"].mean()


def test_hidden_live_preview(win):
    win.show_screen("Hidden")
    s = win.screens["Hidden"]
    assert s.preview.image is None and "Record or open" in s.preview_note.text()
    win.use_demo()
    settled(s)
    seen = []
    for level in (-50, -40, -30, -20, -10):
        s.level.setValue(level)
        settled(s)
        seen.append(brightness(s))
    assert all(a < b - 1 for a, b in zip(seen, seen[1:]))   # visibly brighter each time
    before = s.preview.info["levels"].copy()
    QTest.keyClicks(s.text, "X")
    settled(s)
    assert s.text.text() == "HELLOX" and not np.array_equal(before, s.preview.info["levels"])
    s.text.setText("")
    settled(s)
    assert s.preview.image is None and s.preview_note.text() == "Enter a message to hide."
    assert win.toast.isHidden()                             # no pop-ups while typing
    s.text.setText("OK")
    settled(s)
    assert s.preview.image is not None


def test_hidden_preview_ends_on_the_latest_change(win):
    win.use_demo()
    win.show_screen("Hidden")
    s = win.screens["Hidden"]
    for level in range(-50, -9):                            # a fast drag
        s.level.setValue(level)
    s.text.setText("HI")
    settled(s)
    expected = s.draw(win.recording, "HI", -10)
    assert np.array_equal(s.preview.info["levels"], expected["levels"])


def test_hidden_preview_matches_result_and_edits_clear_it(win):
    win.use_demo()
    win.show_screen("Hidden")
    s = win.screens["Hidden"]
    s.level.setValue(-40)
    settled(s)
    click(s.go)
    wait(s.result.isVisible)
    assert np.array_equal(s.cards[0][1].info["levels"], s.preview.info["levels"])
    s.level.setValue(-20)
    assert s.result.isHidden()
    click(s.go)
    s.text.setText("HI")                                    # edited before it finishes
    wait(s.go.isEnabled)
    assert s.result.isHidden()
    settled(s)


def test_hidden_preview_follows_the_recording(win):
    win.show_screen("Hidden")
    s = win.screens["Hidden"]
    win.use_demo()
    settled(s)
    win.set_recording(np.zeros(44100), 44100, "short")
    settled(s)
    assert s.preview.image is None and "2 seconds" in s.preview_note.text()
    win.show_screen("Encrypt")
    win.use_demo()                                          # replaced while hidden
    win.show_screen("Hidden")
    settled(s)
    assert s.preview.image is not None


def test_benchmark(win):
    win.show_screen("Analysis")
    s = win.screens["Analysis"]
    click(s.go)
    wait(s.table.isVisible)
    assert s.table.rowCount() == 8 and win.source.isHidden()


def feed(seconds):
    FakeStream.last.callback(np.full((44100 * seconds, 1), 0.1, np.float32),
                             44100 * seconds, None, None)


def test_recording(win):
    click(win.record_button)
    feed(1)
    win._recording_tick()
    assert "Stop 0:01" in win.record_button.text()
    click(win.record_button)
    assert len(win.recording[0]) == 44100
    click(win.record_button)
    feed(61)
    win._recording_tick()                                   # stops itself at the limit
    assert not win.recorder.active and len(win.recording[0]) == 60 * 44100
    click(win.record_button)
    click(win.record_button)
    assert win.toast.text() == "Nothing was recorded."


def test_playback(win):
    win.use_demo()
    bar = win.source_play
    click(bar.button)
    out = np.zeros((1000, 1), np.float32)
    FakeStream.last.callback(out, 1000, None, None)
    assert np.allclose(out[:, 0], win.recording[0][:1000], atol=1e-6)
    click(bar.button)
    assert bar.at == 1000 and win.player.owner is None
    click(bar.button)                                       # resumes
    FakeStream.last.callback(out, 1000, None, None)
    assert win.player.position == 2000
    with pytest.raises(audio.sd.CallbackStop):
        while True:
            FakeStream.last.callback(out, 1000, None, None)
    FakeStream.last.finished()
    bar._tick()
    assert bar.at == 0 and win.player.owner is None
    click(bar.button)
    win.show_screen("Decrypt")
    assert win.player.owner is None and bar.button.text() == "▶"


def test_no_sound_hardware(win, monkeypatch):
    def broken(**_):
        raise OSError("no device")
    monkeypatch.setattr(audio.sd, "OutputStream", broken)
    monkeypatch.setattr(audio.sd, "InputStream", broken)
    win.use_demo()
    click(win.source_play.button)
    assert "speakers" in win.toast.text()
    click(win.record_button)
    assert "microphone" in win.toast.text() and not win.recorder.active



def test_cleanup_workflow_and_invalidation(win):
    win.use_demo()
    win.show_screen("Cleanup")
    s = win.screens["Cleanup"]
    s.mode.setCurrentIndex(0)
    s.hum.setChecked(True)
    s.notch.setChecked(True)
    click(s.go)
    wait(s.result.isVisible)
    assert "Synthetic experiment" in s.stats.text()
    assert s.output is not None
    s.hum_level.setValue(-20)
    assert s.result.isHidden() and s.output is None
    click(s.go)
    wait(s.result.isVisible)
    expected = s.output[0].copy()
    click(s.use)
    assert win.current == "Encrypt"
    assert np.array_equal(win.recording[0], expected)
    assert "recovered" in decrypt_after_cleanup(win).snr.text()


def decrypt_after_cleanup(win):
    encrypt(win)
    return decrypt(win, "pw")


def test_cleanup_rejects_stale_results(win):
    win.use_demo()
    win.show_screen("Cleanup")
    s=win.screens["Cleanup"]
    click(s.go)
    s.mode.setCurrentIndex(0)
    wait(s.go.isEnabled)
    assert s.output is None and s.result.isHidden()
    click(s.go)
    win.use_demo()
    wait(s.go.isEnabled)
    assert s.output is None




def test_strong_default_and_processing(win,monkeypatch):
    from scrambler import strong_denoise
    calls=[]
    def process(x,rate,strength,postfilter):
        calls.append((rate,strength,postfilter))
        return x*.5
    monkeypatch.setattr(strong_denoise,'enhance',process)
    win.use_demo();win.show_screen('Cleanup')
    s=win.screens['Cleanup']
    assert s.mode.currentIndex()==4 and s.extra.isEnabled()
    assert 'DeepFilterNet3' in s.engine_note.text()
    click(s.go);wait(s.result.isVisible)
    assert calls==[(44100,1.,True)]
    assert 'AI Strong v2 / DeepFilterNet3' in s.stats.text()
    assert s.response_card.isHidden()
    s.extra.setChecked(False)
    assert s.output is None
    click(s.go);wait(s.result.isVisible)
    assert calls[-1][2] is False
    click(s.use)
    assert win.current=='Encrypt'
    assert 'recovered' in decrypt_after_cleanup(win).snr.text()


def test_m4a_loading_is_async_and_ignores_stale_result(win,tmp_path,monkeypatch):
    path=tmp_path/'voice.m4a';path.write_bytes(b'\x00\x00\x00\x18ftypM4A '+b'\x00'*12)
    fake=np.ones(16000)*.1
    original=audio_io.read_audio
    monkeypatch.setattr(audio_io,'read_audio',lambda data:(fake.copy(),16000))
    win.load_audio(path)
    wait(lambda:win.recording is not None and win.open_button.isEnabled())
    assert win.source_name.text()=='voice.m4a'
    assert np.array_equal(win.recording[0],fake)
    win.load_audio(path)
    win.use_demo()
    wait(win.open_button.isEnabled)
    assert win.source_name.text()=='Demo sound'


def test_text_modem_local_message_and_wrong_key(win):
    win.show_screen('TextModem')
    s=win.screens['TextModem']
    assert win.source.isHidden()
    s.message.setPlainText('مرحبا Abdel Karim')
    s.tx_password.setText('secret')
    click(s.build);wait(lambda:s.data is not None and s.build.isEnabled())
    assert 'AES-256-GCM' in s.tx_status.text()
    s.noise.setChecked(True);s.snr.setValue(10)
    click(s.test);wait(lambda:bool(s.received.toPlainText()))
    assert s.received.toPlainText()=='مرحبا Abdel Karim'
    assert 'no microphone' in s.rx_status.text()
    s.rx_password.setText('wrong')
    s.tabs.setCurrentIndex(0)
    click(s.test);wait(s.test.isEnabled)
    assert s.received.toPlainText()==''
    assert 'Password incorrect' in win.toast.text()
    s.message.setPlainText('Changed')
    assert s.data is None and s.signal_card.isHidden()


def test_text_modem_microphone_auto_receive(win):
    from scrambler import text_modem as modem
    win.show_screen('TextModem');s=win.screens['TextModem']
    s.rx_password.setText('pw')
    click(s.listen)
    assert s.listening and not s.rx_password.isEnabled()
    samples,_=modem.build_signal('Microphone path مرحبا','pw')
    from scipy.signal import resample_poly
    samples=resample_poly(samples,441,160).astype(np.float32)
    samples=np.pad(samples,(16013,0))
    # Feed the same InputStream callback that a real microphone invokes.
    stream=FakeStream.last
    stream.callback(samples[:,None],len(samples),None,None)
    s.next_poll=0;s.tick()
    wait(lambda:not s.listening)
    assert s.received.toPlainText()=='Microphone path مرحبا'
    assert 'Microphone:' in s.rx_status.text()
    assert s.rx_password.isEnabled()


def test_text_modem_listening_stops_on_navigation(win):
    win.show_screen('TextModem');s=win.screens['TextModem']
    s.rx_password.setText('pw');click(s.listen)
    assert s.listening
    win.show_screen('Encrypt')
    assert not s.listening and not s.recorder.active


def test_modem_password_change_stops_capture_and_stale_text(win):
    win.show_screen('TextModem');s=win.screens['TextModem']
    s.rx_password.setText('pw');click(s.listen)
    s.rx_password.setText('changed')
    assert not s.listening and not s.recorder.active
    assert 'password changed' in s.rx_status.text()
    s.received.setPlainText('old')
    s.rx_password.setText('again')
    assert s.received.toPlainText()==''


def test_images_encrypt_save_and_receive_independently(win,tmp_path,monkeypatch):
    from PIL import Image
    from desktop import images as image_ui
    path=tmp_path/'photo.jpg';Image.new('RGB',(120,80),'#268bd2').save(path)
    original=path.read_bytes()
    win.show_screen('Images');s=win.screens['Images']
    s.load_image(path);wait(lambda:s.original is not None)
    s.tx_password.setText('pw');click(s.encrypt_button)
    wait(lambda:s.encrypted is not None)
    cipher=s.encrypted
    encrypted_path=tmp_path/'encrypted.png'
    monkeypatch.setattr(image_ui.QFileDialog,'getSaveFileName',lambda *a:(str(encrypted_path),''))
    click(s.save_encrypted_button)
    assert encrypted_path.read_bytes()==cipher
    # The receiver loads only the saved cipher PNG, without sender plaintext.
    s.original=None;s.encrypted=None
    s.rx_password.setText('pw');s.load_encrypted(encrypted_path)
    click(s.decrypt_button);wait(lambda:s.restored is not None)
    assert s.restored==original and s.restored_extension=='jpg'
    restored_path=tmp_path/'restored.jpg'
    monkeypatch.setattr(image_ui.QFileDialog,'getSaveFileName',lambda *a:(str(restored_path),''))
    click(s.save_restored_button)
    assert restored_path.read_bytes()==original
    s.rx_password.setText('wrong');click(s.decrypt_button);wait(s.decrypt_button.isEnabled)
    assert s.restored is None and not s.save_restored_button.isEnabled()
    assert 'Password incorrect' in s.rx_status.text()


def test_text_modem_tabs_show_result_and_keep_graphs_separate(win):
    win.show_screen('TextModem');s=win.screens['TextModem']
    assert s.tabs.count()==3 and not s.tabs.isTabEnabled(2)
    s.message.setPlainText('مرحبا');s.tx_password.setText('pw');click(s.build)
    wait(lambda:s.data is not None)
    assert s.tabs.isTabEnabled(2)
    click(s.test);wait(lambda:bool(s.received.toPlainText()))
    assert s.tabs.currentIndex()==1


def test_only_strong_ai_remains(win):
    s=win.screens['Cleanup']
    assert s.mode.count()==5 and s.mode.currentIndex()==4
    assert all('DTLN' not in s.mode.itemText(i) for i in range(s.mode.count()))
