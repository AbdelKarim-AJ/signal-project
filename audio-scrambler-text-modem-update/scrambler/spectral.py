"""Frames and keyed operations on their spectra. A row is one frame."""
import numpy as np

from .keys import permutation, random_bytes, uniform
from .transforms import fft, ifft

N = 1024
HALF = N // 2
INNER = slice(1, HALF)          # bins that can hold any complex value


def to_frames(x):
    count = max(1, -(-len(x) // N))
    padded = np.zeros(count * N)
    padded[:len(x)] = x
    return padded.reshape(count, N)


def to_spectrum(frames):
    return fft(frames)[:, :HALF + 1]


def to_signal(half):
    """Rebuild the upper half with X[N-k] = conj(X[k]), then invert."""
    full = np.concatenate([half, np.conj(half[:, HALF - 1:0:-1])], axis=1)
    return ifft(full).real.reshape(-1)


def _bin_orders(key, count):
    return np.stack([permutation(key, "bins", i, HALF - 1) for i in range(count)])


def shuffle_bins(X, key):
    out = X.copy()
    out[:, INNER] = np.take_along_axis(X[:, INNER], _bin_orders(key, len(X)), axis=1)
    return out


def unshuffle_bins(X, key):
    out = X.copy()
    inverse = np.argsort(_bin_orders(key, len(X)), axis=1)
    out[:, INNER] = np.take_along_axis(X[:, INNER], inverse, axis=1)
    return out


def _rotations(key, count):
    """Unit-magnitude factors; DC and Nyquist are +1 or -1 to stay real."""
    R = np.ones((count, HALF + 1), dtype=complex)
    for i in range(count):
        R[i, INNER] = np.exp(2j * np.pi * uniform(key, "phase", i, HALF - 1))
        signs = random_bytes(key, "sign", i, 1)[0]
        R[i, 0] = -1 if signs & 1 else 1
        R[i, HALF] = -1 if signs & 2 else 1
    return R


def rotate_phase(X, key):
    return X * _rotations(key, len(X))


def unrotate_phase(X, key):
    return X * np.conj(_rotations(key, len(X)))


def shuffle_time(X, key):
    return X[permutation(key, "time", 0, len(X))]


def unshuffle_time(X, key):
    return X[np.argsort(permutation(key, "time", 0, len(X)))]
