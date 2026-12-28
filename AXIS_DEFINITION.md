# Offline axis binding (RNA-Y330 / RB7-Z530)

This is an editor for operator-reviewed axis definitions, not a map locator or an ECU memory writer.

1. Choose **Tools > Bind / export BIN axes**.
2. Choose the full 1 MiB source BIN, and the reviewed JSON definition for that exact file.
3. The tool checks complete SHA-256, the known calibration ID location, both expected byte sequences, exact dimension, encoding, non-overlap, file bounds, and protected header/identity ranges. The definition itself is operator evidence; the tool cannot prove the bytes are really axes. Do not use guessed values.
4. Enter the RPM and MAP (kPa absolute) breakpoints. Count is fixed, strictly increasing, nonnegative, and each value must be exactly representable using the declared encoding. It does not resize tables or automatically interpolate/resample cells. Shared references and other affected tables must be reviewed before using a modification.
5. Export a new file ending `_AXIS_UNVERIFIED_FLASH.bin` and matching JSON audit. The source is never overwritten. The audit records original/modified SHA-256, expected old/new raw bytes, changes, and SUM8 residual before/after. Checksum is NOT corrected by this editor; use separate validated tooling for your reference and verify independently. No ECU write allowed.

## Required definition keys

- schema: literal `aloneperfs-axis-v1`
- profile: `RNA-Y330` or `RB7-Z530`
- source_sha256: full SHA-256 of the exact selected binary
- evidence: reference to operator independently reviewed address/encoding evidence (e.g., your own map definition, disassembly or cross-referenced calibration). Text does not constitute verification by this application.
- axes: object with exactly `rpm` and `map` subobjects. Each requires:
  - offset: actual file offset as integer or hex string with prefix 0x; not RAM address
  - count: number of breakpoints
  - size: integer 1, 2, or 4 bytes per breakpoint
  - endian: big or little
  - signed: boolean
  - factor: positive, exact decimal scale
  - bias: decimal additive offset (default 0)
  - expected_hex: the full original bytes, independently read from exactly that input BIN

Physical = raw × factor + bias. No preset Y330 or Z530 axis location is shipped in this draft. The automated test has invented offsets in artificial byte arrays ONLY; those are not real Honda addresses. No original or edited ECU firmware is distributed with this draft.
