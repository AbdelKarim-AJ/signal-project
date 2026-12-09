IMAGES + TEXT MODEM UI UPDATE

1. Close the app.
2. Copy all contents of this update into your current project folder, next to
   run.py. Replace matching files. Keep your .venv, models and tools folders.
3. Run run.py using the existing interpreter.

No new packages are needed if your TextModem already worked.
Both TextModem and Images use the cryptography package you installed earlier.
For a new environment, install requirements.txt and requirements-text.txt.

CHANGES
- The old DTLN Auto Denoise option was removed. AI Strong v2 remains.
- TextModem now separates Write and send / Receive / Signal details into tabs.
  Local-test results switch directly to Receive. Graphs stay in Signal details.
- Images encrypts a photo into a standalone colored-noise PNG and restores the
  exact original image with its password.

IMAGES QUICK START
Choose image -> password -> Encrypt image -> Save encrypted PNG.
On Receiver: Open encrypted PNG -> same password -> Decrypt image -> Save original.
Try receiver on this laptop stages only the encrypted PNG for a local demo.
Transfer the encrypted PNG AS A FILE without resizing or JPEG compression.
Images are transferred as files, not as audio.

The full new project no longer contains the DTLN module/model. Applying the small
update removes it from the app; old unused DTLN files may remain in your existing
folder but are not imported or used. The existing AI Strong model is unchanged.
