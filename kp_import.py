"""Read unprotected WinOLS map definitions. Table bytes always come from the current BIN."""
from dataclasses import dataclass
from decimal import Decimal
from display_precision import value_places
from pathlib import Path
import hashlib
import math
import re
import struct
import zlib

LIMIT = 16 * 1024 * 1024
MAX_CELLS = 16384
MAGIC = b"\x0b\0\0\0WinOLS File\0"


@dataclass(frozen=True)
class Axis:
    unit: str
    factor: float
    offset: float
    source: int
    address: int
    order: int
    width: int
    inline: bytes = b""


@dataclass(frozen=True)
class Definition:
    name: str
    cols: int
    rows: int
    order: int
    width: int
    address: int
    factor: float
    offset: float
    unit: str
    signed: bool
    inverse: bool
    decimals: int
    x: Axis
    y: Axis
    group_id: int = 0


@dataclass(frozen=True)
class Group:
    key: int
    name: str
    indices: tuple


@dataclass(frozen=True)
class Pack:
    version: int
    project: str
    maps: tuple
    folders: tuple = ()
    digest: str = ''

    def groups(self, query=""):
        """Keep the KP directory order, then stream order within each folder."""
        labels = dict(self.folders)
        buckets = {key: [] for key in labels}
        query = query.strip().casefold()
        for i, m in enumerate(self.maps):
            key = m.group_id
            if key not in labels:
                labels[key] = f"Group {key}" if key else "Ungrouped"
                buckets[key] = []
            if not query or query in labels[key].casefold() or query in (
                    f"{i+1:03} {m.name} {m.unit} {m.cols}x{m.rows} {m.width*8}-bit {m.width*8}bit").casefold():
                buckets[key].append(i)
        return tuple(Group(key, labels[key], tuple(ids)) for key,ids in buckets.items() if ids)


class Reader:
    def __init__(self, data, version):
        self.data = data
        self.pos = 0
        self.modern = version == 859

    def take(self, n):
        if n < 0 or n > len(self.data) - self.pos:
            raise ValueError("Incomplete KP record.")
        self.pos += n
        return self.data[self.pos-n:self.pos]

    def read(self, fmt):
        fmt = "<" + fmt
        return struct.unpack(fmt, self.take(struct.calcsize(fmt)))

    def string(self):
        n, = self.read("i")
        if n in (-1, 0):
            return ""
        if not 0 < n <= 65536:
            raise ValueError("Unsupported KP string layout.")
        data = self.take(n)
        if not self.modern and self.take(1) != b"\0":
            raise ValueError("Invalid KP string terminator.")
        return " ".join(data.decode("cp1252", "replace").replace("\0", " ").split())

    def axis(self):
        self.string()
        if self.modern:
            self.take(12)
        unit = self.string()
        factor, offset, source, address, order, width = self.read("ddIIII")
        self.take(27 if self.modern else 23)
        length, = self.read("I")
        if length > 65536:
            raise ValueError("Unsupported KP axis length.")
        inline = self.take(length)
        self.take(40 if self.modern else 8)
        return Axis(unit, factor, offset, source, address, order, width, inline)

    def definition(self):
        self.take(5)
        self.string()  # comment
        self.take(17 if self.modern else 1)
        name = self.string()
        if self.modern:
            self.take(12)
        _, _, order, width, _, group_id = self.read("6I")
        identifier = self.string()
        self.take(113 if self.modern else 57)
        inv, signed, _, _ = self.read("4B")
        cols, rows, _, _, decimals = self.read("5I")
        self.string()
        unit = self.string()
        factor, offset, start, end = self.read("ddII")
        self.take(36 if self.modern else 32)
        x, y = self.axis(), self.axis()
        self.take(77)
        if self.take(3) != b"\1\1\1":
            raise ValueError("Unsupported KP record layout.")
        if self.modern:
            self.take(72)
        if not (1 <= cols <= 2048 and 1 <= rows <= 2048 and cols*rows <= MAX_CELLS):
            raise ValueError("Invalid KP map dimensions.")
        if width not in (1, 2, 4) or end-start != width*cols*rows:
            raise ValueError("KP map size does not match its dimensions.")
        if not all(math.isfinite(v) and abs(v) <= 1e12 for v in (factor, offset)):
            raise ValueError("Invalid KP scale.")
        return Definition(name or identifier or "Map", cols, rows, order, width, start,
                          factor, offset, unit, bool(signed), bool(inv),
                          decimals if decimals <= 8 else 0, x, y, group_id)


def read_folders(data, version, zip_start, central):
    """Read the optional KP directory just after the single-member ZIP.
    Never search through the embedded image for strings or folder signatures.
    """
    r = Reader(data, version)
    r.pos = central
    if r.take(4) != b"PK\x01\x02":
        return ()
    r.take(24)
    name_len, extra_len, comment_len = r.read("3H")
    r.take(12)
    if name_len != 6 or r.take(name_len) != b"intern":
        return ()
    r.take(extra_len + comment_len)
    end = r.pos
    if r.take(4) != b"PK\x05\x06":
        return ()
    disk, first, on_disk, total, size, start, comment = r.read("4H2IH")
    if (disk, first, on_disk, total, size, start) != (0,0,1,1,end-central,central-zip_start):
        return ()
    r.take(comment)
    r.take(20 if r.modern else 12)
    count, = r.read("I")
    if count > 4096:
        return ()
    folders = {}
    for _ in range(count):
        key, _kind = r.read("II")
        label = r.string()
        if key in folders or len(label) > 512:
            return ()
        folders[key] = label or (f"Group {key}" if key else "Ungrouped")
        if r.modern:
            r.take(13)
            options, = r.read("I")
            if options > 4096:
                return ()
            r.take(options + 29)
        else:
            r.take(21)
    return tuple(folders.items())


def parse(data):
    if not 104 <= len(data) <= LIMIT or not data.startswith(MAGIC):
        raise ValueError("Select an unprotected WinOLS .kp file.")
    version, size = struct.unpack_from("<II", data, 16)
    if version not in (292, 859):
        raise ValueError(f"KP revision {version} is not supported. Supported revisions are 292 and 859.")
    if len(data) != size:
        raise ValueError("Incomplete KP file.")
    header = Reader(data, version)
    header.take(96)
    project = header.string()
    # A KP may carry image data after the ZIP. Read just the named intern member,
    # with a fixed expansion limit, without extracting or consuming any image.
    pos = data.find(b"PK\x03\x04", header.pos)
    if pos < 0 or pos+36 > len(data):
        raise ValueError("No supported KP map directory.")
    flags, method, _, _, crc, packed, length, n, extra = struct.unpack_from("<4H3I2H", data, pos+6)
    if flags & ~6 or method != 8 or n != 6 or data[pos+30:pos+36] != b"intern":
        raise ValueError("Protected or unsupported KP directory.")
    begin = pos+36+extra
    if not 5 <= length <= LIMIT or not 0 < packed <= len(data)-begin:
        raise ValueError("Invalid KP directory size.")
    inflater = zlib.decompressobj(-15)
    try:
        payload = inflater.decompress(data[begin:begin+packed], length+1)
    except zlib.error as exc:
        raise ValueError("Corrupt KP map directory.") from exc
    if not inflater.eof or inflater.unused_data or len(payload) != length or zlib.crc32(payload) != crc:
        raise ValueError("KP map integrity check failed.")
    reader = Reader(payload, version)
    _, count = reader.read("BI")
    if not 1 <= count <= 4096:
        raise ValueError("Invalid KP map count.")
    entries = []
    for index in range(count):
        try:
            entries.append(reader.definition())
        except ValueError as exc:
            raise ValueError(f"Map {index+1} of {count} · {exc}") from exc
    if reader.pos != length:
        raise ValueError("Unsupported trailing KP definitions.")
    try:
        folders = read_folders(data, version, pos, begin+packed)
    except ValueError:
        # Preserve validated definitions with their numeric IDs if labels are missing.
        folders = ()
    return Pack(version, project, tuple(entries), folders, hashlib.sha256(data).hexdigest())


def load(path):
    path = Path(path)
    if path.suffix.lower() != ".kp":
        raise ValueError("Select a .kp file.")
    with path.open("rb") as stream:
        return parse(stream.read(LIMIT+1))


@dataclass(frozen=True)
class Preview:
    raw: tuple
    values: tuple
    x: tuple
    y: tuple
    x_unit: str
    y_unit: str
    match: int | None


FORMATS = {(1, 1): ">B", (2, 2): ">H", (3, 2): "<H", (4, 4): ">I", (5, 4): "<I"}


def check_project(pack, filename, name):
    """Explicit ID conflicts block pairing. A filename is never proof of identity."""
    text = (pack.project + " " + Path(filename).name).upper()
    ids = set(re.findall(r"(?<![A-Z0-9])(?:37805[-_ ]?)?([A-Z0-9]{3})[-_ ]([A-Z]\d{3})(?![A-Z0-9])", text))
    if ids and ids != {tuple(name.split("-")[-2:])}:
        raise ValueError("MapPack software number differs from the open BIN. Open the matching BIN first.")
    if not ids and re.search(r"(?<![A-Z0-9])RNA(?![A-Z0-9])", text) and "-RNA-" not in name:
        raise ValueError("This MapPack is for RNA.")
    return bool(ids)


def numbers(data, address, count, order, width, signed=False):
    code = FORMATS.get((order, width))
    if not code or address < 0 or address+count*width > len(data):
        raise ValueError("Unsupported encoding or data outside this BIN.")
    kind = code[1].lower() if signed else code[1]
    return struct.unpack_from(code[0] + str(count) + kind, data, address)


def axis_labels(axis, count, data):
    index = tuple(range(1, count+1)), "Index"
    if data is None or axis.source not in (1, 4):
        return index
    try:
        raw = numbers(data if axis.source == 1 else axis.inline,
                      axis.address if axis.source == 1 else 0, count, axis.order, axis.width)
    except ValueError:
        return index
    labels = tuple(round(v*axis.factor + axis.offset, 8) for v in raw)
    if not all(math.isfinite(v) and abs(v) <= 1e12 for v in labels):
        return index
    return labels, axis.unit or "Raw"


def matching_map(ws, entry):
    for i, m in enumerate(ws.maps):
        if hasattr(m,"kp_number") or getattr(m,"phase5_review",False):
            continue
        if (m.offset, m.cols, m.rows) != (entry.address, entry.cols, entry.rows):
            continue
        if (m.bits.startswith("8-bit") and (entry.order, entry.width) == (1, 1) or
                m.bits.startswith("16-bit BE") and (entry.order, entry.width) == (2, 2)):
            return i
    return None


def preview(ws, entry):
    if ws.raw is None:
        raise ValueError("Open the matching BIN with Ctrl+O to see values.")
    match = matching_map(ws, entry)
    # Untrusted definitions must not turn a protected library into a byte viewer.
    if ws.protected and match is None:
        raise ValueError("Protected library · only built-in table ranges are available.")
    raw = numbers(ws.raw, entry.address, entry.cols*entry.rows, entry.order, entry.width, entry.signed)
    values = tuple(None if entry.inverse and v == 0 else
                   round((entry.factor/v if entry.inverse else entry.factor*v)+entry.offset, 10)
                   for v in raw)
    linked = ws.maps[match] if match is not None else None
    if linked is not None and getattr(linked, "log_axes", None) is not None:
        x, y = linked.log_axes
        return Preview(raw, values, tuple(x), tuple(y), "RPM", "kPa", match)
    data = None if ws.protected else ws.raw
    x, xu = axis_labels(entry.x, entry.cols, data)
    y, yu = axis_labels(entry.y, entry.rows, data)
    return Preview(raw, values, x, y, xu, yu, match)


def scale_places(entry):
    """Exact decimal places of the linear scale, independent of the cell width."""
    return max(0, *(-Decimal(str(v)).normalize().as_tuple().exponent
                    for v in (entry.factor, entry.offset)))


def display_places(entry,values=()):
    # Display precision is independent of full editor/codec precision.
    available=3 if entry.inverse else min(6, scale_places(entry))
    return value_places(entry.name,entry.unit,entry.factor,entry.inverse,available,values)


def display(value, decimals=None):
    """None selects compact axis labels. Raw values explicitly use zero."""
    if value is None:
        return "—"
    n = 3 if decimals is None else min(6, max(0, decimals))
    text = f"{value:z.{n}f}"
    return text.rstrip("0").rstrip(".") if decimals is None else text
