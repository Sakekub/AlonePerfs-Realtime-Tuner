"""Verify static Y330 descriptor evidence without modifying the reference BIN."""
import hashlib, json, struct, sys
from pathlib import Path
SHA = "9ec10d4500fea5fa7df89d614ae91741c0dad2e5724b829438f5241023673479"
def inspect(b):
    if len(b)!=1048576 or hashlib.sha256(b).hexdigest()!=SHA:
        raise ValueError("Not the exact original Y330 BIN")
    def u32(a): return struct.unpack_from(">I",b,a)[0]
    def u16(a): return struct.unpack_from(">H",b,a)[0]
    def lit(pc):
        word=u16(pc)
        assert word >> 12 == 0xD
        return u32(((pc+4)&~3)+(word&255)*4)
    specs = [
        ("Ignition A",0xC738,0x13C94,0x53618,2),
        ("Ignition B",0xC74C,0x13E4C,0x5361E,2),
        ("Lambda A",0xBE88,0x1295E,0x4C9E8,1),
        ("Lambda B",0xBE9C,0x12A26,0x4C9FA,1),
        ("Lambda C",0xBEB0,0x12AEE,0x4C9F0,1),
        ("Lambda D",0xBEC4,0x12BB6,0x4CA02,1),
        ("Lambda E",0xBEDC,0x12C7E,0x4A5E0,1),
        ("Lambda F",0xBEF0,0x12D46,0x4A5E6,1),
    ]
    maps=[]
    for label,desc,offset,call,cell_bytes in specs:
        assert b[desc]==20 and b[desc+2]==10
        assert u32(desc+16)==offset
        assert lit(call)==desc
        axes=[u32(desc+8),u32(desc+12)]
        maps.append(dict(label=label,descriptor=hex(desc),flash_offset=hex(offset),
                         literal_load_pc=hex(call),axis_rom_offsets=[hex(x) for x in axes],
                         cells=200,cell_bytes=cell_bytes,active_ram_map=None))
    assert lit(0x53620)==0x908C and u16(0x53622)==0x4E0B
    assert lit(0x53612)==0xFFFF4126 and u16(0x53628)==0x81A5
    assert u16(0x9366)==0x5EB4 and u16(0x90CC)==0x5EB2
    return dict(sha256=SHA,maps=maps,ignition_lookup_inputs={"rpm":"0xFFFF2896",
        "load_input":"0xFFFF4126", "selector_byte":"0xFFFF3212"},
        ignition_lookup_result="0xFFFF4130", lookup="0x908C",
        base_fuel={"descriptor":"0xBCCC","flash":"0x12510","parallel_descriptor":"0xBCD8","parallel_flash":"0x12534"},
        limitations="Static only; no active RAM map or writable region established; engine control output timing not verified.")
if __name__=="__main__":
    print(json.dumps(inspect(Path(sys.argv[1]).read_bytes()),indent=2))
