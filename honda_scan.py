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

# Workshop-supplied 29-bit physical request addresses, independent of CALID.
# A response identifies the controller path, not a mechanical inspection.
HONDA_PATHS = {
    "can29":    (0x18DA10F1, 0x18DAF110, "MT",  "da10"),
    "can29_11": (0x18DA11F1, 0x18DAF111, "AT",  "fd_da11"),
    "can29_0e": (0x18DA0EF1, 0x18DAF10E, "CVT", "da0e"),
}
PATH_LABELS={k:f"{tx:08X} ({gear})" for k,(tx,rx,gear,ref) in HONDA_PATHS.items()}
PATH_LABELS.update(auto="Auto scan",can11="7E0  /  11-bit",can11f="7DF  /  Functional")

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
    tx,rx,gear,_=HONDA_PATHS.get(route,(0x7DF if route=="can11f" else 0x7E0,0x7E8,"",""))
    return dict(route=route,address=ROUTES[route],calids=tuple(ids),software=name,
                tx=f"{tx:X}",rx=f"{rx:X}",gear=gear,
                hint=hint,evidence=source,selected=selected,
                mismatch=bool(hint and gear and hint!=gear),
                manual_conflict=bool(gear and selected!="Auto" and gear!=selected))

def description(scan):
    cal=scan["software"] or ", ".join(scan["calids"][:2]) or "CALID unavailable"
    hint=("  /  "+scan["hint"]) if scan["hint"] else ""
    gear=scan["gear"] or "Unconfirmed"
    warning="  ·  SW mismatch" if scan["mismatch"] else ""
    if scan["manual_conflict"]:warning+="  ·  Manual selection differs"
    return f'{gear}  ·  CAN {scan["tx"]} → {scan["rx"]}  ·  SW {cal}{hint}{warning}'

def candidates(key,profiles=()):
    # Saved REF decoders never influence which addresses are checked.
    return tuple(HONDA_PATHS)+("can11",) if key=="auto" else (key,)

def active_profiles(route,profiles,match_engine):
    if route not in HONDA_PATHS:return []
    expected=HONDA_PATHS[route][3]
    result=[expected] if match_engine or expected in profiles else []
    if "at_da1d" in profiles and route=="can29_11":result.append("at_da1d")
    if "fuel_da60" in profiles:result.append("fuel_da60")
    return result
