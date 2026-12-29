"""Readouts always follow real samples, even in repeated lanes and during log append."""
import unittest
from display_config import SERIES_BY_KEY
from log_model import LogData,pixel_runs
from realtime_plot import RetainedPlot
from test_realtime_plot import FakeCanvas

class GraphReadoutTests(unittest.TestCase):
    def test_live_and_hover(self):
        for mode in ("Groups","Stacked","Overlay"):
            with self.subTest(mode=mode):
                c=FakeCanvas()
                plot=RetainedPlot(c,"grey","white",None)
                if mode=="Groups":
                    plot.prepare_groups(380,700,[dict(name="Engine",channels=["rpm"]),
                          dict(name="Power",channels=["rpm","map"])])
                    self.assertEqual(len(plot.readouts["rpm"]),2)
                else:
                    plot.prepare(380,700,[SERIES_BY_KEY[k] for k in ("rpm","map")],mode=="Stacked")
                self.assertEqual(set(plot.readouts),{"rpm","map"})
                left,_,right,_=plot.rect
                rows=[dict(_t=1,rpm=2000,map=None),dict(_t=2,rpm=3456,map=75.21)]
                n=c.num
                for x,expected in ((None,["3456 rpm","75.2 kPa"]),((left+right)/2,["2000 rpm","—"]),(left,["—","—"])):
                    plot.read_sample(rows,2,2,x)
                    for key,label in zip(("rpm","map"),expected):
                        for item in plot.readouts[key]:
                            self.assertEqual(c.items[item][1]["text"],label)
                plot.read_sample(rows,3,2)
                self.assertEqual(plot.values["rpm"],"—")
                self.assertEqual(n,c.num)

    def test_append_to_cached_trace(self):
        log=LogData()
        for i in range(1100):
            log.append({"rpm":i%95,"map":95-i%95},i*.01)
        for k in ("rpm","map"):log.plot_runs(k,0,25,(0,0,60,100),0,100)
        for t in (11.0,11.1,11.2,16.,17.):
            log.append({"rpm":95,"map":None if t==11.1 else 45},t)
            for k in ("rpm","map"):
                self.assertEqual(log.plot_runs(k,0,25,(0,0,60,100),0,100),
                    pixel_runs(log.times,log.columns[k],0,25,(0,0,60,100),low=0,high=100))
        self.assertEqual(len(log._spans["map"]),3)
        self.assertEqual(len(log._spans["rpm"]),2)
