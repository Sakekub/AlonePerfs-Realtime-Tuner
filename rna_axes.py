"""Read display axes from the selected RNA file. No writes or J040 tagging."""
from dataclasses import dataclass
import struct
from axis_model import strictly_ascending


@dataclass(frozen=True)
class Layout:
    ignition_desc:int
    lambda_desc:int
    ignition:tuple
    lambda_base:int
    rpm:tuple
    load:int


_a=Layout(0xc738,0xbe88,(0x13c94,0x13e4c),0x1295e,(0x13c58,0x13e24),0x13c80)
_b=Layout(0xc7a8,0xbef8,(0x13dd4,0x13f8c),0x12a9e,(0x13d98,0x13f64),0x13dc0)
_c=Layout(0xcbd0,0xc370,(0x14bb8,0x14d70),0x132ac,(0x14b7c,0x14d48),0x14ba4)
LAYOUTS={
    **{"37805-RNA-"+cal:_a for cal in ("Y330","Y710","Y820","Y830")},
    **{"37805-RNA-"+cal:_b for cal in ("Y730","Y840")},
    "37805-RNA-Y750":_c,
}


def table_profile(name):
    layout=LAYOUTS[name]
    return name,layout.ignition,layout.lambda_base


def read_axes(raw,name):
    """Validate every descriptor, then decode the two RPM banks and shared MAP.
    A malformed breakpoint list disables physical labels only where used.
    """
    if len(raw)!=1048576 or name not in LAYOUTS:raise ValueError("Unknown RNA layout")
    layout=LAYOUTS[name]
    positions=(layout.ignition_desc,layout.ignition_desc+20,
               *(layout.lambda_desc+d for d in (0,20,40,60,84,104)))
    targets=(*layout.ignition,*(layout.lambda_base+200*i for i in range(6)))
    axes={}
    for i,(pos,start) in enumerate(zip(positions,targets)):
        header,x,y,table=struct.unpack_from(">8sIII",raw,pos)
        expected=bytes.fromhex("14660a6666000000" if i<2 else "14660a6603000000")
        bank=(0,1,1,0,1,0,0,1)[i]
        if (header,x,y,table)!=(expected,layout.rpm[bank],layout.load,start):
            raise ValueError(f"{name} · Table layout differs. Use ECU → ORI / Compare to inspect this file.")
        pair=decode_axes(raw,x,y)
        if pair is not None:axes[table]=pair
    return axes


def decode_axes(raw,x,y):
    """Only call after validating both pointers against the SW layout."""
    rpm=struct.unpack_from(">20H",raw,x)
    pressure=tuple(round(v*133/10000,2) for v in struct.unpack_from(">10H",raw,y))
    try:
        strictly_ascending(rpm,20)
        strictly_ascending(pressure,10)
    except ValueError:
        return None
    return rpm,pressure


def bind(m,axes):
    pair=axes.get(m.offset)
    if pair is None:return
    m.log_axes=pair
    m.bin_axes=True
    m.x,m.y=map(list,pair)
    m.original_x,m.original_y=m.x[:],m.y[:]
    m.source="BIN · RPM / MAP"
