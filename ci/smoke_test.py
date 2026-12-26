"""Test packaged x86 Windows application without touching actual hardware."""
from pathlib import Path
import json
import queue
import struct
import subprocess
import sys
import threading
import urllib.request
import urllib.error

exe = Path(sys.argv[1]).resolve()
with exe.open("rb") as f:
    assert f.read(2) == b"MZ", "Not a Windows EXE"
    f.seek(0x3C)
    off = struct.unpack("<I", f.read(4))[0]
    f.seek(off)
    assert f.read(4) == b"PE\0\0", "Invalid PE header"
    machine = struct.unpack("<H",f.read(2))[0]
    assert machine == 0x14C, f"Expected x86, got {machine:#x}"

p = subprocess.Popen([str(exe), "--no-browser"], stdout=subprocess.PIPE,
                     stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
q = queue.Queue()
def read_lines():
    for line in p.stdout:
        q.put(line)
threading.Thread(target=read_lines, daemon=True).start()
try:
    for _ in range(20):
        line=q.get(timeout=30)
        if line.startswith("Local dashboard:"):
            url=line.split("Local dashboard:",1)[1].strip()
            break
        print(line.rstrip())
    else:
        raise AssertionError("No dashboard URL")
    base,token=url.split("/?token=")
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
    def req(path, body=None, auth=True):
        headers={"X-AlonePerfs-Token":token,"Content-Type":"application/json"} if auth else {}
        r=urllib.request.Request(base+path,data=json.dumps(body).encode() if body is not None else None,headers=headers)
        with opener.open(r,timeout=15) as response:
            return response.read()
    assert b"ALONE" in req("/")
    try:
        req("/api/status",auth=False)
    except urllib.error.HTTPError as e:
        assert e.code == 403
    else:
        raise AssertionError("Unauthenticated API access")
    data=json.loads(req("/api/status"))
    assert data["phase"]=="idle",data
    try:
        req("/api/connect",{"transport":"INVALID"})
    except urllib.error.HTTPError as e:
        assert e.code == 400
    else:
        raise AssertionError("Invalid transport accepted")
    assert json.loads(req("/api/shutdown",{}))["ok"]
    p.wait(timeout=15)
    assert p.returncode==0
    print(f"PASS x86 PE / packaged server / token gate / invalid transport / shutdown: {exe.name}")
finally:
    if p.poll() is None:
        p.kill()
        p.wait(timeout=10)
