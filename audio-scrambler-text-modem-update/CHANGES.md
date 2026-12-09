# Change report: fewer tabs, and Steps as its own program

Date: 2026-12-09

## Summary

The desktop app now has four tabs instead of nine. The Steps screen moved into a
separate program, `steps.py`. The Filter, Hidden, Analysis and Images tabs were
removed.

| Tab before | Now |
|---|---|
| Cleanup | In `run.py` |
| Encrypt | In `run.py` |
| Decrypt | In `run.py` |
| TextModem | In `run.py` |
| Steps | Separate program: `steps.py` |
| Filter | Removed |
| Hidden | Removed |
| Analysis | Removed |
| Images | Removed |

## How to run

```powershell
.\.venv\Scripts\python.exe run.py      # Cleanup, Encrypt, Decrypt, Text Modem
.\.venv\Scripts\python.exe steps.py    # Steps only
```

No new dependencies are needed.

## What changes for users

- The two programs do not share a recording or a password. To look at the stages
  of a recording, open or record it again in the Steps program.
- The Steps window has no sidebar. It keeps the Record, Open file, demo sound and
  drag-and-drop controls.
- Encrypting no longer copies the key's poles and zeros into a Filter editor,
  because there is no editor. The Encrypt tab still shows the pole-zero chart and
  the filter response.
- Image encryption is no longer available from the interface.
- The description on the Cleanup tab no longer mentions the Filter page.

## Changes by file

| File | Change |
|---|---|
| `steps.py` | New. The Steps screen and the code that starts its window. |
| `desktop/window.py` | The window takes its list of screens, starting screen and title as arguments, so both programs use it. The sidebar is hidden when there is one screen. Image drag-and-drop was removed. `encrypted_ready` no longer takes zeros and poles. |
| `desktop/screens.py` | Removed the Steps, Filter, Hidden and Analysis classes and the imports only they used. |
| `desktop/images.py` | Deleted. |
| `tests/test_steps.py` | New. The Steps test, now run against the stand-alone window. |
| `tests/test_desktop.py` | Removed the tests for the removed screens, and moved the Steps test out. |
| `README.md` | Updated the page table, removed the Images section and added how to start `steps.py`. |

The encryption and audio code in `scrambler/` is unchanged.

## Test results

Run on Windows with Qt off screen.

| | Passed | Failed | Skipped |
|---|---|---|---|
| Before | 132 | 8 | 6 |
| After | 123 | 8 | 6 |

Nine fewer tests pass because the tests for the Filter (2), Hidden (5),
Analysis (1) and Images (1) screens were removed with them.

Both windows were also built off screen to check their tabs. They were not
checked by eye on a display.

## Known issue: AI Strong denoiser

The 8 failures happened before this change too. They are in
`tests/test_denoise.py` and `tests/test_strong_denoise.py`. The code expects
`models/deepfilternet3/` and `tools/deep-filter.exe`, and neither folder is in the
repository. Without them the AI Strong mode on the Cleanup tab, which is the
default mode, reports that its files are missing. The manual filters do not need
them.

## Left in place

- `scrambler/image_crypto.py`, `scrambler/watermark.py` and
  `analysis.benchmark` are no longer used by the interface. Their tests remain,
  and `try_watermark.py` still uses the hidden-message code.
- The editable mode of the pole-zero chart in `desktop/charts.py` is now unused.
- `PLAN.md`, `VALIDATION.md` and `README_IMAGES_UI_UPDATE.txt` still describe the
  earlier set of tabs.
