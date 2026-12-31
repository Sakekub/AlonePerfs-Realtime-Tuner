"""Read-only, virtualized byte viewer for an explicitly opened BIN."""
from dataclasses import dataclass
import re

BYTES_PER_ROW = 16
HEX_POS = tuple(10+3*i+(i>=8) for i in range(BYTES_PER_ROW))
ASCII_POS = 61


def source_error(ws):
    if not ws.raw:
        return "Open a BIN first."
    if ws.protected:
        return "Hexdump is unavailable for protected library files. Open your external BIN."
    return ""


def parse_offset(text, length):
    value = text.strip()
    if not re.fullmatch(r"(?:0[xX])?[0-9a-fA-F]+",value):
        raise ValueError("Enter a hexadecimal file offset, e.g. 13F8C.")
    offset = int(value,16)
    if offset>=length:
        raise ValueError(f"Offset outside the file (00000000–{length-1:08X}).")
    return offset


def pattern(text, kind):
    if kind=="ASCII":
        try:
            data=text.encode("ascii")
        except UnicodeEncodeError as exc:
            raise ValueError("ASCII search accepts ASCII characters only.") from exc
    elif kind=="HEX":
        try:
            data=bytes.fromhex(re.sub(r"(?i)(?<!\S)0x","",text.strip()))
        except ValueError as exc:
            raise ValueError("Enter complete hexadecimal bytes, e.g. 37 38 30 35.") from exc
    else:
        raise ValueError("Unknown search mode.")
    if not 1<=len(data)<=4096:
        raise ValueError("Enter a search pattern (1–4096 bytes).")
    return data


def row(offset, block):
    block=block[:16]
    cells = [f"{v:02X}" for v in block] + ["  "]*(16-len(block))
    text = "".join(chr(v) if 32<=v<=126 else "." for v in block)
    return f"{offset:08X}  {' '.join(cells[:8])}  {' '.join(cells[8:])}  |{text:<16}|"


def byte_at_column(column):
    for j,pos in enumerate(HEX_POS):
        if pos<=column<=pos+1:return j
    if ASCII_POS<=column<ASCII_POS+16:return column-ASCII_POS
    return None


def find(data, needle, selection=None, backwards=False):
    """Find next/previous, wrap once; overlapping occurrences are allowed."""
    if not needle:return None
    if selection is None:
        hit=data.rfind(needle) if backwards else data.find(needle)
    elif backwards:
        hit=data.rfind(needle,0,min(len(data),selection+len(needle)-1))
        if hit<0:hit=data.rfind(needle)
    else:
        hit=data.find(needle,selection+1)
        if hit<0:hit=data.find(needle)
    return hit if hit>=0 else None


def row_count(data):
    return (len(data)+15)//16


def clamp_top(top, total, visible):
    return max(0,min(int(top),max(0,total-visible)))


def selected_map_offset(ws):
    m=ws.active
    if m is None or m.offset is None or getattr(m,"observed",None):
        return None
    r,c=ws.sel[-2:]
    if hasattr(m,"kp_codec"):
        width=m.kp_codec.width
    elif m.bits.startswith("8-bit"):width=1
    elif m.bits.startswith("16-bit"):width=2
    elif m.bits.startswith("32-bit"):width=4
    else:return None
    offset=m.offset+(r*m.cols+c)*width
    if 0<=offset and offset+width<=len(ws.raw):
        return offset,width
    return None


@dataclass(frozen=True)
class Snapshot:
    original: bytes
    preview: bytes | None
    changed: tuple
    reason: str

    @classmethod
    def from_workspace(cls,ws):
        reason=source_error(ws)
        if reason:raise ValueError(reason)
        # This snapshot is never tied to a mutable workspace buffer.
        original=bytes(ws.raw)
        if not ws.changes():
            return cls(original,None,(),"No pending table edits.")
        from bin_export import prepare
        try:
            preview=prepare(ws).image
        except (ValueError,OverflowError) as exc:
            return cls(original,None,(),str(exc))
        modified=tuple(i for i,(a,b) in enumerate(zip(original,preview)) if a!=b)
        return cls(original,preview,modified,"")
