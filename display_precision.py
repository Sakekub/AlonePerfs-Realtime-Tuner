"""Concise engineering presentation; never changes the scaling or raw codec."""
import math

def _fold(text):
    return (text or "").casefold().strip()

def _nonzero_guard(dp,limit,values):
    # A genuine nonzero must not disappear as 0 solely due to display rounding.
    numbers=[v for v in values if v is not None and math.isfinite(v) and v]
    while dp<limit and any(round(v,dp)==0 or (abs(v)<1 and abs(round(v,dp)-v)>abs(v)*.1) for v in numbers):
        dp+=1
    return dp

def value_places(name,unit,factor,inverse,available,values=()):
    """Choose a display-only precision per known table family."""
    name,unit=_fold(name),_fold(unit)
    available=max(0,available)
    if name.startswith("speed limit by tps"):
        # The nominal whole-number limit contains small conversion residues.
        # Retain a fractional digit if the actual curve is not near integers.
        dp=0 if values and all(v is None or abs(v-round(v))<=.025 for v in values) else 1
    elif unit in ("afr",) or "afr" in name or name=="laf o2":
        dp=2
    elif unit in ("λ","lambda") or (inverse and factor==128):
        dp=3
    elif unit in ("rpm","us","µs","μs") or (unit=="raw" and factor in (None,1)):
        dp=0
    elif unit in ("°","°c","deg","degree","celsius") or (factor==.1 and any(k in name for k in ("ignition","igntion","knock","fan","ect","iat"))):
        dp=1
    elif unit in ("kpa","kpa absolute","bar") or (factor in (.0133,.01333) and any(k in name for k in ("cam cut","cam recovery","map"))):
        dp=2
    elif unit=="v":
        dp=2
    elif "%" in unit or any(k in name for k in ("tps","throttle plate","accelerator pedal","idle duty")):
        dp=1
    elif unit=="ms":
        dp=3
    else:
        dp=min(3,available)
    return _nonzero_guard(min(available,dp),available,values)

def axis_places(unit,values,limit=6):
    """Do not round distinct physical breakpoints into identical labels."""
    u=_fold(unit)
    if u=="index" or u.startswith("raw ") or u=="rpm":dp=0
    elif u in ("°","°c","deg","degree","celsius") or "%" in u:dp=1
    elif u in ("kpa","kpa absolute","bar","v"):dp=2
    else:dp=2
    vals={v for v in values if v is not None and math.isfinite(v)}
    while dp<limit and (len({round(v,dp) for v in vals})<len(vals) or any(v and round(v,dp)==0 for v in vals)):
        dp+=1
    return dp

def compact(value,dp):
    if value is None:return "—"
    text=f"{value:z.{dp}f}"
    return text.rstrip("0").rstrip(".") if dp else text

def axis_text(m,index,value):
    dps=getattr(m,"kp_axis_dp",None)
    return compact(value,dps[index] if dps is not None else 3)
