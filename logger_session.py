"""Read-only CAN acquisition and discovery. One outstanding request at a time."""
import threading
from collections import deque
import time
from datetime import datetime,timezone
from j2534 import J2534,TRANSPORTS
from honda_scan import GEARS,ROUTES,candidates,identify,description,HONDA_PATHS,PATH_LABELS,active_profiles
from can_parameters import STANDARD,HONDA,discover,profile_list
from honda_channels import apply_profile, j040_matches, j040_queries

MIN_REQUEST_GAP=.012
class Session:
    def __init__(self):
        self.channel_profile=None
        self.lock=threading.Lock();self.stop=threading.Event();self.worker=None
        self.last_ui=time.monotonic();self.events=deque(maxlen=3000);self.dropped=0
        self.state={"probes":{},"scan":{},"phase":"idle","message":"Not connected","data":{},"raw":{},"seq":0,"transport":"","time":None,"rates":{},"sample_key":None,"received_at":{},"inventory":{},"bitmap_pages":{},"profiles":[],"dropped":0}
    def update(self,**kwargs):
        with self.lock:
            if self.stop.is_set() and kwargs.get("phase")=="live":return
            self.state.update(kwargs)
    def snapshot(self):
        with self.lock:self.last_ui=time.monotonic();return dict(self.state)
    def drain_samples(self):
        with self.lock:
            events=list(self.events);self.events.clear();return events
    def start(self,key,profiles=(),gear="Auto",match_engine=False,*,id_only=False,j040_auto=True):
        if self.state.get("close_failed"):raise OSError("J2534 CLOSE FAILED: restart required")
        if gear not in GEARS:raise ValueError("Invalid transmission")
        if key!="auto" and key not in TRANSPORTS:raise ValueError("Unsupported transport")
        profiles=profile_list(profiles)
        if "at_da1d" in profiles and (gear!="AT" or key!="can29_11"):raise ValueError("DA1D requires a manual AT selection for this connection.")
        if profiles and key!="auto" and not TRANSPORTS[key].extended:raise ValueError("Honda reference modules require CAN 29-bit. Select can29 or disable profiles.")
        if profiles and key!="auto" and any(p not in active_profiles(key,profiles,match_engine) for p in profiles):
            raise ValueError("Choose auto or the selected Honda reference route.")
        with self.lock:
            if self.worker and self.worker.is_alive():raise ValueError("Stop current connection first")
            self.stop.clear();self.last_ui=time.monotonic();self.events.clear();self.dropped=0
            self.state.update(phase="connecting",channel_status="",message="Opening J2534 adapter…",data={},raw={},seq=0,time=None,rates={},sample_key=None,received_at={},scan={},probes={},driver="",transport="Honda Auto Scan" if key=="auto" else TRANSPORTS[key].label,inventory={},bitmap_pages={},profiles=profiles,dropped=0)
            self.worker=threading.Thread(target=self.run,args=(key,profiles,gear,match_engine,id_only,j040_auto),daemon=True);self.worker.start()
    def disconnect(self):
        with self.lock:
            if self.worker and self.worker.is_alive() and self.state["phase"] in ("connecting","live","stopping"):
                self.stop.set();self.state.update(phase="stopping",message="Closing J2534 connection…",data={},raw={},rates={},received_at={},sample_key=None)
            else:self.state.update(phase="idle",message="Not connected",data={},raw={},rates={},received_at={},sample_key=None)
    def run(self,key,profiles=(),gear="Auto",match_engine=False,id_only=False,j040_auto=True):
        port=None;error=None
        try:
            direct=id_only and key!="auto"
            routes=() if direct else candidates(key,profiles)
            matches=[key] if direct else []
            if direct:port=J2534(TRANSPORTS[key])
            probes={}
            for route in routes:
                if self.stop.is_set():return
                transport=TRANSPORTS[route]
                if not transport.extended and matches:break
                self.update(message=f"Honda scan  ·  {PATH_LABELS[route]}  ·  Reading RPM twice")
                if port and transport.extended:
                    port.select_ecm(route)
                else:
                    if port:port.close();port=None
                    port=J2534(transport)
                samples=[]
                for _ in range(2):
                    if self.stop.is_set():return
                    rpm=port.read_pid(0x0C,2)
                    if rpm is None or len(rpm)!=2:break
                    samples.append(rpm.hex().upper())
                    if len(samples)==1 and self.stop.wait(MIN_REQUEST_GAP):return
                probes[route]=tuple(samples)
                self.update(probes=dict(probes))
                if len(samples)==2:matches.append(route)
            if self.stop.is_set():return
            responders=[key for key,values in probes.items() if values and key in HONDA_PATHS]
            if len(responders)>1:
                addresses=", ".join(PATH_LABELS[k] for k in responders)
                raise OSError(f"Multiple replies: {addresses}. Gearbox unconfirmed. Select a physical address.")
            if not matches:raise OSError("No stable RPM reply. Check ignition, adapter and CAN profile. Close HDS / WinOLS first.")
            route=matches[0]
            transport=TRANSPORTS[route]
            if key=="auto" and transport.extended:port.select_ecm(route)
            profiles=active_profiles(route,profiles,match_engine)
            self.update(profiles=profiles)
            if self.stop.is_set():return
            self.update(message="Reading Honda CALID and Software ID…",transport=transport.label)
            ids=port.read_calids(self.stop.is_set) if hasattr(port,"read_calids") else ()
            if self.stop.is_set():return
            application,invalid=("","")
            if hasattr(port,"read_software_id") and route!="can11f":
                application,invalid=port.read_software_id(self.stop.is_set)
            if self.stop.is_set():return
            scan=identify(route,ids,gear,application=application,invalid=getattr(port,"calid_error","") or invalid)
            scan["automatic"]=key=="auto"
            scan["id_only"]=id_only
            if id_only:
                self.update(scan=scan)
                return
            self.update(message="Reading supported Honda channels…")
            pids,pages=discover(port.read_pid,self.stop.is_set,max(STANDARD))
            pids.intersection_update(STANDARD)
            # Prefer wideband current if both formats report the same sensor.
            if 0x34 in pids:pids.discard(0x24)
            pids.add(0x0C)
            if self.stop.is_set():return
            if hasattr(port,"set_advertised"):port.set_advertised(pids)
            custom=self.channel_profile
            auto_j040=j040_auto and custom is None and j040_matches(scan)
            enabled=list(profiles)
            if auto_j040 and "da10" not in enabled:enabled.append("da10")
            if enabled:port.configure_honda(enabled)
            queries=[STANDARD[0x0C]]+[STANDARD[pid] for pid in sorted(pids-{0x0C})]
            queries.extend(q for profile in profiles for q in HONDA[profile])
            if auto_j040:
                queries=j040_queries(queries,scan)
                channel_status="J040 auto · TOUT + MAP/MAF V (est.) · verify with HDS"
            else:
                queries,channel_status=apply_profile(queries,scan,custom)
            self.update(channel_status=channel_status)
            byid={q.id:q for q in queries};expiry={f.key:max(3.5,2.5*q.period) for q in queries for f in q.fields};origin=time.monotonic()
            due={q.id:origin for q in queries}
            vals={};raw={};received={};raw_received={};times={f.key:deque(maxlen=120) for q in queries for f in q.fields};misses=0;seq=0
            inventory={q.id:{"request":q.id,"source":"Honda reference" if q.service==0x22 else "OBD-II","status":"Reference / pending" if q.service==0x22 else "Advertised" if q.code in pids and pages else "RPM probe","fields":[f.key for f in q.fields],"raw":"","received_at":None,"misses":0} for q in queries}
            rpm_id=STANDARD[0x0C].id
            self.update(phase="live",scan=scan,message=description(scan)+f" · {len(pids)} core · {len(queries)-len(pids)} REF",driver=port.path,inventory=inventory,bitmap_pages=pages)
            while not self.stop.is_set():
                tick=time.monotonic()
                with self.lock:idle_ui=tick-self.last_ui
                if idle_ui>15:raise OSError("Dashboard inactive for 15 seconds; connection closed.")
                ready=[k for k,d in due.items() if d<=tick]
                if not ready:self.stop.wait(min(.05,max(0,min(due.values())-tick)));continue
                # RPM stays responsive; others ordered by normalized lateness so slower
                # requests eventually run rather than starving behind the fast set.
                if rpm_id in ready and tick-due[rpm_id]>.12:q=byid[rpm_id]
                else:q=byid[max(ready,key=lambda k:(tick-due[k])/max(.2,byid[k].period))]
                if q.service==0x22:b=port.read_honda(q.module,q.code)
                elif q.fields:
                    # Preserve full OBD payload when supported; compatible with existing mock.
                    b=port.read_advertised(q.code) if hasattr(port,"read_advertised") else port.read_pid(q.code,q.length)
                else:b=port.read_advertised(q.code)
                now=time.monotonic()
                if self.stop.is_set():break
                valid=b is not None and len(b)>=max(1,q.length)
                decoded=q.decode(b) if valid else {}
                prev=inventory[q.id]
                fail=0 if valid else prev["misses"]+1
                due[q.id]=now+(q.period if valid else min(20,max(.4 if q.id==rpm_id else 1.5,q.period)*2**min(3,fail-1)))
                if q.id==rpm_id:
                    misses=0 if valid else misses+1
                    if misses>=3:raise OSError("ECM RPM response lost; connection closed.")
                raw_id="raw_"+q.id.lower()
                if b is not None:
                    raw[raw_id]=b.hex().upper();raw_received[raw_id]=now
                else:raw.pop(raw_id,None);raw_received.pop(raw_id,None)
                for f in q.fields:
                    k=f.key
                    if k in decoded:
                        vals[k]=decoded[k];received[k]=now;raw[k]=b.hex().upper();times[k].append(now)
                    else:vals.pop(k,None);received.pop(k,None);raw.pop(k,None);times[k].clear()
                # Explicit per-signal expiry: do not display stale values as live.
                for old,t in list(received.items()):
                    if now-t>expiry[old]:vals.pop(old,None);received.pop(old,None);raw.pop(old,None);times[old].clear()
                for old,t in list(raw_received.items()):
                    if now-t>12:raw.pop(old,None);raw_received.pop(old,None)
                status=("Reference / received" if q.service==0x22 else "Received") if valid else ("Short reply" if b is not None else "No reply")
                if valid and not q.fields:status="Raw only"
                inventory={**inventory,q.id:{**prev,"status":status,"raw":b.hex().upper() if b is not None else "","received_at":now if valid else None,"misses":fail}}
                rates={}
                for k,buf in times.items():
                    while buf and buf[0]<now-5:buf.popleft()
                    if len(buf)>1 and buf[-1]>buf[0] and now-buf[-1]<max(.3,2*(buf[-1]-buf[0])/(len(buf)-1)):rates[k]=(len(buf)-1)/(buf[-1]-buf[0])
                seq+=1;stamp=datetime.now(timezone.utc).isoformat()
                # Keep complete raw request response on its own event (not resampling).
                # UI may process multiple events in one tick.
                event={"_t":now,"stamp":stamp,"data":dict(vals),"raw":dict(raw),"sample_request":q.id,"sample_fields":tuple(decoded),"response_raw":b.hex().upper() if b is not None else "","received_at":dict(received)}
                with self.lock:
                    if len(self.events)==self.events.maxlen:self.dropped+=1
                    self.events.append(event)
                    self.state.update(data=dict(vals),raw=dict(raw),rates=rates,received_at=dict(received),sample_key=next(iter(decoded),None),seq=seq,time=stamp,inventory=inventory,dropped=self.dropped)
                self.stop.wait(max(0,MIN_REQUEST_GAP-(time.monotonic()-tick)))
        except Exception as e:error=str(e)
        finally:
            close_failed=bool(error and "J2534 CLOSE FAILED" in error)
            if port:
                try:port.close()
                except Exception as e:
                    close_failed=True
                    error="Driver close failed. Restart required. "+str(e)
            failed=close_failed or (error and not self.stop.is_set())
            if id_only and (failed or self.stop.is_set()):self.update(scan={})
            self.update(phase="error" if failed else "idle",message=error if failed else "Disconnected",close_failed=close_failed,data={},raw={},rates={},received_at={},sample_key=None,time=None)
