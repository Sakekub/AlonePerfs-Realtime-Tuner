"""Phase 5 review is exact-source, grouped, deduplicated, and read only."""
import copy, hashlib, struct, unittest
from unittest.mock import patch, Mock
from desktop_model import Workspace,Map
from desktop import Desktop
from test_ascii_sw import example
from ori_library import indexed_import
from test_rna_axes import draw,labels
from map_log import trace_axes
import rna_phase5 as p5
import bin_export, kp_import
from studio_ui import match_map

def fixture():
    raw=bytes(example("Y330"))
    w=indexed_import(raw)
    w.layout_sha=w.sha # test fixture for a matching catalog entry
    ds=[]
    for i,m in enumerate(w.maps):
        n=m.cols*m.rows*(2 if i<2 else 1)
        q=m.offset
        d={"id":str(i),"rom_address":hex(q),"cols":m.cols,"rows":m.rows,"element_bits":16 if i<2 else 8,
           "data_bytes":n,"data_sha256":p5.digest(raw[q:q+n]),"native_map":str(i),
           "editable":False,"axis_write":False,"live_write":False,"source_entries":[i+1],
           "aliases":[m.name],"folder":"Native","title":m.name}
        ds.append(d)
    raw_rec={"id":"RAW_TEST","rom_address":hex(0),"cols":2,"rows":1,"element_bits":8,"data_bytes":2,
             "raw_sha256":p5.digest(raw[:2]),"editable":False,"axis_write":False,"live_write":False,
             "source_entries":[9],"title":"Raw fixture","aliases":["Alternate name"],"folder":"Fuel"}
    entries={str(i+1):{"descriptor_ids":[str(i)] if i<8 else [],"raw_view_id":"RAW_TEST" if i==8 else None,"editable":False,"live_write":False} for i in range(156)}
    profile={"sha256":w.sha,"size":len(raw),"write_policy":"DISABLED","descriptors":ds,"raw_views":[raw_rec],"entries":entries}
    return w,profile

class Phase5Tests(unittest.TestCase):
    def attach_fixture(self):
        w,p=fixture()
        with patch.object(p5,"catalog",return_value={w.name:p}),patch.object(p5,"descriptor",side_effect=lambda raw,d:(p5.data_record(raw,d,"data_sha256"),[])):
            self.assertTrue(p5.attach(w))
        return w,p

    @unittest.skipUnless(p5.CATALOG_PATH.is_file(),"Private catalog not shipped in public installer")
    def test_catalog_inventory_without_firmware(self):
        profiles=p5.catalog()
        self.assertEqual(len(profiles),8)
        self.assertEqual(sum(len(d["descriptors"]) for d in profiles.values()),869)
        self.assertEqual(sum(len(d["raw_views"]) for d in profiles.values()),135)
        self.assertEqual(sum(len(d["entries"]) for d in profiles.values()),1248)
        self.assertEqual(sum(bool(d["native_map"]) for p in profiles.values() for d in p["descriptors"]),64)
        for d in profiles.values():
            for m in d["descriptors"]+d["raw_views"]:p5.locked(m)
        raw=p5.CATALOG_PATH.read_bytes()
        self.assertNotIn(b"raw_data_hex",raw)
        self.assertNotIn(b"raw_u16",raw)

    def test_link_permissions_and_render(self):
        w,p=self.attach_fixture()
        self.assertEqual(len(w.maps),9)
        self.assertEqual(p5.linked_maps(w,1),(0,))
        self.assertEqual(p5.linked_maps(w,9),(8,))
        self.assertEqual(p5.linked_maps(w,10),())
        self.assertTrue(w.editable("offline","idle"))
        w.choose(8)
        self.assertTrue(match_map(w.active,"alternate fuel"))
        for mode in ("demo","offline","hardware"):
            self.assertFalse(w.editable(mode,"idle"))
        self.assertIsNone(trace_axes(w))
        self.assertFalse(w.changes())
        with self.assertRaises(ValueError):w.edit("plus",1,"offline","idle")
        ui=draw(w)
        self.assertIn("ORI snapshot",ui.map_sub.config.call_args.kwargs["text"])
        self.assertIn("Read only",ui.map_sub.config.call_args.kwargs["text"])
        w.choose(0)
        w.edit("plus",.1,"offline","idle")
        self.assertEqual(bin_export.prepare(w).changed_bytes,1)
        w.choose(8)
        w.active.cells[0]+=1
        with self.assertRaisesRegex(ValueError,"read-only"):bin_export.prepare(w)

    def test_unchanged_identity_and_fail_closed(self):
        w,p=fixture()
        w.raw=bytes([w.raw[0]^1])+w.raw[1:]
        with patch.object(p5,"catalog",return_value={w.name:p}):
            self.assertFalse(p5.attach(w))
        self.assertEqual(len(w.maps),8)
        w,p=fixture()
        p["raw_views"][0]["editable"]=True
        with patch.object(p5,"catalog",return_value={w.name:p}),patch.object(p5,"descriptor",side_effect=lambda raw,d:(p5.data_record(raw,d,"data_sha256"),[])):
            self.assertFalse(p5.attach(w))
        self.assertEqual(len(w.maps),8)
        self.assertIn("Writable",w.phase5_status)

    def test_descriptor_checks(self):
        b=bytearray(48)
        header=bytes.fromhex("0266036603000000")
        b[:8]=header;struct.pack_into(">III",b,8,20,24,32)
        struct.pack_into(">2H",b,20,10,20);struct.pack_into(">3H",b,24,2,4,6)
        b[32:38]=bytes([1,2,3,4,5,6])
        d=dict(id="D",descriptor_address="0",rom_address="20",cols=2,rows=3,element_bits=8,
               descriptor_header_hex=header.hex(),data_bytes=6,data_sha256=p5.digest(b[32:38]),
               axes=[dict(address="14",count=2,element_bits=16,sha256=p5.digest(b[20:24])),
                     dict(address="18",count=3,element_bits=16,sha256=p5.digest(b[24:30]))],
               editable=False,axis_write=False,live_write=False)
        self.assertEqual(p5.descriptor(b,d),([1,2,3,4,5,6],[[10,20],[2,4,6]]))
        for pos in (0,11,20,24,32):
            q=bytearray(b);q[pos]^=1
            with self.assertRaises(ValueError):p5.descriptor(q,d)

    def test_review_navigation_and_close(self):
        w,p=self.attach_fixture()
        ui=Mock(ws=w,view="2D",prefs={"active_page":"Ignition"})
        Desktop.choose_map_index(ui,8)
        ui.switch_workspace.assert_called_once_with("Tuning",persist=False)
        self.assertEqual(w.index,8)
        ui.draw_map.assert_called_once()
        w.close_bin()
        self.assertIsNone(w.phase5_profile)
        self.assertFalse(w.phase5_targets)

    def test_review_axis_and_kp_whitelist(self):
        w,p=self.attach_fixture()
        w.protected=True
        m=w.maps[-1]
        axis=kp_import.Axis("",1,0,0,0,1,1)
        e=kp_import.Definition("Untrusted",m.cols,m.rows,1,1,m.offset,1,0,"",False,False,0,axis,axis)
        self.assertIsNone(kp_import.matching_map(w,e))
        with self.assertRaises(ValueError):kp_import.preview(w,e)
