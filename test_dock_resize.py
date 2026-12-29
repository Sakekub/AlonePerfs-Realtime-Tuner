import copy
import unittest
import appearance
import settings_model
import workspace_layout
from dock_resize import divider,preference_key
from desktop_model import Workspace

class LayoutTests(unittest.TestCase):
    def test_extremes_do_not_overlap_or_change_preset(self):
        for page in workspace_layout.PRESETS:
            for w,h in ((1120,590),(1356,680),(1910,970)):
                for hidden in ("","runtime_collapsed","explorer_collapsed","datalog_collapsed"):
                    data=workspace_layout.page_preferences(appearance.normalize({}),page)
                    data[hidden]=True
                    base=settings_model.workspace_rectangles(data,w,h)
                    old=copy.deepcopy(base)
                    s=divider(base)
                    if not base["graph"] or not base["map"]:
                        self.assertIsNone(s)
                        continue
                    self.assertIsNotNone(s)
                    self.assertEqual(s.axis,0 if page in ("Fuel","Lambda","Ignition","Dyno") else 1)
                    for pos in (-1000,3000,s.pos+30):
                        out=s.resize(base,pos)
                        rects=[r for r in out.values() if r]
                        for k,(x,y,a,b) in enumerate(rects):
                            self.assertTrue(0<=x<x+a<=w and 0<=y<y+b<=h)
                            self.assertFalse(any(workspace_layout.overlap(rects[k],r) for r in rects[:k]))
                        self.assertEqual(s.restore(base,s.ratio(base,pos,(w,h)[s.axis]),(w,h)[s.axis]),out)
                        if page in ("Fuel","Lambda","Ignition") and out["telemetry"]:
                            self.assertEqual(out["telemetry"][2],out["map"][2])
                    self.assertEqual(base,old)
    def test_family_ratio_and_dock_preferences(self):
        data=workspace_layout.page_preferences(appearance.normalize({}),"Fuel")
        data["graph_splits"]={preference_key(data,0):.36}
        saved=appearance.normalize(data)
        for page in ("Ignition","Fuel","Lambda"):
            prefs=workspace_layout.page_preferences(saved,page)
            self.assertEqual(settings_model.workspace_rectangles(prefs,1800,900)["graph"][2],648)
            prefs["explorer_collapsed"]=True
            self.assertEqual(settings_model.workspace_rectangles(prefs,1800,900)["graph"][2],648)
        self.assertEqual(appearance.normalize({"graph_splits":{"width/Test":True,"height/Test":-1,"width/bad":float("nan")}})["graph_splits"],{})
    def test_clipboard_has_no_silent_shift(self):
        w=Workspace()
        before=w.active.cells[:]
        for bad in ("\t5\t6","5\t6\t","1\t2\r\n3\t","1\tnan","4\tinf"):
            with self.assertRaises(ValueError):w.paste_text(bad)
            self.assertEqual(before,w.active.cells)
        w.select(0,0,0,0)
        w.paste_text("10\t11\r\n12\t13\r\n")
        self.assertEqual(w.bounds(),(0,0,1,1))
        w.revert();self.assertEqual(w.active.cells,before)
