import numpy as np
import pytest

from scrambler import audio_io, pipeline, watermark

RATE = 44100


def match(grid, x, rate=RATE):
    return np.corrcoef(grid.ravel(), watermark.read_band(x, rate).ravel())[0, 1]


@pytest.mark.parametrize("text", ["HI", "HELLO", "Signals 2026!"])
def test_message_is_visible(voice, text):
    marked, grid = watermark.embed(voice, RATE, text)
    assert len(marked) == len(voice) and np.isrealobj(marked)
    band = watermark.read_band(marked, RATE)
    assert band[grid == 1].mean() - band[grid == 0].mean() >= 10
    assert match(grid, marked) > 0.6 and abs(match(grid, voice)) < 0.2


def test_silence_and_other_rates():
    for rate in (44100, 48000, 96000):
        marked, grid = watermark.embed(np.zeros(3 * rate), rate, "HELLO")
        assert match(grid, marked, rate) > 0.6


@pytest.mark.parametrize("rate,seconds,text", [
    (22050, 3, "HI"), (44100, 1, "HI"), (44100, 3, "  "), (44100, 3, "x" * 21), (44100, 3, "مرحبا")])
def test_rejected(rate, seconds, text):
    with pytest.raises(audio_io.AudioError):
        watermark.embed(np.zeros(rate * seconds), rate, text)


def test_through_encryption(voice):
    marked, grid = watermark.embed(voice, RATE, "HELLO")
    y, meta = pipeline.encrypt(marked, RATE, "pw")
    s, _, m = audio_io.read_encrypted(audio_io.write_wav(y, RATE, meta))
    assert abs(match(grid, s[:len(marked)])) < 0.2
    assert match(grid, pipeline.decrypt(s, m, "pw")) > 0.6
    assert abs(match(grid, pipeline.decrypt(s, m, "no"))) < 0.2
