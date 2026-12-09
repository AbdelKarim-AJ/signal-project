M4A SUPPORT + AI STRONG V2 PATCH

1. Close the app.
2. Copy the contents of this patch into your existing project folder (next to
   run.py). Replace matching files. Keep .venv, models and tools folders.
3. In the PyCharm Terminal at the project folder run once:
   .\.venv\Scripts\python.exe -m pip install -r requirements-m4a.txt
4. Run run.py. Open file now accepts .m4a, .mp4 audio and .aac recordings.

This optional package bundles FFmpeg, so the install downloads its binary once.
If FFmpeg is already on PATH no additional installation is required.
M4A is decoded locally to mono 48 kHz samples; the original file is unchanged.
This patch also includes the previous AI Strong v2 pause-stability changes.
It requires the previously installed full AI Strong project (models and tools).
Recording limits remain 60 seconds / 50 MB. Encrypted output remains WAV.
