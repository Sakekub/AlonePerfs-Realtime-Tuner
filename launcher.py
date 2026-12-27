"""AlonePerfs localhost application. No internet services; only Mode 01 OBD data."""
import argparse
import json
import secrets
import threading
import time
import webbrowser
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from j2534 import J2534, TRANSPORTS, PID_DEFS, supported_pids
from bench_probe import run_interactive

class Session:
    def __init__(self):
        self.lock=threading.Lock()
        self.stop=threading.Event()
        self.worker=None
        self.last_ui=time.monotonic()
        self.state={"phase":"idle","message":"Not connected","data":{},"raw":{},"seq":0,"transport":"","time":None}
    def update(self,**kwargs):
        with self.lock: self.state.update(kwargs)
    def snapshot(self):
        with self.lock:
            self.last_ui=time.monotonic()
            return dict(self.state)
    def start(self,key):
        if key not in TRANSPORTS: raise ValueError("Unsupported transport")
        with self.lock:
            if self.worker and self.worker.is_alive(): raise ValueError("Stop current connection first")
            self.stop.clear()
            self.last_ui=time.monotonic()
            self.state.update(phase="connecting",message="Opening Openport 2.0...",data={},raw={},seq=0,time=None,transport=TRANSPORTS[key].label)
            self.worker=threading.Thread(target=self.run,args=(key,),daemon=True)
            self.worker.start()
    def disconnect(self):
        with self.lock:
            if self.worker and self.worker.is_alive():
                self.stop.set()
                self.state.update(phase="stopping",message="Closing J2534 connection...",data={},raw={})
            else:
                self.state.update(phase="idle",message="Not connected",data={},raw={})
    def run(self,key):
        port=None
        error=None
        try:
            port=J2534(TRANSPORTS[key])
            if self.stop.is_set(): return
            rpm=port.read_pid(0x0C,2)
            if rpm is None: raise OSError("No RPM reply from ECM. Check ignition, OBD wiring and CAN profile. Close HDS/WinOLS logger first.")
            pid_mask=port.read_pid(0x00,4)
            pids=supported_pids(pid_mask)
            self.update(phase="live",message="ECM responding to Mode 01 (READ ONLY)",driver=port.path)
            seq=0
            misses=0
            while not self.stop.is_set():
                tick=time.monotonic()
                with self.lock: idle_ui=tick-self.last_ui
                if idle_ui>15: raise OSError("Dashboard inactive for 15 seconds; connection closed.")
                vals={}; raw={}
                for pid in pids:
                    if self.stop.is_set(): break
                    name,n,decoder=PID_DEFS[pid]
                    b=port.read_pid(pid,n)
                    if b is None: continue
                    vals[name]=decoder(b)
                    raw[name]=b.hex().upper()
                    time.sleep(.02)
                if self.stop.is_set(): break
                misses=misses+1 if "rpm" not in vals else 0
                if misses>=3: raise OSError("ECM RPM response lost; connection closed.")
                seq+=1
                self.update(data=vals,raw=raw,seq=seq,time=datetime.now(timezone.utc).isoformat(),message="ECM responding • READ ONLY" if "rpm" in vals else "RPM reply missing")
                self.stop.wait(max(.02,.30-(time.monotonic()-tick)))
        except Exception as e:
            error=str(e)
        finally:
            if port:
                try: port.close()
                except Exception as e:
                    if not error: error=str(e)
            self.update(phase="error" if error and not self.stop.is_set() else "idle",
                        message=error if error and not self.stop.is_set() else "Disconnected",data={},raw={},time=None)

UI=Path(__file__).resolve().parent/"ui"/"index.html"

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--no-browser",action="store_true")
    p.add_argument("--port",type=int,default=0)
    p.add_argument("--bench-probe",action="store_true",help="Isolated RNA Y330 / RB7 Z530 read-only RAM probe")
    p.add_argument("--bin",type=Path,help="Exact original Y330 or Z530 reference BIN")
    p.add_argument("--report",type=Path,help="New JSON probe report path")
    args=p.parse_args()
    if args.bench_probe:
        try:
            return run_interactive(args.bin,args.report)
        finally:
            try: input("Press Enter to close...")
            except (EOFError,KeyboardInterrupt): pass
    session=Session()
    token=secrets.token_urlsafe(32)
    html=UI.read_bytes()
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args): pass
        def send(self,obj,status=200):
            payload=json.dumps(obj,ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type","application/json; charset=utf-8")
            self.send_header("Cache-Control","no-store")
            self.send_header("Content-Length",str(len(payload)))
            self.end_headers(); self.wfile.write(payload)
        def valid_host(self):
            return self.headers.get("Host")==f"127.0.0.1:{self.server.server_port}"
        def auth(self):
            return self.valid_host() and secrets.compare_digest(self.headers.get("X-AlonePerfs-Token",""),token)
        def do_GET(self):
            path=self.path.split("?",1)[0]
            if not self.valid_host(): self.send({"error":"Host rejected"},403); return
            if path=="/":
                self.send_response(200)
                self.send_header("Content-Type","text/html; charset=utf-8")
                self.send_header("Cache-Control","no-store")
                self.send_header("Content-Security-Policy","default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; connect-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'")
                self.send_header("Referrer-Policy","no-referrer")
                self.send_header("Content-Length",str(len(html)))
                self.end_headers(); self.wfile.write(html)
                return
            if not self.auth(): self.send({"error":"Unauthorized"},403); return
            if path=="/api/status": self.send(session.snapshot())
            else: self.send({"error":"Not found"},404)
        def do_POST(self):
            if not self.auth(): self.send({"error":"Unauthorized"},403); return
            try:
                n=int(self.headers.get("Content-Length","0"))
                if n<0 or n>1024: raise ValueError("Invalid payload")
                data=json.loads(self.rfile.read(n) or b"{}")
                if self.path=="/api/connect": session.start(data.get("transport"))
                elif self.path=="/api/disconnect": session.disconnect()
                elif self.path=="/api/shutdown":
                    session.disconnect()
                    threading.Thread(target=self.server.shutdown,daemon=True).start()
                else: self.send({"error":"Not found"},404); return
                self.send({"ok":True})
            except Exception as e: self.send({"error":str(e)},400)
    server=ThreadingHTTPServer(("127.0.0.1",args.port),Handler)
    url=f"http://127.0.0.1:{server.server_port}/?token={token}"
    print("AlonePerfs Realtime Tuner v0.1")
    print("Local dashboard:",url,flush=True)
    if not args.no_browser: webbrowser.open(url)
    try: server.serve_forever()
    except KeyboardInterrupt: pass
    finally:
        session.disconnect()
        if session.worker: session.worker.join(timeout=5)
        server.server_close()

if __name__=="__main__": raise SystemExit(main())
