import numpy as np
import pytest
from scrambler import cleanup, pipeline, audio_io


def tone(f, rate=16000, seconds=3):
    return .2*np.sin(2*np.pi*f*np.arange(rate*seconds)/rate)


def test_notch_preserves_speech_and_rejects_hum():
    speech, hum = tone(900), tone(50)
    result = cleanup.apply(speech+hum, 16000, mode=0, notch=True)
    core = slice(4000, -4000)
    assert np.mean((result[core]-speech[core])**2) < np.mean(hum[core]**2)/100


def test_band_rejects_out_of_band_and_retains_voice():
    speech, noise = tone(900), tone(6000)
    out = cleanup.apply(speech+noise, 16000)
    assert cleanup.metrics(speech[4000:-4000],out[4000:-4000])['snr'] > 40


def test_bypass_short_inputs_and_supported_rates():
    for rate in (8000, 44100, 96000):
        for n in (2, 17, 1000):
            x=np.linspace(-.2,.2,n)
            assert np.array_equal(cleanup.apply(x,rate,mode=0),x)
            assert np.all(np.isfinite(cleanup.apply(x,rate,notch=True)))


def test_noise_levels_reproducible_and_silence_handled():
    x=tone(900)
    noisy=cleanup.add_noise(x,16000,snr_db=12,white=True)
    assert np.array_equal(noisy,cleanup.add_noise(x,16000,snr_db=12,white=True))
    assert cleanup.metrics(x,noisy)['snr']==pytest.approx(12)
    assert cleanup.metrics(np.zeros(10),np.zeros(10))['snr'] is None
    with pytest.raises(audio_io.AudioError):
        cleanup.add_noise(np.zeros(100),16000,hum=True)


def test_effective_response_and_roundtrip():
    x=cleanup.apply(tone(900),16000)
    f,db=cleanup.response(16000,mode=0)
    assert np.all(db==0)
    f,db=cleanup.response(16000,mode=0,notch=True)
    assert db[np.argmin(abs(f-50))] < -20
    y,meta=pipeline.encrypt(x,16000,'pw')
    data=audio_io.write_wav(y,16000,meta)
    y,rate,meta=audio_io.read_encrypted(data)
    out=pipeline.decrypt(y,meta,'pw')
    assert cleanup.metrics(x,out)['snr'] > 80
