import io

import numpy as np
import pytest
import soundfile as sf

from scrambler import audio_io, pipeline, zfilter
from scrambler.analysis import frequency_response, snr, spectrogram

RATE = 44100


def through_file(x, rate=RATE, password="pw", wrong=None):
    y, meta = pipeline.encrypt(x, rate, password)
    s, _, m = audio_io.read_encrypted(audio_io.write_wav(y, rate, meta))
    return pipeline.decrypt(s, m, wrong or password), y


@pytest.mark.parametrize("attempt", range(10))
def test_round_trip(voice, attempt):
    out, enc = through_file(voice)
    assert len(out) == len(voice) and np.max(np.abs(enc)) <= 1
    assert snr(voice, out) >= 80


@pytest.mark.parametrize("wrong", ["pW", "pw ", "other"])
def test_wrong_password_gives_noise(voice, wrong):
    out, _ = through_file(voice, wrong=wrong)
    assert np.all(np.isfinite(out))
    assert snr(voice, out) < 5
    assert abs(np.corrcoef(voice, out)[0, 1]) < 0.1


def test_encrypted_differs_and_salt_is_fresh(voice):
    a, ma = pipeline.encrypt(voice, RATE, "pw")
    b, mb = pipeline.encrypt(voice, RATE, "pw")
    assert ma["salt"] != mb["salt"] and not np.allclose(a, b)
    assert abs(np.corrcoef(voice, a[:len(voice)])[0, 1]) < 0.1


def test_rhythm_is_hidden(voice):
    def envelope(x):
        n = len(voice) // 1024
        return np.sqrt(np.mean(x[:n * 1024].reshape(n, 1024) ** 2, axis=1))
    y, _ = pipeline.encrypt(voice, RATE, "pw", b"s" * 16)
    assert abs(np.corrcoef(envelope(voice), envelope(y))[0, 1]) < 0.4


@pytest.mark.parametrize("n", [1, 5, 1023, 1024, 1025, 5000])
def test_lengths(n):
    x = np.random.default_rng(n).normal(size=n) * 0.2
    out, _ = through_file(x)
    assert len(out) == n and snr(x, out) >= 80


def test_silence():
    out, _ = through_file(np.zeros(5000))
    assert np.all(out == 0)


def test_loud_input_is_scaled():
    x = np.random.default_rng(3).normal(size=20000) * 5
    out, enc = through_file(x)
    assert np.max(np.abs(enc)) <= 1 and snr(x, out) >= 80


def test_stages_agree_with_encrypt(voice):
    salt = b"x" * 16
    stages = pipeline.encrypt_stages(voice, RATE, "pw", salt)
    y, meta = pipeline.encrypt(voice, RATE, "pw", salt)
    assert len(stages) == 6
    assert np.allclose(stages[-1]["signal"] * meta["gain"], y)


@pytest.mark.parametrize("fmt", ["WAV", "FLAC", "OGG", "MP3"])
def test_reads_formats_and_mixes_stereo(fmt):
    buf = io.BytesIO()
    sf.write(buf, np.random.default_rng(0).normal(size=(8000, 2)) * 0.1, RATE, format=fmt)
    x, rate = audio_io.read_audio(buf.getvalue())
    assert x.ndim == 1 and rate == RATE


def test_bad_files(voice):
    y, meta = pipeline.encrypt(voice, RATE, "pw")
    good = audio_io.write_wav(y, RATE, meta)
    for bad in [b"", b"hello", good[:12], audio_io.write_wav(voice, RATE),
                good[:len(good) // 2], good[:-40]]:
        with pytest.raises(audio_io.AudioError):
            audio_io.read_encrypted(bad)
    for key, value in [("salt", "zz"), ("salt", 5), ("length", 10**9), ("length", -1),
                       ("length", 1.5), ("gain", 0.0), ("gain", float("nan")),
                       ("version", 2), ("frame", 64)]:
        with pytest.raises(audio_io.AudioError):
            audio_io.read_encrypted(audio_io.write_wav(y, RATE, {**meta, key: value}))
    for bad in [b"", b"hello", audio_io.write_wav(np.zeros(61 * 8000), 8000)]:
        with pytest.raises(audio_io.AudioError):
            audio_io.read_audio(bad)


def test_sixty_seconds_is_accepted():
    x = np.random.default_rng(0).normal(size=60 * 8000) * 0.1
    x, rate = audio_io.read_audio(audio_io.write_wav(x, 8000))
    out, _ = through_file(x, rate)
    assert snr(x, out) >= 80


def test_analysis_helpers():
    t = np.arange(RATE) / RATE
    s = spectrogram(np.sin(2 * np.pi * 5000 * t), RATE)
    row = s["levels"].mean(axis=1).argmax()
    assert abs(row / len(s["levels"]) * s["fmax"] - 5000) < 200
    z, p = zfilter.design(b"k" * 32)
    assert np.allclose(frequency_response(z, p) + frequency_response(p, z), 0, atol=1e-9)
    assert snr(np.zeros(5), np.zeros(5)) is None
