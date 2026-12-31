"""Exact-ORI KP scaling review. Never grants edits or supplies ECU addresses."""
import hashlib,json,struct,zlib
from functools import lru_cache
from pathlib import Path
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.exceptions import InvalidTag
from bundled_mappack import _KEY
from display_precision import value_places,axis_places
RESOURCE=Path(__file__).resolve().parent/"assets"/"catalog"/"21ad9f0c75e84b32.rsc"
MAGIC=b"DTSMP06"
SIZE=65536
SHA="8833944591587b81c758d5fb1ce26195887024fbff6712e3f989c4fff2f9cfba"

def load(path=None):
    with Path(path or RESOURCE).open("rb") as stream:
        blob=stream.read(len(MAGIC)+12+SIZE+17)
    if len(blob)!=len(MAGIC)+12+SIZE+16 or not blob.startswith(MAGIC):
        raise ValueError("Phase 6 scaling resource incomplete.")
    k=len(MAGIC)
    try: data=AESGCM(_KEY).decrypt(blob[k:k+12],blob[k+12:],MAGIC)
    except InvalidTag as exc:raise ValueError("Phase 6 scaling authentication failed.") from exc
    n=struct.unpack_from(">I",data)[0]
    if not 0<n<=SIZE-4:raise ValueError("Invalid Phase 6 payload.")
    try:
        dec=zlib.decompressobj();raw=dec.decompress(data[4:4+n],2*1024*1024)
    except zlib.error as exc:raise ValueError("Invalid Phase 6 compression.") from exc
    if not dec.eof or dec.unused_data or hashlib.sha256(raw).hexdigest()!=SHA:
        raise ValueError("Phase 6 scaling catalog integrity failed.")
    return json.loads(raw)

@lru_cache(maxsize=1)
def catalog():
    import rna_phase5
    doc=load()
    if doc["schema"]!="didis-rna-phase6-scaling-v1" or doc["base_sha256"]!=rna_phase5.CATALOG_SHA:
        raise ValueError("Phase 6 catalog schema mismatch.")
    return doc["profiles"]

def profile(sw,p):
    item=catalog().get(sw)
    # Test/legacy private catalogs can still fall back to raw review; no
    # physical scale is assigned to a nonmatching ROM.
    if item is None or item["sha256"]!=p["sha256"]:return None
    ids={d["id"] for d in p["descriptors"]+p["raw_views"]}
    if set(item["maps"])!=ids:raise ValueError("Phase 6 descriptor inventory differs.")
    return item["maps"]

def signed(v,bits=16):
    return v-(1<<bits) if v>=(1<<(bits-1)) else v

def signed_axis(values):
    converted=[signed(v) for v in values]
    return any(v>=32768 for v in values) and any(a>b for a,b in zip(values,values[1:])) and all(a<=b for a,b in zip(converted,converted[1:]))

def number(v,factor,inverse=False):
    return (factor/v if v else None) if inverse else v*factor

def expression(rule):
    return f'{rule["factor"]:g} / raw' if rule.get("inverse") else f'raw × {rule["factor"]:g}'

def describe_z(rule,cells,bits):
    state=rule["state"]
    if state=="factor conflict":
        formulas=" / ".join(expression(dict(factor=f,inverse=inv)) for f,inv,s in rule["alternatives"])
        return [signed(v,bits) if rule["signed"] else v for v in cells],"raw",0,"Z factor conflict: "+formulas
    if state=="unknown" or (state=="sign conflict" and any(v>=1<<(bits-1) for v in cells)):
        return cells[:],"raw",0,"Z scale/sign unresolved · RAW"
    vals=[signed(v,bits) if rule["signed"] else v for v in cells]
    values=[number(v,rule["factor"],rule["inverse"]) for v in vals]
    dp=rule["dp"]
    values=[round(v,dp) if v is not None else None for v in values]
    note=expression(rule)
    if state=="sign conflict":note+=" · Signedness unresolved (stock values agree)"
    return values,rule["unit"],dp,note

def describe_axis(values,rule,name):
    is_signed=signed_axis(values)
    data=[signed(v) for v in values] if is_signed else values[:]
    note=name+(" S16 candidate" if is_signed else " U16")
    if rule["state"]=="scaled":
        f=rule["factor"]
        data=[round(v*f,6) for v in data]
        label=rule["unit"] or name+" scaled"
        return data,label,note+f" × {f:g}",is_signed
    if rule["state"]=="factor conflict":
        note+=" · factor conflict "+" / ".join(f"{v:g}" for v in rule["alternatives"])
    else:note+=" · unknown scale"
    return data,"Raw "+name,note,is_signed

def apply_review(m,d,cells,axes,rule):
    """Change presentation only, retaining unmodified unsigned words for audit."""
    values,unit,dp,note=describe_z(rule["z"],cells,d["element_bits"])
    m.phase6_raw=cells[:]
    m.cells=values;m.original=values[:];m.unit=unit;m.dp=dp
    z=rule["z"]
    m.kp_display_dp=value_places(m.name,unit,z.get("factor"),z.get("inverse",False),dp,values)
    finite=[v for v in values if v is not None]
    m.lo=min(finite,default=0);m.hi=max(finite,default=1)
    names=["Index","Index"];notes=[note];count=0
    if len(axes)!=len(rule["axes"]):raise ValueError("Phase 6 axis inventory differs.")
    for i,(raw,a) in enumerate(zip(axes,rule["axes"])):
        out,names[i],detail,s=describe_axis(raw,a,"XY"[i])
        if i==0:m.x=out;m.original_x=out[:]
        else:m.y=out;m.original_y=out[:]
        notes.append(detail);count+=s
    m.kp_axes=tuple(names)
    m.kp_axis_dp=tuple(axis_places(name,axis) for name,axis in zip(names,(m.x,m.y)))
    m.phase6_note=" · ".join(notes)
    m.phase6_signed_axes=count
    m.source="Phase 6 · KP scale review · Read only"

def lambda_decode(raw):
    if not 1<=raw<=255:raise ValueError("Zero raw Lambda has no reciprocal value.")
    return round(128/raw,3)

def lambda_encode(value):
    return max(1,min(255,round(128/value)))

def lambda_quantize(m,value):
    v=round(max(m.lo,min(m.hi,value)),m.dp)
    return lambda_decode(lambda_encode(v)) if getattr(m,"phase6_native_lambda",False) else v

def native_lambda(m,cells,rule):
    # Preserve the established native editor permission. Only the encoding of
    # exact-ORI Lambda presentation changes, with legacy raw-count drafts.
    z=rule["z"]
    if not(z["state"]=="scaled" and z["inverse"] and z["factor"]==128 and not z["signed"] and all(cells)):
        return
    m.cells=[lambda_decode(v) for v in cells];m.original=m.cells[:]
    m.unit="λ (candidate)";m.dp=3;m.lo=lambda_decode(255);m.hi=128.
    m.phase6_native_lambda=True
    m.phase6_note="128 / raw · KP candidate; ECU target not hardware verified"
