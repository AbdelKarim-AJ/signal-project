"""Password -> key -> reproducible random values."""
import hashlib

import numpy as np

SALT_BYTES = 16


def derive_key(password, salt):
    return hashlib.scrypt(password.encode("utf-8"), salt=salt,
                          n=2**14, r=8, p=1, dklen=32)


def random_bytes(key, purpose, index, n):
    """n bytes that depend on every input (SHAKE-256)."""
    label = purpose.encode()
    h = hashlib.shake_256()
    h.update(key + bytes([len(label)]) + label + int(index).to_bytes(8, "big"))
    return h.digest(n)


def uniform(key, purpose, index, n):
    """n floats in [0, 1)."""
    raw = np.frombuffer(random_bytes(key, purpose, index, 8 * n), dtype="<u8")
    return (raw >> 11) * 2.0**-53


def permutation(key, purpose, index, n):
    """Keyed shuffle of 0..n-1, made by sorting random numbers."""
    raw = np.frombuffer(random_bytes(key, purpose, index, 8 * n), dtype="<u8")
    return np.argsort(raw, kind="stable")
