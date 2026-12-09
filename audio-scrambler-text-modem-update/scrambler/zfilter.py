"""Digital filters described by their poles and zeros in the z-plane.

H(z) = prod(1 - z_i z^-1) / prod(1 - p_i z^-1), so b[0] = a[0] = 1 and the
inverse 1/H(z) just swaps b and a. Roots are given as the upper member of
each conjugate pair.
"""
import numpy as np
from scipy.signal import lfilter

from .keys import uniform


def design(key):
    """Two zero pairs and two pole pairs, all inside the unit circle."""
    u = uniform(key, "filter", 0, 8).reshape(2, 4)
    roots = (0.3 + 0.5 * u[0]) * np.exp(1j * np.pi * (0.05 + 0.9 * u[1]))
    return roots[:2], roots[2:]                 # zeros, poles


def from_roots(zeros, poles):
    def poly(roots):
        c = np.ones(1)
        for r in roots:
            c = np.convolve(c, [1.0, -2 * r.real, abs(r) ** 2])
        return c
    return poly(zeros), poly(poles)


def apply(x, zeros, poles):
    b, a = from_roots(zeros, poles)
    return lfilter(b, a, x)


def invert(y, zeros, poles):
    b, a = from_roots(zeros, poles)
    return lfilter(a, b, y)


def stability(zeros, poles):
    """H(z) needs its poles inside the circle; 1/H(z) needs the zeros inside."""
    return {"filter": bool(all(abs(p) < 1 for p in poles)),
            "inverse": bool(all(abs(z) < 1 for z in zeros))}


def apply_guarded(b, a, x, limit=1e6, block=128):
    """Filter in blocks; stop at the first sample over the limit.

    Returns the output (zeros after that point) and that index, or None.
    """
    y = np.zeros(len(x))
    state = np.zeros(max(len(a), len(b)) - 1)
    for start in range(0, len(x), block):
        out, state = lfilter(b, a, x[start:start + block], zi=state)
        bad = np.flatnonzero(~(np.abs(out) <= limit))
        if len(bad):
            stop = start + int(bad[0])
            y[start:stop] = out[:bad[0]]
            return y, stop
        y[start:start + len(out)] = out
    return y, None
