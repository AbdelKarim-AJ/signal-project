"""Try the hidden message alone, without encryption or the app.

    python try_watermark.py                      (test tone, "HELLO")
    python try_watermark.py input.wav "HELLO"
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image

from scrambler import analysis, audio_io, watermark


def main(args):
    if len(args) > 2:
        sys.exit(__doc__)
    text = args[1] if len(args) == 2 else "HELLO"
    try:
        if args:
            source = Path(args[0])
            x, rate = audio_io.read_audio(source.read_bytes())
        else:
            source, rate = Path("test_tone.wav"), 44100
            t = np.arange(4 * rate) / rate
            x = 0.3 * np.sin(2 * np.pi * 440 * t) * np.sin(np.pi * t) ** 2
        marked, _ = watermark.embed(x, rate, text)
    except (audio_io.AudioError, OSError) as e:
        sys.exit(str(e))
    wav = source.with_name(source.stem + "_marked.wav")
    png = wav.with_suffix(".png")
    wav.write_bytes(audio_io.write_wav(marked, rate))
    s = analysis.spectrogram(marked, rate, fmin=14000, fmax=19000)
    Image.fromarray(s["levels"][::-1]).resize((1200, 400)).save(png)
    print(f"Wrote {wav} and {png}")


if __name__ == "__main__":
    main(sys.argv[1:])
