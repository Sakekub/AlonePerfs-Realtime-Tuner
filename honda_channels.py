"""Optional local channel definitions for already-enabled Honda REF responses.

A channel definition never adds a request or a transport. It can only extract
a field from an existing response for an exact software ID and physical route.
"""
from dataclasses import replace
from math import isfinite
from can_parameters import Field, HONDA
from tuning_channels import EXTRA, SOURCES
from honda_scan import parse_software_id, HONDA_PATHS

PROFILE_KEYS=set(EXTRA)-set(SOURCES)-{"injector_duty_est"}
SWITCHES={"lockup","vtec_active"}
TRANS={"trans_input","trans_output","lockup","gear"}
REQUESTS={q.id:q for queries in HONDA.values() for q in queries}

def validate_profile(profile):
    if not isinstance(profile,dict) or profile.get("schema")!="didis-honda-channels-v1":
        raise ValueError("Select a Didis Honda channel definition.")
    software=profile.get("software_id")
    if not isinstance(software,str) or not software or not software.isascii() or parse_software_id(software.encode())!=software:
        raise ValueError("Enter the exact Honda Software ID.")
    route=next((info for info in HONDA_PATHS.values() if f"{info[0]:08X}"==profile.get("tx")),None)
    if not route:raise ValueError("Invalid Honda engine address.")
    if not isinstance(profile.get("evidence"),str) or not profile["evidence"].strip():
        raise ValueError("Missing reference for the offsets and units.")
    specs=profile.get("signals")
    if not isinstance(specs,dict) or not specs or not set(specs)<=PROFILE_KEYS:
        raise ValueError("Unsupported or empty channel list.")
    result={}
    for key,spec in specs.items():
        if not isinstance(spec,dict):raise ValueError("Invalid field definition.")
        qid=spec.get("request")
        q=REQUESTS.get(qid) if isinstance(qid,str) else None
        if not q or not (q in HONDA[route[3]] or (route[2]=="AT" and key in TRANS and q.module==0x1D)):
            raise ValueError(f"{key} does not use an allowed response for this address.")
        off,n=spec.get("offset"),spec.get("size")
        if type(off) is not int or type(n) is not int or n not in (1,2,4) or not 0<=off<=4096-n:
            raise ValueError(f"Invalid byte range for {key}.")
        mask=spec.get("mask")
        if key in SWITCHES:
            if type(mask) is not int or mask<=0 or mask>=1<<(8*n) or mask&(mask-1):
                raise ValueError(f"Expected a single status bit for {key}.")
        elif mask is not None:raise ValueError("Only status fields use a bit mask.")
        factor,bias=spec.get("factor"),spec.get("bias")
        signed=spec.get("signed",False)
        if type(signed) is not bool or not all(type(x) in (int,float) and abs(x)<=1e9 and isfinite(x) for x in (factor,bias)) or not factor:
            raise ValueError(f"Missing or invalid scaling for {key}.")
        if mask and (factor!=1 or bias!=0 or signed):raise ValueError("Status outputs are unsigned zero or one.")
        if spec.get("unit")!=EXTRA[key][1]:raise ValueError(f"Incorrect display unit for {key}.")
        if spec.get("endian") not in ("big","little"):raise ValueError("Specify the byte order.")
        invalid=spec.get("invalid",[])
        if not isinstance(invalid,list) or len(invalid)>32 or any(type(x) is not int or x<0 or x>=1<<(8*n) for x in invalid):
            raise ValueError("Invalid sentinel list.")
        def decode(data,i=off,size=n,order=spec["endian"],bad=tuple(invalid),bit=mask,sgn=signed,m=factor,b=bias):
            if len(data)<i+size:return None
            sample=data[i:i+size]
            raw=int.from_bytes(sample,order)
            if raw in bad:return None
            if bit:return int(bool(raw&bit))
            return int.from_bytes(sample,order,signed=sgn)*m+b
        title,unit,dp,lo,hi,_=EXTRA[key]
        result.setdefault(qid,[]).append(Field(key,title,unit,dp,lo,hi,"Honda profile",decode,"Honda REF"))
    return result

def apply_profile(queries,scan,profile):
    if not profile:return queries,""
    mapped=validate_profile(profile)
    if (scan.get("identity_error") or scan.get("manual_conflict") or scan.get("tx")!=profile["tx"]
            or scan.get("software_id","").replace("-","").upper()!=profile["software_id"].replace("-","")):
        return queries,"Profile inactive · check Software ID / CAN address"
    count=sum(len(mapped.get(q.id,())) for q in queries)
    if not count:return queries,"Profile inactive · enable matching REF"
    return [replace(q,fields=q.fields+tuple(mapped[q.id])) if q.id in mapped else q for q in queries],f"{count} profile signals"
