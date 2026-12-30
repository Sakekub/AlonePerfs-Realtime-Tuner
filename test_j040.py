"""Synthetic RNA-J040 channel tests. No customer ROM or recording needed."""
import time
import unittest
from unittest.mock import patch
import appearance
from can_parameters import HONDA
from honda_channels import j040_matches, j040_queries
from honda_scan import identify
from logger_session import Session
from ori_library import resolve
from tuning_channels import display_sample


class J040Test(unittest.TestCase):
    def setUp(self):
        self.scan=identify("can29",(),application="37805-RNA-J040")

    def test_identity(self):
        self.assertTrue(j040_matches(self.scan))
        self.assertTrue(j040_matches(identify("can29",("37805RNAJ040",))))
        self.assertEqual(resolve(("37805RNAJ040",)),"37805-RNA-J040")
        cases=[identify("can29",("37805-RNA-Y330",),application="37805-RNA-J040"),
               identify("can29_11",(),application="37805-RNA-J040"),
               identify("can29",("37805RNA-J040",)),identify("can29",())]
        for key,value in [('tx','18DA11F1'),('software_id','37805-RNA-Y330'),('rx','18DAF111'),('manual_conflict',True)]:
            cases.append({**self.scan,key:value})
        for scan in cases:
            self.assertEqual(j040_queries([],scan),[])

    def test_fields(self):
        qs=j040_queries([],self.scan)
        self.assertEqual([q.code for q in qs],[0x2610,0x2611,0x2612])
        full=j040_queries(HONDA['da10'],self.scan)
        self.assertEqual([q.id for q in full],[q.id for q in HONDA['da10']])
        self.assertEqual(sum(f.key=="injector_pw" for q in full for f in q.fields),1)
        q=qs[0]
        b=bytearray(54)
        b[14],b[33]=128,64
        b[24:26]=(750).to_bytes(2,'big')
        v=q.decode(b)
        self.assertEqual([v[k] for k in ('injector_pw','map_voltage','maf_voltage')],[3,2.5,1.25])
        self.assertEqual(display_sample(dict(v,rpm=2000))['injector_duty_est'],5)
        self.assertNotIn('injector_duty_est',display_sample(dict(v,rpm=0)))
        b[24]=129
        self.assertNotIn('injector_pw',q.decode(b))
        self.assertFalse(q.decode(b[:25]))
        self.assertNotIn('maf_voltage',q.decode(bytes([255])*54))
        self.assertNotIn('injector_pw',HONDA['da10'][0].decode(bytes(54)))

    def test_auto_and_opt_out(self):
        self.assertTrue(appearance.normalize({})['j040_auto'])
        self.assertFalse(appearance.normalize({'j040_auto':False})['j040_auto'])
        class Port:
            path='Test'
            def __init__(self,t):pass
            def close(self):pass
            def read_pid(self,p,n):return bytes(n)
            def read_calids(self,stop):return ()
            def read_software_id(self,stop):return '37805-RNA-J040',''
            def configure_honda(self,profiles):self.profiles=profiles
            def read_honda(self,module,did):return bytes(54)
        with patch("logger_session.J2534",Port):
            for enabled in (True,False):
                s=Session()
                s.start("can29",j040_auto=enabled)
                try:
                    end=time.monotonic()+3
                    while time.monotonic()<end:
                        snap=s.snapshot()
                        if "rpm" in snap["data"] and (not enabled or "injector_pw" in snap["data"]):break
                        time.sleep(.01)
                    self.assertEqual(snap['phase'],'live',snap['message'])
                    ids={'010C','222610_DA10','222611_DA10','222612_DA10'} if enabled else {'010C'}
                    self.assertEqual(set(snap['inventory']),ids)
                    self.assertEqual('injector_pw' in snap['data'],enabled)
                finally:
                    s.disconnect()
                    s.worker.join(2)
