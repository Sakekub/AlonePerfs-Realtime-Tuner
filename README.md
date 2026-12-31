# DidisTuningSuite 0.7.37

Open a full BIN with Ctrl+O, then choose File > Import MapPack (.kp) to browse unprotected WinOLS map packs (292 or 859). The Calibration sidebar keeps the original folders. Search for 8-bit, 16-bit or 32-bit and select a table to edit a local draft. File > Browse MapPack compares raw and scaled values in the original BIN. Protected library files retain their existing table restrictions.

The grid and 3D editor show up to three decimal places. The selection shows the raw value so small changes remain visible. Ctrl+S saves a draft at the original precision. Reopen the same BIN and KP before loading the draft. Editing a MapPack leaves the original files and ECU unchanged.

The public installer contains no firmware or enrollment key. Use File > Import Library ZIP once with your original private 0.7.33 resource ZIP. Only the two data entries are read. The app verifies all 12 calibrations and stores an encrypted collection in assets beside the executable, bound to the current Windows account. Keep the original ZIP private. Open tables from File > ORI Library or Speed Density. Ctrl+O still opens external full BIN files.

Uniform numeric maps use the palette midpoint. Empty samples keep the dark background. Read-only J040 comparison maps use the file’s RPM and MAP axes after descriptor validation. Invalid axis sequences use indices without a trace.

Windows x86 public test release. This update keeps the existing startup and in-app update process. The Thai Tips guide and DTC preview use local examples. No activation server is required by this public build.

File groups map, edit audit and axis exports. ECU groups ORI comparison, firmware and RAM Bench. Engineering Studio is under Datalog. The toolbar lists secondary layouts under Workspaces.


## BIN identification

Open a full 1 MiB BIN with Ctrl+O. The application reads the SW number from the calibration area, then compares the exact local original for that SW or falls back to its catalog SHA-256. ORI BIN denotes an exact match. MOD BIN denotes any difference, including potential corruption. NO ORI appears when an application SW can be read but has no reference. Unsaved edits and saved drafts never change this file badge.

RNA Y330, Y710, Y730, Y750, Y820, Y830 and Y840 read 20 RPM and 10 absolute MAP breakpoints per table from the selected file. Each table uses its own descriptor. Pressure uses 0.0133 kPa per count. Unordered breakpoints retain index labels. J040 edits and offline RAM simulation require the exact original. Modified J040 tables are read only and require the expected descriptors and axes. The file information view remains available for unsupported layouts. The badge does not establish flash readiness.

## J040 offline RAM simulation

Disconnect, open the exact supported J040 original using File → Open BIN, then choose Ignition Low or High → Sim RAM → Start offline RAM simulation. The simulator copies both draft tables into a local 800-byte buffer. Edits in 0.1° steps and Undo update the simulated readback. SIM ON → Verify both tables checks all 400 cells. Reset both to BIN also changes the draft and can be undone. Stop simulation keeps the draft and enables F3 again. Save the draft with Ctrl+S.

Use SIM ON → Replay RPM / MAP CSV to trace a local recording with time or elapsed_s in seconds, rpm and map in absolute kPa. Enable Trace to see the cursor. Playback follows the selected table and does not infer cam state or actual ignition timing. No customer recordings or firmware are bundled. There is no ECU RAM or flash write path in the simulator.

The connected banner beside Tips shows only the ECU software number, or an em dash when unavailable.

## J2534 adapter

Open **ECU → J2534 adapter** while disconnected. Install the Windows x86 J2534 04.04 driver supplied by the manufacturer. Choose **Scanmatik SM2 / SM2 Pro USB** and **Save**, close any other diagnostics applications and use **F3**. The device list detects registered drivers only. Actual communication starts when you connect. SM3, Bluetooth and Wi-Fi profiles are excluded.

Auto keeps Openport first when both drivers are installed. Select SM2 explicitly to use it on a PC with both drivers. A failed open never tries another device. Settings/J2534.json stores only the adapter preference. The same selection applies to existing CAN logging, identification, and read-only bench paths. Mock driver tests do not establish hardware compatibility. No new ECU profiles or write functions are added.

[Scanmatik driver guide](https://scanmatik.ru/downloads/SM_J2534_RP1210_DPDU_Guide_EN.pdf)

## Tips

Click **Tips F1** on the top bar or press **F1**. From the DTC screen or ORI comparison, F1 opens the corresponding topic. The Thai guide shows the original app portrait and an interactive example below each explanation. The sample controls never change a tuning file, real log playback, DTC draft, ECU state or preferences.

- Pick a tab or use Page Up and Page Down. Tab and Shift+Tab move keyboard focus. Enter or Space activates the selected control. Escape returns to the previous window.
- Practice independent DTC switches and right-click actions, select a sample ORI or SD source, select all demo cells with Ctrl+A, rotate a sample surface and use arrow keys, freeze a sample graph with P and step with Left or Right, and compare three Runtime display styles.
- Closing the guide discards all example choices. It uses local resources and does not request additional access. The update uses the same startup as 0.7.14.

## Settings

Open **Settings → Open settings folder** to find `Settings\settings.json` and `settings.backup.json` next to the application. The folder must be writable. The first launch imports the existing profile from `%LOCALAPPDATA%\AlonePerfs\Realtime Tuner\settings.json` without deleting it. The local profile takes priority, with the backup used for a missing or unreadable main file. The installer preserves this folder on updates. To move your setup, close the app and copy the whole Settings folder to the new install. Logs, recovery files and the workshop library retain their original locations.

## RNA-J040 live trace

Press **F3** on DA10 with an exact RNA-J040 ID. With **Trace ON**, Fuel, Ignition and Lambda follow fresh RPM and absolute MAP in the same session. The 20 × 10 grid highlights the nearest breakpoint within 500–7000 rpm and 13.3–103.74 kPa. The reference pressure scale is 0.0133 kPa per count. The trace clears outside the grid, at engine stop, after signal loss or on disconnect. The delay field applies to cursor time. Selection stays independent.

Open the exact original J040 BIN or import it in ORI / Compare before F3. Ignition defaults to **Ignition Low** (formerly ORI A). Choose **Ignition High** (formerly ORI B) manually. Both file tables use 0.1° per count. PgUp and PgDn adjust by 0.1°. Save a local .dts.json draft with Ctrl+S and restore it via File → Open tuning draft. No edits are sent to RAM, flash or the source BIN. The trace cannot identify the active cam.

Injector PW, Timing log and measured Lambda are separate read-only observations and work without a file. The original also provides six read-only raw Lambda views. Fuel loop displays OFF when RPM is zero and the status is 0x00. Logs retain the raw status.

## RNA-J040 automatic profile

F3 activates **J040 Auto** only on an exact 37805-RNA-J040 Software ID at 18DA10F1 / 18DAF110. With no manual channel file, it reads the three recorded Honda groups 2610, 2611 and 2612. No JSON or engine-wide REF setting is needed. The ID-only command remains separate. To turn off this profile, disconnect and use **Diagnostics → J040 Auto → Save REF**. The broader Engine REF setting remains independent. A manual profile takes precedence and requires its matching REF setting.

TOUT is nominal. MAP and MAF voltages assume a 5 V ADC reference. Cross-check on a stationary vehicle with HDS. Testing used recorded SM2 responses. J040 ORI comparison requires your own exact reference via **Import ORI**. No firmware, customer recordings or write access are added for J040.

## Tuning channels

The runtime selector and Honda Auto Scan start with 12 signals. Choose Fuel, Ignition, Air & temp or Gearbox, or search all tuning groups. Received now shows only live values. Use Advanced for legacy graph channels and Diagnostics for the request inventory, raw bytes, REF controls and exports. Logging shows recorded tuning values first. More reveals other captured columns. Saving a layout does not enable extra CAN traffic.

Supported scaled log inputs include injector pulse width (TOUT), injector duty, knock retard and count, Lambda target, MAP and MAF sensor voltages, accelerator pedal position, VTC actual and target angles, gauge fuel pressure, gear, input and output shaft speeds, lock-up and VTEC active. The CSV reader recognizes named Honda H.2610, H.2611, H.2612 and H.2662 columns. It prefers a populated Honda column to a duplicate generic signal and leaves gaps in that source intact. VTEC solenoid command and pressure switch remain separate from VTEC active. Knock control and retard remain separate. Commanded equivalence ratio is distinct from Honda Lambda target.

When RPM and TOUT are available without direct duty, Duty (est.) assumes one injection per 720 degrees and uses RPM × PW in ms / 1200. The estimate has its own key. It is unsuitable for split injection. Missing channels stay empty.

### Optional Honda channel file

Under ECU > Honda Auto Scan / Channels > Diagnostics, load a reviewed local JSON definition while disconnected. It lasts for this application session. A file never enables new requests. Enable the matching REF separately. A manual file overrides J040 Auto. Validate the exact software, route, decoding and units against HDS before use.

Use schema `didis-honda-channels-v1`, exact `software_id` in the 37805-XXX-XXXX format, uppercase eight-digit `tx`, nonempty `evidence`, and a `signals` object keyed by a supported field in `honda_channels.PROFILE_KEYS`. Each field specifies an existing REF `request` ID, zero-based `offset` within the DID data after the service and DID, `size` (1, 2 or 4 bytes), `endian` (big or little), `factor`, `bias` and the exact `unit` in `tuning_channels.EXTRA`. Optional `signed` defaults to false. Optional `invalid` is a list of unsigned raw sentinels. Switches require a single-bit `mask`, unsigned data, unit 0/1, factor 1 and bias 0. Incomplete samples or invalid codes yield no value.

## Time-linked tuning views

Press **P** in a live log under the tuning table to freeze or resume the display. Recording continues. Use **← / →** for samples, **Shift + ← / →** for faster movement (about 10% of the visible time span), and **↑ / ↓** to zoom in and out around the cursor. Click a table cell to give the arrow keys back to the table. The Logging chart uses the same arrows and respects its row-step setting.

**Fuel Log** pairs the split table and surface with RPM, absolute MAP, Lambda and AFR. **Ignition Log** shows RPM, absolute MAP and ignition timing. Both keep the same recorded sample when changing tabs or cams. Click or drag in a plot, step with the wheel or arrow keys, zoom with Ctrl + wheel, or choose Live to resume. The trace highlights the nearest in-range RPM and MAP breakpoints. Editing still operates on the separate selection.

Missing channels display a dash. A BIN without automatic axis data needs reviewed axes from **Link axes** before tracing. The display binding applies to the open table only and makes no changes to the file. See [axis definition](AXIS_DEFINITION.md). Closing the BIN shows the application logo and ECU status.

Native Windows x86 Honda calibration workbench and read-only J2534 logger. This is an unsigned bench prerelease. The application and shortcuts use DidisTuningSuite. The executable name, installation directory and updater remain unchanged. See [Thai instructions](README_TH.txt).

Installed Windows users can choose **Settings → Updates → Check & install** after saving work and disconnecting the ECU. The standalone Draft ZIP does not check for releases. Use the Windows installer for in-app updates. The installer keeps the existing application directory and user settings.

## Closing files and updating

File → Close BIN or Ctrl+W clears the tuning view and its history. The logger and ECU connection are independent. Use File → Open BIN or Demo profile to load a new session. Before closing an edited file or handing off to an update, the application saves local edits under `%LOCALAPPDATA%\AlonePerfs\Realtime Tuner\Recovery`. Load a .dts.json draft from the same tuning source or use Demo profile → Open demo backup for a simulation. These copies contain table data and never modify a BIN.

Check & install verifies the download, backs up edits, starts a separate helper and immediately exits this tuner process. The helper installs the update and launches the new version. Automatic installation in the background still follows the user's preference. Stop logging, disconnect and finish edits and dialogs first. A failed backup keeps the application open. For the first upgrade from 0.7.11, use Check now in the previous version.

## Table scrolling and Windows shortcuts

Shift + wheel scrolls horizontally. The wheel over the RPM header or horizontal bar also moves left and right. Drag the RPM header with the left button or the table with the middle button. The normal wheel scrolls vertically when rows extend past the window and horizontally when all rows fit. The 3D plot retains wheel zoom.

Silent upgrades refresh existing desktop and Start menu shortcuts using the bundled portrait ICO. The desktop shortcut stays optional for new installations.

## Desktop menus

The six main menus use larger text, spaced command rows, line icons and shortcut labels. Use the arrow keys to navigate, Enter to choose and Escape to dismiss. The app, installer, shortcuts and loading screen share the new portrait icon.

## Interactive 3D and recorded logs

Click the graph and use the arrow keys to step along the nearest displayed RPM and MAP axes. The keys follow camera rotation in 3D, Split and Stack. Click the table to use the original row and column directions. Steep changes in height do not reverse an arrow key.

Page Up and Page Down adjust the selected range by 0.100 ms for Direct PW and 0.5° for demo ignition and 0.1° for J040 file ignition. Raw values and lambda retain their own step. Click a mesh vertex to select it, drag vertically to preview, then release for one undoable edit. Shift-drag inspects vertices. Escape cancels the gesture. Both live and recorded traces use 1 px lines.

Rotation and wheel zoom now share one camera update queue in 3D, Stack and Split. Projected faces, color assignments and canvas items are reused during a gesture. Value edits update the current grid and affected mesh faces in place. Each key changes the model immediately, and pending paints share a Tk idle callback. Changes to the table, axes, display settings or geometry rebuild the mesh. Double-click resets the camera.

Open Logging and use Open CSV or Import ZIP for compatible CSV recordings. To review a simulated run, start and stop recording with R in Demo, then open Current recording. Press R for your own log. Channel chips select traces. The parameter list keeps values for hidden channels. Right-click the chart for Graph Properties, drag to zoom, double-click for the full time span, and drag the blue overview to navigate. Each channel is scaled independently in Auto. Use identical manual limits for a shared numeric scale. The report contains statistics for visible channels in the selected time range. No hardware operations are triggered by viewing logs.

## Choose tuning source

An exact match on F3 or Read Software ID automatically prompts for an explicit source. Cancel preserves the current workspace. **Start from ORI** uses the verified local reference. **Open BIN / variant** compares an independently supplied image and shows differences before **Use ECU BIN** opens it. Read / Compare returns to the separate comparison and isolated bench workflow. No automatic full read or fallback. A failed read discards any stale result. A refusal never triggers another read strategy.

The Tuning workspace uses the selected bytes, labels their provenance and keeps the base file immutable. The seven supported RNA Y profiles include Ignition A/B and Lambda 1–6. The indexed ignition editor uses 0.1° per count (290 displays as 29.0°). PgUp and PgDn change the selection by 0.1°. Indexed Lambda drafts retain raw counts. The v1 draft file keeps integer ignition counts for backward compatibility. Unmapped profiles or different boot areas open without editable tables. Ctrl+S saves a local .dts.json change list, independent of logging and unable to program the ECU. Open the same source first to restore from File → Open tuning draft. Validate the layout independently for modified firmware.

## File features

Choose tuning source displays the supported items for each file. The strip above the map follows the selected source. A blank workspace hides it. DEMO refers to simulation maps. BASE LAYOUT means the editor is using the reference layout of a comparison BIN. Provisional offsets and raw indexes still require validation.

Lambda and Ignition follow the table definitions. Speed Density means Direct PW. Speed Density is declared separately for the exact BIN by SHA-256. DTC OFF availability is a shared workshop setting for the verified original and registered variants with the same calibration ID, reference digest and boot area. The two columns put shared features first. The labels describe supported features. They cannot confirm what is running on an ECU, add map offsets, change injector control, disable fault codes, grant write access or authorize flashing.

1. Import the exact original into ORI / Compare first. Import a stock ZIP or a single supported original BIN.
2. For a known workshop version, open **ECU → File profiles**. Select the full BIN. Set only confirmed options to Available and save. The per-file profile is stored in Settings/ORI_Profiles under the application directory. DTC OFF uses a shared record in its DTC subfolder. Setting Available or Not listed for DTC OFF updates the whole matching group. The editor reuses the shared setting when registering a new variant. Reopen the source after a change. Older v1 profiles with a positive DTC declaration supply a default for that calibration until an explicit shared setting is saved.
3. Use Import ORI with a single profiled BIN to keep a separate Modified BIN in the workshop archive. Select it with Variants when the same calibration is matched. F3 continues to select the original. Choosing an archived variant preserves the current readback.
4. Open BIN / variant compares a single file without archiving it. File → Open BIN also recognizes registered versions when their original has already been imported. A changed file needs its own profile. A different boot area suppresses features and cannot be stored as a matched variant.

This build supplies no customer firmware or real Direct PW / DTC OFF declarations. The sample comparison uses synthetic bytes to demonstrate the interface. The default Y330 simulation is a separate Direct PW example.

## RNA file review

Select **ECU → DTC** in demo mode or with an RNA file open. Use keys 1 through 4 for Secondary O2, EVAP, EGR and Immo. Choose **Open RNA BIN** and optionally **Compare BIN**. CSV export covers all four groups without internal locations.

The counts are matches of selected 16-bit values within the inspected file section. Duplicate words count separately. A zero does not establish that the ECU lacks a monitor. Immo displays an archived comparison only for previously reviewed file identities. No live fault status, key operation, diagnostic clearing, BIN modification or vehicle write is provided by this screen.

## Other profiles

The independent local DTC preview for other eligible profiles keeps its sample switches and JSON drafts. It has no ECU connection.

## ORI / Compare

In **ECU → ORI / Compare**, import the private ORI ZIP or a single original BIN once. F3 loads the full 1 MiB file in the comparison panel from the local Projects archive. It leaves unsaved table edits alone. The software number must resolve to one exact reference. A gearbox hint or boot ID alone cannot select a file. The archive entry must be an Original BIN and match the workshop SHA-256. A known file is a comparison reference and does not certify factory provenance.

**Read Software ID** runs a one-shot identity check on the selected transport and releases the adapter. On Auto scan it first selects a single stable RPM responder. For a known physical address, select it on the main toolbar before opening the panel to check identity without polling live PIDs. **F3** checks the same identity sources before logging. Both use the advertised OBD CALID and request the UDS application Software ID (F181) on physical routes. Functional 7DF uses CALID alone. Complete ASCII Honda program numbers are accepted with or without the two separators. Conflicting or ambiguous IDs block automatic matches. **Save ID JSON** exports identity evidence without a ROM dump. Support for these requests on individual ECUs requires hardware testing.

**Open BIN / variant** compares an external full file against RNA Y330, Y710, Y730, Y750, Y820, Y830, Y840 or RB7 Z530. The comparison shows changes across 64 file ranges and exports JSON. Imported BINs are labeled separately. **Read ECU ×2** is the existing experimental isolated-bench reader for Y330 and Z530 only. Stop logging and disconnect first. This opens an independent 11-bit session, checks identity again and stops on refusal, failed checks, cancellation or inconsistent passes. A successful read saves a separate timestamped BIN and JSON in the local workshop/Readbacks folder. No ROM ships in the public app.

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
* The session follows Mode 01 capability pages through 40 hex at most, keeps the verified RPM probe and uses a list of 19 supported Mode 01 PIDs (at most 18 in a session). Gauge fuel pressure 010A and pedal D 0149 depend on ECU support. If both wideband formats are advertised the logger uses 0134, with 0124 for ECUs that advertise only the voltage format.
* When Mode 09 advertises InfoType 04, the scan reads the CALID list. Unknown, malformed or conflicting IDs give no software hint. Exact RNA-Y330 (MT) and RNA-Y730 (AT) associations are workshop reports. RB7-Z530 is recognized without a transmission claim. The 5AA-A07 and 5AA-A58 examples are from [Honda's US Civic software table, page 5](https://static.nhtsa.gov/odi/tsbs/2019/MC-10154474-0001.pdf).
* The full Honda reference catalog is optional. **Diagnostics > Engine REF** follows the responding path. Previous model-based selections are retired. Use **Save REF** to enable optional reads after comparing with HDS. DA1D requires explicit selection of the AT path. Reference scaling has not been checked on physical RNA/RB7 vehicles.

## Workspaces

Use **Settings → Workspace tabs** to choose the pages in the workspace menu, **Settings → Layout** and the **[** / **]** shortcut cycle. Switch off **Show workspace button on toolbar** to make room on the toolbar. The keyboard shortcuts still work. **Apply & save** remembers both choices. If you hide the active page, the dialog names the next available page before you save.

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
- **File → Demo profile → Open TOUT demo** loads an offline RNA Direct PW example. Choose Y330 (default), Y710, Y730, Y750, Y820, Y830 or Y840. **File → Open BIN** recognizes the seven exact locked TOUT demo files by SHA-256 and opens the corresponding simulation. No ROM is bundled and Save BIN stays disabled for these examples.
- The 29 December 2026 sample archive supplies the same 20×20 table for Low and High cam in all seven profiles. Each copy is independently editable. The selected-cell line identifies 258 logged TOUT medians, 51 interpolated values and 91 P3 model values per table. The log was marked Turbo 0.4. These values are unverified for an NA engine. They are for offline display only. Ignition and Lambda remain synthetic examples.
- The blank Y330 and RB7-Z530 profiles and the stock-map simulation are still available. RAM and flash writing remain locked.

## CSV input
UTF-8 CSV with `elapsed_s` (seconds from recording start, chronological) or supported time/stamp header. Available analysis channels:
`rpm,map,tps,lambda,lambda_target,knock,afr,injector_pw,injector_duty,fuel_pressure,oil_pressure,oil_temp,egt,ethanol,torque_nm,power_kw,power_hp,dyno_rpm`.
MAP in kPa absolute, OBD fuel pressure in kPa gauge (verify source), angles in degrees, TPS/ethanol/duty in percent, temperatures in Celsius, PW in ms, torque in Nm. Import the correct signal units beforehand. A source label of `simulation` denotes artificial data. No target Lambda means no mixture suggestion. Align external and base logs by their respective recording-start times plus an explicit external offset in seconds; unmatched points remain missing. Offline CAN capture: `elapsed_s,can_id,data_hex`; ID is hexadecimal, bytes contain a classic CAN frame. Do not invent decoder definitions.

## Validation

Run Python 3.12 x86 with Tk on Windows. Run `python -m unittest discover -v`, `python desktop.py --self-test report.json` and `node test_ui_logic.js`. The Windows workflow also tests the compiled GUI, installer, updater and uninstall. Automated tests use simulation or mock adapters. Physical ECU readback, vehicle safety and calibration accuracy are not certified.
