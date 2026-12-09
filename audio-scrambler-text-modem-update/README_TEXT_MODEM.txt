TEXT MODEM UPDATE — ONE LAPTOP OR TWO

1. Close the app. Copy this update's contents into the existing project folder,
   next to run.py. Replace matching files. Keep .venv, models and tools folders.
2. In the PyCharm Terminal at the project folder, run once:
   .\.venv\Scripts\python.exe -m pip install -r requirements-text.txt
3. Run run.py and open TextModem in the left sidebar.
4. Type a short message and password; press Build encrypted signal.
5. For your one-laptop demo, press Test locally — no microphone.
   Scroll down to Receiver to see the recovered message.
6. Send through speakers plays the same waveform. To use two laptops, enter the
   same password on the receiver and press Listen with microphone BEFORE playing
   Send on the sender. The receiver decodes automatically when a full packet arrives.

The one-laptop software test does not need a microphone, second laptop or network.
It processes actual signal samples, not a direct text copy. Physical two-laptop
reception is implemented but still needs checking on your devices/in your room.
OS echo cancellation/noise suppression can remove the modem tones.

Use short messages: maximum 128 UTF-8 bytes (Arabic typically ~64 letters).
A short message can take 8-26 seconds to transmit due to encryption/framing/FEC.
A wrong password produces an authentication failure, not the original message.
The text tones bypass speech-cleanup/AI filters.

This is a cumulative source update. It keeps AI Strong v2 and M4A support.
The original AI Strong full project's models/tools must already be present.
Optional M4A and older DTLN dependencies are not needed to use TextModem.
