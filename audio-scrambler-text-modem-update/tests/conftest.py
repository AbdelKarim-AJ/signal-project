import numpy as np
import pytest


@pytest.fixture
def voice():
    """3 s of harmonics under a syllable-like envelope, with pauses."""
    t = np.arange(3 * 44100) / 44100
    env = np.clip(np.sin(2 * np.pi * 1.3 * t), 0, 1)
    x = sum(np.sin(2 * np.pi * 140 * k * t) / k for k in range(1, 20))
    return 0.2 * env * x + 1e-4 * np.random.default_rng(0).normal(size=len(t))
