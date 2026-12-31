"""Local editor for exact copies of the eight supplied 20x20 model files."""
import struct
import hashlib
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


# Fingerprints of the same known images, masking only supported data tables.
EDITED_DIGESTS = {'37805-RNA-J040': 'c790bb67cced28ea0f410b1297ec93a485806eb927cd5b15b3f8ec61077cefa3', '37805-RNA-Y330': '8b1ad03cb7cd0339ccaee6c9a465f503ac1868af65fcafca9e25dc6c4baec251', '37805-RNA-Y710': '4142f9c5264a4d78fe28958511f102407e1e415be9c83d4d4bd6390040be9b5f', '37805-RNA-Y730': '0de8967d83548c9d472086ed5b5cb414dd85d515deff478a82eb712c79412a60', '37805-RNA-Y750': '5fbfa541375744fa483d5ce4f9d343784ea9cae1602a0e1103ee909be0da6079', '37805-RNA-Y820': 'e637733c5cafbc524c26db33506ec2a4ce81789819a0e2233b677f82c5dc4d17', '37805-RNA-Y830': '6b2f0faa57426baa421dde641c92b25c40be2b2381e52264436f92805f00402f', '37805-RNA-Y840': '59c813d09de088994f87fe9fab066d74df7dc412659640ffd31a8d9062320653'}


def edited_digest(ws):
    if len(ws.raw)!=1<<20 or len(ws.maps)!=8:return None
    buf=bytearray(ws.raw)
    for m in ws.maps:
        if m.offset is None or m.rows!=10 or m.cols!=20:return None
        size=400 if m.bits.startswith("16-bit") else 200 if m.bits=="8-bit" else 0
        if not size or not 0<=m.offset<=len(buf)-size:return None
        buf[m.offset:m.offset+size]=bytes(size)
    for start in (0x7ed00,0x7f040):buf[start:start+800]=bytes(800)
    return hashlib.sha256(buf).hexdigest()


def attach(ws):
    if not ws.maps or ws.bin_badge!="MOD BIN" or ws.name not in DIGESTS:
        return
    if DIGESTS[ws.name]!=ws.sha and edited_digest(ws)!=EDITED_DIGESTS[ws.name]:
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
