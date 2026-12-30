"""Four RNA review groups. All observations are read-only file comparisons."""
import csv
import io
from collections import Counter
from dataclasses import dataclass
from rna_signals import LAYOUT, KNOWN
import flash_preflight as f

@dataclass(frozen=True)
class Image:
    name: str
    kind: str
    digest: str
    observed: bytes

def inspect(data):
    if type(data) is not bytes or len(data)!=f.ROM_SIZE:
        raise ValueError("Expected a full 1 MiB RNA file.")
    digest=f.sha(data)
    ref=f.PROFILES["RNA-Y330"]
    name,kind=KNOWN.get(digest,(ref.cal_id,"Variant · unverified"))
    _,_,start,end,pos=LAYOUT[name]
    if data[pos:pos+len(name)]!=name.encode("ascii"):
        raise ValueError("Select a reviewed RNA BIN or supported Y330 file.")
    if name==ref.cal_id:
        if (data[pos+len(name)]!=0 or f.sha(data[:f.APPLICATION_START])!=ref.boot_sha or
            f.sha(data[f.APPLICATION_START:f.CHECKSUM_OFFSET]+data[f.CHECKSUM_OFFSET+1:f.HEADER_END])!=ref.header_sha):
            raise ValueError("Y330 file identity does not match.")
    return Image(name,kind,digest,data[start:end])

O2, EVAP, EGR, IMMO = GROUPS = ("Secondary O2", "EVAP", "EGR", "Immo")
# This attestation covers the 35 samples reviewed for this version.
REVIEWED_IMMO = (frozenset(KNOWN) if f.sha("\n".join(sorted(KNOWN)).encode()) ==
                 "67545cf7fee4e60ac50ca3e9e7154d5f224270ffa8665d94125cac9f923960e7" else frozenset())
FLAG_FIELDS = {O2:13, EVAP:11, EGR:3}
CODES = {
    O2: {
        "P0137": "Rear O2 signal low", "P0138": "Rear O2 signal high",
        "P0139": "Slow rear O2 response", "P0141": "Rear O2 heater circuit",
        "P2270": "Signal stays lean", "P2271": "Signal stays rich",
    },
    EVAP: {
        "P0443": "Purge valve circuit", "P0496": "High purge flow",
        "P0497": "Low purge flow", "P145C": "Purge flow fault",
        "P0451": "Tank pressure sensor range", "P0452": "Tank pressure signal low",
        "P0453": "Tank pressure signal high", "P1454": "Tank pressure sensor performance",
        "P0455": "Large leak", "P0456": "Very small leak", "P0457": "Check fuel cap seal",
        "P0498": "Vent valve circuit low", "P0499": "Vent valve circuit high",
        "P2422": "Vent valve stays closed",
    },
    EGR: {
        "P0400": "EGR leak indication", "P0401": "Low EGR flow",
        "P0404": "Valve range or performance", "P0406": "Valve position signal high",
        "P2413": "EGR system fault",
    },
    IMMO: {},
}

@dataclass(frozen=True)
class Summary:
    image: object
    counts: dict
    sources: dict
    flags: dict

    @classmethod
    def read(cls, data):
        image = inspect(data)
        origin,_,_,_,_=LAYOUT[image.name]
        flags={g:data[origin+relative]==1 for g,relative in FLAG_FIELDS.items()}
        sources={g:"DIRECT_READ" for g in FLAG_FIELDS}
        # Immo is the saved comparison result only, never a live security state.
        # A new profile must not inherit evidence from the same calibration ID.
        flags[IMMO]=True if image.digest in REVIEWED_IMMO else None
        sources[IMMO]="ARCHIVED_STRUCTURAL_MATCH" if flags[IMMO] else "PENDING"
        section = image.observed
        words = Counter(section[i:i+2] for i in range(0, len(section)-1, 2))
        counts = {code: words[bytes.fromhex(code[1:])] for group in GROUPS for code in CODES[group]}
        return cls(image,counts,sources,flags)

    def stats(self, group):
        if group == IMMO:
            return None
        numbers = [self.counts[c] for c in CODES[group]]
        return sum(n > 0 for n in numbers), sum(numbers)

    def status(self, group):
        if self.flags[group] is None:
            return "Pending"
        if not self.flags[group]:
            return "Differs"
        return "Archived match" if self.sources[group] == "ARCHIVED_STRUCTURAL_MATCH" else "Match"

def report(samples):
    out = io.StringIO(newline="")
    w = csv.writer(out)
    w.writerow(("calibration","kind","group","flag_comparison","flag_source","dtc","description",
                "word_matches","vehicle_tested","sha256"))
    for s in samples:
        for g in GROUPS:
            prefix = [s.image.name,s.image.kind,g,s.status(g),s.sources[g]]
            for code, info in CODES[g].items():
                w.writerow(prefix+[code,info,s.counts[code],"NO",s.image.digest])
            if g == IMMO:
                w.writerow(prefix+["","Reference only. No DTC inferred.","","NO",s.image.digest])
    return out.getvalue().encode("utf-8-sig")
