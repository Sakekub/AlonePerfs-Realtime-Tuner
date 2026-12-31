"""Unique explorer rows and intact original maps for native/MapPack aliases."""
from dataclasses import replace
import unittest
from unittest.mock import Mock,patch
from desktop import Desktop
from ori_library import indexed_import
from test_ascii_sw import example
from test_phase5 import fixture
import rna_phase5 as phase5
import map_navigation as nav
from studio_ui import map_group
import kp_import,kp_editor

def attach_phase5():
    w,p=fixture()
    for d in p["descriptors"]:
        d["folder"]="Ignition Main" if d["element_bits"]==16 else "Fuel"
    with patch.object(phase5,"catalog",return_value={w.name:p}),patch.object(phase5,"descriptor",side_effect=lambda raw,d:(phase5.data_record(raw,d,"data_sha256"),[])):
        assert phase5.attach(w)
    return w

def pack_for(w):
    a=kp_import.Axis("",1,0,0,0,1,1)
    def definition(i,label,group):
        m=w.maps[i];width=2 if m.bits.startswith("16") else 1
        return kp_import.Definition(label,m.cols,m.rows,width,width,m.offset,.1 if width==2 else 1,0,m.unit,False,False,1 if width==2 else 0,a,a,group)
    maps=(definition(0,"Ignition Low alternate",2),definition(0,"Ignition Low",1),
          definition(1,"Ignition High",1),definition(2,"Lambda 1",3),
          definition(2,"Lambda other alias",2),
          # Same size but different address; must not disappear.
          replace(definition(0,"Ignition correction",1),address=0),
          # Same address but different dimensions; also distinct.
          replace(definition(0,"Ignition subset",1),cols=1),
          # Same address & shape but different byte order; never dedup.
          replace(definition(0,"Ignition other endian",1),order=3))
    return kp_import.Pack(859,w.name,maps,((1,"Ignition Main"),(2,"Alternate"),(3,"Fuel")))

def import_pack(w):
    p=pack_for(w)
    kp_editor.attach(w,p)
    w.kp_session=(w.sha,"test.kp",p)
    return p

def groups(p,n,q=""):
    return {i for g in n.groups(p,q) for i in g.indices}

class UniqueNavigationTests(unittest.TestCase):
    def test_auto_phase5_single_native_rows(self):
        w=attach_phase5()
        self.assertEqual(len(w.maps),9)
        self.assertEqual(map_group(w.maps[0]),"Ignition Main")
        self.assertEqual(map_group(w.maps[2]),"Fuel")
        self.assertTrue(w._can_edit_map(w.maps[0],"offline","idle"))
        ui=Mock(ws=w)
        ui.finder.query.get.return_value=""
        ui.nav.exists.return_value=False
        ui.nav.get_children.return_value=()
        Desktop.filter_maps(ui)
        inserted={c.kwargs["iid"]:c for c in ui.nav.insert.call_args_list}
        self.assertEqual(len([k for k in inserted if k.startswith("m")]),9)
        self.assertEqual(inserted["m0"].args[0],inserted["m1"].args[0])
        self.assertEqual(inserted["m2"].args[0],inserted["m8"].args[0])
        self.assertNotIn("RO",inserted["m0"].kwargs["values"][0])
        self.assertIn("RO",inserted["m8"].kwargs["values"][0])
        self.assertEqual(Desktop.family_indices(ui,"Ignition"),[0,1])

    def test_hide_legacy_read_only_folder_without_removing_data(self):
        w=attach_phase5()
        hidden=w.maps[8]
        hidden.phase5_folder="Civic FD RNA-Y340"
        before=list(w.maps)
        def tree(query=""):
            ui=Mock(ws=w)
            ui.finder.query.get.return_value=query
            ui.nav.exists.return_value=False
            ui.nav.get_children.return_value=()
            Desktop.filter_maps(ui)
            return {c.kwargs["iid"]:c for c in ui.nav.insert.call_args_list}
        listing=tree()
        self.assertNotIn("m8",listing)
        self.assertNotIn("Civic FD RNA-Y340",[c.kwargs["text"] for c in listing.values()])
        self.assertEqual(listing["phase5_group"].kwargs["text"],"RNA MapPack · 8")
        self.assertEqual({k for k in listing if k.startswith("m")},{f"m{i}" for i in range(8)})
        self.assertNotIn("m8",tree("Raw fixture"))
        self.assertNotIn("m8",tree("Civic FD RNA-Y340"))
        self.assertEqual(w.maps,before)
        self.assertEqual(phase5.linked_maps(w,9),(8,))
        self.assertFalse(w._can_edit_map(hidden,"offline","idle"))
        # A native map is never hidden, even if its source label is the same.
        w.maps[0].phase5_folder="Civic FD RNA-Y340"
        self.assertIn("m0",tree())
        self.assertTrue(w._can_edit_map(w.maps[0],"offline","idle"))

    def test_manual_exact_aliases_only(self):
        w=indexed_import(bytes(example("Y330")))
        p=import_pack(w);n=nav.Navigation(w)
        self.assertEqual(groups(p,n),{1,2,3,5,6,7})
        self.assertEqual(groups(p,n,"alternate"),{1,3})
        self.assertEqual(groups(p,n,"Lambda target 1"),{3})
        self.assertEqual(n.node(0),"kp1")
        self.assertEqual(n.node(w.kp_binding.targets[0]),"kp1")
        self.assertEqual(n.node(2),"kp3")
        self.assertEqual(len(w.kp_binding.targets),8)
        ui=Mock(ws=w);ui.nav.selection.return_value=("kp1",)
        w.choose(0)
        Desktop.select_map(ui)
        ui.open_kp_table.assert_not_called()
        self.assertIn(0,Desktop.family_indices(ui,"Ignition"))
        self.assertNotIn(w.kp_binding.targets[1],Desktop.family_indices(ui,"Ignition"))
        self.assertIn(w.kp_binding.targets[5],Desktop.family_indices(ui,"Ignition"))

    def test_phase5_plus_manual_and_protected(self):
        for protected in (False,True):
            with self.subTest(protected=protected):
                w=attach_phase5();w.protected=protected
                p=import_pack(w);n=nav.Navigation(w)
                self.assertEqual(groups(p,n),{5,6,7})
                self.assertEqual(n.node(w.kp_binding.targets[0]),"m0")
                self.assertEqual(n.node(w.kp_binding.targets[3]),"m2")
                self.assertTrue(n.native_search(0,p,"alternate"))
                self.assertEqual(n.node(8),"m8")
                self.assertEqual(phase5.linked_maps(w,1),(0,))

if __name__=="__main__":unittest.main()
