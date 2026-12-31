"""Display capabilities for one image and the DTC layout it shares with its ORI."""
from dataclasses import dataclass
from pathlib import Path
import json
import re
import tempfile

import flash_preflight as f

LABELS = {
    "lambda": "LAMBDA TABLE",
    "ignition": "IGNITION TABLE",
    "speed_density_direct_pw": "SPEED DENSITY",
    "dtc_off": "DTC OFF",
}
EXTRAS = ("speed_density_direct_pw", "dtc_off")
LEGACY = "DidisTuningSuite.features.v1"
FORMAT = "DidisTuningSuite.features.v2"
LAYOUT = "DidisTuningSuite.dtc_layout.v1"


@dataclass(frozen=True)
class Features:
    source: str
    keys: tuple[str, ...] = ()

    @property
    def labels(self):
        return tuple(LABELS[key]+(" REVIEW" if key=="dtc_off" else " AVAILABLE") for key in self.keys)


def folder():
    from appearance import program_directory
    return program_directory() / "Settings" / "ORI_Profiles"


def _digest(value):
    return isinstance(value,str) and bool(re.fullmatch("[0-9a-f]{64}",value))


def _read(path):
    try:
        if not path.is_file() or path.stat().st_size>4096:return None
        data=json.loads(path.read_text(encoding="utf-8-sig"))
        return data if isinstance(data,dict) else None
    except (OSError,ValueError,RecursionError):
        return None


def _write(target,data):
    target.parent.mkdir(exist_ok=True,parents=True)
    with tempfile.NamedTemporaryFile("w",dir=target.parent,delete=False,encoding="utf-8") as stream:
        temp=Path(stream.name)
        json.dump(data,stream,indent=2)
    try:temp.replace(target)
    finally:temp.unlink(missing_ok=True)


def _record(digest):
    if not _digest(digest):return None
    data=_read(folder()/(digest+".json"))
    if not data or data.get("sha256")!=digest or not isinstance(data.get("calibration"),str):
        return None
    if type(data.get("speed_density_direct_pw")) is not bool:return None
    base={"format","sha256","calibration","speed_density_direct_pw"}
    if data.get("format")==LEGACY:
        if set(data)==base|{"dtc_off"} and type(data["dtc_off"]) is bool:return data
    elif data.get("format")==FORMAT:
        fields={"reference_sha256","boot_sha256"}
        if set(data)==base|fields and all(_digest(data[k]) for k in fields):return data
    return None


def _layout_path(reference,boot):
    return folder()/"DTC"/reference/(boot+".json")


def shared_dtc(name,reference,boot):
    """Only an explicit workshop declaration, never an inference from a filename or a trouble code."""
    from ori_library import CATALOG
    if not _digest(reference) or not _digest(boot) or CATALOG.get(name)!=reference:return False
    path=_layout_path(reference,boot)
    if path.exists():
        data=_read(path)
        return data==dict(format=LAYOUT,calibration=name,reference_sha256=reference,
                          boot_sha256=boot,dtc_off=True) and data["dtc_off"] is True
    # Pre-layout profiles only carried a CALID. Preserve positive declarations
    # for the same calibration until the workshop saves a shared setting.
    for path in folder().glob("*.json"):
        item=_record(path.stem)
        if item and item["format"]==LEGACY and item["calibration"]==name and item["dtc_off"]:
            return True
    return False


def profile(digest):
    """An image is registered only by an exact per-file record, never by a shared DTC flag."""
    from ori_library import CATALOG
    data=_record(digest)
    if not data or data["calibration"] not in CATALOG:return None
    if data["format"]==FORMAT:
        if data["reference_sha256"]!=CATALOG[data["calibration"]]:return None
        data["dtc_off"]=shared_dtc(data["calibration"],data["reference_sha256"],data["boot_sha256"])
    return data


def from_workspace(ws):
    if ws.empty:return Features("")
    if any(getattr(m,"sd_model",False) for m in ws.maps):
        return Features("SD MODEL",("speed_density_direct_pw","ignition","lambda"))
    if getattr(ws.active,"j040",False):
        if ws.raw is None:return Features("J040 LIVE")
        return Features("J040 ORI" if ws.bin_badge=="ORI BIN" else "J040 MOD",("ignition","lambda"))
    ids={m.id for m in ws.maps}
    keys=[]
    if any(k.startswith("lambda") for k in ids):keys.append("lambda")
    if any(k.startswith("ign") for k in ids):keys.append("ignition")
    if ws.raw is None:
        if {"pwLow","pwHigh"}<=ids:keys.append("speed_density_direct_pw")
        return Features("DEMO",tuple(keys))
    if getattr(ws,"indexed_sw",False):return Features("SW MATCH",tuple(keys))
    if not ws.matching_boot:return Features("UNVERIFIED")
    return for_image(ws.name,ws.sha,ws.layout_sha,keys,ws.tune_source not in (None,"Fresh ORI"),
                     f.sha(ws.raw[:f.APPLICATION_START]))


def for_image(name,digest,reference,table_keys,use_ecu,boot):
    keys=list(table_keys)
    data=_record(digest)
    original=digest==reference
    source=("ECU BIN" if use_ecu else "ORI") if original else "BASE LAYOUT"
    registered=bool(data and data["calibration"]==name and
                    (data["format"]==LEGACY or
                     (data["reference_sha256"]==reference and data["boot_sha256"]==boot)))
    if registered:
        if data["speed_density_direct_pw"]:keys.append("speed_density_direct_pw")
        source="ORI PROFILE" if original else "FILE PROFILE"
    if (original or registered) and shared_dtc(name,reference,boot):
        keys.append("dtc_off")
    return Features(source,tuple(keys))


def identify(raw):
    from ori_library import APPLICATION_IDS,CATALOG,check_id
    import rna_tout
    if rna_tout.identify(raw):raise ValueError("Locked TOUT examples are simulations")
    names=[name for name,offset in APPLICATION_IDS.items() if raw[offset:offset+len(name)]==name.encode("ascii")]
    if len(names)!=1 or names[0] not in CATALOG:raise ValueError("Expected one known Honda calibration ID")
    name=names[0]
    check_id(name,raw)
    return name,CATALOG[name],f.sha(raw[:f.APPLICATION_START])


def register(path,*,speed_density_direct_pw,dtc_off=None,expected=None,previous=None,expected_shared=None):
    """Update a file-specific PW declaration and the optional shared layout declaration."""
    if type(speed_density_direct_pw) is not bool or (dtc_off is not None and type(dtc_off) is not bool):
        raise ValueError("Select explicit feature flags")
    raw=f.read_bin(path)
    name,reference,boot=identify(raw)
    digest=f.sha(raw)
    if expected is not None and digest!=expected:raise ValueError("File changed. Select the BIN again.")
    target=folder()/(digest+".json")
    if previous is None and target.exists():raise FileExistsError(target)
    if previous is not None and profile(digest)!=previous:
        raise ValueError("Profile changed. Select the BIN again.")
    shared=shared_dtc(name,reference,boot)
    if expected_shared is not None and expected_shared!=shared:
        raise ValueError("Shared DTC setting changed. Select the BIN again.")
    data=dict(format=FORMAT,sha256=digest,calibration=name,reference_sha256=reference,
              boot_sha256=boot,speed_density_direct_pw=speed_density_direct_pw)
    layout=dict(format=LAYOUT,calibration=name,reference_sha256=reference,boot_sha256=boot,
                dtc_off=shared if dtc_off is None else dtc_off)
    old=_record(digest)
    _write(target,data)
    try:
        _write(_layout_path(reference,boot),layout)
    except OSError:
        if old is None:target.unlink(missing_ok=True)
        else:_write(target,old)
        raise
    return target
