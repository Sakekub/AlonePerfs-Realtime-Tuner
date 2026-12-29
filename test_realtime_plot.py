import math, unittest
from collections import deque
from realtime_plot import RetainedPlot, window_samples, series_paths, next_deadline
import appearance

S=(("rpm","RPM",8000,"#f00"),)
R=(33,9,1033,109)

class FakeCanvas:
    def __init__(self):self.items={};self.num=0;self.deleted=[];self.coord_calls=0
    def create_line(self,*coords,**kw):return self._create(coords,kw)
    def create_text(self,*coords,**kw):return self._create(coords,kw)
    def _create(self,coords,kw):
        self.num+=1;self.items[self.num]=[coords,dict(kw)];return self.num
    def delete(self,tag):
        self.deleted.append(tag)
        for item in list(self.items):
            if tag==item or tag in self.items[item][1].get("tags",()):del self.items[item]
    def tag_lower(self,tag):pass
    def coords(self,item,*coords):self.items[item][0]=coords;self.coord_calls+=1
    def itemconfigure(self,item,**kw):self.items[item][1].update(kw)

class PlotTests(unittest.TestCase):
    def test_fixed_time_axis_and_left_clip(self):
        rows=[{"_t":-1,"rpm":0},{"_t":1,"rpm":8000},{"_t":5,"rpm":4000},{"_t":9,"rpm":4000}]
        # Continuous samples only; a >3.5-second hole separates segments.
        paths=series_paths(rows,S,10,10,R)["rpm"]
        self.assertEqual(paths[0],(33,59,133,9))
        rows=[{"_t":1,"rpm":4000},{"_t":2,"rpm":4000}]
        x0=series_paths(rows,S,10,10,R)["rpm"][0]
        x1=series_paths(rows,S,10.1,10,R)["rpm"][0]
        self.assertAlmostEqual(x0[0]-x1[0],10);self.assertAlmostEqual(x0[2]-x1[2],10)
        self.assertEqual(x0[1],x1[1])
    def test_missing_not_connected(self):
        rows=[{"_t":1,"rpm":3000},{"_t":2,"rpm":4000},{"_t":3,"rpm":None},{"_t":4,"rpm":5000},{"_t":5,"rpm":6000}]
        self.assertEqual(len(series_paths(rows,S,10,10,R)["rpm"]),2)
        self.assertEqual(rows[2]["rpm"],None)
    def test_dense_peak_survives(self):
        rows=[{"_t":i/1000,"rpm":8000 if i==503 else 0} for i in range(1000)]
        runs=series_paths(rows,S,1,1,(0,0,100,100))["rpm"]
        self.assertTrue(any(x==0 for x in runs[0][1::2]))
        self.assertLess(len(runs[0]),len(rows)*2)
        self.assertEqual(rows[503]["rpm"],8000)
    def test_recent_and_pause(self):
        data=[{"_t":i,"rpm":i} for i in range(100)]
        self.assertEqual([r["_t"] for r in window_samples(deque(data),99,5)],[93,94,95,96,97,98,99])
        self.assertEqual([r["_t"] for r in window_samples(data,49,5,50)],[43,44,45,46,47,48,49])
        self.assertEqual(window_samples(data,49,5,0),[])
    def test_cadence_no_drift(self):
        deadline=0.;count=0
        for i in range(1000):
            now=100+i*.015625
            if now>=deadline:
                deadline=next_deadline(deadline,now,1/60);count+=1
        self.assertGreater(count,900)
        self.assertLessEqual(count,1000)
        self.assertGreater(next_deadline(100,120,.016),120-.000001)
    def test_canvas_retained(self):
        c=FakeCanvas();renderer=RetainedPlot(c,"#ccc","#999",None)
        self.assertTrue(renderer.prepare(1050,150))
        for i in range(120):
            self.assertTrue(renderer.prepare(1050,150))
            renderer.render({"rpm":[(33,20,40+i,50)]},{"rpm":"#f00"},"Live · 10s")
        self.assertEqual(renderer.created_lines,1)
        self.assertEqual(renderer.axis_rebuilds,1)
        self.assertEqual(c.deleted,["plot_axes"])
        item=renderer.pool["rpm"][0]
        self.assertEqual(c.items[item][1]["width"],1)
        renderer.render({},{},"Review")
        self.assertEqual(c.items[item][1]["state"],"hidden")
        renderer.render({"rpm":[(33,20,40,50)]},{"rpm":"#f00"},"Live")
        self.assertEqual(c.items[item][1]["state"],"normal")
        self.assertEqual(renderer.pool["rpm"][0],item)
    def test_stacked_axes_retained(self):
        renderer=RetainedPlot(FakeCanvas(),"#ccc","#999",None)
        series=((*S[0],),("ign","Ignition",64,"#aaf"))
        self.assertTrue(renderer.prepare(400,500,series,True))
        self.assertTrue(renderer.stacked)
        a,b=renderer.lane_rects["rpm"],renderer.lane_rects["ign"]
        self.assertLess(a[3],b[1])
        rows=[{"_t":1,"rpm":4000,"ign":0},{"_t":2,"rpm":4000,"ign":0}]
        paths=renderer.project(rows,series,2,2)
        self.assertAlmostEqual(paths["rpm"][0][1],(a[1]+a[3])/2)
        self.assertAlmostEqual(paths["ign"][0][1],(b[1]+b[3])/2)
        renderer.render(paths,{"rpm":"#f00","ign":"#aaf"},"Live")
        renderer.prepare(400,500,series,True)
        self.assertEqual(renderer.axis_rebuilds,1)
        self.assertTrue(renderer.prepare(400,70,series,True))
        self.assertFalse(renderer.stacked)
    def test_settings(self):
        self.assertEqual(appearance.normalize({})["plot_fps"],60)
        self.assertEqual(appearance.normalize({"plot_fps":30,"plot_window_s":20})["plot_window_s"],20)
        self.assertEqual(appearance.normalize({"plot_fps":1000,"plot_window_s":-1})["plot_fps"],60)

if __name__=="__main__":unittest.main()
