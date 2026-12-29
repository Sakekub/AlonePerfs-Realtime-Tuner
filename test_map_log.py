import unittest
from types import SimpleNamespace
from log_model import LogData
from map_log import (channel_key,checked_axes,live_window,sample_at,trace_axes,trace_cell)
from record_store import rows

class MapLogTests(unittest.TestCase):
    def test_nearest_on_nonuniform_axes(self):
        axes=([500,1250,4000,5000,7000],[13.3,45,80,93.1,103.7])
        self.assertEqual(trace_cell(axes,4913,91.553),(3,3))
        self.assertEqual(trace_cell(axes,7000,103.7),(4,4))
        self.assertEqual(trace_cell(axes,500,13.3),(0,0))
        for rpm,pressure in ((0,45),(650,110),(None,30),(4800,None),(float("nan"),20)):
            self.assertIsNone(trace_cell(axes,rpm,pressure))
        self.assertIsNone(trace_cell(None,4100,76))
    def test_no_index_fallback_on_binary(self):
        table=SimpleNamespace(id="ignL",cols=3,rows=3,x=[1,2,3],y=[1,2,3])
        workspace=SimpleNamespace(sha="not a demo",active=table)
        self.assertIsNone(trace_axes(workspace))
        from test_axis_binding import AxisTests
        raw,definition=AxisTests().fixture()
        table.log_axes=checked_axes(raw,table,definition)
        self.assertEqual(trace_cell(trace_axes(workspace),1010,39),(1,1))
        with self.assertRaises(ValueError):checked_axes(raw,table,dict(definition,map_id="ignH"))
        table.cols=20
        with self.assertRaises(ValueError):checked_axes(raw,table,definition)
    def test_missing_and_reference(self):
        self.assertIsNone(channel_key(["lambda_target","afr"],"lambda"))
        self.assertIsNone(channel_key(["lambda"],"afr"))
        self.assertEqual(channel_key(["o2_eq_v_1"],"lambda"),"o2_eq_v_1")
        self.assertIsNone(channel_key(["o2_eq_v_1","o2_eq_i_1"],"lambda"))
        self.assertEqual(channel_key(["o2_eq_v_1","lambda"],"lambda"),"lambda")
    def test_live_and_recorded_have_aligned_samples(self):
        samples=[{"_t":1,"rpm":900},{"_t":21,"map":65,"lambda":1.15},
                 {"_t":21.1,"rpm":6100,"afr":12.4}]
        d=live_window(samples,22,10)
        self.assertIsNone(sample_at(d,1))
        self.assertEqual(d.columns,{"rpm":[None,6100],"map":[65,None],"lambda":[1.15,None],"afr":[None,12.4]})
        self.assertEqual(sample_at(d,9.09),1)
        self.assertIsNone(trace_cell(([500,7000],[20,100]),d.columns["rpm"][1],d.columns["map"][1]))
        self.assertTrue({"lambda","afr"}<=set(next(rows(samples))))
    def test_gaps(self):
        d=LogData()
        self.assertIsNone(sample_at(d,0))
        for t in (1,1.1,12):d.append({"rpm":5000},t)
        self.assertEqual(sample_at(d,.08),1)
        self.assertIsNone(sample_at(d,6))
        self.assertEqual(sample_at(d,11),2)

if __name__=="__main__":unittest.main()
