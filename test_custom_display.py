import unittest, tempfile
from pathlib import Path
import appearance,display_config as dc
from realtime_plot import RetainedPlot,group_layout
from test_realtime_plot import FakeCanvas
from ui_geometry import custom_runtime_layout
from workspace_layout import overlap
class CustomDisplayTests(unittest.TestCase):
    def test_group_and_tab_validation(self):
        g=dc.groups([{"name":"Load","channels":["map","tps","map","bad",None]},{"name":"RPM","channels":["rpm","map"]}])
        self.assertEqual(g[0]["channels"],["map","tps"]);self.assertEqual(g[1]["channels"],["rpm","map"])
        t=dc.tabs([{"name":"Custom","widgets":[{"key":"loop","kind":"Gauge","size":"huge"},{"key":"rpm","kind":"Gauge","size":"Large"},{"key":"rpm","kind":"Digital","size":"Small"}]}])
        self.assertEqual(t[0]["widgets"],[dc.widget("loop","Status"),dc.widget("rpm","Gauge","Large")])
        self.assertTrue(dc.native_group(["stft","ltft"]))
        self.assertFalse(dc.native_group(["rpm","map"]));self.assertFalse(dc.native_group(["ect","iat"]))
        self.assertIsNone(dc.fraction("rpm","—"));self.assertIsNone(dc.fraction("rpm","nan"))
        self.assertEqual(dc.fraction("ign","0"),.5)
    def test_config_roundtrip(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"config.json"
            cfg=appearance.normalize({"graph_mode":"Groups","graph_groups":[{"name":"My graph","channels":["rpm","map"]}],"runtime_style":"Custom","runtime_tabs":[{"name":"My tab","widgets":[dc.widget("rpm","Gauge","Large")]}],"runtime_tab":9})
            appearance.save(cfg,p);fresh=appearance.load(p)
            for k in ("graph_mode","graph_groups","runtime_style","runtime_tabs","runtime_tab"):self.assertEqual(cfg[k],fresh[k])
            self.assertEqual(fresh["runtime_tab"],0)
    def test_custom_geometry(self):
        for w,h,scale in ((1100,130,1),(275,400,1),(700,100,1.25),(1140,125,1.5)):
            rects=custom_runtime_layout(w,h,dc.DEFAULT_TABS[0]["widgets"],scale)
            self.assertEqual(list(rects),[x["key"] for x in dc.DEFAULT_TABS[0]["widgets"]])
            self.assertTrue(all(x>=0 and y>=0 and x+cw<=w and ch>=70 for x,y,cw,ch in rects.values()))
            self.assertFalse(any(overlap(a,b) for i,a in enumerate(rects.values()) for b in list(rects.values())[i+1:]))
    def test_groups_retained_duplicate_channels(self):
        groups=dc.groups([{"name":"Load","channels":["rpm","map"]},{"name":"RPM","channels":["rpm"]}])
        c=FakeCanvas();r=RetainedPlot(c,"#444","#aaa",None);r.prepare_groups(500,700,groups)
        a,b=r.group_rects;self.assertLess(a[3],b[1])
        rows=[{"_t":1,"rpm":4000,"map":127.5},{"_t":2,"rpm":4000,"map":127.5}]
        paths,colors=r.project_groups(rows,2,2);self.assertEqual(set(paths),{"g0:rpm","g0:map","g1:rpm"})
        self.assertAlmostEqual(paths["g0:rpm"][0][1],(a[1]+a[3])/2)
        self.assertAlmostEqual(paths["g1:rpm"][0][1],(b[1]+b[3])/2)
        r.render(paths,colors,"Live");ids={k:tuple(v) for k,v in r.pool.items()}
        r.prepare_groups(500,700,groups);r.render(paths,colors,"Live")
        self.assertEqual(r.axis_rebuilds,1);self.assertEqual(ids,{k:tuple(v) for k,v in r.pool.items()})
        paths,colors=r.project_groups(rows,2,2,(0,a[3]-25));self.assertNotIn("g1:rpm",paths)
        r.render(paths,colors,"Live");self.assertEqual(r.visible["g1:rpm"],0)
        virtual,rects=group_layout(300,200,groups*5);self.assertGreater(virtual,200)
        self.assertTrue(all(a[2]<b[0] for a,b in zip(rects,rects[1:])))
if __name__=="__main__":unittest.main()
