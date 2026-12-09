AUDIO SCRAMBLER — AI STRONG V2 / PAUSE STABILITY

No new pip install is needed for this update on Windows 64-bit.

1. Close the app. Extract this ZIP to a separate folder.
2. Copy ALL contents of audio-scrambler-main into your existing project folder.
   Replace matching files and include BOTH models and tools folders.
   Keep your existing .venv folder and project interpreter.
3. Run run.py.
4. Record or open speech with background noise.
5. Open Cleanup: AI Strong v2 — DeepFilterNet3 is already selected.
6. Leave Add white noise and Add 50 Hz hum OFF for an actual noisy recording.
7. Keep AI/original mix at 100%, then press Clean voice — AI Strong.
8. Listen to Filtered (not Source or Input).
9. Save filtered WAV or Use filtered audio -> Encrypt.

Extra noise suppression is ON by default. If speech sounds too processed,
turn it OFF and apply again, or lower the AI/original mix.

The old DTLN model remains in the menu for comparison. AI Strong uses a different
model and its official offline engine. It reduces background noise; it does not
choose your voice among people speaking at the same time. Results vary by input.
Do not test using only the musical demo: the AI targets speech, not music.

You must copy tools/deep-filter.exe as well as the models folder. Run the same
run.py inside the folder you updated. The result text must say
AI Strong v2 / DeepFilterNet3 so you can verify the new model ran.

V2 adds stable residual-noise suppression using likely pauses in the recording.
Keep Extra suppression + pause stability checked and Mix 100% to test it.
