"""Offline KP tables inside the regular editor. No BIN or adapter writes."""
from dataclasses import dataclass
import math
import struct

import kp_import as kp
from display_precision import axis_places
from desktop_model import Map


@dataclass(frozen=True)
class Codec:
    start: int
    fmt: str
    factor: float
    offset: float = 0
    inverse: bool = False

    @property
    def width(self):
        return struct.calcsize(self.fmt)

    @property
    def limits(self):
        n = 1 << (8*self.width)
        return (-n//2,n//2-1) if self.fmt[-1].islower() else (0,n-1)

    def display(self, raw, dp):
        if self.inverse and not raw:
            raise ValueError("Zero has no reciprocal KP value.")
        value = self.factor/raw if self.inverse else self.factor*raw
        return round(value+self.offset,dp)

    def raw(self, value):
        return struct.unpack(self.fmt, self.encode(value))[0]

    def encode(self, value):
        delta = value-self.offset
        if self.inverse and not delta:
            raise ValueError("This value has no KP representation.")
        word = self.factor/delta if self.inverse else delta/self.factor
        if not math.isfinite(word):
            raise ValueError("Invalid KP scale.")
        low,high = self.limits
        word = min(high,max(low,round(word)))
        if self.inverse and not word:
            raise ValueError("Invalid reciprocal value.")
        return struct.pack(self.fmt,word)


def make_map(entry, preview, number, folder):
    code = kp.FORMATS[entry.order,entry.width]
    if entry.signed:
        code = code[0]+code[1].lower()
    if not entry.factor or any(v is None for v in preview.values):
        raise ValueError("Undefined KP scaling. Use Browse MapPack for the raw cells.")
    codec = Codec(entry.address,code,entry.factor,entry.offset,entry.inverse)
    first,last = codec.limits
    if entry.inverse:
        if first < 0:
            raise ValueError("Signed reciprocal tables are preview only.")
        first = 1
    dp = max(entry.decimals, 6 if entry.inverse else 0, kp.scale_places(entry))
    if dp > 10:
        raise ValueError("Scale exceeds the editor precision.")
    low,high = sorted(codec.display(v,dp) for v in (first,last))
    values = [codec.display(v,dp) for v in preview.raw]
    if low == high or any(codec.raw(v) != raw for v,raw in zip(values,preview.raw)):
        raise ValueError("KP precision is ambiguous. Use Browse MapPack.")
    unit = entry.unit or ("°" if "ignition" in entry.name.casefold() and entry.factor == .1
                          else "λ" if entry.inverse and entry.factor == 128 else "raw" if entry.factor==1 else "scaled")
    bits = f"{entry.width*8}-bit" + ((" BE" if code[0]==">" else " LE") if entry.width>1 else "")
    m = Map(f"kp_{number+1:04}",entry.name,bits,unit,low,high,dp,values,values[:],
            entry.address,list(preview.x),list(preview.y),"KP · Local draft")
    m.kp_number = number
    m.kp_display_dp = kp.display_places(entry,values)
    m.kp_folder = folder
    m.kp_axes = preview.x_unit,preview.y_unit
    m.kp_axis_dp = tuple(axis_places(unit,axis) for unit,axis in zip(m.kp_axes,(m.x,m.y)))
    m.kp_step = abs(entry.factor) if not entry.inverse else 0.001
    m.kp_codec = codec
    return m


def native_codec(m):
    if getattr(m,"phase6_native_lambda",False):
        return Codec(m.offset,">B",128,inverse=True)
    if getattr(m,"sd_model",False):
        return Codec(m.offset,">H",.001)
    if m.indexed_ignition or getattr(m,"file_ignition",False):
        return Codec(m.offset,">H",.1)
    if m.bits=="8-bit" and m.unit=="raw":
        return Codec(m.offset,">B",1)


class Binding:
    def __init__(self, ws, pack):
        self.digest = pack.digest
        self.base = next((i for i,m in enumerate(ws.maps) if hasattr(m,"kp_number")),len(ws.maps))
        self.maps = ws.maps[:self.base]
        self.targets = {}
        self.errors = {}
        self.codecs = {}
        budget = 131072
        folders = {g.key:g.name for g in pack.groups()}
        for i,entry in enumerate(pack.maps):
            try:
                if entry.rows*entry.cols > budget:
                    raise ValueError("Editor capacity reached. Preview this table in Browse MapPack.")
                v = kp.preview(ws,entry)
                if ws.protected:
                    # Keep protected images confined to existing editor permissions and tables.
                    self.targets[i] = v.match
                    continue
                m = make_map(entry,v,i,folders[entry.group_id])
            except ValueError as exc:
                self.errors[i] = str(exc)
                continue
            budget -= len(m.cells)
            index = len(self.maps)
            self.targets[i] = index
            self.codecs[index] = m.kp_codec
            self.maps.append(m)
        if not self.targets:
            return
        if not ws.protected:
            for i,m in enumerate(self.maps[:self.base]):
                if m.offset is None or not ws._can_edit_map(m,"offline","idle"):
                    continue
                codec = native_codec(m)
                if codec:
                    self.codecs[i] = codec

    def expand(self, ws, updates, strict=False):
        """Stage affected bytes only, then derive every overlapping view before committing."""
        patches = {}
        outputs = {i:v for i,v in updates.items() if i not in self.codecs}
        for i,values in updates.items():
            if i not in self.codecs:
                continue
            codec = self.codecs[i]
            m = ws.maps[i]
            for k,(before,value) in enumerate(zip(m.cells,values)):
                if before == value:
                    continue
                start = codec.start + k*codec.width
                for pos,b in enumerate(codec.encode(value),start):
                    if patches.setdefault(pos,b) != b:
                        raise ValueError("Conflicting edits in overlapping KP tables.")
        if not patches:
            return outputs
        first,last = min(patches),max(patches)
        for i,codec in self.codecs.items():
            m = ws.maps[i]
            width = codec.width
            a = max(0,(first-codec.start)//width)
            b = min(len(m.cells),(last-codec.start)//width+1)
            if a>=b:
                continue
            cells = m.cells[:]
            for k in range(a,b):
                p = codec.start+k*width
                if not any(pos in patches for pos in range(p,p+width)):
                    continue
                old = codec.encode(cells[k])
                data = bytes(patches.get(p+j,byte) for j,byte in enumerate(old))
                value = codec.display(struct.unpack(codec.fmt,data)[0],m.dp)
                if codec.encode(value)!=data or not m.lo<=value<=m.hi:
                    raise ValueError("Edit is outside the precision of an overlapping table.")
                cells[k] = value
            if cells != m.cells:
                outputs[i] = cells
        if strict:
            for i in self.codecs:
                if outputs.get(i,ws.maps[i].cells)!=updates.get(i,ws.maps[i].cells):
                    m=ws.maps[i]
                    # Before 0.7.39 these native MOD ignition views were read
                    # only and absent from saved KP drafts. Derive their values
                    # from the consistent KP bytes when restoring onto a fresh BIN.
                    if (getattr(m,"modified_file_ignition",False) or getattr(m,"file_lambda",False)) and i not in updates and m.cells==m.original:
                        continue
                    raise ValueError("Inconsistent KP draft values. No edits applied.")
        return outputs


def attach(ws,pack):
    if ws.raw is None:
        return None
    previous = getattr(ws,"kp_binding",None)
    if previous and previous.digest == pack.digest:
        return previous
    if ws.ram_sim is not None:
        raise ValueError("Stop RAM simulation before importing a MapPack.")
    if ws.unsaved():
        raise ValueError("Save your current draft before importing another MapPack.")
    binding = Binding(ws,pack)
    if not binding.targets:
        raise ValueError(next(iter(binding.errors.values()),"No supported KP tables."))
    if any(m.cells!=m.original for m in ws.maps):
        raise ValueError("Reopen the original BIN before switching MapPacks. Keep your saved draft.")
    ws.maps = binding.maps
    ws.kp_binding = binding
    if not ws.tune_source and not ws.protected:
        ws.tune_source = "MapPack BIN"
    if ws.index >= binding.base:
        ws.choose(next(iter(binding.targets.values())))
    ws.undo.clear()
    return binding
