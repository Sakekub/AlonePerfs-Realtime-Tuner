import unittest
from desktop_model import Workspace, Y730_HASH
from surface_edit import PointGesture

class PointStepTests(unittest.TestCase):
    def test_steps(self):
        w=Workspace()
        for name in ("RNA-Y330 SD PW","RNA-Y330 blank","RB7-Z530 SD PW"):
            w.demo(name)
            for idx,increment in enumerate((.1,.1,.5,.5)):
                w.choose(idx)
                m=w.active
                self.assertEqual(m.page_step,increment)
                w.select(3,6,2,3)
                w.edit("set",7.123)
                orig=m.cells[:]
                w.edit("plus",m.page_step)
                self.assertEqual(m.cells,[round(x+increment,m.dp) if i in w.selected() else x for i,x in enumerate(orig)])
                w.edit("minus",m.page_step)
                self.assertEqual(m.cells,orig)
                for op,bound in (("plus",m.hi),("minus",m.lo)):
                    w.edit("set",bound)
                    w.edit(op,increment)
                    self.assertEqual({m.cells[i] for i in w.selected()},{bound})
            self.assertIsNone(w.maps[4].page_step)

    def test_raw_keeps_its_own_scale(self):
        w=Workspace()
        self.assertIsNone(w.maps[0].page_step)
        w._load_tables(bytes(1048576),"mock",Y730_HASH,"local draft")
        self.assertTrue(w.maps)
        self.assertEqual([m.page_step for m in w.maps[:2]],[.1,.1])
        self.assertTrue(all(m.page_step is None for m in w.maps[2:]))

    def test_drag(self):
        w=Workspace()
        w.demo("RNA-Y330 SD PW")
        g=PointGesture(None,None,w.active,(0,0),100,100,5.123,5.123,False,200,10)
        self.assertEqual(g.value_at(99),5.123)
        self.assertEqual(g.value_at(80),6.123)
        self.assertEqual(g.value_at(120),4.123)
        self.assertEqual(g.value_at(10000),0)
        self.assertEqual(g.value_at(-10000),65.535)
