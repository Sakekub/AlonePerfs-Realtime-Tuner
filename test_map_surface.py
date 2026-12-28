import unittest
from map_surface import project_surface,highlight_color
import workspace_layout as layout

class SurfaceTests(unittest.TestCase):
    def test_flat_and_rotation(self):
        cells=[0.0]*400
        a=project_surface(cells,20,20,660,320);b=project_surface(cells,20,20,660,320,90,50,1.2)
        self.assertEqual(len(a["faces"]),361)
        self.assertEqual(len(b["faces"]),361)
        self.assertNotEqual(a["faces"],b["faces"])
        self.assertTrue(all(v==0 for p,v in a["faces"]))
        self.assertTrue(all(0<=v<= (660 if i%2==0 else 320) for p,_ in a["faces"] for i,v in enumerate(p)))
    def test_holes_and_values(self):
        a=project_surface([0,1,2,3,None,5,6,7,8],3,3,500,300)
        self.assertFalse(a["faces"])
        a=project_surface([0,1,2,3],2,2,500,300)
        self.assertEqual(a["faces"][0][1],1.5)
    def test_highlight(self):
        self.assertEqual(highlight_color("#e9eef5","#F7FF36",1),("#f7ff36","#000000"))
        self.assertEqual(highlight_color("#e9eef5","#000033",1),("#000033","#ffffff"))
        self.assertNotEqual(highlight_color("#e9eef5","#F7FF36",.48)[0],"#f7ff36")
    def test_dock_swaps(self):
        base=layout.PRESETS["Tuning"]
        swapped=layout.drop(base,"map",base["map"],"graph")
        self.assertEqual(swapped["map"],base["graph"])
        self.assertEqual(swapped["graph"],base["map"])
        self.assertIsNone(layout.drop(base,"map",base["map"],"explorer"))
        self.assertEqual(layout.normalize(base),base)
    def test_dock_empty(self):
        base={"map":[0,0,12,8],"explorer":None,"telemetry":None,"graph":None}
        self.assertEqual(layout.drop(base,"map",[12,4,12,8])["map"],[12,4,12,8])
        self.assertIsNone(layout.drop(base,"map",[14,4,12,8]))

if __name__=="__main__":unittest.main()
