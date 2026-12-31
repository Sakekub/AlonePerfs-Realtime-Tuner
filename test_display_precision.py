"""Presentation regression tests; no private firmware or calibration values."""
import unittest
from dataclasses import replace
import phase6_scaling as s
from desktop_model import Map
from display_precision import value_places,axis_places,compact
import kp_import as kp
from test_kp_import import sample
from test_rna_axes import draw,labels
from desktop_model import Workspace

class PrecisionPolicyTests(unittest.TestCase):
    def test_speed_limit_removes_conversion_residue(self):
        m=Map("review","Speed Limit by TPS%","16-bit BE","scaled",0,120,4,[0]*4,[0]*4,10,[1,2,3,4],[1])
        source=[12345,20000,30000,0] # synthetic values
        # A scale chosen to yield nearly whole quantities; retain exact
        # previous Phase 6 values for CSV, status and raw word inspection.
        f=.004
        rule={"z":dict(state="scaled",factor=f,inverse=False,signed=False,unit="scaled",dp=4),
              "axes":[]}
        s.apply_review(m,{"element_bits":16},source,[],rule)
        self.assertEqual(m.dp,4)
        self.assertEqual(m.cells,[49.38,80,120,0])
        self.assertEqual(m.display_dp,1)
        rule["z"]["factor"]=.0040001
        source=[10000,15000,20000,0]
        s.apply_review(m,{"element_bits":16},source,[],rule)
        self.assertEqual(m.display_dp,0)
        self.assertEqual(m.phase6_raw,source)
        self.assertEqual(m.cells,[40.001,60.0015,80.002,0])
        w=Workspace();w.maps=[m];w.index=0
        self.assertEqual(labels(draw(w),"cell_0"),["40"])

    def test_known_families_and_small_values(self):
        for name,unit,factor,inv,expected in [
            ("Ignition","°",.1,False,1),("TPS WOT On","scaled",.005,False,1),
            ("MAP WOT","kPa",.0133,False,2),("AFR","AFR",1,True,2),
            ("Lambda","λ",128,True,3),("Idle","rpm",1,False,0),
            ("Injector","µs",2,False,0),("LAF","V",.0001,False,2),
            ("Raw block","raw",1,False,0),("Other","scaled",.004881,False,3),
        ]:
            with self.subTest(name=name):
                self.assertEqual(value_places(name,unit,factor,inv,4,[10,20]),expected)
        self.assertEqual(value_places("TPS","%",.005,False,3,[.005,2]),3)
        self.assertEqual(value_places("Speed Limit by TPS%","scaled",.003,False,4,[20.2,35]),1)

    def test_axis_labels_keep_distinct_points(self):
        self.assertEqual(axis_places("rpm",[1000,2000]),0)
        self.assertEqual(axis_places("°C",[-30,-15,0,40]),1)
        self.assertEqual(axis_places("kPa",[13.3,23.94]),2)
        self.assertEqual(compact(23.94,2),"23.94")
        narrow=[.1234,.1235,.1236]
        dp=axis_places("V",narrow)
        self.assertEqual(len(set(compact(v,dp) for v in narrow)),len(narrow))
        self.assertEqual(axis_places("Raw X",[1,65535]),0)

    def test_imported_pack_same_named_policy(self):
        entry=replace(kp.parse(sample()).maps[0],name="Speed Limit by TPS%",factor=.003052,unit="")
        self.assertEqual(kp.display_places(entry,[25.003,30.004,0]),0)
        self.assertEqual(kp.display_places(entry,[25.4,30.0,0]),1)
        self.assertGreaterEqual(kp.scale_places(entry),6)
