"""Conservative SH7058 firmware RAM reference inventory. Offline; never writes an ECU.

A gap between raw ROM pointer values is NOT proof of available RAM.
The scan intentionally over-counts data coincidences and cannot see all derived addresses.
"""
import argparse, hashlib, json, struct
from pathlib import Path

BASE, LIMIT = 0xFFFF0000, 0xFFFFC000
HASHES = {
    "RNA-Y330": "9ec10d4500fea5fa7df89d614ae91741c0dad2e5724b829438f5241023673479",
    "RB7-Z530": "25101257303dc855dead7601e5e444e73473dba66f1a225d7d8c039071dd60f5",
}
# Only original, full firmware images are allowed for this comparison.
WINDOWS = {
    "RNA-Y330": [(0xFFFF8001,0xFFFF9000)],
    "RB7-Z530": [(0xFFFFA201,0xFFFFAC94),(0xFFFFB173,0xFFFFBE80)],
}
def hx(n): return f"0x{n:08X}"
def u32(b,i): return struct.unpack_from(">I",b,i)[0]
def u16(b,i): return struct.unpack_from(">H",b,i)[0]
def pc_lit32(b,pc):
    op=u16(b,pc)
    if op>>12!=0xD: raise ValueError("Not MOV.L @(disp,PC)")
    pool=((pc+4)&~3)+(op&255)*4
    return u32(b,pool)

def inventory(b):
    raw32, pc32, pc16 = set(), set(), set()
    n32 = n16 = 0
    for pc in range(0,len(b)-1,2):
        if pc+4<=len(b):
            v=u32(b,pc)
            if BASE<=v<LIMIT: raw32.add(v)
        op=u16(b,pc)
        if op>>12==0xD:
            a=((pc+4)&~3)+(op&255)*4
            if a+4<=len(b):
                v=u32(b,a)
                if BASE<=v<LIMIT: pc32.add(v); n32+=1
        elif op>>12==9:
            a=pc+4+(op&255)*2
            if a+2<=len(b):
                # MOV.W sign extends; this also catches unrelated constants.
                v=u16(b,a)
                if 0x8000<=v<=0xBFFF:pc16.add(BASE+v);n16+=1
    return raw32,pc32,pc16,n32,n16

def gap(raw,start,end):
    assert BASE<=start<end<=LIMIT
    a,b= start,end
    return {"start":hx(a),"end_inclusive":hx(b-1),"bytes":b-a,
            "raw_32bit_targets":sum(a<=x<b for x in raw),
            "status":"UNQUALIFIED_DO_NOT_WRITE"}

def audit(profile,b):
    sha=hashlib.sha256(b).hexdigest()
    if profile not in HASHES or len(b)!=1048576 or sha!=HASHES[profile]:
        raise ValueError("Exact full original firmware required; modified/padded images rejected")
    raw,pc,short,n32,n16=inventory(b)
    reset,sp=u32(b,0),u32(b,4)
    if profile=="RNA-Y330":
        evidence={"reset_pc":hx(reset),"reset_sp":hx(sp),
                  "startup_test_start":hx(pc_lit32(b,0x33CC)),
                  "startup_test_end":hx(pc_lit32(b,0x33CE)),
                  "startup_test_pattern_pcs":[hx(0x33DA),hx(0x33E4)],
                  "range_table_rom":hx(0x1CA98),
                  "range_table_words":[hx(u32(b,i)) for i in range(0x1CA98,0x1CAC0,4)],
                  "range_reference_code":[hx(0x1CF04),hx(0x1CF08),hx(0x1CF78),hx(0x1CF7C)]}
    else:
        evidence={"reset_pc":hx(reset),"reset_sp":hx(sp),
                  "startup_test_start":hx(pc_lit32(b,0x3398)),
                  "startup_test_end":hx(pc_lit32(b,0x339A)),
                  "startup_test_pattern_pcs":[hx(0x33A6),hx(0x33B0)],
                  "additional_range_test_helper":hx(0x7E8),
                  "additional_ranges":[
                      {"start":hx(pc_lit32(b,a)),"end_parameter":hx(pc_lit32(b,c)),
                       "caller_pc":hx(a),"mode_argument":mode}
                      for a,c,mode in [(0x1A70,0x1A72,0),(0x1A7A,0x1A7C,1),
                                        (0x1A82,0x1A84,1),(0x1A8A,0x1A8C,1)]]}
    windows=[]
    for a,c in WINDOWS[profile]:
        d=gap(raw,a,c)
        d["possible_sign_extended_targets"]=sum(a<=v<c for v in short)
        d["overlaps_other_startup_range_information"]= True if profile=="RB7-Z530" else None
        windows.append(d)
    pages=[]
    for a in range(BASE,LIMIT,4096):
        pages.append({"start":hx(a),"end_inclusive":hx(a+4095),
                      "raw32_unique":sum(a<=v<a+4096 for v in raw),
                      "pc32_unique":sum(a<=v<a+4096 for v in pc),
                      "pc16_possible_unique":sum(a<=v<a+4096 for v in short)})
    return {"profile":profile,"sha256":sha,"size_bytes":len(b),
            "ram_start":hx(BASE),"ram_end_inclusive":hx(LIMIT-1),"ram_bytes":LIMIT-BASE,
            "literal32_unique_targets":len(raw),"pc_relative32_unique_targets":len(pc),
            "pc_relative32_matches":n32,"pc_relative16_possible_targets":len(short),
            "pc_relative16_matches":n16,"reset_and_ranges":evidence,
            "reference_gaps":windows,"pages":pages,"qualified_free_bytes":0,
            "live_write_enabled":False,
            "limitations":"Two-byte aligned raw 32-bit values and possible SH PC-relative operands; includes data false positives. Missing xrefs do not rule out GBR/base-offset, sign extension, stack, DMA, indirect tables, or asynchronous access. Range tests do not establish persistent availability. No physical RAM was read or written."}

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("y330",type=Path);p.add_argument("z530",type=Path)
    arg=p.parse_args()
    out=[audit(k,f.read_bytes()) for k,f in zip(HASHES,(arg.y330,arg.z530))]
    print(json.dumps(out,indent=2))
