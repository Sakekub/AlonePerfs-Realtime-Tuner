"""The live observer is a separate explorer group; no tune permission changes."""
from unittest import TestCase
from unittest.mock import Mock
from desktop import Desktop
from desktop_model import Workspace
from studio_ui import is_live_table,map_group,map_label,match_map
from j040_trace import maps as observed_maps
from test_unique_map_navigation import attach_phase5

def tree_rows(w,query=""):
    ui=Mock(ws=w)
    ui.finder.query.get.return_value=query
    ui.nav.exists.return_value=False
    ui.nav.get_children.return_value=()
    Desktop.filter_maps(ui)
    return {c.kwargs["iid"]:c for c in ui.nav.insert.call_args_list}

class LiveTableGroupTests(TestCase):
    def test_three_live_observations_and_phase5_remain_separate(self):
        w=attach_phase5()
        w.maps=observed_maps()+w.maps
        tree=tree_rows(w)
        parent=tree["m0"].args[0]
        self.assertEqual(tree[parent].kwargs["text"],"Live Table")
        self.assertEqual([tree[f"m{i}"].args[0] for i in range(3)],[parent]*3)
        self.assertEqual([tree[f"m{i}"].kwargs["text"] for i in range(3)],["Injector PW","Ignition Timing","Lambda Measured"])
        self.assertEqual([tree[f"m{i}"].kwargs["values"] for i in range(3)],[("Live",)]*3)
        for i in range(3,len(w.maps)):
            self.assertNotEqual(tree[f"m{i}"].args[0],parent)
        for m in w.maps[:3]:
            self.assertTrue(is_live_table(m))
            self.assertFalse(w._can_edit_map(m,"offline","idle"))
            self.assertTrue(match_map(m,"live table"))
        self.assertTrue(w._can_edit_map(w.maps[3],"offline","idle"))
        filtered=tree_rows(w,"live table")
        self.assertEqual({n for n in filtered if n.startswith("m")},{"m0","m1","m2"})
        filtered=tree_rows(w,"ignition timing")
        self.assertIn("m1",filtered)
        self.assertNotIn("m0",filtered)
        ui=Mock(ws=w,prefs={"active_page":"Tuning"})
        self.assertIn(1,Desktop.family_indices(ui,"Ignition"))
        self.assertIn(2,Desktop.family_indices(ui,"Lambda"))

    def test_offline_demo_not_live_and_labels(self):
        w=Workspace()
        self.assertFalse(any(is_live_table(m) for m in w.maps))
        self.assertEqual(map_group(w.maps[0]),"Fuel")
        self.assertEqual(map_group(w.maps[2]),"Ignition")
        self.assertTrue(match_map(w.maps[2],"ignition high"))
        self.assertFalse(match_map(w.maps[2],"live table"))
        self.assertEqual(map_label(w.maps[0]),"High cam")
