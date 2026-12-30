"""Local, read-only workshop references. An ECU CALID selects a file, never a readback."""
from dataclasses import dataclass, field
from pathlib import Path
from zipfile import ZipFile, BadZipFile
from datetime import datetime, timezone
import sqlite3
import re
import struct
import zlib

import flash_preflight as f
import flash_integrity
from project_vault import Vault
from desktop_model import DEFS, Workspace
import rna_tout
import ori_features
from honda_scan import software_identity

# Application identity in the supplied files. Do not use boot strings, filenames,
# gearbox guesses or a nearest software revision. No new bench profiles here.
APPLICATION_IDS = {
    "37805-RNA-J040": 0x1CDAC,
    "37805-RNA-Y330": 0x1CA74, "37805-RNA-Y710": 0x1CA74,
    "37805-RNA-Y730": 0x1CDAC, "37805-RNA-Y750": 0x1BD54,
    "37805-RNA-Y820": 0x1CA74, "37805-RNA-Y830": 0x1CA74,
    "37805-RNA-Y840": 0x1CDAC, "37805-RB7-Z530": 0x1C13C,
}
CATALOG = {name:digest for digest,(name,_,_) in DEFS.items() if name in APPLICATION_IDS}
PROJECT = "Honda ORI library"
VARIANTS = "Honda workshop variants"
ERRORS = (OSError, ValueError, sqlite3.Error, BadZipFile, RuntimeError, EOFError, zlib.error)


def resolve(ids):
    if not ids:
        raise ValueError("CALID unavailable")
    if len(ids) != 1:
        raise ValueError("Multiple CALIDs")
    value = ids[0].upper()
    for name in CATALOG:
        if value in (name, name.replace("-", "")):
            return name
    raise ValueError("Unknown CALID")


def check_id(name, data):
    offset = APPLICATION_IDS[name]
    if len(data) != f.ROM_SIZE or data[offset:offset+len(name)] != name.encode("ascii"):
        raise ValueError("Expected a full 1 MiB file for " + name)


def application_sw(raw,*,allow_unknown=False):
    """Read the application SW at a known slot. A boot ID can differ."""
    if len(raw)!=f.ROM_SIZE:
        raise ValueError("Expected a full 1 MiB BIN.")
    found=[]
    for offset in sorted(set(APPLICATION_IDS.values())):
        field=raw[offset:offset+14]
        if re.fullmatch(rb"37805-[A-Z0-9]{3}-[A-Z0-9]{4}",field):
            found.append((field.decode("ascii"),offset))
    if not found:raise ValueError("No application SW number found. Check the BIN model and file size.")
    if len(found)!=1:raise ValueError("Conflicting application SW numbers. No layout selected.")
    name,offset=found[0]
    if allow_unknown and name not in APPLICATION_IDS:return name
    if APPLICATION_IDS.get(name)!=offset or name not in CATALOG:
        raise ValueError(f"{name} · Unknown SW or unexpected application slot. No layout selected.")
    return name


# Descriptor positions only. Map data and axes are read from the selected file.
INDEXED_LAYOUTS={
    "37805-RNA-Y330":(0xc738,0xbe88),
    "37805-RNA-Y730":(0xc7a8,0xbef8),
}


def open_candidate(root,raw,label):
    """Read application SW first, compare only its own reference, then select tables."""
    raw=bytes(raw)
    name=application_sw(raw,allow_unknown=True)
    if rna_tout.identify(raw):raise ValueError("Open this locked example in the simulation workspace.")
    profile=CATALOG.get(name)
    if profile is None:
        ws=Workspace.file_info(name,raw,f.sha(raw),None,"No matching ORI for this SW. No tables loaded.")
        ws.bin_note="No reference for this SW"
        return None,ws
    reference=None
    note="Catalog SHA-256"
    try:
        reference=lookup(root,name)
    except MissingOriginal:
        pass
    except ERRORS:
        # Never consume a damaged local copy. Keep the verified catalog fallback visible.
        note="Library unavailable · Catalog SHA-256"
    digest=f.sha(raw)
    review=None
    if reference is not None:
        review=Review(name,reference,status="Local ORI")
        if raw==reference:
            note="Local ORI · Identical"
        else:
            try:
                review._use_import(raw,label)
                count=review.report["changed_bytes"]
                note="Local ORI · 1 byte differs" if count==1 else f"Local ORI · {count:,} bytes differ"
            except ValueError as exc:
                review.clear_readback(str(exc))
                note="Local ORI · Comparison incomplete"
    if digest==profile:
        # An exact file can serve as its own verified reference for this session.
        review=review or Review(name,raw,status="Verified original")
        ws=review.tune_workspace(False)
    elif reference is not None and raw[:f.APPLICATION_START]!=reference[:f.APPLICATION_START]:
        ws=Workspace.file_info(name,raw,digest,profile,"Boot area differs from local ORI. Tables unavailable.")
    elif name in INDEXED_LAYOUTS or name=="37805-RNA-J040":
        try:
            if name in INDEXED_LAYOUTS:
                ws=indexed_import(raw)
            else:
                import j040_trace
                ws=Workspace.file_info(name,raw,digest,profile,"J040 comparison")
                ws.maps=j040_trace.modified_tables(raw)
                ws.tune_source="Imported ECU BIN"
            if reference is not None:
                ws.matching_boot=True
                ws.indexed_sw=False
        except ValueError as exc:
            ws=Workspace.file_info(name,raw,digest,profile,str(exc))
    else:
        ws=Workspace.file_info(name,raw,digest,profile,"No table definitions for this SW. File information only.")
    ws.bin_note=note
    return review,ws


def indexed_import(raw):
    """Full-size local file, identified by SW. Never supplies an ORI or a bench profile."""
    raw=bytes(raw)
    digest=f.sha(raw)
    if digest in DEFS or rna_tout.identify(raw):
        raise ValueError("Use the reference or simulation loader for this file.")
    name=application_sw(raw)
    if name not in INDEXED_LAYOUTS:
        raise ValueError(f"{name} · Edited BIN not mapped for this SW. Use ECU → ORI / Compare.")
    if raw[:f.APPLICATION_START] in (bytes(f.APPLICATION_START),b"\xff"*f.APPLICATION_START):
        raise ValueError(f"{name} · Incomplete or padded boot area. Select a full BIN.")
    profile=CATALOG[name]
    _,ign,lam=DEFS[profile]
    timing,fuel=INDEXED_LAYOUTS[name]
    # Cross-check both ignition and all six lambda descriptors. Editing the
    # cell values or axis breakpoints does not change the layout pointers.
    positions=(timing,timing+20,*(fuel+d for d in (0,20,40,60,84,104)))
    values=(*ign,*(lam+200*i for i in range(6)))
    x_a,x_b=ign[0]-60,ign[1]-40
    y=ign[0]-20
    for i,(pos,start) in enumerate(zip(positions,values)):
        header,xp,yp,table=struct.unpack_from(">8sIII",raw,pos)
        expected=bytes.fromhex("14660a6666000000" if i<2 else "14660a6603000000")
        if (header!=expected or xp!=(x_a if i in (0,3,5,6) else x_b)
                or yp!=y or table!=start):
            raise ValueError(f"{name} · Table layout differs. Use ECU → ORI / Compare to inspect this file.")
    ws=Workspace()
    ws._load_tables(raw,digest,profile,"Imported ECU BIN",matching_boot=False,indexed_sw=True)
    return ws


def verified_name(data):
    digest = f.sha(data)
    if digest not in DEFS or DEFS[digest][0] not in CATALOG:
        raise ValueError("Unknown or modified ORI. Demo files are not references.")
    name = DEFS[digest][0]
    check_id(name, data)
    return name


def import_originals(root, path):
    """Validate all members before storing any. Never extract archive paths."""
    path = Path(path)
    data = {}
    if path.suffix.lower() == ".zip":
        if path.stat().st_size > 12 * f.ROM_SIZE:
            raise ValueError("ORI archive too large")
        with ZipFile(path) as archive:
            members = [m for m in archive.infolist() if m.filename.lower().endswith(".bin")]
            if not 1 <= len(members) <= len(CATALOG):
                raise ValueError("Expected a ZIP with one to nine original BIN files")
            for item in members:
                if item.file_size != f.ROM_SIZE:
                    raise ValueError("Expected complete 1 MiB files")
                with archive.open(item) as stream:
                    raw = stream.read(f.ROM_SIZE+1)
                data[verified_name(raw)] = raw
    else:
        raw = f.read_bin(path)
        data[verified_name(raw)] = raw
    vault = Vault(root)
    project = None
    for name,raw in data.items():
        existing = vault.original_version(CATALOG[name], f.ROM_SIZE)
        if existing:
            if vault.open_verified(existing)[1] != raw:
                raise ValueError("Archived original differs")
            continue
        if project is None:
            project = next((x["id"] for x in vault.projects() if x["name"] == PROJECT), None)
            if not project:
                project = vault.create(PROJECT)
        vault.import_bytes(project, "Original BIN", name+".bin", raw, "Workshop reference / "+name)
    return tuple(sorted(data))


class MissingOriginal(ValueError):pass


def lookup(root, name):
    if not (Path(root)/"projects.sqlite3").is_file():
        raise MissingOriginal("Import ORI first")
    vault = Vault(root)
    version = vault.original_version(CATALOG[name], f.ROM_SIZE)
    if not version:
        raise MissingOriginal("ORI missing · "+name[-4:])
    row, raw = vault.open_verified(version)
    if row["kind"] != "Original BIN" or verified_name(raw) != name:
        raise ValueError("ORI verification failed")
    return raw


def difference(name, original, target):
    if verified_name(original) != name:
        raise ValueError("Reference mismatch")
    check_id(name,target)
    digest = f.sha(target)
    if digest in rna_tout.BIN_SHA256.values():
        raise ValueError("TOUT simulation file, not a readback")
    if target[:f.APPLICATION_START] in (bytes(f.APPLICATION_START), b"\xff"*f.APPLICATION_START):
        raise ValueError("Incomplete or padded boot area")
    counts = []
    first = last = None
    step = 16384
    for start in range(0, f.ROM_SIZE, step):
        a,b = original[start:start+step],target[start:start+step]
        changed = [i for i,(x,y) in enumerate(zip(a,b)) if x!=y] if a!=b else []
        counts.append(len(changed))
        if changed:
            if first is None:
                first = start+changed[0]
            last = start+changed[-1]
    return dict(calibration_id=name, bytes=f.ROM_SIZE, reference_sha256=CATALOG[name],
                comparison_sha256=digest, identical=original==target, changed_bytes=sum(counts),
                file_block_bytes=step, changed_by_block=counts, first_offset=first, last_offset=last,
                flash_authorized=False)


@dataclass
class Review:
    name: str = ""
    reference: bytes | None = field(default=None,repr=False)
    scan: dict = field(default_factory=dict)
    status: str = "Select ORI"
    report: dict | None = None
    saved: Path | None = None
    readback: bytes | None = field(default=None,repr=False)
    read_error: str = ""
    read_label: str = ""

    def clear_readback(self,error=""):
        self.report=self.readback=self.saved=None
        self.read_error=error
        self.read_label=""

    def import_readback(self,path):
        self.clear_readback()
        raw=f.read_bin(path)
        self._use_import(raw,Path(path).name)

    def _use_import(self,raw,label):
        self.report=self.compare(raw)
        self.readback=raw
        self.read_label=label

    @classmethod
    def variant(cls,root,raw,label):
        """Keep an exact workshop variant on the comparison side of a verified stock ORI."""
        digest=f.sha(raw)
        data=ori_features.profile(digest)
        if not data or digest in DEFS or data["calibration"] not in CATALOG:
            return None
        name=data["calibration"]
        check_id(name,raw)
        review=cls.manual(root,name)
        if raw[:f.APPLICATION_START]!=review.reference[:f.APPLICATION_START]:
            raise ValueError("Boot area differs. Use Open BIN / variant for read-only comparison.")
        review._use_import(raw,label)
        return review

    def save_variant(self,root):
        """The explicit Import action is the only place we archive a workshop BIN."""
        if not self.report or self.report.get("source")!="IMPORTED_BIN" or self.features(True).source!="FILE PROFILE":
            raise ValueError("This file has no matching workshop profile")
        vault=Vault(root)
        group=next((p["id"] for p in vault.projects() if p["name"]==VARIANTS),None)
        if not group:group=vault.create(VARIANTS)
        digest=f.sha(self.readback)
        for item in vault.versions(group):
            if item["kind"]=="Modified BIN" and item["sha"]==digest and item["note"]==self.name:
                vault.open_verified(item["id"])
                return item["id"]
        return vault.import_bytes(group,"Modified BIN",self.read_label,self.readback,self.name)

    def saved_variants(self,root):
        if not self.reference or not (Path(root)/"projects.sqlite3").is_file():return []
        vault=Vault(root)
        rows=[]
        for project in vault.projects():
            if project["name"]!=VARIANTS:continue
            for item in vault.versions(project["id"]):
                if item["kind"]!="Modified BIN" or item["note"]!=self.name:continue
                data=ori_features.profile(item["sha"])
                if data and data["calibration"]==self.name:
                    rows.append(item)
        return rows

    def open_variant(self,root,version):
        """Use an independent review so switching the picker never discards a readback."""
        if not any(item["id"]==version for item in self.saved_variants(root)):
            raise ValueError("Variant is no longer available")
        row,raw=Vault(root).open_verified(version)
        other=Review.variant(root,raw,row["name"])
        if not other or other.name!=self.name or other.reference!=self.reference or other.features(True).source!="FILE PROFILE":
            raise ValueError("Variant does not match the selected ORI")
        other.scan=self.scan.copy()
        return other

    def features(self,use_ecu=False):
        if self.reference is None or (use_ecu and self.readback is None):
            return ori_features.Features("")
        # Do not recalculate the whole diff or copy map cells when repainting the picker.
        unknown=ori_features.Features("UNVERIFIED")
        reference=f.sha(self.reference)
        if (len(self.reference)!=f.ROM_SIZE or CATALOG.get(self.name)!=reference or
                reference not in DEFS or DEFS[reference][0]!=self.name):return unknown
        digest=reference
        if use_ecu:
            digest=f.sha(self.readback)
            if (not self.report or len(self.readback)!=f.ROM_SIZE
                    or self.report.get("comparison_sha256")!=digest
                    or self.report.get("reference_sha256")!=reference
                    or self.report.get("calibration_id")!=self.name
                    or self.readback[:f.APPLICATION_START]!=self.reference[:f.APPLICATION_START]):return unknown
        _,ign,lam=DEFS[reference]
        tables=[]
        if self.name=="37805-RNA-J040" and digest==reference:tables.extend(("lambda","ignition"))
        if lam is not None:tables.append("lambda")
        if ign:tables.append("ignition")
        return ori_features.for_image(self.name,digest,reference,tables,use_ecu,
                                      f.sha(self.reference[:f.APPLICATION_START]))

    def tune_workspace(self,use_ecu):
        if self.reference is None or verified_name(self.reference)!=self.name:
            raise ValueError("A verified ORI is required")
        raw=self.reference
        source="Fresh ORI"
        if use_ecu:
            if not self.report or self.readback is None:
                raise ValueError("Choose a complete ECU readback first")
            raw=self.readback
            checked=self.compare(raw,self.report.get("evidence"))
            if any(self.report.get(k)!=checked[k] for k in
                   ("source","comparison_sha256","reference_sha256","calibration_id")):
                raise ValueError("Readback changed. Compare it again.")
            source="ECU ×2" if checked["source"]=="BENCH_TWO_READS" else "Imported ECU BIN"
        ws=Workspace()
        ws._load_tables(raw,f.sha(raw),f.sha(self.reference),source,
                        raw[:f.APPLICATION_START]==self.reference[:f.APPLICATION_START])
        return ws

    @classmethod
    def scanned(cls,root,scan):
        result = cls(scan=dict(scan))
        try:
            value,_,problem=software_identity(scan.get("calids",()),scan.get("application_id",""),
                                              scan.get("identity_error",""))
            if problem:raise ValueError(problem)
            result.name = resolve((value,))
            result.reference = lookup(root,result.name)
            result.status = "Loaded from library"
        except ERRORS as e:
            result.status = str(e)
        return result

    @classmethod
    def manual(cls,root,name):
        return cls(name,lookup(root,name),status="Manual selection")

    @property
    def bench(self):
        return bool(self.reference and any(p.cal_id==self.name and p.reference_sha==f.sha(self.reference)
                                          for p in f.PROFILES.values()))

    def compare(self,raw,evidence=None):
        if self.reference is None:
            raise ValueError("Missing ORI")
        info = difference(self.name,self.reference,raw)
        if evidence is not None:
            read = evidence.get("read_report",{})
            if not (self.bench and not evidence.get("error") and evidence.get("channel_closed")
                    and evidence.get("reference_sha256")==info["reference_sha256"]
                    and read.get("status")=="TWO_READS_MATCH" and read.get("reads_equal")
                    and read.get("pass_count")==2 and read.get("bytes")==len(raw)
                    and read.get("sha256")==info["comparison_sha256"]
                    and read.get("calibration_ids")==[self.name]):
                raise ValueError("No confirmed two-pass readback for this reference")
        info.update(source="IMPORTED_BIN" if evidence is None else "BENCH_TWO_READS",
                    reference_source="LOCAL_ORI",scan=self.scan,created=datetime.now(timezone.utc).isoformat(),
                    evidence=evidence)
        return info

    def save_readback(self,directory,raw,evidence):
        if evidence is None:
            raise ValueError("Missing read evidence")
        report = self.compare(raw,evidence)
        directory = Path(directory)
        directory.mkdir(parents=True,exist_ok=True)
        path = directory/(self.name+datetime.now(timezone.utc).strftime("_ECU_%Y%m%dT%H%M%S_%fZ.bin"))
        flash_integrity.pair(path,raw,report)
        self.report,self.saved = report,path
        self.readback=bytes(raw)
        self.read_error=""
        self.read_label=path.name
