"""Read-only CAN telemetry catalog. Standard fields and separately marked Honda reference fields.

Honda field offsets/scales come from the user's AlonePerfs Civic/City PID/DID reference
(2026-12-28); unverified for specific RNA/RB7 calibration. No raw HDS offsets assumed.
Normal diagnostic session only. Never sends memory/programming/control services.
"""
from dataclasses import dataclass
from typing import Callable
from math import isfinite

@dataclass(frozen=True)
class Field:
    key:str
    label:str
    unit:str
    dp:int
    low:float
    high:float
    category:str
    decode:Callable
    source:str="OBD-II"
    @property
    def color(self):
        colors=("#54dab4","#62b0ff","#af92ff","#f6b14e","#f17b9c","#a4dc7d","#ff886e","#5dc6fc")
        return colors[sum(map(ord,self.key))%len(colors)]

@dataclass(frozen=True)
class Query:
    service:int
    code:int
    length:int
    fields:tuple
    period:float
    module:int=0
    @property
    def id(self):
        return f"{self.service:02X}{self.code:0{2 if self.service==1 else 4}X}"+(f"_DA{self.module:02X}" if self.module else "")
    def decode(self,b):
        if b is None or len(b)<self.length:return {}
        vals={}
        for f in self.fields:
            try:v=f.decode(b)
            except (ValueError,IndexError,OverflowError):continue
            if v is not None and (isinstance(v,str) or isinstance(v,(int,float)) and isfinite(v)):vals[f.key]=v
        return vals

def u(b,o=0,n=1):return int.from_bytes(b[o:o+n],"big")
def linear(o=0,n=1,m=1,c=0):
    return lambda b:u(b,o,n)*m+c if len(b)>=o+n else None
def flag(o,mask):return lambda b:int(bool(b[o]&mask)) if len(b)>o else None
def pct(o=0):return linear(o,m=100/255)
def trim(o=0):return linear(o,m=100/128,c=-100)
def temp(o=0):return linear(o,c=-40)
def loop(b):
    return {1:"OPEN",2:"CLOSED",4:"OPEN / LOAD",8:"OPEN / FAULT",16:"CLOSED / FAULT"}.get(b[0],"0x%02X"%b[0])

STANDARD={}
def std(pid,n,key,label,unit,dp,lo,hi,cat,fn,period=.8,extra=()):
    STANDARD[pid]=Query(1,pid,n,(Field(key,label,unit,dp,lo,hi,cat,fn),*extra),period)
def field(key,label,unit,dp,lo,hi,cat,fn):
    return Field(key,label,unit,dp,lo,hi,cat,fn)

std(0x01,4,"mil","MIL","0/1",0,0,1,"Diagnostics",flag(0,128),3,(
    field("dtc_count","Stored DTC count","count",0,0,127,"Diagnostics",lambda b:b[0]&127),))
std(0x03,2,"loop","Fuel loop","",0,0,1,"Fuel",loop,.7)
std(0x04,1,"load","Engine load","%",1,0,100,"Air",pct(),.35)
std(0x05,1,"ect","Coolant","°C",0,-40,215,"Temperature",temp(),1.2)
for pid,key,label in ((6,"stft","STFT B1"),(7,"ltft","LTFT B1"),(8,"stft2","STFT B2"),(9,"ltft2","LTFT B2")):
    std(pid,1,key,label,"%",1,-100,100,"Fuel",trim(),.65)
std(0x0A,1,"fuel_pressure","Fuel pressure (gauge)","kPa",0,0,765,"Fuel",linear(m=3),.5)
std(0x0B,1,"map","MAP","kPa",1,0,255,"Air",linear(),.055)
std(0x0C,2,"rpm","Engine RPM","rpm",0,0,8000,"Engine",linear(n=2,m=.25),.04)
std(0x0D,1,"speed","Vehicle speed","km/h",0,0,255,"Vehicle",linear(),.4)
std(0x0E,1,"ign","Ignition timing","°",1,-64,64,"Ignition",linear(m=.5,c=-64),.15)
std(0x0F,1,"iat","Intake temp","°C",0,-40,215,"Temperature",temp(),1.2)
std(0x10,2,"maf","MAF","g/s",2,0,655.35,"Air",linear(n=2,m=.01),.4)
std(0x11,1,"tps","Throttle","%",1,0,100,"Air",pct(),.08)
for pid in range(0x14,0x1C):
    idx=pid-0x13
    std(pid,2,f"o2_v_{idx}",f"O2 sensor {idx} voltage","V",3,0,1.275,"Oxygen",linear(m=.005),.55,(
        field(f"o2_trim_{idx}",f"O2 sensor {idx} trim","%",1,-100,100,"Oxygen",lambda b:None if b[1]==255 else trim(1)(b)),))
std(0x1F,2,"runtime_s","Engine run time","s",0,0,65535,"Engine",linear(n=2),4)
std(0x21,2,"mil_distance","Distance with MIL","km",0,0,65535,"Diagnostics",linear(n=2),5)
std(0x22,2,"rail_relative","Fuel rail relative pressure","kPa",1,0,5177.265,"Fuel",linear(n=2,m=.079),.55)
std(0x23,2,"rail_gauge","Fuel rail gauge pressure","kPa",0,0,655350,"Fuel",linear(n=2,m=10),.5)
for pid in range(0x24,0x2C):
    i=pid-0x23
    std(pid,4,f"o2_eq_v_{i}",f"Wideband O2 {i} ratio (V)","ratio",3,0,2,"Oxygen",linear(n=2,m=1/32768),.45,(
        field(f"wideband_v_{i}",f"Wideband O2 {i} voltage","V",3,0,8,"Oxygen",linear(2,2,1/8192)),))
for pid,key,label in ((0x2C,"egr_cmd","Commanded EGR"),(0x2E,"evap_purge","EVAP purge"),(0x2F,"fuel_level","Fuel level")):
    std(pid,1,key,label,"%",1,0,100,"Fuel",pct(),2)
std(0x2D,1,"egr_error","EGR error","%",1,-100,100,"Air",trim(),2)
std(0x30,1,"warmups","Warm-ups since clear","count",0,0,255,"Diagnostics",linear(),5)
std(0x31,2,"dist_clear","Distance since clear","km",0,0,65535,"Diagnostics",linear(n=2),5)
std(0x33,1,"baro","Barometric pressure","kPa",0,0,255,"Air",linear(),2)
for pid in range(0x34,0x3C):
    i=pid-0x33
    std(pid,4,f"o2_eq_i_{i}",f"Wideband O2 {i} ratio (mA)","ratio",3,0,2,"Oxygen",linear(n=2,m=1/32768),.45,(
        field(f"wideband_ma_{i}",f"Wideband O2 {i} current","mA",3,-128,128,"Oxygen",linear(2,2,1/256,-128)),))
for pid,label in ((0x3C,"Catalyst B1S1"),(0x3D,"Catalyst B2S1"),(0x3E,"Catalyst B1S2"),(0x3F,"Catalyst B2S2")):
    std(pid,2,f"cat_{pid:02x}",label,"°C",1,-40,1500,"Temperature",linear(n=2,m=.1,c=-40),2)
std(0x42,2,"battery_v","ECU supply voltage","V",3,0,20,"Electrical",linear(n=2,m=.001),.8)
std(0x43,2,"abs_load","Absolute load","%",1,0,25700,"Air",linear(n=2,m=100/255),.5)
std(0x44,2,"cmd_equiv","Commanded equivalence ratio","ratio",3,0,2,"Fuel",linear(n=2,m=1/32768),.35)
std(0x46,1,"ambient","Ambient temperature","°C",0,-40,215,"Temperature",temp(),3)
for pid,key,label in ((0x45,"rel_tps","Relative throttle"),(0x47,"tps_b","Throttle B"),(0x48,"tps_c","Throttle C"),(0x49,"app_d","Accelerator D"),(0x4A,"app_e","Accelerator E"),(0x4B,"app_f","Accelerator F"),(0x4C,"tac","Commanded throttle"),(0x5A,"rel_app","Relative pedal")):
    std(pid,1,key,label,"%",1,0,100,"Air",pct(),.45)
for pid,key,label in ((0x4D,"mil_time","Run time with MIL"),(0x4E,"time_clear","Time since clear")):
    std(pid,2,key,label,"min",0,0,65535,"Diagnostics",linear(n=2),5)
std(0x52,1,"ethanol","Ethanol content","%",1,0,100,"Fuel",pct(),2)
std(0x59,2,"rail_abs","Fuel rail absolute pressure","kPa",0,0,655350,"Fuel",linear(n=2,m=10),.5)
std(0x5C,1,"oil_temp","Engine oil temperature","°C",0,-40,215,"Temperature",temp(),1.5)
std(0x5D,2,"inj_timing","Injection timing","°",1,-210,302,"Fuel",linear(n=2,m=1/128,c=-210),.7)
std(0x5E,2,"fuel_rate","Engine fuel rate","L/h",2,0,3276.75,"Fuel",linear(n=2,m=.05),.8)
std(0x61,1,"driver_torque_pct","Driver demand torque","%",0,-125,130,"Engine",linear(c=-125),.6)
std(0x62,1,"actual_torque_pct","Actual engine torque","%",0,-125,130,"Engine",linear(c=-125),.6)
std(0x63,2,"ref_torque","Reference torque","Nm",0,0,65535,"Engine",linear(n=2),3)
# Retain only the engine channels used for Honda tuning. No generic raw polling.
CORE_PIDS=frozenset((0x03,0x04,0x05,0x06,0x07,0x0B,0x0C,0x0D,0x0E,0x0F,0x10,0x11,0x33,0x34,0x42,0x44))
# Pre-0.7 CSVs can still be read without exposing these requests on the bus.
ARCHIVED_FIELDS={f.key:f for pid,q in STANDARD.items() if pid not in CORE_PIDS for f in q.fields}
STANDARD={pid:q for pid,q in STANDARD.items() if pid in CORE_PIDS}
# OEM: explicit modules, distinct channel keys to prevent mixing calibrations.
HONDA={}
PROFILES={"fd_da11":"Civic FD — DA11 reference","da10":"Civic / City — DA10 reference","da0e":"Civic 2012–13 — DA0E reference","at_da1d":"AT — DA1D reference","fuel_da60":"Fuel level — DA60 reference"}
def honda(profile,module,did,period,specs):
    fields=[];n=0
    for key,label,unit,dp,lo,hi,cat,offset,size,fn in specs:
        n=max(n,offset+size)
        fields.append(Field("h_"+profile+"_"+key,label+" · "+f"DA{module:02X} [REF]",unit,dp,lo,hi,"Honda / "+cat,fn,"Honda reference (unverified)"))
    HONDA.setdefault(profile,[]).append(Query(0x22,did,n,tuple(fields),period,module))
def hs(key,label,unit,dp,lo,hi,cat,o,n=1,m=1,c=0,mask=None):
    return (key,label,unit,dp,lo,hi,cat,o,n,flag(o,mask) if mask is not None else linear(o,n,m,c))
for profile,mod in (("fd_da11",0x11),("da10",0x10),("da0e",0x0E)):
    ac=[hs("ac_clutch","A/C clutch","0/1",0,0,1,"Electrical",32,mask=2)]
    if profile!="fd_da11":ac.append(hs("alt","Alternator load","%",1,0,100,"Electrical",23,m=100/255))
    honda(profile,mod,0x2610,1.2,ac)
    honda(profile,mod,0x2611,.45,[hs("afr","Gasoline-equivalent AFR","AFR",2,0,30,"Fuel",8,2,29.4/65535)])
    if profile!="da0e":
        vs=[hs("vtec","VTEC solenoid","0/1",0,0,1,"Engine",21,mask=1)]
        if profile=="da10":vs.append(hs("vtec_pressure","VTEC pressure switch","0/1",0,0,1,"Engine",21,mask=2))
        honda(profile,mod,0x2612,.6,vs)
    if profile=="fd_da11":
        honda(profile,mod,0x2613,2,[hs("ac_raw","A/C pressure raw","raw",0,0,65535,"Electrical",15,2)])
        honda(profile,mod,0x2661,1.5,[hs("elec_load","Electrical load current","A",1,0,128,"Electrical",17,m=.5)])
    honda(profile,mod,0x2660,3,[hs("runtime","Engine run time","s",0,0,65535,"Engine",46,2)])
    k=[hs("knock_control","Knock control index","index",3,0,2,"Ignition",10,m=(1.99 if profile=="fd_da11" else 2)/255),
       hs("vtc_duty","VTC duty","%",1,0,100,"Engine",28,m=100/255)]
    if profile=="fd_da11":k.append(hs("cat","Catalyst temp","°C",1,-40,1500,"Temperature",12,2,.1,-40))
    honda(profile,mod,0x2662,.6,k)
    if profile!="da0e":
        mis=[hs(f"misfire_{i+1}_s2",f"Misfire cyl {i+1} / set 2","count",0,0,65535,"Diagnostics",34+i*2,2) for i in range(4)]
        if profile=="fd_da11":mis += [hs(f"misfire_{i+1}_s3",f"Misfire cyl {i+1} / set 3","count",0,0,65535,"Diagnostics",20+i*2,2) for i in range(4)]
        honda(profile,mod,0x2663,2,mis)
honda("at_da1d",0x1D,0x2201,1.5,[hs("atf","Transmission fluid temp","°C",0,-40,215,"Transmission",26,c=-40)])
honda("fuel_da60",0x60,0x7029,3,[hs("fuel_l","Fuel volume","L",2,0,100,"Fuel",12,2,.01)])
ALL_FIELDS={f.key:f for q in list(STANDARD.values())+[q for group in HONDA.values() for q in group] for f in q.fields}
REQUEST_BY_FIELD={f.key:q.id for q in list(STANDARD.values())+[q for group in HONDA.values() for q in group] for f in q.fields}
BITMAPS=tuple(range(0,0x100,0x20))
def advertised(mask,base):
    if mask is None or len(mask)!=4:return set()
    bits=int.from_bytes(mask,"big")
    return {base+i for i in range(1,33) if base+i<=255 and bits&(1<<(32-i))}
def discover(read,stop=lambda:False,max_base=255):
    """Follow advertised bitmap continuation only; no blind scanning."""
    result=set();pages={}
    for base in BITMAPS:
        if base>max_base or stop():break
        b=read(base,4)
        if b is None or len(b)!=4:break
        pages[base]=b.hex().upper()
        found=advertised(b,base);result.update(found)
        if base+32 not in found:break
    return result-set(BITMAPS),pages
def profile_list(profiles):
    # Distinct modules; at most one candidate engine profile.
    clean=[p for p in dict.fromkeys(profiles or ()) if p in HONDA]
    engines=[p for p in clean if p in ("fd_da11","da10","da0e")]
    if len(engines)>1:raise ValueError("Choose only one Honda engine module reference.")
    return clean
