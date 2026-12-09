"""Handwritten Fourier transforms. All of them work along the last axis."""
from functools import lru_cache

import numpy as np


def dft(x):
    """X[k] = sum x[n] e^(-j 2 pi k n / N), evaluated directly: O(N^2)."""
    x = np.asarray(x, dtype=complex)
    n = np.arange(x.shape[-1])
    W = np.exp(-2j * np.pi * np.outer(n, n) / x.shape[-1])
    return x @ W.T


def idft(X):
    """x[n] = (1/N) conj(DFT(conj(X)))."""
    X = np.asarray(X, dtype=complex)
    return np.conj(dft(np.conj(X))) / X.shape[-1]


@lru_cache(maxsize=32)
def _plan(N):
    """Bit-reversed input order, and the twiddle factors for each stage."""
    bits = N.bit_length() - 1
    order = np.zeros(N, dtype=int)
    for b in range(bits):
        order |= ((np.arange(N) >> b) & 1) << (bits - 1 - b)
    twiddles = []
    half = 1
    while half < N:
        twiddles.append(np.exp(-1j * np.pi * np.arange(half) / half))
        half *= 2
    return order, twiddles


def fft(x):
    """Radix-2 decimation-in-time FFT: O(N log N). N must be a power of two."""
    x = np.asarray(x, dtype=complex)
    N = x.shape[-1]
    if N < 1 or N & (N - 1):
        raise ValueError("FFT length must be a power of two")
    order, twiddles = _plan(N)
    X = x[..., order]
    for w in twiddles:
        half = len(w)
        blocks = X.reshape(X.shape[:-1] + (N // (2 * half), 2 * half))
        even = blocks[..., :half].copy()
        odd = blocks[..., half:] * w
        blocks[..., :half] = even + odd       # butterfly
        blocks[..., half:] = even - odd
        X = blocks.reshape(x.shape)
    return X


def ifft(X):
    """Inverse FFT through the conjugation identity."""
    X = np.asarray(X, dtype=complex)
    return np.conj(fft(np.conj(X))) / X.shape[-1]
