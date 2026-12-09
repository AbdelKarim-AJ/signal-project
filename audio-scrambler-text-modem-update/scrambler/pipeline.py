"""The complete encryption and decryption chains."""
import os

import numpy as np

from . import keys, spectral, zfilter

VERSION = 1


def _steps(samples, key):
    """Run encryption, yielding (name, signal, spectrum or None) per stage."""
    frames = spectral.to_frames(samples)
    yield "Original", np.asarray(samples, float), None
    X = spectral.to_spectrum(frames)
    yield "Framed", frames.reshape(-1), X
    X = spectral.shuffle_bins(X, key)
    yield "Bins shuffled", spectral.to_signal(X), X
    X = spectral.rotate_phase(X, key)
    yield "Phase changed", spectral.to_signal(X), X
    X = spectral.shuffle_time(X, key)
    y = spectral.to_signal(X)
    yield "Time shuffled", y, X
    yield "Filtered", zfilter.apply(y, *zfilter.design(key)), None


def encrypt(samples, rate, password, salt=None):
    salt = salt or os.urandom(keys.SALT_BYTES)
    key = keys.derive_key(password, salt)
    *_, (_, y, _) = _steps(samples, key)
    gain = 1 / max(1.0, float(np.max(np.abs(y))))
    return y * gain, {"version": VERSION, "salt": salt.hex(), "frame": spectral.N,
                      "length": len(samples), "gain": gain}


def decrypt(samples, metadata, password):
    key = keys.derive_key(password, bytes.fromhex(metadata["salt"]))
    y = zfilter.invert(np.asarray(samples, float) / metadata["gain"], *zfilter.design(key))
    X = spectral.to_spectrum(spectral.to_frames(y))
    X = spectral.unshuffle_time(X, key)
    X = spectral.unshuffle_bins(spectral.unrotate_phase(X, key), key)
    return spectral.to_signal(X)[:metadata["length"]]


def encrypt_stages(samples, rate, password, salt=b"steps-preview-01"):
    """Every stage as {name, signal, spectra}; a row of spectra is one frame's magnitudes."""
    key = keys.derive_key(password, salt)
    stages = []
    for name, signal, X in _steps(samples, key):
        if X is None:
            X = spectral.to_spectrum(spectral.to_frames(signal))
        stages.append({"name": name, "signal": signal, "spectra": np.abs(X)})
    return stages
