"""Regression tests for the native workbench. No display or hardware needed."""
import unittest
import appearance, workspace_layout as layout
from settings_model import workspace_rectangles
from desktop_model import demo_maps,sd_demo_maps
from studio_ui import match_map
from map_surface import project_surface
from realtime_plot import RetainedPlot
from test_realtime_plot import FakeCanvas
from display_config import SERIES_BY_KEY
from log_model import CHANNELS

class StudioUiTest(unittest.TestCase):
    def test_lookup(self):
        maps=sd_demo_maps("RNA-Y330 SD PW")
        self.assertEqual([m.id for m in maps if match_map(m,"High  fuel")],["pwHigh"])
        self.assertEqual([m.id for m in maps if match_map(m,"Low   16-BIT ignition")],["ignL"])
        self.assertEqual([m.id for m in demo_maps() if match_map(m,"target 4")],["lambda4"])
        self.assertEqual(len([m for m in maps if match_map(m,"")]),10)
        self.assertFalse(any(match_map(m,"nonexistent") for m in maps))
    def test_maps_and_selection(self):
        points=project_surface([13,0,2,None],2,2,580,340)["points"]
        self.assertEqual(set(points),{(0,0),(0,1),(1,0)})
        self.assertNotEqual(points[0,0],points[1,0])
    def test_color_consistency(self):
        for key in ("rpm","map","tps","ign","stft","ltft","maf","ect","iat","load","speed"):
            self.assertEqual(SERIES_BY_KEY[key][3],CHANNELS[key].color)
    def test_plot_readout(self):
        plot=RetainedPlot(FakeCanvas(),"#abc","#def",None)
        plot.prepare(430,480,[SERIES_BY_KEY[k] for k in ("rpm","map")],True)
        rows=[{"_t":1,"rpm":1800,"map":None},{"_t":2,"rpm":float("nan"),"map":40}]
        n=plot.canvas.num
        x0,y0,x1,y1=plot.rect
        self.assertEqual(plot.read_sample(rows,2,2,(x0+x1)/2),"Cursor  −1.00 s")
        self.assertEqual(plot.values["rpm"],"1800 rpm")
        self.assertEqual(plot.values["map"],"—")
        self.assertIn("No sample",plot.read_sample(rows,2,2,x0))
        self.assertEqual(plot.values["rpm"],"—")
        self.assertFalse(plot.read_sample(rows,2,2))
        self.assertEqual(plot.values["rpm"],"—")
        self.assertEqual(plot.values["map"],"40.0 kPa")
        self.assertEqual(n,plot.canvas.num)
        self.assertFalse(plot.read_sample([],2,2))
        self.assertEqual(plot.values["map"],"—")
        self.assertFalse(plot.read_sample(rows,4,2))
        self.assertEqual(plot.values["map"],"—")
        plot.prepare(410,135,[SERIES_BY_KEY["rpm"]],False)
        self.assertFalse(plot.read_sample(rows,2,2))
    def test_compact_geometry(self):
        for w,h in ((1140,604),(1355,685),(1910,1000)):
            for mask in range(8):
                prefs=layout.page_preferences(appearance.DEFAULT,"Ignition")
                prefs.update(runtime_collapsed=bool(mask&1),datalog_collapsed=bool(mask&2),explorer_collapsed=bool(mask&4))
                rects=workspace_rectangles(prefs,w,h)
                shown=[r for r in rects.values() if r]
                self.assertTrue(all(x>=0 and y>=0 and u>0 and v>0 and x+u<=w and y+v<=h for x,y,u,v in shown))
                self.assertFalse(any(layout.overlap(a,b) for i,a in enumerate(shown) for b in shown[i+1:]))
                if rects["telemetry"]:self.assertGreaterEqual(rects["telemetry"][3],154)
