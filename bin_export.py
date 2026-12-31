"""Export offline editor changes into a new copy of the input image."""
from dataclasses import dataclass
from pathlib import Path
import hashlib
import math
import os
import tempfile
from kp_editor import native_codec

IMAGE_SIZE = 1 << 20


@dataclass(frozen=True)
class Export:
    image: bytes
    changed_bytes: int
    tables: int


def source_error(ws):
    if ws.protected:
        return "Protected library files allow drafts only. Open your own external BIN with Ctrl+O."
    if ws.raw is None or len(ws.raw) != IMAGE_SIZE or not ws.tune_source or not ws.maps:
        return "Open a full 1 MiB BIN with editable tables first."
    if ws.ram_sim is not None:
        return "Stop RAM simulation and keep the draft before exporting."
    return ""


def prepare(ws):
    reason = source_error(ws)
    if reason:
        raise ValueError(reason)
    source = ws.raw
    if hashlib.sha256(source).hexdigest() != ws.sha:
        raise ValueError("The original BIN snapshot changed. Reopen the source.")
    binding = ws.kp_binding
    if binding and ws.kp_session:
        sha, _, pack = ws.kp_session
        if sha != ws.sha or binding.digest != pack.digest:
            raise ValueError("Reopen the matching BIN and MapPack.")
    patches = {}
    tables = 0
    # Every editable alias must describe the same output, including unchanged
    # cells of overlapping 8/16/32-bit views. Compare against original bytes.
    views = []
    for index, m in enumerate(ws.maps):
        if m.x != m.original_x or m.y != m.original_y:
            raise ValueError(f"{m.name}: axis edits cannot be exported.")
        dirty = m.cells != m.original
        if not ws._can_edit_map(m, "offline", "idle"):
            if dirty:
                raise ValueError(f"{m.name}: read-only table changed.")
            continue
        codec = native_codec(m)
        if hasattr(m, "kp_number"):
            if not binding or binding.targets.get(m.kp_number) != index or binding.codecs.get(index) != m.kp_codec:
                raise ValueError("MapPack binding changed. Reopen the matching files.")
            codec = m.kp_codec
        if codec is None or m.offset is None:
            if dirty:
                raise ValueError(f"{m.name}: unsupported BIN encoding.")
            continue
        size = m.rows*m.cols
        width = codec.width
        if (len(m.cells) != size or len(m.original) != size or codec.start != m.offset
                or codec.start < 0 or codec.start + size*width > len(source)):
            raise ValueError(f"{m.name}: table lies outside the BIN or has changed shape.")
        views.append((m, codec))
        if not dirty:
            continue
        tables += 1
        for k, (old, new) in enumerate(zip(m.original, m.cells)):
            if old == new:
                continue
            start = codec.start + k*width
            if codec.encode(old) != source[start:start+width]:
                raise ValueError(f"{m.name}: source cell differs from the open BIN.")
            if not math.isfinite(new) or not m.lo <= new <= m.hi or codec.display(codec.raw(new), m.dp) != new:
                raise ValueError(f"{m.name}: cell {k+1} cannot be encoded exactly.")
            for pos, byte in enumerate(codec.encode(new), start):
                if patches.setdefault(pos, byte) != byte:
                    raise ValueError("Overlapping tables contain conflicting edits.")
    if not patches:
        raise ValueError("No table changes to save. Edit a cell or load a tuning draft.")
    result = bytearray(source)
    changed = 0
    for pos, byte in patches.items():
        if source[pos] != byte:
            result[pos] = byte
            changed += 1
    if not changed:
        raise ValueError("The edited values produce no byte changes.")
    for m, codec in views:
        width = codec.width
        for k, value in enumerate(m.cells):
            start = codec.start + k*width
            if any(pos in patches for pos in range(start, start+width)):
                if result[start:start+width] != codec.encode(value):
                    raise ValueError(f"{m.name}: overlapping view disagrees with the exported value.")
    return Export(bytes(result), changed, tables)


def write_new(export, destination, original=None):
    """Read back a complete temporary file before publishing without replacement."""
    path = Path(destination).absolute()
    if path.suffix.lower() != ".bin" or ":" in path.name:
        raise ValueError("Choose a new .bin filename.")
    if original is not None and Path(original).resolve() == path.resolve():
        raise ValueError("Choose a name different from the input BIN.")
    if path.exists() or path.is_symlink():
        raise ValueError("File already exists. Choose a new filename.")
    if len(export.image) != IMAGE_SIZE:
        raise ValueError("Expected a complete 1 MiB image.")
    temp = tempfile.NamedTemporaryFile(dir=path.parent, prefix=".didis-", delete=False)
    tmp = Path(temp.name)
    try:
        with temp as stream:
            stream.write(export.image)
            stream.flush()
            os.fsync(stream.fileno())
        if tmp.read_bytes() != export.image:
            raise OSError("BIN verification failed.")
        if os.name == "nt":
            os.rename(tmp, path)  # Windows refuses an existing destination.
        else:
            os.link(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)
