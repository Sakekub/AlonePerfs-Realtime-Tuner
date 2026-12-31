"""Local editor for exact copies of the eight supplied 20x20 model files."""
import struct
from axis_model import strictly_ascending
from desktop_model import Map

# Generated from the private set's verified inventory. Filename alone is never enough.
DIGESTS = {
    "37805-RNA-J040": "a6f185eb4051c8059d4f95c357116d9ffb35bd78a9f32e2db758a9dea9e491b3",
    "37805-RNA-Y330": "07a7931bc95358b6d1367174ae7d5bd289d0ec8acd5e719f798664558f555f41",
    "37805-RNA-Y710": "a8850795e24a4197bd14a025f88b23ac072ea8a9a0559a1b63e8aa999e509796",
    "37805-RNA-Y730": "f170d1b8985fc11edbf27cafbe1b521960c9a3e92f12b1d13dd6825530afb76a",
    "37805-RNA-Y750": "734cbb163f11e77a5dbce21e058ede8fe0d8879256e84a58c99eb2063d54a9cb",
    "37805-RNA-Y820": "3c9bab2848c68342d58928c8df81592a5d01883b8bf39186fc644716a00fab25",
    "37805-RNA-Y830": "86bd5d05fe2d97a763233c3daaab2339d1a08bdf49c71cde07f5235421a7d87f",
    "37805-RNA-Y840": "d40e8ea7dbe9cc1217952b04d50054793c47910503136b522d52944ba1b53287"
}


def attach(ws):
    if not ws.maps or ws.bin_badge!="MOD BIN" or DIGESTS.get(ws.name)!=ws.sha:
        return
    x=strictly_ascending(struct.unpack_from(">20H",ws.raw,0x7ec50),20)
    y=strictly_ascending([round(v*0.0133,2) for v in struct.unpack_from(">20H",ws.raw,0x7ec78)],20)
    for cam,offset in (("Low",0x7ed00),("High",0x7f040)):
        cells=[v/1000 for v in struct.unpack_from(">400H",ws.raw,offset)]
        m=Map("pw"+cam,"SD Direct PW · "+cam+" Cam","16-bit BE","ms",0,65.535,3,
              cells,cells[:],offset,x[:],y[:],"SD model · Bench only",bin_axes=True)
        m.log_axes=(tuple(x),tuple(y))
        m.sd_model=True
        ws.maps.append(m)
    ws.choose(len(ws.maps)-2)
