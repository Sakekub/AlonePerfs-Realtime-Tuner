# AlonePerfs Realtime Tuner v0.1
Windows x86 installer for Tactrix Openport 2.0 / J2534. ECU connection is read-only;
the calibration editor is simulation-only. No flash or RAM write support.

## Build using GitHub Actions
- Open **Actions → Build Windows Installer → Run workflow**.
- Open **Releases** and download `AlonePerfs_Realtime_Tuner_v0.1_Setup_x86.exe` and `SHA256SUMS.txt` from the completed build's private pre-release.
- Run the installer. Python is bundled; no Python installation needed.
- Install the official Tactrix J2534 driver separately if it is not already installed.

The installer uses per-user installation, Start menu, optional desktop shortcut,
and a standard uninstaller. Setup is not digitally signed. Check its SHA-256
against the checksum uploaded to the same private release. Each build has a distinct pre-release tag.

## Tests
`python -m unittest test_tuner.py`
`node test_ui_logic.js`

The CI runs unit tests, checks the x86 PE header, launches the packaged program
on Windows, tests localhost API, then installs, smoke-tests and uninstalls
the installer. It cannot verify a real ECU or physical Tactrix.
