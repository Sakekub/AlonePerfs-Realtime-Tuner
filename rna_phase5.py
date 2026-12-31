"""Phase 5 exact-ORI review definitions. No firmware bytes in the catalog."""
import hashlib
import json
import struct
from pathlib import Path
from functools import lru_cache

CATALOG_SHA = "cf65c27c9a6c08a1fa697284ce79f0db6b383d2b4da1c1548b026a850b1d5061"
SUPPORTED_SW=frozenset("37805-RNA-"+c for c in ("J040","Y330","Y710","Y730","Y750","Y820","Y830","Y840"))
CATALOG_PATH=Path(__file__).resolve().parent/"assets"/"profiles"/"rna_phase5.json"

def digest(raw):
    return hashlib.sha256(raw).hexdigest()

def validate_catalog(raw):
    """Verify the exact private descriptor data, never accept arbitrary definitions."""

    if digest(raw)!=CATALOG_SHA:
        raise ValueError("Phase 5 definition catalog failed integrity check.")
    data=json.loads(raw)
    if data["schema"]!="didis-rna-phase5-definitions-v1" or data["write_policy"]!="READ_ONLY":
        raise ValueError("Unsupported Phase 5 catalog.")
    return data["profiles"]

@lru_cache(maxsize=1)
def catalog():
    import bundled_mappack
    if bundled_mappack.RESOURCE.is_file():
        # Released applications always have the verified definitions, without
        # needing a private firmware library or a local account credential.
        return validate_catalog(bundled_mappack.load())
    from appearance import program_directory
    from protected_bin import Collection
    collection=Collection(program_directory())
    if collection.profile.exists():
        raw=collection.read_profile()
    elif CATALOG_PATH.is_file():
        # Compatibility with older private source kits.
        raw=CATALOG_PATH.read_bytes()
    else:
        raise ValueError("MapPack resource missing. Update or reinstall DidisTuningSuite.")
    return validate_catalog(raw)

def span(raw, offset, size):
    if type(offset)!=int or type(size)!=int or not 0<=offset<=len(raw)-size or size<1:
        raise ValueError("Phase 5 range outside ORI.")
    return raw[offset:offset+size]

def values(raw,bits):
    if bits==8:return list(raw)
    if bits==16 and len(raw)%2==0:return list(struct.unpack(">"+str(len(raw)//2)+"H",raw))
    raise ValueError("Unsupported Phase 5 raw type.")

def locked(d):
    if any(d[k] is not False for k in ("editable","axis_write","live_write")):
        raise ValueError("Writable Phase 5 review record rejected.")

def data_record(raw,d,hash_key):
    locked(d)
    bits=d["element_bits"]
    n=d["cols"]*d["rows"]
    if not 1<=d["cols"]<=2048 or not 1<=d["rows"]<=2048 or not 1<=n<=16384 or bits not in (8,16) or n*bits//8!=d["data_bytes"]:
        raise ValueError("Invalid Phase 5 dimensions.")
    start=int(d["rom_address"],16)
    block=span(raw,start,d["data_bytes"])
    if digest(block)!=d[hash_key]:
        raise ValueError("Phase 5 data checksum differs.")
    return values(block,bits)

def descriptor(raw,d):
    """Return flat unsigned values and raw breakpoint vectors."""
    cells=data_record(raw,d,"data_sha256")
    header=bytes.fromhex(d["descriptor_header_hex"])
    start=int(d["descriptor_address"],16)
    pointers=[int(a["address"],16) for a in d["axes"]]+[int(d["rom_address"],16)]
    expected=header+struct.pack(">"+"I"*len(pointers),*pointers)
    if span(raw,start,len(expected))!=expected:
        raise ValueError("Phase 5 descriptor header/pointers differ.")
    axes=[]
    for i,a in enumerate(d["axes"]):
        count=a["count"]
        if i>1 or a["element_bits"]!=16 or count!=(d["cols"],d["rows"])[i]:
            raise ValueError("Phase 5 axis dimensions differ.")
        b=span(raw,int(a["address"],16),2*count)
        if digest(b)!=a["sha256"]:raise ValueError("Phase 5 axis checksum differs.")
        axes.append(values(b,16))
    return cells,axes

def make_review(d,cells,axes,kind):
    from desktop_model import Map
    bits=d["element_bits"]
    x=list(axes[0]) if axes else list(range(1,d["cols"]+1))
    y=list(axes[1]) if len(axes)>1 else list(range(1,d["rows"]+1))
    m=Map("p5_"+d["id"],d["title"],"8-bit" if bits==8 else "16-bit BE",
          "raw",0,(1<<bits)-1,0,cells,cells[:],int(d["rom_address"],16),x,y,
          "Phase 5 · ORI snapshot · Read only")
    m.phase5_review=True
    m.phase5_folder=d["folder"]
    m.phase5_aliases=" / ".join(d["aliases"])+" "+" ".join("#"+str(i) for i in d["source_entries"])
    m.phase5_id=d["id"]
    m.phase5_kind=kind
    # Reuse the presentation-only generic axis labels. These axes are not
    # declared RPM/MAP, have no physical scale and never drive trace or edits.
    m.kp_axes=("Raw X" if axes else "Index","Raw Y" if len(axes)>1 else "Index")
    return m

def attach(ws):
    """Attach the audit snapshot only on the exact matching original; atomically."""
    if getattr(ws,"phase5_profile",None) is not None:return True
    ws.phase5_status=""
    if ws.raw is None or ws.name not in SUPPORTED_SW or ws.sha!=ws.layout_sha or len(ws.raw)!=1<<20:return False
    try:
        p=catalog().get(ws.name)
        if p is None or p["sha256"]!=ws.sha or p["size"]!=len(ws.raw) or digest(ws.raw)!=p["sha256"]:
            return False
        if p["write_policy"]!="DISABLED":raise ValueError("Phase 5 review policy differs.")
        import phase6_scaling as scaling
        rules=scaling.profile(ws.name,p)
        extra=[];targets={};native=0;native_aliases=[]
        for d in p["descriptors"]:
            cells,axes=descriptor(ws.raw,d)
            ident=d["id"]
            if ident in targets:raise ValueError("Duplicate Phase 5 descriptor.")
            if d["native_map"]:
                # Preserve the existing native calibration editor. The phase 5
                # record is an audit link, not a new alias or new write permission.
                found=[m for m in ws.maps if m.offset==int(d["rom_address"],16) and
                       m.rows==d["rows"] and m.cols==d["cols"] and m.bits.startswith(str(d["element_bits"])+"-bit")]
                if len(found)!=1:raise ValueError("Phase 5 native map did not match.")
                targets[ident]=found[0].id;native+=1
                native_aliases.append((found[0],d,cells))
            else:
                m=make_review(d,cells,axes,"Variant group" if d.get("variant") else "Descriptor candidate")
                if rules:scaling.apply_review(m,d,cells,axes,rules[ident])
                targets[ident]=m.id;extra.append(m)
        for d in p["raw_views"]:
            cells=data_record(ws.raw,d,"raw_sha256")
            m=make_review(d,cells,[],"Raw view · no unique descriptor")
            if d["id"] in targets:raise ValueError("Duplicate Phase 5 view.")
            if rules:scaling.apply_review(m,d,cells,[],rules[d["id"]])
            targets[d["id"]]=m.id;extra.append(m)
        if native!=8 or len(p["entries"])!=156:raise ValueError("Incomplete Phase 5 native or entry set.")
        for e in p["entries"].values():
            if e["editable"] or e["live_write"] or any(i not in targets for i in e["descriptor_ids"]) or (e["raw_view_id"] and e["raw_view_id"] not in targets):
                raise ValueError("Invalid Phase 5 entry link.")
    except (OSError,ValueError,KeyError,TypeError,struct.error) as exc:
        ws.phase5_status="Phase 5 unavailable: "+str(exc)
        return False
    for m,d,cells in native_aliases:
        m.phase5_native=True
        m.phase5_folder=d["folder"]
        m.phase5_id=d["id"]
        m.phase5_aliases=" / ".join([m.name,*d["aliases"]])+" "+" ".join("#"+str(i) for i in d["source_entries"])
        m.name=d["title"]
        if rules:
            rule=rules[d["id"]]
            if str(d["native_map"]).startswith("lambda"):scaling.native_lambda(m,cells,rule)
            elif rule["z"]["state"]=="sign conflict":m.phase6_note="0.1° · Signedness unresolved; existing native editor retained"
    ws.maps.extend(extra)
    ws.phase5_profile=p
    ws.phase5_targets=targets
    ws.phase5_status=f"Phase {6 if rules else 5} · {len(p['descriptors'])} descriptors / {len(p['raw_views'])} raw views"
    return True

def linked_maps(ws,entry):
    """Resolve deduplicated audit links to map IDs, including split components."""
    p=getattr(ws,"phase5_profile",None)
    if not p:return ()
    e=p["entries"][str(entry)]
    ids=e["descriptor_ids"]+([e["raw_view_id"]] if e["raw_view_id"] else [])
    wanted=[ws.phase5_targets[i] for i in ids]
    index={m.id:i for i,m in enumerate(ws.maps)}
    return tuple(index[i] for i in wanted if i in index)
