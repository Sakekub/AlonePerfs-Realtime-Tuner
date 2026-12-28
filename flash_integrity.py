"""Offline analysis only. These partitions are file-offset models, not ECU erase commands."""
import json,os
from pathlib import Path
import flash_preflight as f
LAYOUT=(4096,)*8+(98304,)+(131072,)*7
assert sum(LAYOUT)==f.ROM_SIZE

def inspect(reference,target):
    r=f.inspect(reference,target)
    prefix=target[:f.APPLICATION_START]
    state="EXACT" if r["checks"]["boot_identical"] else "ALL_FF_PREFIX" if prefix==b"\xff"*f.APPLICATION_START else "ALL_ZERO_PREFIX" if prefix==bytes(f.APPLICATION_START) else "DIFFERENT"
    rows=[];start=0
    for i,n in enumerate(LAYOUT):
        a,b=reference[start:start+n],target[start:start+n]
        change=sum(x!=y for x,y in zip(a,b))
        status="SAME" if not change else "PROTECTED / BLOCK" if i<8 else "CHANGED"
        if change and i<8 and b==b"\xff"*n:status="FF PAD / BLOCK"
        if i==8 and not r["checks"]["header_identical_except_sum8"]:status="HEADER / BLOCK"
        rows.append(dict(part=i,start=start,end_exclusive=start+n,size=n,changed=change,reference_sum8=sum(a)%256,target_sum8=sum(b)%256,status=status))
        start+=n
    r.update(prefix=state,rows=rows,possible_application_export=state=="ALL_FF_PREFIX",geometry_verified=False,flash_authorized=False)
    return r

def external(reference,target,corrected):
    before,after=inspect(reference,target),inspect(reference,corrected)
    if not before["eligible_for_offline_sum8_correction"] or not after["eligible_for_offline_sum8_correction"]:
        raise ValueError("Both images must match protected areas and CALID")
    expected,_=f.correct(reference,target);changes=sum(a!=b for a,b in zip(target,corrected))
    return {"status":"EXACT_MATCH_OFFLINE_SUM8_ONLY" if corrected==expected else "ADDITIONAL_OR_DIFFERENT_CHANGES",
            "changed_bytes":changes,"input_sha256":f.sha(target),"external_sha256":f.sha(corrected),
            "external_sum8":after["full_sum8"],"other_checksums_verified":False,"flash_authorized":False}

def pair(path,raw,report):
    p=Path(path);a=p.with_suffix(".json")
    if p.suffix.lower()!=".bin" or p.exists() or a.exists():raise ValueError("Choose new BIN + JSON filenames")
    created=[]
    try:
        for file,data in ((p,raw),(a,json.dumps(report,indent=2).encode())):
            with file.open("xb") as stream:
                created.append(file);stream.write(data);stream.flush();os.fsync(stream.fileno())
            if file.read_bytes()!=data:raise OSError("Disk verification failed")
    except BaseException:
        for file in created:file.unlink(missing_ok=True)
        raise

def virtual(reference,target,backup=None,scope="full",stop=None):
    """Host memory only. Two scope models: full and changed file partitions.
    Does not call a driver or emulate a physical flash erase/recovery algorithm.
    """
    if scope not in ("full","changed"):raise ValueError("Unknown virtual mode")
    r=inspect(reference,target)
    if not r["eligible_for_offline_sum8_correction"] or not r["checks"]["sum8_zero"]:raise ValueError("Compatible, SUM8-passing target required")
    base=reference if backup is None else backup
    b=inspect(reference,base)
    if not b["eligible_for_offline_sum8_correction"] or not b["checks"]["sum8_zero"]:raise ValueError("Baseline not compatible")
    if base==target:raise ValueError("No changes to rehearse")
    chunks=[(i,min(i+4096,len(base))) for i in range(0,len(base),4096)]
    # Virtual changed units are not instrument erase sectors; protect prefix.
    units=chunks if scope=="full" else [(i,j) for i,j in chunks if base[i:j]!=target[i:j]]
    def write(buf,source,units):
        for i,j in units:
            if stop is not None and stop.is_set():raise InterruptedError("Cancelled virtual rehearsal")
            buf[i:j]=source[i:j]
    buf=bytearray(base);write(buf,target,units)
    if bytes(buf)!=target:raise AssertionError("Virtual readback mismatch")
    cases=[]
    for cut in sorted({0,len(units)//2,len(units)-1}):
        buf=bytearray(base);write(buf,target,units[:cut])
        i,j=units[cut];mid=i+(j-i)//2;buf[i:mid]=target[i:mid]
        write(buf,base,units[:cut+1])
        cases.append(bytes(buf)==base)
    if not all(cases):raise AssertionError("Virtual rollback mismatch")
    return {"status":"VIRTUAL_PASS_ONLY","scope":scope,"units":len(units),"readback_byte_exact":True,"rollback_cases":cases,
            "baseline_sha256":f.sha(base),"target_sha256":f.sha(target),"hardware_recovery_verified":False,"flash_authorized":False}
