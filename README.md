# AlonePerfs Realtime Studio — v0.6.5 LOG ANALYSIS CONTEXT MENUS — WINDOWS BENCH PRERELEASE

Native x86 Windows desktop. No browser or localhost required. Experimental bench prerelease; no real ECU programming.
Upgrade via Settings > Updates or download the matching x86 Windows installer and SHA256SUMS.txt from GitHub Releases. The installed application retains preferences in `AlonePerfs/Realtime Tuner`. Automatic update checks/downloads are enabled by default; unattended installation remains opt-in, only when idle and no unsaved workspace or ECU connection exists. Installers are unsigned; SHA-256 checks integrity, not publisher authenticity.

Development lineage: rebuilt from public v0.5.5; the unpublished v0.5.6 source was unavailable. Subsequent development drafts through v0.6.5 are included; this is not an exact restoration of v0.5.6. No private firmware or calibration BIN is included.

## Run from source
1. Unpack to a separate folder, install Python 3.12 x86 for Windows (with Tkinter).
2. In the extracted folder: `py -3.12-32 desktop.py`. Alternatively use `python desktop.py` if that command uses an appropriate Python environment.
3. Use the workspace dropdown for Fuel, Ignition, Lambda or Logging, or press [ / ]. Use the table dropdown for Low/High or target map. Click **Studio** in the top menu. Load simulation to explore the tabs; values are synthetic and not suitable for a real calibration.
4. Use Back to tune to return to the inherited native tuning workspace.

The official Tactrix Openport J2534 driver is separate. Using the physical interface is experimental and only intended for verified, isolated ECU bench environments. Do not use this prerelease to flash or tune a running engine.

## v0.6.5 — Log Analysis context menus
- Parameters is a readout only: flat channel name and cursor value, colored consistently with the trace. No checkbox; clicking on a value does not change graph visibility.
- Right-click a parameter or a plotted trace to show/hide that signal, show only that signal, choose channels, or hide all graphs. Right-click the parameter panel background or press Shift+F10 to open the channel-selection menu.
- Choose graph channels opens a searchable pair of Available parameters / On graph lists with Show and Hide actions (double-click also works). All recorded parameter values remain visible even if their graphs are hidden.
- Follow recording is an explicit ON/OFF button, not a checkbox. Selection, including an intentionally empty graph selection, is retained across a theme rebuild.
- Verified 104 unit tests, Log Analysis context-menu behavior, catalog and Track Hybrid regression smoke tests, and native Full HD simulation. No change to ECU communications, calibration data, RAM or flash programming. Windows installer tests run in GitHub Actions before publishing. Physical ECU validation remains pending.

## v0.6.4 — CAN parameter catalog & acquisition
- Standard read-only Mode 01: 77 decoded PID requests / 102 fields. Discover supported PID bitmap pages 00–E0 following continuation bits only; query every advertised PID, store raw hex for unmapped PID responses, no guessed conversion. RPM is independently probed; if bitmap discovery fails only confirmed RPM is polled.
- Honda Mode 22: 37 reference fields from the AlonePerfs Civic/City PID-DID PDF (DA11, DA10, DA0E, optional DA1D and DA60). Explicit opt-in under ECU > CAN parameters / Honda profiles; 29-bit CAN only. One engine module reference at a time; no blind manufacturer DID scan, no security access or diagnostic-session change. These layouts are NOT validated on RNA-Y330/RB7-Z530 and are labeled REF in the runtime, graphs and CSV.
- Bounded classic-CAN ISO-TP reassembly with physical-address flow-control, correct responder ID, prefix/sequence and length checks. Short replies are not padded. No ECU RAM/Flash writes.
- Native CAN catalog: search/filter, response status, actual measured channel Hz, raw payload, export inventory CSV. New channels selectable in Graph Groups, Runtime, and Log Analysis; graph group limits 24 channels/24 groups; rendering independent from acquisition.
- Per-request event queue, exact timestamp, request ID, fresh field names and raw response in the recorded CSV. Display holds only time-bounded latest values. Live rate depends on the ECU, selected protocol, supported PID count and request latency. Up to 20,000 recorded event rows per recording, previously existing cap.
- Unmapped PID data are raw bytes only; no automatic Honda-specific decoding of undocumented signals or arbitrary broadcast CAN frames. Additional exact-calibration HDS traces and trusted definitions are needed for injector PW/duty, actual cam/knock retard and any other unsupported proprietary signal.
- Validation uses synthetic CAN frames and a mock J2534 driver only. Physical Openport/vehicle hardware validation remains pending.

## v0.6.3 — Graph group polish
- Replaced graph-group checkbox rows with native, color-coded signal cards and on/off switches. Full-card click, Space/Enter keyboard operation, hover and focus states, live count and Select all / Clear actions. All group configuration behavior is preserved.

## v0.6.2 — Custom display
- Datalog **Groups** editor adds, duplicates, removes, names and reorders up to 24 groups, each with arbitrary supported numeric channels; the same channel can appear in different groups. Common time window, native units when all channels have identical scale and units, clearly labelled normalized % otherwise. Scroll for additional groups; only visible groups are projected. Existing Auto / Stacked / Overlay modes remain available. Graph display scale is not an ECU limit.
- Runtime **Options > Runtime designer** creates and reorders up to 12 named tabs with independent widget order, channel, display type and size (Small / Medium / Large). Gauge, Horizontal bar, Vertical bar, Digital, Parameter, Status. Status is reserved for categorical signal(s); unsupported/missing values remain absent. Right-click a widget to customize it. Switch tabs from the Runtime header. The original Parameter List and Hybrid styles remain.
- Custom definitions and selected tab persist across restart in the application preferences; no calibration, CAN communication, sample acquisition or writing logic changed. Layout screenshots are simulation only. Run `python tools/custom_display_smoke.py`; physical ECU hardware validation is still pending.

## v0.6.1 — Track Black
- New default for fresh settings: pure black (#000000) calibration canvas, 3D surface background, live Datalog, and recorded Log Analysis. Dark neutral panel surfaces preserve readable contrast. Previous Track Hybrid and Light themes remain selectable in Settings > Appearance. Existing saved theme choices are preserved.
- Map cell colors, yellow trace, compact sizing, and all ECU restrictions remain unchanged.

## v0.6.0 — Compact workbench
- Fuel / Ignition / Lambda open with a compact table above an interactive 3D surface, explorer left, independent stacked signal plots right, and compact Runtime below. Users can collapse panes and save custom layouts. Existing custom geometry is preserved; only the exact built-in legacy layouts migrate.
- Cells no longer stretch to fill the pane. Default size is approximately 48 × 22 screen pixels at 100% scaling, with font-aware minimums and independent Cells 75/100/125/150% control. The 2D, Stack, Split and 3D views remain selectable.
- Native-unit stacked graph lanes share a time window and retain their canvas trace objects. Signals > Graph layout supports Auto, Stacked and Overlay; a cramped graph falls back to normalized overlay rather than overlapping lane labels.
- Verified native GUI on an Xorg Linux test display at 1920×1080 (both 20×10 and 20×20), and resize to 1366×768. No connected ECU, no hardware writing, no Windows installer or published update. Run `python tools/workbench_smoke.py`.

## v0.5.9 — Compact Full HD (prior draft)
- Designed for 1920×1080. Smaller titlebar, command strip, buttons and default fonts; Settings > Appearance > Interface density (Compact FHD / Comfort). Existing font and map-font controls remain adjustable.
- Built-in Fuel/Ignition/Lambda workspace allocation changed from 3/6/3 to 2/8/2 docking rows (runtime/table/graph). All 400 cells of the 20×20 SD demo fit in the native FHD test.
- Runtime **only** offers Parameter List and Hybrid. Parameter List is a compact left-label/right-value row layout. Hybrid adds an RPM hero with a display-only 0–9000 rpm scale, with other chosen channels in a flat row list. The retired Digital/Bar/Compact tile styles migrate to the nearest new layout. Right-click or Options to switch and choose signals. When RPM is deselected, Hybrid uses the list.
- Previous custom dock geometry and chosen channels are preserved. No ECU, calibration, or checksum behavior altered by this UI revision.
- Native GUI smoke checked 1920×1080, 1920×1040, 1366×768 and 1150×690 plus simulated 125% Tk scale; not validated against Windows hardware. Run `python tools/compact_smoke.py`. Screenshots use simulation.

## Track Hybrid
- New graphite / blue theme, with contrasting colorful calibration cells and yellow map trace. Existing Light/Soft Gray/Dark themes are retained.
- Fuel, Ignition, Lambda and Logging are separate workspace pages; Low/High are chosen inside the family. Exact-stock formats without a defined family are not guessed. The workspace dropdown is on the main toolbar and [ / ] cycle pages.
- 2D, Split (editable demo table + rotating 3D) and full 3D. Map size/format, trace delay, keyboard edit, interpolation, 3D surface and panel dragging remain available. Runtime right-click or Options selects channels and Parameter List / Hybrid presentation (updated in v0.5.9). Bar scales are display-only, not calibrated sensor limits or warnings. Runtime and Datalog can collapse, and restore in Settings > Layout. The permanent log footer is hidden; P pauses/resumes and recorded-log controls are in Datalog / Logging.
- Logging is an embedded page, not a separate main window. Open CSV, follow current recording, seek cursor, navigator, zoom, channel list with live cursor values, min/max/average and playback. Moving among workspaces preserves loaded log and selection during the session, including appearance rebuilds. Current recording can continue while viewing; pressing P changes review/follow, not recording.
- **Axes** edits the demo table RPM/MAP breakpoints without resampling cells, including Undo and audit. The actual BIN workflow is separate: Tools > Bind / export BIN axes. See AXIS_DEFINITION.md. It is a guarded offline editing mechanism using a user-reviewed definition; no address discovery or validated Y330/Z530 definition is included.

## Available
- **Mixture / Knock:** load existing recording or CSV; RPM x MAP analysis, Lambda error, bounded review suggestions, sample hits, and Knock retard heatmap. Empty/invalid samples remain empty. Reviewed correction can only be applied to nonblank, compatible **demo-only** fuel tables. No hardware control.
- **Map compare:** compare compatible axes, inspect before/after deltas, smooth selected demo cells, batch edit and single batch undo. Does not edit unknown ROM bytes or infer axis addresses.
- **Devices / Dyno:** read external CSV, align with recorded data using explicit relative time offset + tolerance (no interpolation), convert recorded AFR with operator-provided stoichiometric basis, decode offline classic CAN capture using explicitly verified byte layout, and plot recorded RPM, torque and power. No live device driver, live Dyno or wideband connection, and no CAN transmit. Simulation data is clearly marked, including derived exports.
- **Projects:** local SQLite project index and SHA-256 content archive; import stock BIN, modified BIN, recording and audit files, browse versions, verify and export separate copies. Back up the local workshop folder yourself.
- **ECU programming:** inherited exact-stock preflight, experimental J2534 identity/CVN and two-pass read on isolated bench; optional voltage snapshot, bounded read evidence, backup export. Offline file partitions, FF-prefix warning, SUM8-only draft review and external expected checksum-output comparison. Full/changed virtual file readback and rollback rehearsal only; the 16 partitions are linear file ranges, not verified physical flash sectors. SUM8 and CVN are not proof of flash authorization. Actual erase, write, emergency recovery and RAM tuning are locked; none were validated on an ECU.
- Includes inherited demo profiles RNA-Y330 and RB7-Z530 SD Direct PW (16-bit, 20x20), plus the stock-map demo (8-bit fuel/16-bit ignition). Demo address/scale candidates, not verified map definitions. No real BIN supplied. The new offline axis binding is available, but exact Honda RPM/MAP offsets/scales and SHA-pinned definitions still need independent validation. RAM addresses, physical flash protocol and ECU write/recovery remain unverified and locked.

## CSV input
UTF-8 CSV with `elapsed_s` (seconds from recording start, chronological) or supported time/stamp header. Available analysis channels:
`rpm,map,tps,lambda,lambda_target,knock,afr,injector_pw,injector_duty,fuel_pressure,oil_pressure,oil_temp,egt,ethanol,torque_nm,power_kw,power_hp,dyno_rpm`.
MAP/pressure in kPa absolute (verify source), angles in degrees, TPS/ethanol/duty in percent, temperatures in Celsius, PW in ms, torque in Nm. Import the correct signal units beforehand. A source label of `simulation` denotes artificial data. No target Lambda means no mixture suggestion. Align external and base logs by their respective recording-start times plus an explicit external offset in seconds; unmatched points remain missing. Offline CAN capture: `elapsed_s,can_id,data_hex`; ID is hexadecimal, bytes contain a classic CAN frame. Do not invent decoder definitions.

## Validation
`python -m unittest discover -v` (104 tests); `node test_ui_logic.js` (legacy test); `python tools/engineering_smoke.py` (desktop GUI smoke requires a screen). Tests use synthetic fixtures/mocks; native GUI tested in a Linux display environment, not Windows/Tactrix hardware. A native extended regression is available via `python tools/track_smoke.py`. Controlled native self-test `python desktop.py --self-test result.json` measured about 60 FPS and 60 Hz simulation on the Linux test display; these are not Windows or Tactrix rates. The Windows installer is unsigned. The existing release updater is enabled with this bench prerelease; source tests and the Windows build workflow validate packaging, not actual ECU communication. No ECU firmware is included.
