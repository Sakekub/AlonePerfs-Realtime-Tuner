"""Local what-if selections. No ECU transport, DTC addresses, clear operation or firmware output."""
from dataclasses import dataclass
from pathlib import Path
import hashlib
import json
import re
import tempfile

# Illustrative labels for the visual prototype, not a catalogue read from a vehicle.
SAMPLES = (
    ("P0101","Mass air flow sensor range","Air intake"),
    ("P0102","Mass air flow sensor low input","Air intake"),
    ("P0103","Mass air flow sensor high input","Air intake"),
    ("P0106","Manifold pressure sensor range","Air intake"),
    ("P0107","Manifold pressure sensor low input","Air intake"),
    ("P0108","Manifold pressure sensor high input","Air intake"),
    ("P0112","Intake air temperature low input","Temperature"),
    ("P0113","Intake air temperature high input","Temperature"),
    ("P0117","Coolant temperature low input","Temperature"),
    ("P0118","Coolant temperature high input","Temperature"),
    ("P0122","Throttle position sensor A low input","Throttle"),
    ("P0123","Throttle position sensor A high input","Throttle"),
    ("P0222","Throttle position sensor B low input","Throttle"),
    ("P0223","Throttle position sensor B high input","Throttle"),
    ("P0325","Knock sensor circuit","Engine"),
    ("P0335","Crankshaft position sensor circuit","Engine"),
    ("P0340","Camshaft position sensor A circuit","Engine"),
    ("P0500","Vehicle speed sensor","Vehicle"),
    ("P0562","System voltage low","Electrical"),
    ("P0563","System voltage high","Electrical"),
    ("P0603","Control module memory","Electrical"),
    ("P0650","Malfunction indicator lamp circuit","Electrical"),
    ("P0705","Transmission range sensor circuit","Transmission"),
    ("P0715","Input speed sensor circuit","Transmission"),
    ("P0720","Output speed sensor circuit","Transmission"),
    ("U0100","Engine controller communication","Network"),
    ("U0101","Transmission controller communication","Network"),
)
DEFAULTS={code:(desc,group) for code,desc,group in SAMPLES}
FORMAT="DidisTuningSuite.dtc-preview.v1"
CODE=re.compile(r"[PBCU][0-3][0-9A-F]{3}")
HASH=re.compile(r"[a-f0-9]{64}")


@dataclass(frozen=True)
class Sources:
    name: str
    reference: str
    variant: str=""
    variant_label: str="SD"
    demo: bool=False

    def __post_init__(self):
        if not HASH.fullmatch(self.reference) or (self.variant and
                (not HASH.fullmatch(self.variant) or self.reference==self.variant)):
            raise ValueError("Invalid DTC preview identity")

    @property
    def columns(self):
        columns=[("ORI",self.reference)]
        if self.variant:columns.append((self.variant_label,self.variant))
        return tuple(columns)

    @classmethod
    def simulation(cls,name):
        def tag(kind):
            return hashlib.sha256((name+" / draft-only / "+kind).encode()).hexdigest()
        return cls(name,tag("ORI"),tag("SD"),"SD",True)


def for_review(review):
    if "dtc_off" not in review.features().keys:
        raise ValueError("No shared DTC layout has been declared for this ORI.")
    ref=hashlib.sha256(review.reference).hexdigest()
    other=review.features(True).keys
    if "dtc_off" in other:
        digest=hashlib.sha256(review.readback).hexdigest()
        if digest!=ref:
            return Sources(review.name,ref,digest,"SD" if "speed_density_direct_pw" in other else "BIN")
    return Sources(review.name,ref)


def for_workspace(ws,review=None):
    import ori_features
    if ws.empty:raise ValueError("Open a file or a demo first.")
    if ws.raw is None:
        return Sources.simulation(ws.demo_profile.split()[0] if "-" in ws.demo_profile else "Honda CAN")
    keys=ori_features.from_workspace(ws).keys
    if "dtc_off" not in keys:raise ValueError("This file has no confirmed DTC layout.")
    if ws.sha!=ws.layout_sha:
        return Sources(ws.name,ws.layout_sha,ws.sha,"SD" if "speed_density_direct_pw" in keys else "BIN")
    if review and review.name==ws.name and review.reference==ws.raw:
        return for_review(review)
    return Sources(ws.name,ws.layout_sha)


def draft_path(sources):
    from appearance import program_directory
    group="Demo" if sources.demo else "Files"
    return program_directory()/"Settings"/"DTC_Preview"/group/(sources.reference+".json")


def read_doc(path,sources):
    if not path.exists():return None
    if path.stat().st_size>1024*1024:raise ValueError("The DTC preview file is too large.")
    data=json.loads(path.read_text(encoding="utf-8"))
    if (not isinstance(data,dict) or data.get("format")!=FORMAT or data.get("preview_only") is not True
            or data.get("reference")!=sources.reference or data.get("demo") is not sources.demo
            or not isinstance(data.get("off"),dict) or not isinstance(data.get("custom"),list)):
        raise ValueError("Wrong DTC preview format or source.")
    for digest,codes in data["off"].items():
        if not HASH.fullmatch(digest) or not isinstance(codes,list):raise ValueError("Invalid preview source.")
    for codes in (data["custom"],*data["off"].values()):
        if len(codes)>1024 or any(not isinstance(k,str) or not CODE.fullmatch(k) for k in codes):
            raise ValueError("Invalid code list in the saved preview.")
    allowed=set(DEFAULTS).union(data["custom"])
    if any(not set(codes)<=allowed for codes in data["off"].values()):
        raise ValueError("The preview includes an unknown code.")
    return data


class Draft:
    """A common code list with independent choices per file, including alternate SD files."""
    def __init__(self,sources):
        self.sources=sources
        self.path=draft_path(sources)
        self.doc=read_doc(self.path,sources)
        doc=self.doc or {}
        self.custom=set(doc.get("custom",[]))
        self.off=[set(doc.get("off",{}).get(d,[])) for _,d in sources.columns]
        self.history=[]
        self.saved=self.snapshot()

    def snapshot(self):
        return (frozenset(self.custom),tuple(frozenset(v) for v in self.off))

    @property
    def dirty(self):return self.snapshot()!=self.saved

    @property
    def selected(self):return set.union(*self.off)

    def rows(self,query="",only_off=False):
        query=query.strip().casefold()
        keys=self.selected if only_off else set(DEFAULTS).union(self.custom)
        rows=[]
        for code in sorted(keys):
            desc,group=DEFAULTS.get(code,("Custom preview code","Custom"))
            if query in (" ".join((code,desc,group))).casefold():
                rows.append((code,desc,group))
        return rows

    def record(self,before):
        if before!=self.snapshot():
            self.history.append(before)
            del self.history[:-100]

    def add(self,text):
        code=text.strip().upper()
        if not CODE.fullmatch(code):raise ValueError("Use a 5-character code such as P0101.")
        if code not in DEFAULTS and code not in self.custom:
            if len(self.custom)+len(DEFAULTS)>=1024:raise ValueError("Preview list is full.")
            before=self.snapshot()
            self.custom.add(code)
            self.record(before)
        return code

    def set_code(self,code,col,value):
        if code not in DEFAULTS and code not in self.custom:raise ValueError("Code not listed.")
        if type(value) is not bool or (col is not None and (type(col) is not int or not 0<=col<len(self.off))):
            raise ValueError("Invalid preview selection.")
        before=self.snapshot()
        for codes in self.off if col is None else [self.off[col]]:
            if value:codes.add(code)
            else:codes.discard(code)
        self.record(before)

    def reset(self):
        before=self.snapshot()
        for codes in self.off:codes.clear()
        self.record(before)

    def undo(self):
        if not self.history:return
        custom,off=self.history.pop()
        self.custom=set(custom)
        self.off=[set(codes) for codes in off]

    def save(self):
        self.path.parent.mkdir(parents=True,exist_ok=True)
        if read_doc(self.path,self.sources)!=self.doc:
            raise ValueError("The saved draft changed. Reopen the preview first.")
        groups=dict((self.doc or {}).get("off",{}))
        for (_,digest),codes in zip(self.sources.columns,self.off):groups[digest]=sorted(codes)
        data=dict(format=FORMAT,preview_only=True,reference=self.sources.reference,
                  demo=self.sources.demo,custom=sorted(self.custom),off=groups)
        text=json.dumps(data,indent=2)
        if len(text)>1024*1024:raise ValueError("Preview is too large to save.")
        stream=tempfile.NamedTemporaryFile("w",dir=self.path.parent,delete=False,encoding="utf-8",newline="\n")
        temp=Path(stream.name)
        try:
            with stream:stream.write(text)
            temp.replace(self.path)
        finally:temp.unlink(missing_ok=True)
        self.doc=data
        self.saved=self.snapshot()
