# AlonePerfs — RNA Y330 + RB7 Z530 — SH7058 RAM phase 2
**Static audit and dual-profile experimental read-only J2534 probe. Not a live-write or flash release.**

## Evidence and sources
- Renesas SH7058, confirmed by owner for both ECU families. On-chip SRAM: 0xFFFF0000–0xFFFFBFFF, 49,152 bytes. Registers: 0xFFFFC000–0xFFFFFFFF (do not treat as SRAM).
- Source file: RNA Y330 original, SHA256 9ec10d4500fea5fa7df89d614ae91741c0dad2e5724b829438f5241023673479.
- Source file: RB7 Z530 original, SHA256 25101257303dc855dead7601e5e444e73473dba66f1a225d7d8c039071dd60f5.
- Both files are 1,048,576 bytes; reset SP word is 0xFFFF1000.
- Z530 Phase34 previously delivered guarded/locked image differs from stock and begins with 32,770 consecutive FF bytes. It is NOT accepted as an exact original or used to claim any free RAM. Prior Phase34 audit explicitly says no hardware validation, no flash readiness, no active PW.
- Reproduce static analysis with `python bench/dual_ram_audit.py <original_Y330.bin> <original_Z530.bin>`. Stock firmware is not included in the repo.

## New static RAM evidence
| ROM evidence | RNA Y330 | RB7 Z530 |
|---|---|---|
| Reset entry | 0x3370 | 0x32DC |
| Reset initial SP | 0xFFFF1000 | 0xFFFF1000 |
| Startup pattern loop | 0x33CC–0x33EE | 0x3398–0x33BA |
| Tested start / end parameter | 0xFFFF0000 / 0xFFFF1000 | same |
| Raw 32-bit unique RAM-range values (even-aligned ROM positions) | 4475 | 4446 |
| PC-relative MOV.L candidate unique addresses | 3366 | 3669 |

Initial RAM pattern test writes 0xAAAAAAAA then 0x55555555, checks the readback and advances. Starting RAM / stack page is not a calibration allocation. More range evidence:
- RNA: ROM 0x1CA98..0x1CABC contains bounds, including 0xFFFF1000 / 0xFFFF7AD4 and 0xFFFF9000 / 0xFFFFB00A. Code loads these through ROM pointers at 0x1CF04/08 and 0x1CF78/7C and uses range operations. These are not linker allocation certificates.
- RB7: 0x1A70–0x1A90 calls helper 0x7E8 (word/long memory read/write pattern test) with the range parameters [0xFFFF1000,0xFFFF871C], [0xFFFF871C,0xFFFFBE80], [0xFFFFBE80,0xFFFFBFB2], [0xFFFFBFBC,0xFFFFBFFE]. Bounds are listed exactly as parameters, not claimed as inclusive. In particular both RB7 candidate windows fall inside the second test span. A startup test can touch RAM that is not in use later; being touched by this test does not by itself establish runtime occupancy or free capacity.

## Potential observation windows, NOT free space
| Profile | Start–inclusive end | Span | Raw32 targets | Possible MOV.W sign-extended targets |
|---|---|---:|---:|---:|
| RNA Y330 | 0xFFFF8001–0xFFFF8FFF | 4095 bytes | 0 | 92 |
| RB7 Z530 | 0xFFFFA201–0xFFFFAC93 | 2707 bytes | 0 | 36 |
| RB7 Z530 | 0xFFFFB173–0xFFFFBE7F | 3341 bytes | 0 | 7 |

There is no qualified free address or allocation (zero bytes qualified; not a claim zero free bytes physically exist). Raw pointer values can occur in data by chance; absence of raw pointers misses computed addresses, GBR/base displacement, signed immediate loads, address tables, stack, RAM/ROM copy routines, DMA, ISRs and diagnostic buffers. Even zero or constant bytes on a bench do not prove memory is free. These spans are not sent to the ECU. No canary writing or bulk dumping.

## Two separate profiles — scalar RAM read transport test
| Candidate signal | RNA Y330 | RB7 Z530 |
|---|---|---|
| RPM U16 BE | 0xFFFF2896 | 0xFFFF2A6A |
| MAP U16 BE | 0xFFFF29B8 | 0xFFFF2B9A |

RNA addresses are from previous scalar static trace. RB7 addresses are corroborated by original ROM literals and earlier Z530 model (e.g., 0x65962/0x65968, 0x6CF92). Candidate scaling RPM=raw and MAP=raw*0.0133 kPa, not validated on hardware. Original Z530 ROM at 0x65B54 / 0x65B5C points at the two inputs; the 0x65962 etc trace dereferences them, but semantic meaning/scale remains candidate. No arbitrary addresses.

Use installer shortcut **RNA RB7 RAM Bench Probe (Read Only)**. Choose exact original BIN; profile is selected by SHA. Confirm actual installed calibration independently with authorized identification tool, then type the exact profile confirmation. Use a supported official 32-bit Tactrix driver and isolated current-limited KOEO bench with real engine and actuators absent; close other J2534 tools.
Probe uses one standard read-memory request per scalar in a default diagnostic session, comparison to OBD, and optionally repeats at a changed stable bench MAP input. A negative response, timeout, mismatch or evidence of running ECU stops. No attempts to unlock, change sessions, erase/flash, program/write memory, or try unknown services. Positive result means only scalar read validation, not writable regions. Send JSON reports separately for both calibrations.
Tactrix supports J2534/CAN, which does not establish a Honda RAM service. Read-only UDS support is experimental.

## Next phase gate
- Match the actual connected calibration and readback, get a read-only bench report per profile.
- Verify RAM lifetime using complete static call/indirect/interrupt/DMA analysis and independent runtime instrumentation; agree a reserved range with proof. If the stock image has no usable memory service, stop and determine supported authorized path rather than trial-and-error writes.
- Construct a shadow-map architecture with explicit initialization and independent recovery path; double-buffer or suitable atomic handoff, sanity checks, timeout, restore original path on reset. Validate code timing, all map scaling, fuel cut & safety logic on a disconnected bench. No executable patch is proposed here.
- Budget: two 20x20 U16 PW tables = 1600 bytes for one bank. 2×20x10 U16 ignition + 6×20x10 U8 lambda = 2000 more bytes in RNA proposed layout. 3600 bytes for one set, 7200 for two sets, plus axes/header/control buffers. RB7 maps and dimensions need independent validation. The unqualified gaps above are not enough to assume the entire double bank fits.
- Real hardware live writes: **NOT IMPLEMENTED** until evidence establishes the actual protocol, reserved region, calibration data flow and independent recovery/verification on the bench.

References:
Renesas SH7058 HW manual, Table 9.3: https://www.renesas.com/ja/document/mah/sh-2e-sh7058-f-ztat-tm-hardware-manual
Tactrix OP2 official: https://www.tactrix.com/
