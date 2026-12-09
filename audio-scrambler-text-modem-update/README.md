# Audio Scrambler

A Python desktop project for digital signals: voice processing, an audible encrypted
text modem, and authenticated image encryption. Python 3.10+; tested with offscreen
Qt on Linux and designed for the user's Windows desktop environment.

## Install and run

In the existing project folder, keep the existing `.venv` and interpreter.
For a new installation:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip install -r requirements-text.txt
.\.venv\Scripts\python.exe run.py
```

The optional `requirements-text.txt` installs cryptography for BOTH TextModem and
Images. No additional image-specific packages are required; Pillow is already
part of the main requirements. If these features already worked, no install is
needed for the Images/UI update. For M4A input only, install `requirements-m4a.txt`
if FFmpeg is not already available on PATH.

| Page | Purpose |
|---|---|
| Cleanup | Manual filters, synthetic noise experiment and AI Strong v2 |
| Encrypt / Decrypt | Reversible voice scrambling and recovery with a password |
| Steps | Voice processing stages, waveform and spectrum |
| Filter | Interactive poles/zeros, H(z), inverse and stability |
| Hidden | Text rendered in a high-frequency audio spectrogram |
| Analysis | Handwritten DFT versus FFT timing |
| TextModem | AES-encrypted text represented by audible BFSK tones |
| Images | Original image → encrypted noise PNG → exact original file |

## Images

### Encrypt

1. Open **Images → Encrypt image** and choose PNG, JPEG, WEBP, BMP, GIF or TIFF.
2. Enter a password and press **Encrypt image**.
3. The output is a valid RGB PNG that looks like colored noise.
4. **Save encrypted PNG** exports the standalone cipher image. Transfer that PNG
   as a file, without resizing, pixel/color changes or lossy conversion.

### Receiver

1. On this or another laptop open **Images → Open and decrypt**.
2. **Open encrypted PNG**, enter the same password, then **Decrypt image**.
3. **Save original image** restores the exact original bytes and original format,
   including metadata/animation. The preview shows the first frame of animations.
4. For a local demo, **Try receiver on this laptop** stages only the encrypted PNG
   and switches to the receiver tab. If its password is empty the sender password
   is copied for convenience; decryption still authenticates the encrypted data.

Images travel as files, not as audio. The receiver needs only the encrypted PNG
and password, not the sender's original file or a sidecar. Inputs are limited to
20 MB / 20 megapixels; encrypted PNG input is limited to 22 MB. Cipher PNGs may
have different dimensions from the source, to compactly store the encrypted file.

Encryption is AES-256-GCM with a fresh 16-byte salt and 12-byte nonce on each
operation. scrypt derives the 32-byte key (N=16384, r=8, p=1). Header and encrypted
length are authenticated. RGB pixel bytes hold an `IMGAES01` envelope: magic (8),
ciphertext length (4, big-endian), salt (16), nonce (12), ciphertext plus GCM tag,
and random padding to the PNG canvas size. No PNG text metadata is required;
lossless re-saving that preserves every RGB pixel is supported. Padding outside
the authenticated envelope is not part of the original file.

A wrong password, damaged encrypted pixels or an altered header is rejected and
no restored image is displayed or saved. All processing is local.

## TextModem

The UI has three tabs: **Write and send**, **Receive**, and **Signal details**.
The main workflow stays compact; graphs and technical/noise controls are in the
last tab. Successful local reception switches directly to Receive.

### One laptop

Type a short message and password, press **Encrypt and build signal**, then
**Test on this laptop**. If the receiver password is empty, the sender password
is copied for this local demo. A nonempty receiver password is respected. This
actually modulates and demodulates the waveform, including an arbitrary delay;
it does not skip directly from encrypted bytes to text. It needs no microphone.

**Play / send sound** plays the same waveform; **Save signal WAV** exports it.
Receiver can also open such a WAV independently. Optional synthetic noise affects
only the local test and is controlled from Signal details.

### Two laptops

Enter the same password on the receiver and start **Listen with microphone**
before playing the sender's signal. The receiver automatically decodes a complete
valid packet. Use moderate volume with laptops nearby; OS microphone noise
suppression/echo cancellation can remove these tones. This page bypasses the
app's speech filters and AI. Listening stops after reception, authentication
failure, leaving this page, or the 60-second limit. **Stop and decode** provides
manual control. A real same-laptop speaker/microphone experiment is also possible
where simultaneous device input/output and echo processing permit it.

No Wi-Fi/internet is used. Real two-laptop room-acoustic testing remains pending
on the user's actual hardware. Synthetic channel tests do not guarantee every
room, distance, audio driver or clock condition.

### TXM1 protocol

- UTF-8 text, maximum 128 bytes (Arabic usually uses more than one byte per letter).
- Internal rate 16 kHz, 160 samples/bit, 100 coded bits/s; 0 is 1200 Hz, 1 is 2200 Hz.
- 300 ms guard, 48 alternating training bits and sync word 0xd391c5a7.
- Packet: TXM1 magic (4), plaintext length (2), salt (16), nonce (12), AES-256-GCM
  ciphertext with 16-byte tag, CRC32 (4). Magic and length are authenticated.
- scrypt: N=16384, r=8, p=1, 32-byte key. Fresh salt/nonce for each signal build.
- SECDED extended Hamming (13,8), eight interleaved codewords per block. Single-bit
  correction and double-bit detection are supplemented by CRC and authentication.
- Quadrature tone-energy detection with start/timing search and modest clock
  adjustment. A short transmission takes about 8–26 seconds due to overhead.
- No replay protection, acknowledgments or automatic retransmission. This is an
  educational modem, not an audited messaging product.

## Voice processing

Read or record mono audio up to 60 seconds / 50 MB. Native inputs: WAV, FLAC, OGG,
MP3. Optional FFmpeg decoding supports AAC/ALAC in M4A/MP4 and ADTS AAC; it imports
mono float samples at 48 kHz in a background worker, leaves the file unchanged,
and rejects excessive duration or invalid output.

The original voice scrambler uses a handwritten radix-2 FFT/IFFT, keyed spectral
bin permutation, phase rotation, frame permutation and a reversible keyed H(z).
It is audio scrambling, NOT modern authenticated cryptographic encryption.
The text and image features separately use AES-GCM. A wrong voice password gives
noise; text/image authentication instead rejects it.

Encrypted voice output is a 32-bit float WAV with an extra SCRM metadata chunk.
Do not convert/re-save that encrypted voice WAV through another application.
Original recording length, gain, salt and framing data are needed for recovery.

Cleanup offers main-filter bypass, 100–3400 Hz speech band, 3400 Hz low-pass,
100 Hz high-pass, independent 50 Hz notch and **AI Strong v2**. The old DTLN
option, model and module have been removed from the current project package.
Manual filters use offline forward/backward filtering (zero phase, magnitude
|H|²), not arbitrary general-purpose noise removal.

AI Strong uses the official DeepFilterNet3 model and self-contained deep-filter
v0.5.6 Windows x64 executable in `models/` and `tools/`. No PyTorch, ONNX Runtime
or extra install is needed for this mode. It operates at 48 kHz, compensates
latency and flushes the tail. Extra suppression combines the upstream postfilter
(beta 0.05) with a stable residual-noise estimate from likely pauses. These
energy-based pause estimates are imperfect and can also affect speech. The
original/processed mix permits a gentler result. This is not speaker identity
isolation and cannot guarantee all background sounds will be removed.

Synthetic-noise SNR/MSE compare against the supplied source. For a real recording
without a clean reference, true denoising SNR is unknown. Saved float samples and
metrics retain their values; the existing player normalizes clips over full scale.

## Credits and model license

DeepFilterNet: Hendrik Schroeter and contributors, MIT OR Apache-2.0. Upstream
licenses, pinned source commit/release URLs and SHA-256 hashes are bundled in
`models/deepfilternet3/`. The official engine and model are checksum-verified.
Reference: *DeepFilterNet: Perceptually Motivated Real-Time Speech Enhancement*,
Interspeech 2023, https://arxiv.org/abs/2305.08227 .
Source: https://github.com/Rikorose/DeepFilterNet .
Pretrained AI model weights and the upstream engine are credited, not claimed as
student-trained code. The manual transforms, filters and acoustic protocol are
separate project components.

## Tests

```powershell
.\.venv\Scripts\python.exe -m pytest
```

See VALIDATION.md for results and hardware limitations.
