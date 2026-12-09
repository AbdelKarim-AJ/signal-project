import shutil,subprocess,sys
from pathlib import Path
import numpy as np
import pytest
from scrambler import audio_io,m4a_io


@pytest.fixture
def m4a_file(tmp_path):
    ff=shutil.which('ffmpeg')
    if not ff: pytest.skip('FFmpeg not installed for codec integration test')
    rate=22050;t=np.arange(rate)/rate
    x=.2*np.sin(2*np.pi*500*t)
    source=tmp_path/'source.wav';source.write_bytes(audio_io.write_wav(x,rate))
    target=tmp_path/'voice.m4a'
    subprocess.run([ff,'-v','error','-i',str(source),'-c:a','aac',str(target)],check=True)
    return target


def test_real_m4a_decode(m4a_file):
    x,rate=audio_io.read_audio(m4a_file.read_bytes())
    assert rate==48000 and x.ndim==1 and np.all(np.isfinite(x))
    assert 48000<=len(x)<52000
    # Decoder preserves the 500 Hz tone instead of changing playback speed.
    peak=np.argmax(abs(np.fft.rfft(x))) * rate/len(x)
    assert abs(peak-500)<3
    assert np.sqrt(np.mean(x*x))>.05


def test_alac_and_raw_aac(m4a_file,tmp_path):
    ff=shutil.which('ffmpeg')
    for codec,suffix in [('alac','.m4a'),('aac','.aac')]:
        target=tmp_path/('voice2'+suffix)
        subprocess.run([ff,'-v','error','-i',str(m4a_file),'-c:a',codec,str(target)],check=True)
        assert m4a_io.is_m4a(target.read_bytes())
        x,rate=audio_io.read_audio(target.read_bytes())
        assert rate==48000 and len(x)>48000//2


def test_missing_decoder_actionable_error(monkeypatch):
    monkeypatch.setattr(m4a_io.shutil,'which',lambda _:None)
    monkeypatch.setitem(sys.modules,'imageio_ffmpeg',None)
    with pytest.raises(audio_io.AudioError,match='requirements-m4a'):
        m4a_io.decoder_path()


def test_corrupt_m4a(m4a_file):
    with pytest.raises(audio_io.AudioError,match='readable audio'):
        audio_io.read_audio(m4a_file.read_bytes()[:32])


def test_long_m4a_is_rejected(tmp_path):
    ff=shutil.which('ffmpeg')
    if not ff:pytest.skip('FFmpeg not installed')
    path=tmp_path/'long.m4a'
    subprocess.run([ff,'-v','error','-f','lavfi','-i','sine=frequency=500:sample_rate=8000:duration=61','-c:a','aac',str(path)],check=True)
    with pytest.raises(audio_io.AudioError,match='60 seconds'):
        audio_io.read_audio(path.read_bytes())


def test_native_formats_do_not_require_extra_decoder(monkeypatch):
    monkeypatch.setattr(m4a_io,'decoder_path',lambda:pytest.fail('WAV requested extra codec'))
    x=np.zeros(8000)
    out,rate=audio_io.read_audio(audio_io.write_wav(x,8000))
    assert rate==8000 and np.array_equal(out,x)
