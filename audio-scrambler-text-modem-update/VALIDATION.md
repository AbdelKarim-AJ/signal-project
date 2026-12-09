# Current validation

132 tests passed after the Images/UI update and removal of obsolete DTLN tests.
Final label/spacing edits were cosmetic and did not change behavior.

## Image encryption

- Actual AES-GCM encrypt/decrypt with PNG, JPEG, WEBP, BMP, GIF and TIFF fixtures.
- Saved cipher PNG is loaded independently, without sender plaintext, and the
  recovered file bytes match the original exactly.
- Fresh salt/nonce/output per operation, wrong-password rejection, altered-pixel
  authentication rejection, normal/damaged-image rejection.
- Re-saving the cipher as lossless RGB PNG with different compression preserves
  recovery; decryption does not depend on PNG text metadata.
- Offscreen UI checks cover original/cipher previews, save cipher, independent
  receiver load/decrypt, save original, clearing old output on password changes,
  and disabling restored-file export after authentication failure.

## Text modem and UI

- UTF-8 Arabic, English and emoji; byte limit; fresh authenticated ciphertext.
- SECDED single-bit correction/interleaved burst correction; double-bit and CRC
  rejection; actual-tone bit errors; independent saved-WAV recovery.
- Separate synthetic channel tests: arbitrary delay, 0 dB broadband noise, clipping,
  band-pass filtering, 45 ms echo at 0.3 amplitude, sample-rate conversion and
  +/-0.1% clock drift. These are not a claim of simultaneous robustness to all
  conditions or of guaranteed real-room performance.
- Offscreen UI exercises exact-waveform local tests, wrong-password handling,
  receiver tab navigation, capture lifecycle and automatic reception by feeding
  generated tones through a fake microphone InputStream callback.
- The new three-tab layout and both image tabs were visually inspected.
- Physical speakers/microphones, OS processing and actual two-laptop acoustic
  transmission were not available on this host and still need user testing.

## Voice and file regression

- Existing transforms, audio scrambling/float-WAV recovery, stability editor,
  watermarking, voice controls, M4A/AAC/ALAC decoding and invalid-file cases passed.
- AI Strong's Windows subprocess wiring and bundle hashes are checked; actual
  inference uses the official same-release Linux QA engine on this Linux host.
  Windows binary execution/live audio hardware are not exercised here.
- Manual filtering and the residual-noise speech/pause/speech regression passed.
  The obsolete DTLN entry and assets are excluded from the current full package.

## Test environment

Qt runs offscreen. A test-only sounddevice import stand-in exposes the same stream
surface because this host lacks PortAudio; tests replace streams with FakeStream.
This substitution is NOT included in application code. Actual codec and crypto
libraries are used. Model/software-channel success is separate from user hardware
and subjective audio quality.
