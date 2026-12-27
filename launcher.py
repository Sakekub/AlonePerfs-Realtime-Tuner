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
from bench_probe import run_interactive

from logger_session import Session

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
