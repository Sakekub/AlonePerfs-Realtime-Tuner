# AlonePerfs Realtime Tuner Desktop v0.2
Native Windows x86 desktop (Tk widgets and Canvas), no browser or localhost
service in the installed app. Direct in-process J2534 worker keeps ECU requests
off the UI thread. No ECU memory writes, flash or calibration changes.

- Dark dashboard, 2D heatmap and 3D view, range edits/undo for simulation only.
- OBD Mode 01 read-only telemetry and bounded session CSV recording.
- Exact-hash Y330/Y730 candidate map viewer; Z530 original identification.
- Separate RNA Y330 / RB7 Z530 read-only RAM Bench probe dialog.
- Legacy browser source remains in repository for development history, but is
  not the desktop entry point or bundled HTML.

## Install
Download `AlonePerfs_Realtime_Tuner_v0.2_Setup_x86.exe` and `SHA256SUMS.txt`
from the completed private GitHub release. Python and Tk are bundled. Install
the official Tactrix Openport 2.0 J2534 driver separately. Setup is unsigned.
Open the desktop or Start menu shortcut; close all other J2534 tools.

## Tests
`python -m unittest test_tuner.py test_bench_probe.py test_desktop_model.py`
and the legacy offline JS test. GitHub Actions tests the actual x86 GUI on
Windows, editing/undo, 3D, telemetry, bench window, installer and uninstall.
Tests do not establish physical ECU compatibility, writable RAM, or real-world speed.
