"""Exact-reference Honda SH7058 1 MiB offline preflight.
SUM8 is independently reproduced on both user-supplied reference images.
This is one checksum, not an authorization, ECU CVN/signature or flash validation.
"""
from dataclasses import dataclass
import hashlib
from pathlib import Path
import json
import datetime
from bench_probe import PROFILE_HASHES
ROM_SIZE=0x100000
APPLICATION_START=0x8000  # file preflight protection boundary only; NOT an erase range
CHECKSUM_OFFSET=0x8400
HEADER_END=0x9000

@dataclass(frozen=True)
class Profile:
    key:str
    cal_id:str
    cal_offset:int
    reference_sha:str
    boot_sha:str
    header_sha:str
    stock_sum_byte:int

PROFILES={
 "RNA-Y330":Profile("RNA-Y330","37805-RNA-Y330",0x1CA74,PROFILE_HASHES["RNA-Y330"],
    "957fc9b832557e29572c627aeced076a22b65904e035cb07e73118168b64480c","60c32401625059324e7fc00c9760513c874a7dcb71d840fd6cbf36ef5cab0960",0x2e),
 "RB7-Z530":Profile("RB7-Z530","37805-RB7-Z530",0x1C13C,PROFILE_HASHES["RB7-Z530"],
    "3804623f2cb0c0724587271dd2ed58faa67440976300ed386699369bdc567e55","b106aa319ab87034bd06d10b7583c55b798aba040ef76036b722205a43501f63",0x61),
}
def sha(data):return hashlib.sha256(data).hexdigest()
def read_bin(path):
    p=Path(path)
    if p.stat().st_size!=ROM_SIZE:raise ValueError("Expected full 1 MiB BIN. Partial/RWD files are not accepted.")
    raw=p.read_bytes()
    if len(raw)!=ROM_SIZE:raise ValueError("BIN size changed during reading")
    return raw

def get_profile(reference):
    p=next((p for p in PROFILES.values() if sha(reference)==p.reference_sha),None)
    if p is None or len(reference)!=ROM_SIZE:raise ValueError("Exact original Y330 or Z530 reference required")
    return p
def inspect(reference,target):
    p=get_profile(reference)
    if len(target)!=ROM_SIZE:raise ValueError("Target must be a full 1 MiB BIN")
    checks={
        "exact_reference":True,
        "boot_identical":target[:APPLICATION_START]==reference[:APPLICATION_START] and sha(target[:APPLICATION_START])==p.boot_sha,
        "header_identical_except_sum8":target[APPLICATION_START:CHECKSUM_OFFSET]+target[CHECKSUM_OFFSET+1:HEADER_END]==reference[APPLICATION_START:CHECKSUM_OFFSET]+reference[CHECKSUM_OFFSET+1:HEADER_END] and sha(target[APPLICATION_START:CHECKSUM_OFFSET]+target[CHECKSUM_OFFSET+1:HEADER_END])==p.header_sha,
        "calibration_id_identical":target[p.cal_offset:p.cal_offset+len(p.cal_id)]==p.cal_id.encode("ascii"),
        "reference_sum8_valid":sum(reference)%256==0 and sum(reference[APPLICATION_START:])%256==0 and reference[CHECKSUM_OFFSET]==p.stock_sum_byte,
    }
    residual=sum(target)%256
    app_residual=sum(target[APPLICATION_START:])%256
    checks["sum8_zero"]=residual==0 and app_residual==0
    eligible=all(v for k,v in checks.items() if k!="sum8_zero")
    changed=sum(a!=b for a,b in zip(reference,target))
    return {"profile":p.key,"calibration_id":p.cal_id,"reference_sha256":p.reference_sha,"target_sha256":sha(target),
        "bytes":len(target),"changed_bytes":changed,"checks":checks,"checksum_offset":"0x8400",
        "stored_byte":target[CHECKSUM_OFFSET],"full_sum8":residual,"application_sum8":app_residual,
        "proposed_sum8_byte":(target[CHECKSUM_OFFSET]-residual)%256 if eligible else None,
        "eligible_for_offline_sum8_correction":eligible,
        "flash_authorized":False,"other_checksums_cvn_signature":"UNVALIDATED","result":"SUM8_PASS_ONLY" if eligible and checks["sum8_zero"] else "SUM8_CORRECTION_CANDIDATE" if eligible else "BLOCKED_REFERENCE_OR_PROTECTED_REGION"}
def correct(reference,target):
    report=inspect(reference,target)
    if not report["eligible_for_offline_sum8_correction"]:raise ValueError("Protected boot/header/identity or reference mismatch. Correction blocked.")
    adjusted=bytearray(target);adjusted[CHECKSUM_OFFSET]=report["proposed_sum8_byte"];adjusted=bytes(adjusted)
    verified=inspect(reference,adjusted)
    if not verified["checks"]["sum8_zero"] or any(a!=b for i,(a,b) in enumerate(zip(target,adjusted)) if i!=CHECKSUM_OFFSET):
        raise AssertionError("SUM8 correction invariant failed")
    return adjusted,{"before":report,"after":verified,"only_checksum_byte_changed":True,"flash_authorized":False}
def write_new(path,data):
    # Exclusive create; never overwrite the user's backup or input.
    p=Path(path)
    with p.open("xb") as f:
        f.write(data);f.flush()
        import os
        os.fsync(f.fileno())
    if p.read_bytes()!=data:raise OSError("File readback mismatch")
    return p
def save_corrected(path,reference,target):
    p=Path(path)
    if not p.name.upper().endswith("_SUM8_UNVERIFIED_FLASH.BIN"):raise ValueError("Output name must end _SUM8_UNVERIFIED_FLASH.bin")
    corrected,report=correct(reference,target)
    write_new(p,corrected)
    write_new(p.with_suffix(".json"),json.dumps(report,indent=2).encode())
    return report
def recovery_review(reference,backup):
    p=get_profile(reference)
    if len(backup)!=ROM_SIZE:raise ValueError("Incomplete recovery image")
    return {"profile":p.key,"backup_sha256":sha(backup),"stock_exact_match":sha(backup)==p.reference_sha,
            "checksum":inspect(reference,backup),"recovery_protocol_verified":False,"recovery_can_be_executed":False,
            "note":"Backup inspection only. A BIN or a passing SUM8 does not prove the bootloader can recover an interrupted write."}
