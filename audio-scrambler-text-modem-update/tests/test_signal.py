import numpy as np
import pytest

from scrambler import keys, spectral, zfilter
from scrambler.transforms import dft, fft, idft, ifft

rng = np.random.default_rng(1)
KEY = bytes(range(32))


@pytest.mark.parametrize("n", [1, 2, 8, 64, 1024])
def test_transforms_match_numpy(n):
    x = rng.normal(size=(3, n)) + 1j * rng.normal(size=(3, n))
    ref = np.fft.fft(x)
    assert np.allclose(fft(x), ref) and np.allclose(dft(x), ref)
    assert np.allclose(ifft(ref), x) and np.allclose(idft(ref), x)


def test_dft_any_length_and_fft_rejects():
    x = rng.normal(size=12)
    assert np.allclose(dft(x), np.fft.fft(x))
    with pytest.raises(ValueError):
        fft(x)


def test_fft_leaves_input_alone():
    x = rng.normal(size=16) + 0j
    before = x.copy()
    fft(x)
    assert np.array_equal(x, before)


def test_keys_depend_on_everything():
    base = keys.random_bytes(KEY, "a", 0, 16)
    assert base == keys.random_bytes(KEY, "a", 0, 16)
    assert base != keys.random_bytes(KEY, "b", 0, 16)
    assert base != keys.random_bytes(KEY, "a", 1, 16)
    assert base != keys.random_bytes(KEY[::-1], "a", 0, 16)
    assert keys.derive_key("a", b"1" * 16) != keys.derive_key("a", b"2" * 16)


@pytest.mark.parametrize("step", ["shuffle_bins", "rotate_phase", "shuffle_time"])
def test_spectral_steps_undo(step):
    X = spectral.to_spectrum(spectral.to_frames(rng.normal(size=20000)))
    Y = getattr(spectral, step)(X, KEY)
    assert not np.allclose(Y, X)
    assert np.allclose(getattr(spectral, "un" + step)(Y, KEY), X)


def test_scrambled_spectrum_is_a_real_signal():
    X = spectral.to_spectrum(spectral.to_frames(rng.normal(size=5000)))
    X = spectral.rotate_phase(spectral.shuffle_bins(X, KEY), KEY)
    full = np.concatenate([X, np.conj(X[:, 511:0:-1])], axis=1)
    assert np.max(np.abs(ifft(full).imag)) < 1e-12


def test_time_order_depends_on_key():
    assert not np.array_equal(keys.permutation(KEY, "time", 0, 50),
                              keys.permutation(KEY[::-1], "time", 0, 50))


def test_random_filters_are_stable_and_invertible():
    x = rng.normal(size=3000)
    for i in range(1000):
        z, p = zfilter.design(i.to_bytes(32, "big"))
        b, a = zfilter.from_roots(z, p)
        assert np.all(np.abs(np.roots(b)) < 1) and np.all(np.abs(np.roots(a)) < 1)
        if i < 50:
            assert np.allclose(zfilter.invert(zfilter.apply(x, z, p), z, p), x, atol=1e-8)


@pytest.mark.parametrize("radius", [1.01, 1.5])
def test_editor_instability(radius):
    outside, inside = [radius * np.exp(1j)], [0.5 * np.exp(0.5j)]
    assert zfilter.stability(outside, inside) == {"filter": True, "inverse": False}
    assert zfilter.stability(inside, outside) == {"filter": False, "inverse": True}
    x = rng.normal(size=20000)
    b, a = zfilter.from_roots(inside, outside)
    y, stop = zfilter.apply_guarded(b, a, x)
    assert stop is not None and np.all(np.isfinite(y))
    # A zero outside: H is fine, but the inverse blows up from rounding error.
    b, a = zfilter.from_roots(outside, inside)
    y, stop = zfilter.apply_guarded(b, a, x)
    assert stop is None
    back, stop = zfilter.apply_guarded(a, b, y)
    assert stop is not None and np.all(np.isfinite(back))
