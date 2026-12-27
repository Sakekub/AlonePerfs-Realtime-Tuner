# SH7058 Phase 3: ECU programming preparation and read transport
Source files inspected locally; no firmware binaries or user private input data included.

| Reference | SHA-256 | Byte 0x8400 | Full SUM8 | ROM application SUM8 from 0x8000 |
|---|---|---:|---:|---:|
| 37805-RNA-Y330 | 9ec10d4500fea5fa7df89d614ae91741c0dad2e5724b829438f5241023673479 | 0x2E | 0 | 0 |
| 37805-RB7-Z530 | 25101257303dc855dead7601e5e444e73473dba66f1a225d7d8c039071dd60f5 | 0x61 | 0 | 0 |

Both references are exactly 1 MiB. The documented community SUM8 compensation byte is corroborated by both reference images. Independent calculation: compensation = (current byte - full byte sum mod 256) mod 256. The boot portion also sums to zero. Modified A3 Z530 input had SUM8 0x42 and proposed byte 0x1F; only an offline calculation, no modified file issued or flashed. Z530 Phase33B/34 locked files have changed boot contents and are explicitly blocked from correction. This is not proof of all required checksums, ECU CVN, signatures, programming format or flash validity. Boot/header boundaries here are offline protection checks, NOT a flash erase plan.

Experimental read-only J2534 path uses physical 11-bit CAN / ISO15765, official x86 DLL flow control and strictly allowlisted requests. No security access, session change, programming voltage, erase, download, transfer write, reset, or arbitrary access. Exact Mode 09 CALID and two flash anchors required; if ECU rejects request, reports unexpected format, times out, wrong ID, or cannot prove stationary, stop. Read full file only after successful actual probe; two independent, matching complete readbacks and protected reference checks required, no partial or invented data. User may cancel. Saves fresh BIN and JSON, never overwrites source.

Recovery UI verifies candidate backup against exact stock reference, including SHA-256 and offline SUM8 checks. It does not execute bootloader recovery. Recovery requires actual authorized loader protocol, evidence of erase geometry, requested programming units, authorization/session handling, verification routine, voltage conditions and independent recovery test. Do not infer ECU protocol based on SH7058 alone. No write transport in release.

SD demonstration data uses axes and blank maps from owner's RNA SD P2 locked archive (Y330 candidate sha 0976dc528d8245c17c64e745ca7aa285301eb9f3d08e267d98b2344b6c934366) and RB7 Phase34 locked file (sha de3e39d588887cc9fb6b8f0bc049f1877e4bffc87adc27a7642a2cdfe5c5e13e). Both have all-zero 400-cell Low and 400-cell High U16 BE values. Display factors 0.001 ms and axis 0.0133 kPa are **candidate display conventions, not hardware-verified timing/scaling**. Only axes and blank data copied into simulation source, never flash data.

Sources:
- https://techinfo.honda.com/rjanisis/pubs/web/RJAAI001_J2534.htm (official reprogramming safety)
- https://www.tactrix.com/index.php?Itemid=41&catid=41%3Aj2534&id=68%3Awhat-j2534-software-does-the-openport-20-work-with&option=com_content&view=article (interface support; not exact ECU protocol)
- https://github.com/bouletmarc/HondaReflashTool/blob/main/Class_RWD.cs (community SUM8 observation; formula independently implemented/tested)
- https://scandoc.org/en/develop/j2534/pt_start_msgfilt.html (ISO15765 flow control)
- Original and locked images supplied by owner.
