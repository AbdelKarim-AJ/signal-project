"""Optional offline noise experiment and speech filters, before scrambling.

A recorded source is only a reference, not a claim that the recording is clean.
SNR/MSE below measure error relative to that reference in synthetic experiments.
"""
import numpy as np
from scipy.signal import butter, iirnotch, tf2sos, sosfiltfilt, sosfreqz

from .audio_io import AudioError

MODES = ('Bypass main filter', 'Speech band (100–3400 Hz)', 'Low-pass (3400 Hz)',
         'High-pass (100 Hz)')


def design(rate, mode=1, notch=False):
    if not 8000 <= rate <= 96000 or mode not in range(len(MODES)):
        raise AudioError('Unsupported sample rate or filter mode.')
    sections = []
    if mode == 1:
        sections.append(butter(4, [100, 3400], btype='bandpass', fs=rate, output='sos'))
    elif mode == 2:
        sections.append(butter(4, 3400, btype='lowpass', fs=rate, output='sos'))
    elif mode == 3:
        sections.append(butter(4, 100, btype='highpass', fs=rate, output='sos'))
    if notch:
        sections.append(tf2sos(*iirnotch(50, 30, fs=rate)))
    return np.vstack(sections) if sections else None


def add_noise(x, rate, snr_db=10.0, hum_db=-15.0, white=False, hum=False, seed=0):
    x = np.asarray(x, dtype=float)
    if x.ndim != 1 or len(x) < 2 or not np.all(np.isfinite(x)):
        raise AudioError('Use at least two finite mono samples.')
    rms = float(np.sqrt(np.mean(x*x)))
    if (white or hum) and rms < 1e-12:
        raise AudioError('Choose a non-silent source for the noise experiment.')
    y = x.copy()
    if white:
        n = np.random.default_rng(seed).normal(size=len(x))
        n *= rms * 10**(-snr_db / 20) / np.sqrt(np.mean(n*n))
        y += n
    if hum:
        y += np.sqrt(2) * rms * 10**(hum_db/20) * np.sin(2*np.pi*50*np.arange(len(x))/rate)
    return y


def apply(x, rate, mode=1, notch=False):
    x = np.asarray(x, dtype=float)
    if x.ndim != 1 or len(x) < 2 or not np.all(np.isfinite(x)):
        raise AudioError('Use at least two finite mono samples.')
    sos = design(rate, mode, notch)
    if sos is None:
        return x.copy()
    # Forward/backward filtering is offline and has zero phase. The magnitude
    # is |H|^2. Short inputs use bounded padding rather than raising padlen errors.
    return sosfiltfilt(sos, x, padlen=min(len(x)-1, 3*(2*len(sos)+1)))


def response(rate, mode=1, notch=False):
    sos = design(rate, mode, notch)
    if sos is None:
        return np.linspace(0, rate/2, 1024), np.zeros(1024)
    grid = np.unique(np.r_[np.linspace(0, rate/2, 4096),
                              np.linspace(45, 55, 101), 100, 3400])
    f, h = sosfreqz(sos, worN=grid, fs=rate)
    return f, 40*np.log10(np.maximum(np.abs(h), 1e-8))


def metrics(reference, candidate):
    error = float(np.mean((np.asarray(reference)-np.asarray(candidate))**2))
    power = float(np.mean(np.asarray(reference)**2))
    snr = None if power == 0 else (float('inf') if error == 0 else 10*np.log10(power/error))
    return {'mse': error, 'snr': snr}
