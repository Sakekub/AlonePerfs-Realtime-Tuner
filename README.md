# DidisTuningSuite 0.7.3

Native Windows x86 Honda calibration workbench and read-only Tactrix Openport 2.0 logger. This is an unsigned bench prerelease. The application and shortcuts use DidisTuningSuite. Legacy executable names, installation directory, settings location and updater contract are retained. See [Thai instructions](README_TH.txt).

## Honda Auto Scan

Park safely, turn the ignition on and close other diagnostic tools. Leave the transport on **Auto scan** and press **F3** once to start a read-only connection. The dark status panel shows progress, then **ECU Connect**, **Error** with details or **Disconnect**. Press F3 again to cancel or disconnect. Open **ECU > Honda Auto Scan / Channels** for the scan result, driver detection, software hints and manual address selection.

The workshop maps the following 29-bit diagnostic paths to controller variants. These mappings are specific to the supplied reference. They have not been established across all Honda vehicles.

| Path | Request | Response |
| --- | --- | --- |
| MT | 18DA10F1 | 18DAF110 |
| AT | 18DA11F1 | 18DAF111 |
| CVT | 18DA0EF1 | 18DAF10E |

* Auto checks all three paths at 500 kbit/s. Two valid RPM responses, including zero RPM, are required on a single path. Multiple responsive 29-bit paths leave the selection unresolved. Inspect **Scan CSV** or choose one path explicitly. The 7E0 fallback provides engine data without a transmission label. No VIN or ECU write services are requested.
* The result describes the responding controller. If swapped software also changes the diagnostic address, or the gearbox is physically converted, the observed path alone cannot establish the mechanical transmission. The displayed path is independent of CALID. A conflicting known software hint is marked **SW mismatch**.
* The session follows Mode 01 capability pages through 40 hex at most, polls only 16 curated service IDs (17 decoded channels) when supported and keeps the verified RPM probe. Generic and unmapped PID polling has been removed. Previously configured channels outside this set are filtered out.
* When Mode 09 advertises InfoType 04, the scan reads the CALID list. Unknown, malformed or conflicting IDs give no software hint. Exact RNA-Y330 (MT) and RNA-Y730 (AT) associations are workshop reports. RB7-Z530 is recognized without a transmission claim. The 5AA-A07 and 5AA-A58 examples are from [Honda's US Civic software table, page 5](https://static.nhtsa.gov/odi/tsbs/2019/MC-10154474-0001.pdf).
* The 37 Honda reference channels remain optional. **Engine REF** follows the responding path. Previous model-based selections are retired. Use **Save REF** to enable optional reads after comparing with HDS. DA1D requires explicit selection of the AT path. Reference scaling has not been checked on physical RNA/RB7 vehicles.

## Workspaces

Use **Settings → Workspaces** to choose the pages in the workspace menu, **Settings → Layout** and the **[** / **]** shortcut cycle. Switch off **Show workspace button on toolbar** to make room on the toolbar. The keyboard shortcuts still work. **Apply & save** remembers both choices. If you hide the active page, the dialog names the next available page before you save.

Keep at least one page visible. **Show all** restores the page list. Hidden layouts stay editable in Workspace Editor. Direct actions such as **Datalog → Log Analysis** remain available.

![Workspace visibility controls with two hidden pages](docs/workspaces.png)

## Desktop

Drag the divider between the map and Datalog to resize them. Fuel, Ignition and Lambda remember a shared split. Double-click to reset it or press Esc during a drag to cancel.

Hold the left mouse button at any edge or corner of the table to extend the selection beyond the visible cells. Move back inside or release to stop. With the table focused, **Ctrl+A** selects every cell, **Ctrl+C** copies tab-separated values and **Ctrl+V** pastes a rectangular block into an editable demo table. One number fills the selection. **Ctrl+Z** reverses the whole paste in one step.

The 2D, Stack and Split editors move the selection outline, highlights and 3D point while retaining cell objects and the surface mesh. Dragging, Shift selection and arrow keys share the same range. The release event immediately commits the latest selection for editing.

Startup displays initialization stages. Esc or click skips the minimum display time. Use Ctrl+F to find maps, [ and ] to switch layouts, right-click for channel options and Settings for staged appearance previews. Barlow Condensed is packaged under its [OFL license](assets/fonts/OFL.txt).

Use **R** to start or stop logging, **P** to pause the graph and **Logging > Open CSV** for saved logs. Normal stop, disconnect, the 20,000-sample limit and normal exit save a timestamped local CSV to %LOCALAPPDATA%\AlonePerfs\Realtime Tuner\Logs. Simulation recordings are labeled separately. Data stays in memory until stop. No cloud upload.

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

Run Python 3.12 x86 with Tk on Windows. Run `python -m unittest discover -v`, `python desktop.py --self-test report.json` and `node test_ui_logic.js`. The Windows workflow also tests the compiled GUI, installer, updater and uninstall. Automated tests use simulation or mock adapters. Physical ECU readback, vehicle safety and calibration accuracy are not certified.
