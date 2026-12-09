"""Reading and writing audio. Errors meant for the user are AudioError."""
import io
import json
import math
import re
import struct

import numpy as np
import soundfile as sf

MAX_SECONDS = 60
CHUNK = b"SCRM"


class AudioError(ValueError):
    pass


def read_audio(data):
    """Any supported file -> (mono float samples, rate)."""
    try:
        with sf.SoundFile(io.BytesIO(data)) as f:
            rate = f.samplerate
            if not 8000 <= rate <= 96000:
                raise AudioError("Sample rate must be between 8 and 96 kHz.")
            # Bounded read: the length claimed by the header is not trusted.
            x = f.read(MAX_SECONDS * rate + 1, dtype="float64", always_2d=True)
    except sf.LibsndfileError as e:
        from .m4a_io import is_m4a, decode
        if is_m4a(data):
            return decode(data, MAX_SECONDS)
        raise AudioError("This file isn't readable audio. Use WAV, FLAC, OGG, MP3 or M4A.") from e
    if len(x) == 0:
        raise AudioError("The recording is empty.")
    if len(x) > MAX_SECONDS * rate:
        raise AudioError(f"Recordings are limited to {MAX_SECONDS} seconds.")
    if not np.all(np.isfinite(x)):
        raise AudioError("The recording contains invalid samples.")
    return x.mean(axis=1), rate


def _chunk(name, body):
    return name + struct.pack("<I", len(body)) + body + b"\0" * (len(body) % 2)


def write_wav(samples, rate, metadata=None):
    """32-bit float WAV; metadata goes in a chunk that players skip."""
    data = np.asarray(samples, dtype="<f4").tobytes()
    body = _chunk(b"fmt ", struct.pack("<HHIIHHH", 3, 1, rate, rate * 4, 4, 32, 0))
    body += _chunk(b"fact", struct.pack("<I", len(samples)))
    body += _chunk(b"data", data)
    if metadata is not None:
        body += _chunk(CHUNK, json.dumps(metadata).encode())
    return b"RIFF" + struct.pack("<I", 4 + len(body)) + b"WAVE" + body


def _find_chunk(data):
    if data[:4] != b"RIFF" or data[8:12] != b"WAVE":
        return None
    pos = 12
    while pos + 8 <= len(data):
        size = struct.unpack_from("<I", data, pos + 4)[0]
        if data[pos:pos + 4] == CHUNK:
            return data[pos + 8:pos + 8 + size]
        pos += 8 + size + size % 2
    return None


def _valid(m, count):
    def integer(v):
        return isinstance(v, int) and not isinstance(v, bool)
    return (isinstance(m, dict) and m.get("version") == 1 and m.get("frame") == 1024
            and isinstance(m.get("salt"), str) and re.fullmatch("[0-9a-f]{32}", m["salt"])
            and integer(m.get("length")) and m["length"] > 0
            and count == -(-m["length"] // 1024) * 1024
            and isinstance(m.get("gain"), float) and math.isfinite(m["gain"])
            and 1e-9 < m["gain"] <= 1)


def read_encrypted(data):
    """Encrypted WAV -> (samples, rate, metadata)."""
    raw = _find_chunk(data)
    if raw is None:
        raise AudioError("This file wasn't encrypted by this app, "
                         "or it was re-saved by another program.")
    try:
        metadata = json.loads(raw)
        with sf.SoundFile(io.BytesIO(data)) as f:
            rate = f.samplerate
            mono = f.channels == 1
            # Padding to a whole frame can pass 60 s by less than one frame.
            x = f.read(MAX_SECONDS * rate + 1024, dtype="float64", always_2d=True)
    except (ValueError, sf.LibsndfileError) as e:
        raise AudioError("The encrypted file is damaged.") from e
    if (not mono or not 8000 <= rate <= 96000 or not _valid(metadata, len(x))
            or metadata["length"] > MAX_SECONDS * rate or not np.all(np.isfinite(x))):
        raise AudioError("The encrypted file is damaged.")
    return x[:, 0], rate, metadata
