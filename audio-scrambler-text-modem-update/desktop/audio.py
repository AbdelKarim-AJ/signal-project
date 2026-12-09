"""Microphone and speakers, through sounddevice."""
import numpy as np
import sounddevice as sd

from scrambler.audio_io import MAX_SECONDS

RATE = 44100


class Player:
    """Plays one clip at a time, for whichever play bar currently owns it."""

    def __init__(self):
        self.owner = None
        self.position = 0
        self.done = False
        self._stream = None

    def play(self, owner, samples, rate, start=0):
        self.stop()
        data = np.asarray(samples, dtype=np.float32)
        data = data / max(1.0, float(np.max(np.abs(data), initial=0)))
        self.position, self.done = start, False

        def callback(out, frames, _time, _status):
            chunk = data[self.position:self.position + frames]
            out[:len(chunk), 0] = chunk
            out[len(chunk):] = 0
            self.position += len(chunk)
            if len(chunk) < frames:
                raise sd.CallbackStop

        def finished():
            self.done = True

        self._stream = sd.OutputStream(samplerate=rate, channels=1, dtype="float32",
                                       callback=callback, finished_callback=finished)
        self._stream.start()
        self.owner = owner

    def stop(self):
        if self._stream is not None:
            self._stream.abort()
            self._stream.close()
            self._stream = None
        self.owner = None


class Recorder:
    """Records mono audio, up to the length the app accepts."""

    def __init__(self):
        self._stream = None
        self._parts = []
        self._count = 0

    @property
    def active(self):
        return self._stream is not None

    @property
    def seconds(self):
        return self._count / RATE

    def start(self):
        self._parts, self._count = [], 0

        def callback(data, frames, _time, _status):
            if self._count < MAX_SECONDS * RATE:
                self._parts.append(data[:, 0].copy())
                self._count += frames

        stream = sd.InputStream(samplerate=RATE, channels=1, dtype="float32", callback=callback)
        stream.start()
        self._stream = stream

    def snapshot(self):
        """Copy the currently captured samples; the microphone remains active."""
        parts = list(self._parts)
        x = np.concatenate(parts or [np.zeros(0)]).astype(float)
        return x[:MAX_SECONDS * RATE], RATE

    def stop(self):
        """Return (samples, rate)."""
        self._stream.stop()
        self._stream.close()
        self._stream = None
        x = np.concatenate(self._parts or [np.zeros(0)]).astype(float)
        return x[:MAX_SECONDS * RATE], RATE
