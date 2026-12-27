"""Read-only background J2534 polling; shared by desktop and legacy preview."""
import threading
from collections import deque
import time
from datetime import datetime, timezone
from j2534 import J2534, TRANSPORTS, PID_DEFS, supported_pids

# One Mode 01 transaction at a time; targets are not guaranteed ECU rates.
# Roughly 80–100 requests/s maximum aggregate when the ECU responds instantly.
PERIOD = {0x0C:.04,0x0B:.04,0x11:.07,0x0E:.10,0x06:.30,0x07:.50,
          0x05:1.0,0x0F:1.0,0x10:.20,0x0D:.25,0x04:.20,0x03:.50}
MIN_REQUEST_GAP=.01
class Session:
    def __init__(self):
        self.lock=threading.Lock()
        self.stop=threading.Event()
        self.worker=None
        self.last_ui=time.monotonic()
        self.state={"phase":"idle","message":"Not connected","data":{},"raw":{},"seq":0,"transport":"","time":None,"rates":{},"sample_key":None,"received_at":{}}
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
            self.state.update(phase="connecting",message="Opening Openport 2.0...",data={},raw={},seq=0,time=None,rates={},sample_key=None,received_at={},transport=TRANSPORTS[key].label)
            self.worker=threading.Thread(target=self.run,args=(key,),daemon=True)
            self.worker.start()
    def disconnect(self):
        with self.lock:
            if self.worker and self.worker.is_alive():
                self.stop.set()
                self.state.update(phase="stopping",message="Closing J2534 connection...",data={},raw={},rates={},received_at={},sample_key=None)
            else:
                self.state.update(phase="idle",message="Not connected",data={},raw={},rates={},received_at={},sample_key=None)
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
            seq=0; misses=0
            origin=time.monotonic()
            due={pid:origin for pid in pids}
            vals={};raw={};received={};times={name:deque(maxlen=120) for name,_,_ in PID_DEFS.values()}
            while not self.stop.is_set():
                tick=time.monotonic()
                with self.lock: idle_ui=tick-self.last_ui
                if idle_ui>15: raise OSError("Dashboard inactive for 15 seconds; connection closed.")
                pid=min(due,key=due.get)
                if due[pid]>tick:
                    self.stop.wait(min(.05,due[pid]-tick));continue
                name,n,decoder=PID_DEFS[pid]
                b=port.read_pid(pid,n)
                now=time.monotonic()
                if self.stop.is_set():break
                due[pid]=now+(PERIOD[pid] if b is not None else max(PERIOD[pid],.40 if pid==0x0C else 1.5))
                if pid==0x0C:
                    misses=misses+1 if b is None else 0
                    if misses>=3:raise OSError("ECM RPM response lost; connection closed.")
                if b is not None:
                    vals[name]=decoder(b);raw[name]=b.hex().upper();received[name]=now;times[name].append(now)
                else:
                    vals.pop(name,None);raw.pop(name,None);received.pop(name,None);times[name].clear()
                for old,t in list(received.items()):
                    if now-t>3.5:vals.pop(old,None);raw.pop(old,None);received.pop(old,None);times[old].clear()
                rates={}
                for k,q in times.items():
                    while q and q[0]<now-3:q.popleft()
                    if len(q)>1 and q[-1]>q[0] and now-q[-1]<max(.3,2*(q[-1]-q[0])/(len(q)-1)):
                        rates[k]=(len(q)-1)/(q[-1]-q[0])
                seq+=1
                self.update(data=dict(vals),raw=dict(raw),rates=rates,received_at=dict(received),sample_key=name if b is not None else None,seq=seq,time=datetime.now(timezone.utc).isoformat(),message="ECM responding • READ ONLY" if "rpm" in vals else "Waiting for RPM reply")
                self.stop.wait(max(0,MIN_REQUEST_GAP-(time.monotonic()-tick)))
        except Exception as e:
            error=str(e)
        finally:
            if port:
                try: port.close()
                except Exception as e:
                    if not error: error=str(e)
            self.update(phase="error" if error and not self.stop.is_set() else "idle",
                        message=error if error and not self.stop.is_set() else "Disconnected",data={},raw={},rates={},received_at={},sample_key=None,time=None)

