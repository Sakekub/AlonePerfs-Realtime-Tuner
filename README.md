# AlonePerfs Realtime Tuner Desktop v0.3
Windows x86 native Tk/Canvas desktop app. No browser/server required for tuning.
- Light by default; Light / Soft Gray / Dark, accent, font, map heatmap, side-panel widths and visibility, graph position. Preferences persist under LocalAppData. Windows 11 caption colors match theme; older Windows keeps native caption when unsupported.
- Tree-style map explorer; demo map keyboard entry, multi-cell selection, arrow/Shift+arrow, Enter/Tab/Esc, TSV copy/paste, Ctrl+Z, PgUp/PgDn for step +/−, I for axis-aware linear/bilinear interpolation. 2D/3D and demo cursor.
- F3 connects/disconnects OBD; R toggles CSV logging; P pauses graph only, scrub history and select displayed signals. Graph and UI render independently of prioritized serial Mode 01 transactions. Actual per-PID rate and UI loop are displayed separately; no guaranteed ECU Hz.
- Exact-source Y330/Y730 viewer, Z530 identification. Save BIN/As exports unchanged reference bytes only; demo changes export audit/CSV. No checksum algorithm, ECU flash, calibration BIN patching or RAM writes. ECU programming panel explicitly locked. Separate isolated RNA/RB7 read-only bench profile.
- Check for Updates uses authenticated GitHub CLI for private releases, downloads newer compatible installer on approval, verifies SHA-256 against release manifest and requires approval to launch. If unavailable, manual private Releases page. No stored token; no silent installation; installers unsigned.

## Install
Download the matching `AlonePerfs_Realtime_Tuner_v0.3_Setup_x86.exe` and SHA256SUMS.txt
from a successful private release. Python/Tk bundled, install official Tactrix driver separately. Close old tuner and other J2534 tools before install/connect. For in-app private updates install GitHub CLI and sign in via `gh auth login` with access to the repository.

## Tests
`python -m unittest test_tuner.py test_bench_probe.py test_desktop_model.py` and `node test_ui_logic.js`.
Windows CI additionally checks actual x86 GUI, keyboard edits, interpolation, theme switch, graph pause, installer/uninstaller and release-download hash. No actual ECU hardware or network authorization simulated as success.
