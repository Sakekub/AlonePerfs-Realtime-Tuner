# DidisTuningSuite 0.7.0

Native Windows x86 Honda calibration workbench and read-only Tactrix Openport 2.0 logger. This is an unsigned bench prerelease. The application and shortcuts use DidisTuningSuite. Legacy executable names, installation directory, settings location and updater contract are retained. See [Thai instructions](README_TH.txt).

## Honda Auto Scan

Park safely, turn the ignition on and close other diagnostic tools. Leave the transport on **auto**, press **F3** and confirm. Press F3 again to cancel or disconnect. Open **ECU > Honda Auto Scan / Channels** for the scan result, driver detection, software hints and manual gearbox selection.

* The default route tries physical DA11, DA10 and 7E0 in order at 500 kbit/s. The first valid RPM response wins, including zero RPM. A response alone cannot identify the vehicle make or gearbox. No broadcast sweep or VIN request is performed. A manually chosen transport is still available.
* The session follows Mode 01 capability pages through 40 hex at most, polls only 16 curated service IDs (17 decoded channels) when supported and keeps the verified RPM probe. Generic and unmapped PID polling has been removed. Previously configured channels outside this set are filtered out.
* When Mode 09 advertises InfoType 04, the scan reads the CALID list. Unknown, malformed or conflicting IDs give no software hint. Exact RNA-Y330 (MT) and RNA-Y730 (AT) associations are workshop reports. RB7-Z530 is recognized without a transmission claim. The 5AA-A07 and 5AA-A58 examples are from [Honda's US Civic software table, page 5](https://static.nhtsa.gov/odi/tsbs/2019/MC-10154474-0001.pdf).
* Software hints cannot verify installed hardware, especially after a calibration swap. Manual MT, AT or CVT selection is connection-specific. It never selects memory addresses or alters BIN files. Unconfirmed is the default.
* The 37 optional Honda reference channels use separate read-only 29-bit profiles. Saved engine references constrain the auto route to that module. DA1D is gated on manual AT selection for that connection. Compare candidate data against HDS on an isolated bench. No Honda REF scaling, address or transmission identification has been verified on physical RNA/RB7 vehicles.

## Desktop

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
