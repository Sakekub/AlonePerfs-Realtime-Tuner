# DidisTuningSuite

## Windows downloads

- [2.0 Preview 30 for Windows x64](https://github.com/Sakekub/AlonePerfs-Realtime-Tuner/releases/tag/didis-v2.0.0-preview.30) also appears under **Settings → Check for updates** on Preview 23 or later. It adds a 15×15 Throttle Plate view, protected RB7 originals, read-only U920 Paddle TCM review and Service Mode. For protected resources, request a service code from the owner. Existing Preview 29 keys require re-entry on each use.
- **1.x Setup** users can update to **1.0.6**, restart and choose **Settings → Updates → Install Preview 30 (x64)** on a supported Windows x64 PC. The two applications install separately. The 1.x installer verifies Preview 30 against the published SHA-256 before launch.

Save your work, stop logging and disconnect the ECU before installing. Both are unsigned test releases. ECU writes are disabled. Online program activation is not enabled.

## 1.x features

Windows x86 public test release. Update through the existing in-app update feed. The setup installer retains the same application directory, shortcuts and local settings.

- Table-specific display precision: compact speed/TPS limits, percentage, MAP, AFR, Lambda and voltage values; exact raw counts, existing scale formulas and draft encoding are retained.
- Explorer cleanup: the legacy `Civic FD RNA-Y340` read-only review folder is hidden in the main explorer and search for every supported RNA; descriptor records and audit links are unchanged.
- Calibration: separate **Live Table** group (Injector PW, Ignition Timing, Lambda Measured), with no duplicate native Ignition/Lambda map entries in RNA MapPack.
- Import ordinary WinOLS KP files into grouped offline editor, including 8/16/32-bit formats; exact native aliases appear once in the main explorer.
- Ctrl+O opens a full external BIN, Ctrl+S saves a draft, Ctrl+Shift+S saves a new BIN for supported, editable tables. Original files are not overwritten. Checksum correction is not included.
- Ctrl+H opens read-only Hexdump of an external BIN. Ignition uses 0.1° where verified.
- Windows native caption and taskbar minimize/restore.
- RNA Phase 6 applies audited KP scaling for exact ORIs: 397 signed-axis candidates across the eight references, inverse AFR, Lambda candidate 128/raw, and conflicts explicitly flagged. New review maps remain read-only; native Lambda retains raw-count draft compatibility. Unknown axes stay raw.
- RNA Phase 5 descriptor definitions are a read-only ORI review catalog, not an automatic mapping for unverified MOD/SD files. The verified definition-only catalog is bundled as an AES-GCM encrypted asset. Exact supported ORIs load it automatically; a short MapPack Found / Loading notice confirms detection.

## Private library (existing authorized resource users)
Use **File > Import Library ZIP** and select your private expanded Library ZIP (the 0.7.43 private ZIP or 1.0 private collection kit works without extracting it). This import is needed only for the private protected BIN collection, not for MapPack definitions. A verified 12-record legacy collection can upgrade to the 16-record expanded collection while retaining its records. The public installer includes no private firmware, private KP or collection enrollment ticket. The bundled MapPack key is included for offline automatic access; encryption is protection against casual copying, not reverse engineering. The private resources are authenticated, stored under the application directory and bound to the Windows account.

## Safety and scope
SM2/Openport J2534 monitoring, offline editing and read-only review only. No new ECU write permissions. Real RAM/Flash remains locked. No live hardware verification is claimed. An unsigned public test release is not a validated flashing tool. Save drafts, stop logging and disconnect before updating.
