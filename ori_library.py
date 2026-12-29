"""Local, read-only workshop references. An ECU CALID selects a file, never a readback."""
from dataclasses import dataclass, field
from pathlib import Path
from zipfile import ZipFile, BadZipFile
from datetime import datetime, timezone
import sqlite3
import zlib

import flash_preflight as f
import flash_integrity
from project_vault import Vault
from desktop_model import DEFS, Workspace
import rna_tout
from honda_scan import software_identity

# Application identity in the supplied files. Do not use boot strings, filenames,
# gearbox guesses or a nearest software revision. No new bench profiles here.
APPLICATION_IDS = {
    "37805-RNA-Y330": 0x1CA74, "37805-RNA-Y710": 0x1CA74,
    "37805-RNA-Y730": 0x1CDAC, "37805-RNA-Y750": 0x1BD54,
    "37805-RNA-Y820": 0x1CA74, "37805-RNA-Y830": 0x1CA74,
    "37805-RNA-Y840": 0x1CDAC, "37805-RB7-Z530": 0x1C13C,
}
CATALOG = {name:digest for digest,(name,_,_) in DEFS.items() if name in APPLICATION_IDS}
PROJECT = "Honda ORI library"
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
                raise ValueError("Expected a ZIP with one to eight original BIN files")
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


def lookup(root, name):
    if not (Path(root)/"projects.sqlite3").is_file():
        raise ValueError("Import ORI first")
    vault = Vault(root)
    version = vault.original_version(CATALOG[name], f.ROM_SIZE)
    if not version:
        raise ValueError("ORI missing · "+name[-4:])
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
        self.report=self.compare(raw)
        self.readback=raw
        self.read_label=Path(path).name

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
