"""Hide text in a spectrogram. Standalone: encryption never imports this."""
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .audio_io import AudioError
from .transforms import fft, ifft

N, HOP = 1024, 512
BATCH = 32
LOW, HIGH = 15000, 18000
MAX_CHARS = 20
SILENCE_RMS = 0.01              # stands in for the voice level in a silent file
WINDOW = 0.5 - 0.5 * np.cos(2 * np.pi * np.arange(N) / N)    # periodic Hann


def _bins(rate):
    """Bins of the band, highest frequency first (the top image row)."""
    return np.arange(int(HIGH * N / rate), int(np.ceil(LOW * N / rate)) - 1, -1)


def _frame_count(n_samples):
    return (n_samples - N) // HOP + 1


def render_text(text, rows, cols):
    """Text as a 0/1 grid, stretched to fill it with a small margin."""
    text = text.strip()
    if not text:
        raise AudioError("Enter a message to hide.")
    if len(text) > MAX_CHARS:
        raise AudioError(f"The message is limited to {MAX_CHARS} characters.")
    if not (text.isascii() and text.isprintable()):
        raise AudioError("The message can use English letters, digits and symbols.")
    font = ImageFont.load_default(size=160)
    left, top, right, bottom = font.getbbox(text)
    image = Image.new("L", (int(right - left), int(bottom - top)))
    ImageDraw.Draw(image).text((-left, -top), text, fill=255, font=font)
    r, c = max(1, rows // 10), max(1, cols // 30)
    inner = image.resize((cols - 2 * c, rows - 2 * r), Image.Resampling.BOX)
    return np.pad((np.asarray(inner) >= 110).astype(int), ((r, r), (c, c)))


def synthesize(grid, rate, n_samples):
    """Grid -> tones: white pixels become FFT bins, then inverse FFT."""
    rng = np.random.default_rng(0)
    X = np.zeros((grid.shape[1], N), dtype=complex)
    phases = np.exp(2j * np.pi * rng.random(grid.T.shape))
    X[:, _bins(rate)] = grid.T * phases
    X[:, N // 2 + 1:] = np.conj(X[:, N // 2 - 1:0:-1])
    out = np.zeros(n_samples)
    for first in range(0, len(X), BATCH):               # small batches suit the CPU cache
        frames = ifft(X[first:first + BATCH]).real * WINDOW
        for i, frame in enumerate(frames, first):       # overlap-add
            out[i * HOP:i * HOP + N] += frame
    return out


def message_tones(samples, rate, text):
    """Return (the message as sound, as loud as the voice; its grid)."""
    if rate < 44100:
        raise AudioError("Hiding a message needs a sample rate of at least 44.1 kHz.")
    if len(samples) < 2 * rate:
        raise AudioError("Hiding a message needs at least 2 seconds of audio.")
    grid = render_text(text, len(_bins(rate)), _frame_count(len(samples)))
    tones = synthesize(grid, rate, len(samples))
    tone_rms = np.sqrt(np.mean(tones ** 2))
    if tone_rms == 0:
        raise AudioError("The message couldn't be drawn. Try different characters.")
    voice = max(np.sqrt(np.mean(samples ** 2)), SILENCE_RMS)
    return tones * voice / tone_rms, grid


def mix(samples, tones, level_db):
    out = samples + tones * 10 ** (level_db / 20)
    return out / max(1.0, float(np.max(np.abs(out))))


def embed(samples, rate, text, level_db=-30.0):
    """Return (samples with the message, grid)."""
    tones, grid = message_tones(samples, rate, text)
    return mix(samples, tones, level_db), grid


def read_band(samples, rate):
    """The message band in dB, arranged like the grid."""
    idx = np.arange(_frame_count(len(samples)))[:, None] * HOP + np.arange(N)
    X = fft(samples[idx] * WINDOW)[:, _bins(rate)]
    db = 20 * np.log10(np.maximum(np.abs(X), 1e-9)).T
    return np.maximum(db, db.max() - 80)                # same range as the display
