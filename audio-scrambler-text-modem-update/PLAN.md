# Audio Scrambler: Code Plan

## Stack

- **Signal processing:** Python, NumPy, SciPy (filtering), soundfile (audio files), Pillow (text to image)
- **Interface:** PySide6 (Qt) desktop window; charts drawn with QPainter; sounddevice for recording and playback
- **Tests:** pytest
- `python run.py` opens the window

## Structure

```
Signals_Final_Project/
├── run.py
├── requirements.txt
├── scrambler/              # signal processing; knows nothing about the interface
│   ├── transforms.py       # handwritten DFT, FFT and inverses
│   ├── keys.py             # password -> key -> random values
│   ├── spectral.py         # framing, bin shuffle, phase, time shuffle
│   ├── zfilter.py          # H(z), 1/H(z), poles, zeros, stability
│   ├── pipeline.py         # encrypt(), decrypt(), encrypt_stages()
│   ├── audio_io.py         # read/write WAV and metadata
│   ├── watermark.py        # standalone: hide text in a spectrogram
│   └── analysis.py         # spectrogram, response, SNR, benchmark
├── try_watermark.py        # command-line test of watermark.py alone
├── desktop/
│   ├── window.py           # main window, current recording, files, messages
│   ├── screens.py          # the six screens
│   ├── charts.py           # waveform, spectrogram, plots, pole-zero editor
│   ├── widgets.py          # shared controls, play bar, background work
│   ├── audio.py            # microphone and speakers
│   └── style.py            # colors and stylesheet
└── tests/
```

Dependencies go one way: `desktop -> pipeline -> signal modules`.

## Data flow

```
ENCRYPT  audio -> frames -> FFT -> shuffle + phase
               -> time shuffle -> IFFT -> H(z) -> WAV
DECRYPT  WAV -> 1/H(z) -> frames -> FFT -> undo time shuffle
               -> undo phase + shuffle -> IFFT -> audio
                        password + salt controls every keyed step
```

## Signal modules

**transforms.py**
- `dft(x)`, `idft(X)`: direct matrix form, O(N²)
- `fft(x)`, `ifft(X)`: radix-2, vectorized across frames, O(N log N)
- NumPy's FFT is used only in tests, as a reference

**keys.py**
- `derive_key(password, salt)`: scrypt
- `random_bytes(key, purpose, index, n)`: SHAKE-256, so results are reproducible and each purpose and frame gets independent values

**spectral.py**
- Non-overlapping frames, N = 1024; the last frame is zero-padded
- For each frame, shuffle bins 1..N/2-1 and rotate their phases by keyed angles
- Flip the signs of DC and Nyquist by key (they must stay real)
- Time shuffle: permute whole frames across the recording by key. Bin shuffle and phase keys use each frame's original position, so decryption restores the frame order first
- Rebuild the upper half with X[N-k] = conj(X[k]) so the output is real

**zfilter.py**
- `design(key)`: 2 conjugate zero pairs and 2 conjugate pole pairs, radii 0.3 to 0.8
- All roots inside the unit circle, so H(z) and 1/H(z) are both causal and stable
- `from_roots(zeros, poles)`: builds (b, a) for the editor; accepts unstable roots
- `apply_guarded(b, a, x, limit)`: for the editor; stops when the output diverges and reports the sample where it happened
- `apply(x)` filters with (b, a); `invert(y)` filters with (a, b)
- b[0] = a[0] = 1; both directions run over the whole signal from zero initial state

**pipeline.py**
- `encrypt(samples, rate, password, salt=None) -> (samples, metadata)`
- `decrypt(samples, metadata, password) -> samples`
- `encrypt_stages(samples, rate, password)`: runs the same step functions as `encrypt` and returns six stages (original, framed, bins shuffled, phase changed, time shuffled, filtered), each with its signal and the spectrum of every frame. A fixed salt keeps the preview repeatable
- Fresh random salt per recording unless one is given; scale down by a stored gain if the peak exceeds 1
- A wrong password is not rejected: it produces noise

**audio_io.py**
- Accepts WAV, FLAC, OGG and MP3; converts to mono; 60-second limit
- Encrypted output is a playable 32-bit float WAV
- Version, salt, frame size, original length and gain go in a custom RIFF chunk

**analysis.py**
- `spectrogram`, `frequency_response`, `snr`, `benchmark`

## Interface

One dark window: a sidebar, the current recording at the top, and the selected screen below. Slow work runs on a background thread so the window stays responsive, and its result is dropped if the recording has changed.

```
┌───────────┬──────────────────────────────────────┐
│ Scrambler │ [● Record] [Open file] [Demo sound]  │
│           │  ▁▂▅▇▅▃▂▁▂▄▆█▆▄▂▁▂▃▅▃▂▁              │
│ Encrypt   │  ▶ ───●───────────────── 0:02 / 0:04 │
│ Decrypt   ├──────────────────────────────────────┤
│ Steps     │ Password [ ••••••••• ]   [ Encrypt ] │
│ Filter    ├──────────────────┬───────────────────┤
│ Hidden    │ Original         │ Encrypted         │
│ Analysis  │ spectrogram      │ spectrogram     ▶ │
└───────────┴──────────────────┴───────────────────┘
```

- **Encrypt:** record, open a file or use the demo sound, compare before and after, save
- **Decrypt:** open a file or use the last result, play, save, see SNR
- **Steps:** a slider moves through the six stages; waveform, spectrum and spectrogram update, with a play button at each stage and a frame picker
- **Filter:** drag poles and zeros on the unit circle plot (each conjugate mirrors automatically). The responses of H(z) and 1/H(z) and a stability label update live, and Hear it plays the result
  - Pole outside: H(z) is unstable. Zero outside: 1/H(z) is unstable, so decryption fails
  - Starts from the current key's filter. A sandbox only: it never changes how files are encrypted
- **Hidden:** audio, text and strength slider, with a live preview on a fixed brightness scale so a weaker message looks dimmer; embed, play, view the 14-19 kHz spectrogram, save. A "Test through encryption" button shows it scrambled, recovered, and recovered with a wrong password
- **Analysis:** DFT vs FFT speed chart

## Standalone feature: hidden message (`watermark.py`)

Separate from encryption: `pipeline.py` never imports it, and only the Hidden screen and `try_watermark.py` use it. It can be tested before the pipeline exists, needing only `transforms.py` and `audio_io.py`. Embedding happens before encryption, so the message is scrambled with the rest of the audio.

**Functions**
- `render_text(text, rows, cols)`: draws text with Pillow's built-in font and returns a 0/1 grid; up to 20 characters
- `synthesize(grid, rate, n_samples)`: grid to tones, for the whole recording
- `embed(samples, rate, text, level_db=-30)`: returns the mix and the grid; scales down if the peak exceeds 1

**How `synthesize` works**
1. Map rows to FFT bins from 15 to 18 kHz (top row = highest) and columns to time
2. For each frame (N = 1024, hop 512), set the bins of white pixels, with a random phase per bin from a fixed seed
3. Mirror the conjugates, apply our `ifft`, multiply by a periodic Hann window, overlap-add
4. Scale so the tone RMS is `level_db` relative to the voice RMS, with a fixed floor so silent audio works

**Limits:** needs a sample rate of at least 44.1 kHz and at least 2 seconds of audio; otherwise a clear error. MP3 or other lossy saving may remove tones above 15 kHz, so output is WAV.

**Try it alone:** `python try_watermark.py input.wav "HELLO"` writes `input_marked.wav` and `input_marked.png` (the 14-19 kHz spectrogram, drawn with Pillow). With no input file it uses a generated test tone.

## Tests

- DFT and FFT match NumPy; inverses recover the input
- Spectral output is real; undoing it restores the frames
- All poles and zeros are inside the unit circle for 1,000 random keys
- Full round trip through a saved WAV: SNR of at least 80 dB
- Time shuffle undoes exactly; the order changes for different keys
- The last `encrypt_stages` output equals `encrypt` with the same salt, before gain
- Editor: zero outside the circle marks 1/H(z) unstable, pole outside marks H(z) unstable; divergence is caught without NaN or overflow
- Wrong password: SNR below 5 dB
- Hidden message, run alone: white-pixel bins at least 10 dB above black-pixel bins in the band; output is real and the same length; low sample rate, short audio, empty or long text are rejected
- Hidden message, with encryption: the grid is readable after a correct decrypt (correlation with the original grid above 0.6) and not after a wrong one (below 0.2)
- Edge cases: silence, very short audio, length not divisible by N, stereo, corrupt or unencrypted file sent to decrypt
- Interface: drives every screen of the real window off screen, with fake sound streams

## Build order

1. `transforms.py` and tests
2. `keys.py`, `spectral.py`, `zfilter.py` and tests
3. `audio_io.py`, `pipeline.py` and round-trip tests
4. `analysis.py`
5. Window, Encrypt and Decrypt screens
6. Steps screen (step-by-step visualizer)
7. Filter screen (pole-zero editor)
8. Analysis screen
9. Hidden message: `watermark.py`, `try_watermark.py`, tests and screen
