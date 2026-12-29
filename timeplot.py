"""Saved recorded-log layouts. All scaling affects the drawing only."""
from log_model import CHANNELS
from tuning_channels import TUNING_KEYS, channel_key

NAMES={"rpm":"RPM","speed":"SPEED","tps":"TPS","load":"LOAD","map":"MAP","ign":"TIMING",
       "ect":"COOLANT","iat":"IAT","maf":"AIRFLOW","stft":"STFT","ltft":"LTFT","battery_v":"VOLT",
       "injector_pw":"Injector Pulse (TOUT)","injector_duty":"Injector Duty","lambda":"LAMBDA",
       "lambda_target":"Target Lambda","maf_voltage":"MAF Voltage","afr":"AFR",
       "app_d":"APP","gear":"Gear","knock":"Knock Retard","knock_count":"Knock Count",
       "injector_duty_est":"Duty (est.)","map_voltage":"MAP Voltage","vtec_solenoid":"VTEC Cmd",
       "vtc_actual":"VTC Actual","vtc_target":"VTC Target","vtec_active":"VTEC Active",
       "trans_input":"Input RPM","trans_output":"Output RPM","lockup":"Lock-up","atf_temp":"ATF Temp"}
COLORS={"rpm":"#ff891d","speed":"#77bded","tps":"#40f572","ign":"#ff5858","iat":"#e3df48",
        "map":"#bc91ff","injector_pw":"#65ff9a","lambda":"#ff6f9e","lambda_target":"#ff8eef",
        "maf_voltage":"#bc61ff","maf":"#b576fa","stft":"#63cde9","ect":"#ffa15e"}
DEFAULT=(("rpm","map"),("injector_pw",),("ign","knock"),("tps","iat"),("lambda","lambda_target"),("maf_voltage",),
         ("maf",),("ect",),("stft","ltft"),("speed",),("battery_v",),("load",))

def group(keys=()):
    return dict(keys=list(keys),size=1.,ranges={})

def auto_layout(available):
    available=tuple(available)
    chosen=[group(src for k in pair if (src:=channel_key(available,k))) for pair in DEFAULT]
    chosen=[g for g in chosen if g["keys"]][:6]
    if chosen:return chosen
    clean=[src for k in TUNING_KEYS if (src:=channel_key(available,k))]
    return [group([k]) for k in (clean or available)[:6]]

def normalize_groups(rows,allowed=CHANNELS):
    result=[]
    if not isinstance(rows,list):return result
    for row in rows[:256]:
        if not isinstance(row,dict) or not isinstance(row.get("keys"),list):continue
        keys=list(dict.fromkeys(k for k in row["keys"] if isinstance(k,str) and k in allowed))
        if not keys:continue
        g=group(keys)
        size=row.get("size")
        if type(size) in (float,int) and .5<=size<=3:g["size"]=size
        ranges=row.get("ranges")
        if isinstance(ranges,dict):
            for k in keys:
                pair=ranges.get(k)
                if pair=="file":g["ranges"][k]=pair
                elif (isinstance(pair,(list,tuple)) and len(pair)==2 and
                      all(type(n) in (int,float) and -1e15<=n<=1e15 for n in pair)
                      and pair[0]<pair[1]):g["ranges"][k]=list(pair)
        result.append(g)
    return result

def normalize_layouts(raw):
    if not isinstance(raw,dict):return {}
    return {name:normalize_groups(rows) for name,rows in list(raw.items())[:40]
            if isinstance(name,str) and 0<len(name)<=48 and name!="Auto" and isinstance(rows,list)}

def plot_lanes(groups,height,line_height):
    if not groups:return []
    # Use full available height unless readable labels require vertical scrolling.
    minimum=[34+line_height*len(g["keys"]) for g in groups]
    unit=height/sum(g["size"] for g in groups)
    heights=[max(m,g["size"]*unit) for m,g in zip(minimum,groups)]
    extra=sum(heights)-height
    movable=sum(h-m for h,m in zip(heights,minimum))
    fraction=min(1,max(0,extra)/movable) if movable else 0
    result=[];top=0.
    for h,m in zip(heights,minimum):
        bottom=top+h-(h-m)*fraction
        result.append((round(top),round(bottom)))
        top=bottom
    return result

def padded(stats,dp):
    if not stats:return (0.,1.)
    low,high=stats[:2]
    pad=(high-low)*.05 if low!=high else max(abs(low)*.05,10**(-dp))
    return low-pad, high+pad
