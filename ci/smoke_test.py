"""Verify installed/packaged x86 GUI without contacting an ECU."""
from pathlib import Path
import json,struct,subprocess,sys,tempfile
import pefile

def check_executable_icon(exe, portrait):
    # Check the actual RT_ICON resources in the Windows executable, including
    # the small taskbar and desktop sizes. A bundled ICO alone is insufficient.
    raw=portrait.read_bytes()
    assert raw==Path("assets/branding/DidisTuningSuite.ico").read_bytes()
    expected={}
    for i in range(struct.unpack_from("<H",raw,4)[0]):
        w,h,_,_,_,_,size,offset=struct.unpack_from("<BBBBHHII",raw,6+16*i)
        assert w==h
        expected[w or 256]=raw[offset:offset+size]
    assert {16,24,32,48,256}<=expected.keys()
    with pefile.PE(str(exe)) as pe:
        group=next(r for r in pe.DIRECTORY_ENTRY_RESOURCE.entries if r.id==3)
        embedded=set()
        for icon in group.directory.entries:
            for lang in icon.directory.entries:
                data=lang.data.struct
                embedded.add(pe.get_data(data.OffsetToData,data.Size))
        assert set(expected.values())<=embedded,"Executable portrait icon mismatch"
    print("PASS portrait resources",sorted(expected))

exe=Path(sys.argv[1]).resolve()
with exe.open("rb") as f:
    assert f.read(2)==b"MZ"
    f.seek(0x3c);off=struct.unpack("<I",f.read(4))[0]
    f.seek(off);assert f.read(4)==b"PE\0\0"
    assert struct.unpack("<H",f.read(2))[0]==0x14c,"Expected x86"
    f.seek(off+24+68);assert struct.unpack("<H",f.read(2))[0]==2,"Expected Windows GUI subsystem"
with tempfile.TemporaryDirectory() as d:
    out=Path(d)/"native.json"
    try:result=subprocess.run([str(exe),"--self-test",str(out)],timeout=50)
    except subprocess.TimeoutExpired:
        if out.exists():print(out.read_text(encoding="utf-8"))
        raise
    assert out.is_file(),"No native GUI test report"
    data=json.loads(out.read_text(encoding="utf-8"));print(data)
    assert result.returncode==0 and data["pass_"] and data["native_window"] and not data["hardware_contacted"]
    assert data["splash"] and data["mappack_catalog"] and data["phase6_scaling"]
    assert (exe.parent/"_internal"/"assets"/"catalog"/"7d51b18c4e9a2f60.rsc").is_file()
    assert (exe.parent/"_internal"/"assets"/"catalog"/"21ad9f0c75e84b32.rsc").is_file()
    art=exe.parent/"_internal"/"assets"/"branding"
    check_executable_icon(exe,art/"DidisTuningSuite.ico")
    assert all((art/f"mark-{n}.png").is_file() for n in (32,40,96))
    assert len(list((exe.parent/"_internal"/"assets"/"fonts").glob("BarlowCondensed*.ttf")))==4
    assert data["map_count"]==10 and data["canvas_items"]>400
    assert data["keyboard_edit"] and data["interpolate"] and data["theme_switch"] and data["record_pause"]
    assert data["hidden_map_tools"] and data["interactive_3d"] and data["direct_panel_drag"] and data["trace_highlight"] and data["compact_status"]
    assert data["layout_shortcuts"] and data["layout_menu"] and data["dropdown_menus"]
    assert data["log_analysis"] and data["toolbar_status"] and data["collapse_explorer"] and data["map_dimensions"]
    assert data["retained_graph"] and data["graph_item_reuse"] and data["graph_measured_fps"]>10
    assert data["sd_demo"] and data["ribbon_tabs"] and data["programming_locked"] and data["native_caption"] and not data["modern_chrome"] and data["trace"] and data["workspace_editor"] and data["responsive_runtime"] and data["workspace_pages"]
assert not (exe.parent/"_internal"/"ui"/"index.html").exists(),"Legacy browser asset must not be bundled"
print("PASS x86 GUI, native window, keyboard edits, interpolation, themes, record and pause, undo, 3D, telemetry, bench dialog; no ECU contact")

assert (exe.parent/"AlonePerfs_UpdateHelper.exe").is_file()
