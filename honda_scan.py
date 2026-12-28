"""Bounded Honda ECM discovery. A software match never determines the fitted gearbox."""
import re

# Only literal CALIDs. RNA associations are workshop observations. 5AA references
# are the PGM-FI program numbers in Honda bulletin MC-10154474-0001, page 5.
SOFTWARE = {
    "37805RNAY330": ("RNA-Y330", "MT", "workshop"),
    "37805RNAY730": ("RNA-Y730", "AT", "workshop"),
    "37805RB7Z530": ("RB7-Z530", "", "workshop"),
    "378055AAA07": ("5AA-A07", "MT", "Honda US"),
    "378055AAA58": ("5AA-A58", "CVT", "Honda US"),
}
GEARS = ("Auto", "MT", "AT", "CVT")
ROUTES = {"can29_11":"DA11", "can29":"DA10", "can11":"7E0", "can11f":"7DF", "can29_0e":"DA0E"}

def parse_calids(data):
    # ISO 15765 Mode 09 InfoType 04, count followed by 16 bytes per ID.
    if not data or not 1 <= data[0] <= 255 or len(data) != 1+16*data[0]:
        return ()
    ids=[]
    for pos in range(1,len(data),16):
        value=data[pos:pos+16].strip(b" \x00")
        if not re.fullmatch(rb"[A-Za-z0-9][A-Za-z0-9_ .-]*",value):
            return ()
        ids.append(value.decode("ascii"))
    return tuple(ids)

def identify(route, ids, selected="Auto"):
    if selected not in GEARS:
        raise ValueError("Invalid transmission")
    matches={SOFTWARE.get(value.replace("-","").upper()) for value in ids}
    name,hint,source=next(iter(matches)) if len(matches)==1 and None not in matches else ("","","")
    return dict(route=route,address=ROUTES[route],calids=tuple(ids),software=name,
                hint=hint,evidence=source,selected=selected,
                mismatch=bool(hint and selected!="Auto" and hint!=selected))

def description(scan):
    cal=scan["software"] or ", ".join(scan["calids"][:2]) or "CALID unavailable"
    hint=(" · SW "+scan["hint"]+"? ("+scan["evidence"]+")") if scan["hint"] else ""
    gear="unconfirmed" if scan["selected"]=="Auto" else scan["selected"]+" (manual selection)"
    return f'{scan["address"]}  ·  {cal}{hint}  ·  Gearbox {gear}'+("  ·  SW mismatch" if scan["mismatch"] else "")

def candidates(key,profiles):
    if key!="auto":
        return (key,)
    # Explicit reference layouts pin an ECM route. Never apply an engine
    # layout selected for one physical address to a different responder.
    for profile,route in (("fd_da11","can29_11"),("da10","can29"),("da0e","can29_0e")):
        if profile in profiles:
            return (route,)
    return ("can29_11","can29") if profiles else ("can29_11","can29","can11")
