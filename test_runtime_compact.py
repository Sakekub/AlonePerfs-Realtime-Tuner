import unittest
import appearance,workspace_layout as layout
from ui_geometry import runtime_layout
class RuntimeCompactTests(unittest.TestCase):
    def test_layout(self):
        keys=appearance.DEFAULT["telemetry_signals"]
        for w,h,scale in ((1900,115,1),(1300,100,1),(270,600,1),(1150,90,1.25),(1750,120,1.5)):
            for style in ("Parameter List","Hybrid"):
                rects=runtime_layout(w,h,keys,style,scale)
                self.assertEqual(set(rects),set(keys))
                self.assertTrue(all(x>=0 and y>=0 and cw>0 and ch>0 and x+cw<=w for x,y,cw,ch in rects.values()))
                self.assertFalse(any(layout.overlap(a,b) for i,a in enumerate(rects.values()) for b in list(rects.values())[i+1:]))
    def test_fixed_cell_geometry(self):
        from ui_geometry import compact_table_geometry,stacked_table_height
        self.assertEqual(compact_table_geometry(1,100,34,32,40,15,13),(52,22,48,22))
        a=compact_table_geometry(1,75,25,32,40,13,13)
        b=compact_table_geometry(1,150,50,32,40,18,13)
        self.assertLess(a[2],b[2]);self.assertLess(a[3],b[3])
        self.assertEqual(stacked_table_height(242,700),242)
        self.assertLess(stacked_table_height(442,400),442)
        self.assertEqual(appearance.normalize({"cell_zoom":125})["cell_zoom"],125)
    def test_track_black_default_and_other_themes_preserved(self):
        self.assertEqual(appearance.normalize({})["theme"],"Track Black")
        self.assertEqual(appearance.PALETTES["Track Black"][0],"#000000")
        for theme in ("Track Hybrid","Light","Dark","Soft Gray"):
            self.assertEqual(appearance.normalize({"theme":theme})["theme"],theme)
    def test_no_rpm_does_not_add_channel(self):
        rects=runtime_layout(1000,100,["map","tps"],"Hybrid")
        self.assertEqual(set(rects),{"map","tps"})
    def test_old_runtime_styles_migrate(self):
        for old,new in (("Digital","Parameter List"),("Bar","Hybrid"),("Compact","Parameter List")):
            self.assertEqual(appearance.normalize({"runtime_style":old})["runtime_style"],new)
        self.assertNotIn(appearance.DEFAULT["runtime_style"],("Digital","Bar","Compact"))
    def test_old_fuel_preset_migrates_not_custom(self):
        old=layout.PREVIOUS_TUNE_PRESET
        data={**appearance.DEFAULT,"active_page":"Fuel","workspace":old}
        self.assertEqual(appearance.normalize(data)["workspace"],layout.PRESETS["Fuel"])
        self.assertEqual(appearance.normalize({**data,"active_page":"Custom"})["workspace"],old)
        self.assertEqual(layout.PRESETS["Fuel"]["map"],[3,0,14,10])
        self.assertEqual(appearance.normalize({**data,"workspace":layout.V059_TUNE_PRESET})["workspace"],layout.PRESETS["Fuel"])
if __name__=="__main__":unittest.main()
