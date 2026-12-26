# AlonePerfs — Civic FD R18A Y330 | RAM validation phase 1
**Status: static trace passed; physical ECU memory transport and active RAM tables unverified. No write or firmware patch.**

## Reference calibration
- 37805-RNA-Y330.bin (1,048,576 bytes)
- SHA-256: 9ec10d4500fea5fa7df89d614ae91741c0dad2e5724b829438f5241023673479
- All three user-provided BIN copies were byte-identical.
- Static decoding uses SH-family big-endian instructions. Exact MCU and physical memory map still require confirmation.
- Reproduce: `python bench/y330_static_audit.py <original.bin>`. Original BIN is not distributed in this repository.

## Confirmed static ignition lookup path
| Field | A | B |
|---|---|---|
| ROM descriptor | 0xC738 | 0xC74C |
| Flash file offset | 0x13C94 | 0x13E4C |
| RPM axis | 0x13C58 | 0x13E24 |
| Load axis | 0x13C80 | 0x13C80 |
| Dimension / raw cell | 20×10 / 16-bit BE | 20×10 / 16-bit BE |
| Descriptor literal load | 0x53618 | 0x5361E |

Evidence:
- 0x5360A loads RAM selector 0xFFFF3212, read byte at 0x5360E.
- 0x5360C loads 0xFFFF287C; 0x53610 reads word offset 26 => 0xFFFF2896.
- 0x53612 loads 0xFFFF4126, read as word in branch-delay slot at 0x5361C.
- 0x53618/0x5361E select ROM descriptors according to the selector. Cam state naming and polarity require correlation.
- 0x53620 loads common 2-D lookup 0x908C; 0x53622 calls it.
- 0x53628 opcode 81A5 stores R0 to R10+10 => 0xFFFF4130, the lookup output word. Not a map and not necessarily final spark advance.
- Common lookup 0x90CC reads descriptor+8; 0x91E4 reads descriptor+12; 0x9366 reads descriptor+16. Descriptor+16 directly targets ROM table cells.
- No active RAM map address established for either table. A RAM calibration shadow would require a verified reserved region, complete lifetime/stack/ISR/DMA analysis, pointer routing, initialization, reset/recovery and bench confirmation. Do not write to scalar variables or assume unused FF bytes are writable RAM.

## Other static candidates (not physical measurements)
| Name | Address | Type / interpretation |
|---|---|---|
| RPM | 0xFFFF2896 | U16 BE, candidate rpm |
| MAP sensor | 0xFFFF29B8 | U16 BE, candidate raw × 0.0133 kPa |
| Modeled load for lambda | 0xFFFF2EB0 | U16 BE; not direct kPa |
| Ignition lookup load input | 0xFFFF4126 | word; scale unverified |
| Ignition lookup output | 0xFFFF4130 | word; scale unverified |
| Lambda lookup outputs | 0xFFFF3612, 0xFFFF3614 | words; intermediate |
| Base fuel lookup output | 0xFFFF35BC | word; intermediate |
| Parallel fuel lookup output | 0xFFFF3594 | word; intermediate |
| Injector candidates | 0xFFFF3542, 0xFFFF3544, 0xFFFF3546, 0xFFFF3548 | words; units and output mapping unverified |

Six lambda ROM maps (8-bit, 20×10): 0x1295E, 0x12A26, 0x12AEE, 0x12BB6, 0x12C7E, 0x12D46.
Base fuel trace: 0x4A3D8 → ROM descriptor 0xBCCC → 8-point 16-bit curve 0x12510 → 0x4A3E8 stores intermediate output. Parallel 5×5 16-bit descriptor 0xBCD8 → 0x12534. The candidate 8-bit 20×10 fuel map and active RAM table location are **not independently confirmed**.

## Physical validation: isolated ECU only
Close the regular Tuner, HDS and other diagnostic applications. Use a known Y330 ECU on a current-limited isolated bench, with all actuators disconnected and no running engine. A local BIN hash verifies the file, not the ECU installed calibration. Confirm calibration separately with authorized tooling and label the bench ECU.

Install official 32-bit Tactrix Openport 2.0 driver. Start Menu → AlonePerfs Realtime Tuner → **Y330 RAM Bench Probe (Read Only)**. Type the stated confirmation and select the exact reference BIN (via path). The tool checks RPM=0, vehicle speed if supported, then tries a fixed standard single-frame read-only memory request for RPM and MAP. There is no ECU-specific protocol proof; refusal, timeout, mismatch or nonzero RPM stops the probe. No auto-retry, security/session access, write, flash, DTC changes, or arbitrary addresses. It never enables Live Write. Positive replies alone do not establish writable memory.

For optional second sample, change only MAP input pressure on isolated bench, with stable readings, then select SAMPLE. A dynamic match checks both OBD and candidate RAM values at two different pressures. It is not a validation of the ignition/fuel maps. The JSON report is saved in Documents. Share the report for the next engineering phase.

## Next gate
1. Validate read transport and dynamic sensor correlation.
2. Establish exact MCU/firmware identity and real memory organization; verify available memory and map data flow.
3. Design a RAM shadow test and bounded transaction logic, offline first; physical bench verification of rollback and reset recovery required before any ECU-writing build.
4. Only after independently verifying active table behavior and safety limits consider controlled dyno validation with instrumentation. No live-write operation on a running vehicle until verified.

References: Tactrix Openport 2.0 vendor specifications (J2534 and CAN/ISO15765); UDS ReadMemoryByAddress specification summary at https://uds.readthedocs.io/en/latest/pages/knowledge_base/service.html. Tactrix support does not imply that this ECU provides that service.
