"""RNA Y330 / RB7 Z530 bench-only RAM transport probe. No memory writes, sessions or unlocks."""
import argparse
import hashlib
import json
import struct
import time
from datetime import datetime, timezone
from pathlib import Path
import ctypes as C

from j2534 import (CAN, EXTENDED, TIMEOUT, EMPTY, J2534, TRANSPORTS,
                    Msg, make_msg)

SOURCE_SHA256 = "9ec10d4500fea5fa7df89d614ae91741c0dad2e5724b829438f5241023673479"
SOURCE_SIZE = 1048576
Z530_SHA256 = "25101257303dc855dead7601e5e444e73473dba66f1a225d7d8c039071dd60f5"
PROFILE_HASHES = {"RNA-Y330": SOURCE_SHA256, "RB7-Z530": Z530_SHA256}
PROFILE_NAMES = {v: k for k, v in PROFILE_HASHES.items()}
# Only these two candidate scalar RAM locations are permitted.
SIGNALS = {"rpm": (0xFFFF2896, 0x0C, 2, 1.0, 0.0),
           "map": (0xFFFF29B8, 0x0B, 1, 0.0133, 2.0)}
SIGNALS_BY_PROFILE = {
    "RNA-Y330": SIGNALS,
    "RB7-Z530": {"rpm": (0xFFFF2A6A, 0x0C, 2, 1.0, 0.0),
                 "map": (0xFFFF2B9A, 0x0B, 1, 0.0133, 2.0)},
}
PHYSICAL = TRANSPORTS["can11"]

def validate_bin(path):
    raw = Path(path).read_bytes()
    sha = hashlib.sha256(raw).hexdigest()
    if len(raw) != SOURCE_SIZE or sha not in PROFILE_NAMES:
        raise ValueError("Not an exact original RNA-Y330 or RB7-Z530 reference BIN. No CAN request was sent.")
    return sha

def memory_request(transport, name, profile="RNA-Y330"):
    signals = SIGNALS_BY_PROFILE.get(profile, {})
    if transport != PHYSICAL or name not in signals:
        raise ValueError("Disallowed RAM probe profile or address")
    address = signals[name][0]
    # Standard UDS read-only candidate; support is not established on either ECU.
    return struct.pack(">I", transport.tx) + bytes([7, 0x23, 0x14]) + struct.pack(">I", address) + b"\x02"

def parse_memory_reply(msg):
    if (msg.ProtocolID != CAN or msg.RxStatus & (1 | EXTENDED)
            or not 8 <= msg.DataSize <= 12):
        return None
    frame = bytes(msg.Data[:msg.DataSize])
    if int.from_bytes(frame[:4], "big") != PHYSICAL.rx:
        return None
    if frame[4] != 3:
        return None
    data = frame[5:8]
    if data[0] == 0x63:
        return {"status":"positive", "data":data[1:].hex().upper(), "rx":frame.hex().upper()}
    if data[:2] == b"\x7F\x23":
        return {"status":"negative", "nrc":f"0x{data[2]:02X}", "rx":frame.hex().upper()}
    return None

class BenchPort(J2534):
    def __init__(self, profile="RNA-Y330"):
        if profile not in SIGNALS_BY_PROFILE:
            raise ValueError("Unknown profile")
        self.profile = profile
        super().__init__(PHYSICAL)

    def read_fixed_ram(self, name):
        tx = memory_request(self.t, name, self.profile)
        msg = make_msg(tx, 0)
        count = C.c_uint32(1)
        self.check("PassThruWriteMsgs", self.dll.PassThruWriteMsgs(self.ch, C.byref(msg), C.byref(count), 100))
        if count.value != 1:
            raise OSError("Read request not transmitted")
        deadline = time.monotonic()+.6
        # No retry, no flow control, no alternate service, no session change.
        while time.monotonic() < deadline:
            rx = Msg()
            count = C.c_uint32(1)
            rc = self.dll.PassThruReadMsgs(self.ch, C.byref(rx), C.byref(count),
                                           max(1,min(40,int((deadline-time.monotonic())*1000))))
            if rc not in (0,TIMEOUT,EMPTY):
                self.check("PassThruReadMsgs",rc)
            if count.value == 1 and rc == 0:
                result = parse_memory_reply(rx)
                if result is not None:
                    return {**result, "tx":tx.hex().upper()}
            if rc == EMPTY:
                time.sleep(.005)
        return {"status":"timeout", "tx":tx.hex().upper()}

def stationary(port):
    rpm = port.read_pid(0x0C,2)
    speed = port.read_pid(0x0D,1)
    return rpm == b"\x00\x00" and (speed is None or speed == b"\x00")

def capture(port, profile="RNA-Y330"):
    if profile not in SIGNALS_BY_PROFILE or getattr(port, "profile", profile) != profile:
        raise ValueError("Profile mismatch")
    result = {"profile":profile, "status":"incomplete", "signals":[]}
    if not stationary(port):
        result["status"] = "STOP_NOT_STATIONARY_OR_NO_RPM"
        return result
    for name,(address,pid,n,scale,tolerance) in SIGNALS_BY_PROFILE[profile].items():
        before = port.read_pid(pid,n)
        if before is None:
            result["status"] = "STOP_NO_PID"
            return result
        if name == "rpm" and before != b"\x00\x00":
            result["status"] = "STOP_NOT_STATIONARY_OR_NO_RPM"
            return result
        row = {"signal":name, "address":f"0x{address:08X}", "pid_before_raw":before.hex().upper()}
        row.update(port.read_fixed_ram(name))
        result["signals"].append(row)
        if row["status"] != "positive":
            result["status"] = "STOP_RAM_" + row["status"].upper()
            return result
        after = port.read_pid(pid,n)
        if after is None or not stationary(port):
            result["status"] = "STOP_NOT_STATIONARY_OR_NO_PID"
            return result
        row["pid_after_raw"] = after.hex().upper()
        raw = int(row["data"],16)
        decoded = raw * scale
        a,b = (int.from_bytes(x,"big")/(4 if name=="rpm" else 1) for x in (before,after))
        row.update(decoded=decoded, pid_before=a, pid_after=b,
                   match=(abs(a-b)<=tolerance and abs(decoded-a)<=tolerance and abs(decoded-b)<=tolerance))
        if not row["match"]:
            result["status"] = "STOP_SCALAR_MISMATCH"
            return result
    result["status"] = "SCALAR_BASELINE_MATCH_ONLY"
    return result

def classify(samples):
    if len(samples) != 2 or any(s["status"]!="SCALAR_BASELINE_MATCH_ONLY" for s in samples):
        return samples[-1]["status"] if samples else "NO_PROBE"
    if samples[0].get("profile") != samples[1].get("profile"):
        return "STOP_PROFILE_MISMATCH"
    a,b = [next(r for r in s["signals"] if r["signal"]=="map") for s in samples]
    return ("MAP_DYNAMIC_CORRELATION" if abs(a["pid_before"]-b["pid_before"])>=10
            and abs(a["decoded"]-b["decoded"])>=8
            and (a["decoded"]-b["decoded"])*(a["pid_before"]-b["pid_before"])>0
            else "SCALAR_BASELINE_MATCH_ONLY")

def run_interactive(bin_path=None, output=None):
    print("\nDidisTuningSuite RNA Y330 / RB7 Z530 RAM Bench Probe | READ ONLY")
    print("This is an experimental standard read-memory transport test, NOT live tuning.")
    print("Use only the identified ECU on a current-limited isolated bench, engine absent, outputs disconnected.")
    print("Close HDS, WinOLS logger and other J2534 applications. Do not run on a vehicle.")
    bin_path = bin_path or input("Path to the exact original Y330 or Z530 BIN: ").strip().strip('"')
    try:
        sha = validate_bin(bin_path)
    except (OSError,ValueError) as e:
        print(e); return 2
    profile = PROFILE_NAMES[sha]
    print("Reference profile:", profile)
    print("Confirm installed calibration via your authorized identification tool before connecting.")
    if input(f"Type {profile} BENCH READ ONLY to confirm: ").strip() != f"{profile} BENCH READ ONLY":
        print("Cancelled. No CAN request sent.")
        return 2
    report = {"profile":profile, "reference_sha256":sha, "reference_file_only":True,
              "ecu_identity_verified":False,
              "time_utc":datetime.now(timezone.utc).isoformat(), "transport":"CAN11 500 kbps physical",
              "scope":"read-only UDS candidate; no session change, unlock, write or flash",
              "samples":[], "result":"NO_PROBE", "ram_map_verified":False}
    port = None
    try:
        port = BenchPort(profile)
        report["driver"] = port.path
        first = capture(port, profile); report["samples"].append(first)
        print(json.dumps(first,indent=2))
        port.close(); port = None
        if first["status"] == "SCALAR_BASELINE_MATCH_ONLY":
            print("Optional second sample: change only MAP sensor pressure on the isolated bench.")
            if input("When stable, type SAMPLE (anything else skips): ").strip()=="SAMPLE":
                port = BenchPort(profile)
                second = capture(port, profile); report["samples"].append(second)
                print(json.dumps(second,indent=2))
        report["result"] = classify(report["samples"])
    except (OSError,ValueError,KeyboardInterrupt) as e:
        report["result"] = "STOP_ERROR"; report["error"] = str(e)
    finally:
        if port:
            try: port.close()
            except OSError as e: report["close_error"] = str(e)
    path = Path(output) if output else Path.home() / "Documents" / ("DidisTuningSuite_" + profile + "_RAM_" + datetime.now().strftime("%Y%m%d_%H%M%S")+".json")
    path.parent.mkdir(parents=True, exist_ok=True)
    # Exclusively create, never replace an earlier test report.
    with path.open("x",encoding="utf-8") as f:
        json.dump(report,f,indent=2)
    print("\nRESULT:",report["result"])
    print("Saved report:",path)
    print("A positive result does not establish a writable map or permission to write.")
    return 0 if report["result"] in ("MAP_DYNAMIC_CORRELATION","SCALAR_BASELINE_MATCH_ONLY") else 3
