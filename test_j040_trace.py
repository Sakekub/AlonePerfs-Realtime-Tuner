"""Deterministic app-level tests using only synthetic telemetry."""
import unittest
from desktop_model import Workspace
from honda_scan import identify
from j040_trace import Tracker, ID, AXES, open_live, ready
from map_log import trace_axes, trace_cell
from tuning_channels import display_sample


class Cursor(unittest.TestCase):
    def setUp(self):
        self.ws=Workspace()
        self.ws.demo("RNA-Y330 SD PW")
        self.assertTrue(open_live(self.ws))
        self.t=Tracker()
        self.t.reset(identify("can29",(),application=ID))

    def push(self,t,rpm,pressure,fields=(),age=0,**kw):
        d=dict(rpm=rpm,map=pressure,**kw)
        self.t.ingest(self.ws,dict(_t=t,received_at=dict(rpm=t,map=t-age),data=d,sample_fields=fields),display_sample(d))

    def test_all_pages(self):
        self.assertTrue(ready(self.ws))
        self.assertEqual([m.id for m in self.ws.maps],['fuelLive','ignLive','lambdaLive'])
        self.push(1,1000,40,['ign','injector_pw','o2_eq_i_1'],ign=8,injector_pw=2.5,o2_eq_i_1=.96)
        self.push(1.1,3000,80,['ign'],ign=22,injector_pw=2.5,o2_eq_i_1=.96)
        for n,v in enumerate([2.5,8,.96]):
            self.ws.choose(n)
            self.assertEqual(trace_axes(self.ws),AXES)
            self.assertEqual(self.t.position(1.12,0,True)[0],(6,11))
            self.assertEqual(self.t.position(1.12,100,True)[0],(3,3))
            self.assertEqual(self.ws.active.cells[63],v)
            self.assertEqual(self.ws.active.cells[131],22 if n==1 else None)
            self.assertFalse(self.ws.editable("hardware","live"))
        self.assertFalse(self.ws.unsaved())
        self.assertFalse(self.ws.changes())
        self.assertTrue(open_live(self.ws))
        self.assertTrue(all(v is None for m in self.ws.maps for v in m.cells))

    def test_invalid_and_stale(self):
        self.push(1,1000,40)
        self.assertIsNone(self.t.position(1,0,False)[0])
        self.assertIsNone(self.t.position(1.7,0,True)[0])
        for rpm,p,age in [(0,100,0),(7100,85,0),(2000,116,0),(2000,65,.7),(1000,None,0)]:
            self.push(2,rpm,p,age=age)
            self.assertIsNone(self.t.position(2,0,True)[0])
        self.t.reset(identify("can29",(),application="37805-RNA-Y330"))
        self.push(3,1000,40)
        self.assertIsNone(self.t.position(3,0,True)[0])

    def test_no_clobber(self):
        ws=Workspace()
        ws.edit("plus",1)
        self.assertFalse(open_live(ws))
        self.assertTrue(ws.unsaved())
        ws.close_bin()
        ws.raw=b"other firmware"
        self.assertFalse(open_live(ws))

    def test_2610_uses_same_frame(self):
        raw=bytearray(54)
        raw[6:8]=(4000).to_bytes(2,"big")
        raw[15]=40
        values=dict(rpm=3000,map=80,injector_pw=1.8)
        event=dict(_t=1,data=values,received_at=dict(rpm=1,map=1),sample_request="222610_DA10",
                   sample_fields=("injector_pw",),response_raw=raw.hex())
        self.t.ingest(self.ws,event,values)
        self.assertEqual(self.ws.active.cells[63],1.8)
        self.assertIsNone(self.ws.active.cells[131])
