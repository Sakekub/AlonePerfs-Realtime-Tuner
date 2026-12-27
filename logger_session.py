"""Read-only background J2534 polling; shared by desktop and legacy preview."""
import threading
import time
from datetime import datetime, timezone
from j2534 import J2534, TRANSPORTS, PID_DEFS, supported_pids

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

