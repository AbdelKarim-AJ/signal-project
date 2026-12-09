"""Measurements used by the interface and the report."""
import time

import numpy as np

from . import zfilter
from .transforms import dft, fft

RANGE_DB = 80


def spectrogram(x, rate, n=1024, max_cols=480, rows=256, fmin=0.0, fmax=None, top=None):
    """dB magnitudes as bytes (0 = 80 dB below top), low frequency first.

    top is the power shown brightest: by default the loudest point, or a value
    from another spectrogram so that the two can be compared by brightness.
    """
    fmax = min(fmax or rate / 2, rate / 2)
    x = np.asarray(x, float)
    if len(x) < n:
        x = np.pad(x, (0, n - len(x)))
    hop = max(n // 2, (len(x) - n) // max_cols + 1)
    cols = (len(x) - n) // hop + 1
    window = 0.5 - 0.5 * np.cos(2 * np.pi * np.arange(n) / n)
    idx = np.arange(cols)[:, None] * hop + np.arange(n)
    power = np.abs(fft(x[idx] * window)[:, :n // 2 + 1]) ** 2
    lo, hi = int(np.ceil(fmin * n / rate)), int(np.floor(fmax * n / rate))
    power = power[:, lo:hi + 1]
    pool = power.shape[1] // rows
    if pool > 1:
        power = power[:, :power.shape[1] // pool * pool]
        power = power.reshape(cols, -1, pool).sum(axis=2)
    top = max(float(power.max()) if top is None else top, 1e-12)
    db = 10 * np.log10(np.maximum(power / top, 1e-12))
    levels = np.clip((db + RANGE_DB) / RANGE_DB * 255, 0, 255).astype(np.uint8)
    return {"levels": levels.T, "fmin": lo * rate / n, "fmax": hi * rate / n,
            "duration": len(x) / rate, "top": top}


def frequency_response(zeros, poles, points=256):
    """H(z) in dB on the upper half of the unit circle."""
    b, a = zfilter.from_roots(zeros, poles)
    z_inv = np.exp(-1j * np.linspace(0, np.pi, points))
    # The floor keeps a root exactly on the circle from giving infinity.
    num, den = (np.maximum(np.abs(np.polyval(c[::-1], z_inv)), 1e-6) for c in (b, a))
    return 20 * np.log10(num / den)


def snr(original, recovered):
    """Signal-to-noise ratio in dB; None when the original is silent."""
    n = min(len(original), len(recovered))
    signal = float(np.sum(original[:n] ** 2))
    noise = float(np.sum((original[:n] - recovered[:n]) ** 2))
    if signal == 0:
        return None
    return 300.0 if noise == 0 else float(10 * np.log10(signal / noise))


def _best_time(f, x, seconds=0.05, least=5):
    """Fastest single run: other programs only ever make a run slower."""
    best = float("inf")
    runs, began = 0, time.perf_counter()
    while runs < least or time.perf_counter() - began < seconds:
        start = time.perf_counter()
        f(x)
        best = min(best, time.perf_counter() - start)
        runs += 1
    return best


def benchmark(sizes=(16, 32, 64, 128, 256, 512, 1024, 2048)):
    rng = np.random.default_rng(0)
    result = []
    for n in sizes:
        x = rng.standard_normal(n)
        fft(x)                                   # build the plan first
        result.append({"n": n, "dft": _best_time(dft, x), "fft": _best_time(fft, x)})
    return result
