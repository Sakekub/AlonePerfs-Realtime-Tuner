"""Exact-source offline axis binding and guarded export, never ECU I/O."""
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path
import hashlib, json, math
from flash_preflight import ROM_SIZE, HEADER_END, PROFILES
from flash_integrity import pair

MAX_AXIS=128

def strictly_ascending(values,count):
    values=list(values)
    if count<2 or count>MAX_AXIS or len(values)!=count:
        raise ValueError(f"Require exactly {count} points")
    if any(type(v) not in (int,float) or not math.isfinite(v) for v in values):
        raise ValueError("Every breakpoint must be finite numeric")
    if values[0]<0:raise ValueError("RPM and absolute MAP must be nonnegative")
    if any(a>=b for a,b in zip(values,values[1:])):
        raise ValueError("Axis must be strictly increasing")
    return values

def digest(data):return hashlib.sha256(data).hexdigest()

@dataclass(frozen=True)
class Axis:
    name:str
    offset:int
    count:int
    size:int
    endian:str
    signed:bool
    factor:Decimal
    bias:Decimal
    expected:bytes

    @classmethod
    def parse(cls,name,value,protected):
        try:
            if name not in ("rpm","map"):raise ValueError("Unknown axis")
            off=value["offset"]
            if isinstance(off,str):off=int(off,0)
            count=value["count"];size=value["size"]
            if type(off) is not int or type(count) is not int or type(size) is not int or not 2<=count<=MAX_AXIS or size not in (1,2,4):raise ValueError("Invalid axis location/shape")
            if off<HEADER_END or off+count*size>ROM_SIZE or off%size:raise ValueError("Outside writable offline file region or misaligned")
            for start,end in protected:
                if off<end and start<off+count*size:raise ValueError("Axis overlaps protected identity")
            endian=value["endian"];signed=value["signed"]
            if endian not in ("big","little") or type(signed) is not bool:raise ValueError("Invalid encoding")
            factor=Decimal(str(value["factor"]));bias=Decimal(str(value.get("bias",0)))
            if not factor.is_finite() or factor<=0 or not bias.is_finite():raise ValueError("Invalid scaling")
            expected=bytes.fromhex(value["expected_hex"])
            if len(expected)!=count*size:raise ValueError("Expected bytes must cover entire axis")
            return cls(name,off,count,size,endian,signed,factor,bias,expected)
        except (KeyError,TypeError,InvalidOperation,OverflowError) as e:
            raise ValueError("Invalid axis definition") from e

    @property
    def end(self):return self.offset+self.size*self.count
    def decode(self,raw):
        result=[float(Decimal(int.from_bytes(raw[i:i+self.size],self.endian,signed=self.signed))*self.factor+self.bias) for i in range(0,len(raw),self.size)]
        return strictly_ascending(result,self.count)
    def encode(self,values):
        vals=strictly_ascending(values,self.count)
        chunks=[]
        for v in vals:
            try:
                d=(Decimal(str(v))-self.bias)/self.factor
                if not d.is_finite() or d!=d.to_integral_value():raise ValueError(f"{v} is not exactly representable with the supplied axis encoding")
                chunks.append(int(d).to_bytes(self.size,self.endian,signed=self.signed))
            except (InvalidOperation,OverflowError) as e:raise ValueError(f"{v} is outside axis encoding") from e
        raw=b"".join(chunks)
        self.decode(raw)
        return raw

class Binding:
    def __init__(self,source,definition):
        if len(source)!=ROM_SIZE:raise ValueError("Require complete 1 MiB source BIN")
        try:
            if definition["schema"]!="aloneperfs-axis-v1":raise ValueError("Unknown definition schema")
            if definition["source_sha256"].lower()!=digest(source):raise ValueError("Exact source SHA-256 differs")
            p=PROFILES[definition["profile"]]
            if source[p.cal_offset:p.cal_offset+len(p.cal_id)]!=p.cal_id.encode("ascii"):raise ValueError("Source calibration identity does not match")
            evidence=definition["evidence"].strip()
            if not evidence or len(evidence)>1000:raise ValueError("Provide source of independently reviewed axis offsets, units and encoding")
            specs=definition["axes"]
            if set(specs)!={"rpm","map"}:raise ValueError("Require RPM and MAP axis definitions")
        except (KeyError,TypeError,AttributeError) as e:raise ValueError("Definition missing required fields") from e
        self.source=bytes(source);self.profile=p.key;self.evidence=evidence;self.sha=digest(source)
        self.axes={name:Axis.parse(name,value,[(p.cal_offset,p.cal_offset+len(p.cal_id))]) for name,value in specs.items()}
        a,b=self.axes.values()
        if a.offset<b.end and b.offset<a.end:raise ValueError("Axis ranges overlap")
        for axis in self.axes.values():
            if source[axis.offset:axis.end]!=axis.expected:raise ValueError(f"{axis.name}: original expected bytes mismatch")
            axis.decode(axis.expected)
    def current(self):return {k:a.decode(a.expected) for k,a in self.axes.items()}
    def patch(self,values):
        if set(values)!=set(self.axes):raise ValueError("Both axis values required")
        out=bytearray(self.source);ranges=[]
        for k,a in self.axes.items():
            raw=a.encode(values[k]);out[a.offset:a.end]=raw
            ranges.append({"axis":k,"offset":hex(a.offset),"size":len(raw),"before_hex":a.expected.hex(),"after_hex":raw.hex(),"before":a.decode(a.expected),"after":a.decode(raw)})
        result=bytes(out)
        changed=[i for i,(a,b) in enumerate(zip(self.source,result)) if a!=b]
        if not changed:raise ValueError("Nothing changed")
        if any(not any(a.offset<=i<a.end for a in self.axes.values()) for i in changed):raise AssertionError("Unexpected binary diff")
        report={"status":"AXIS_EDIT_UNVERIFIED_FLASH","profile":self.profile,"source_sha256":self.sha,"output_sha256":digest(result),"operator_definition_evidence":self.evidence,"changes":ranges,"changed_bytes":len(changed),"source_sum8":sum(self.source)%256,"output_sum8":sum(result)%256,"checksum_corrected":False,"axis_semantics_verified":False,"flash_authorized":False}
        return result,report
    def save(self,path,values):
        p=Path(path)
        if not p.name.upper().endswith("_AXIS_UNVERIFIED_FLASH.BIN"):raise ValueError("Output must end _AXIS_UNVERIFIED_FLASH.bin")
        result,report=self.patch(values);pair(p,result,report)
        return report
