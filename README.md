# AlonePerfs Realtime Tuner Desktop v0.5
Native x86 Windows desktop without browser or localhost. Modern masthead with optional borderless titlebar, custom controls, real File/Edit/ECU/Datalog/Tools/Settings tabs; toggle native titlebar in settings if needed. Light/Gray/Dark with persistent layout.
- Demo starts with RNA Y330 SD Direct PW Low/High 16-bit 20×20. RB7 Z530 SD and separate stock Fuel 8-bit profile available. Actual locked archive axes, blank zero values; candidate scaling only; no firmware writes. Edit with keyboard, PgUp/PgDn step, I interpolation, CSV, undo and 2D/3D. Adjustable map trace delay 0–2000 ms, color and 100–5000 ms trail; simulation only.
- F3 read-only connect/disconnect, R record, P graph pause/review, select signals. Real sample rates not measured.
- ECU tab: exact-stock preflight, full-file offline SUM8 verify/correct draft, experimental physical J2534 ISO15765 CALID/read probe and two-pass full read only if the probe succeeds. Recovery backup review, no recovery execution.
- Both stock files match SUM8 zero; only byte 0x8400 correctable, new filename suffix _SUM8_UNVERIFIED_FLASH.bin and report. No proof of other ECU checksums/CVN/signatures. Firmware patching, write ECU, and RAM write remain locked. See bench/FLASH_PHASE3.md.
- Settings → Updates checks public GitHub releases at start and every 30 minutes when idle, downloads and validates SHA-256, then offers installation and restart. Optional hands-free install when idle and no log, BIN or edited map is open. No GitHub CLI or account needed. Unsigned; SHA-256 is integrity checking, not code signing. Official Tactrix driver installed separately.

Settings → Workspace editor: drag and resize non-overlapping panels on a 24×12 grid; choose presets, save named layouts and select telemetry values. Apply & save persists the arrangement.

Source tests: python -m unittest test_tuner.py test_bench_probe.py test_desktop_model.py test_flash_preflight.py test_update_layout.py
Windows CI checks x86 GUI, SD maps, ribbon, trace, themes, demo edits, locked programming and installer roundtrip. No actual ECU contacted by CI.

## Studio v0.5.1
- Tuning / Datalog / Dyno / Wide map / Full table quick pages.
- Responsive runtime board with width-based columns, minimum tile height and vertical scroll; values never intentionally squeezed below their font.
- On migration, active custom layout is saved as Previous layout (when room is available) and balanced tuning layout opens instead. Existing named layouts remain.
- The tables, graph, demo and ECU read/write safety gates are unchanged; no actual ECU write support.

## v0.5.2 smooth graph
- Time-based 5/10/20-second live/review plot; 30/45/60 FPS display target (actual graph FPS shown separately from ECU rates).
- Retained native canvas traces, cached axes, bounded visible history, display-only peak-preserving thinning. No graph smoothing or fabricated/extrapolated samples; Datalog raw values unchanged.
- Source and installed native tests exercise all 11 channels and report measured frame cadence and render timing (simulation, not hardware).

## v0.5.3 workspace tuning
- Map adjustment bar and selection summary hidden by default; right-click the map or Edit → Map tools to show them. Keyboard editing and CSV remain available.
- Click 3D or 2D at the top of a table. Drag the 3D surface to rotate, wheel to zoom, double-click to reset. 3D is a preview of the current offline/demo table.
- Drag visible panel headers directly onto compatible panel slots to exchange positions, or into free space. Drop targets that cannot fit are rejected; Edit layout remains available for resizing. Custom layout is saved automatically.
- Trace uses full-cell highlighter fill and contrasting text; the existing color, delay and trail settings are retained. Fresh preferences use vivid yellow.
- Connection state and write lock share the workspace tab row; details move to the footer. Hardware write gates and sampling stay unchanged.

## v0.5.4 workspace navigation & log analysis
- Hide the separate workspace preset row. Choose presets, Custom and saved layouts from Settings → Layout; the same menu opens Workspace editor.
- Press `[` / `]` for previous / next layout, wrapping at either end. Shortcuts do not intercept text entry. Preserve the last Custom arrangement across layout switches and restarts.
- Keep connection status and the RAM / FLASH LOCKED warning on the primary tab strip.

- Datalog → Log Analysis opens a separate non-modal native Windows window. Review a recording independently, optionally follow new recorded samples, or open an AlonePerfs CSV (old ISO-stamp and new elapsed_s exports). Stacked tracks show actual recorded units, selectable channels, visible-range min/max/average, synchronized sample cursor and digital values, overview pan, wheel zoom, and timed playback. Missing signals stay absent; no invented AFR, fuel pressure, or injector data. CSV parsing only accepts supported numeric signal names and timestamp columns.
- Toolbar: OBD2 Connect/Disconnect (F3) and LOG Start/Stop (R), with the connection and update/rate display in the tabs. No separate status footer.
- Collapse Calibration Explorer from its header; restore via Maps or Settings → Layout. Map header shows dimensions and bit format.
- Display-only analysis. No changes to ECU sampling or RAM/flash write locks.

## v0.5.5 compact dropdown toolbar
- File, Edit, ECU, Datalog, Tools and Settings open native dropdown menus on click. The permanent command ribbon is removed; commands no longer displace the workspace. Escape or clicking away dismisses menus.
- Settings → Layout is a nested menu; previous/next layout shortcuts are unchanged. OBD2, transport and LOG controls stay visible in the toolbar. Live rate/update and lock badges stay visible in the integrated masthead.
- Existing command availability, hotkeys and read-only hardware interlocks remain unchanged.
