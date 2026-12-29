import os
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
import unittest
from unittest.mock import Mock, patch

from honda_scan import candidates,parse_calids,identify
from j2534 import J2534,TRANSPORTS
from logger_session import Session
from log_model import LogData
import record_store

class HondaScanTests(unittest.TestCase):
    def test_calids(self):
        ids=(b"37805-RNA-Y330",b"37805-RNA-Y730")
        data=b"\x02"+ids[0].ljust(16,b" ")+ids[1].ljust(16,b"\x00")
        self.assertEqual(parse_calids(data),tuple(x.decode() for x in ids))
        for bad in (None,b"",data[:-1],data+b" ",b"\x01"+b" "*16,b"\x01"+b"X"*15+b"\xff"):
            self.assertEqual(parse_calids(bad),())
        self.assertEqual(identify("can29",parse_calids(data))["hint"],"")
    def test_software_independent_of_vehicle(self):
        for cal,gear in [("37805-RNA-Y330","MT"),("37805RNAY730","AT"),("37805-5AA-A58","CVT"),
                          ("37805-RB7-Z530",""),("Y330",""),("37805-RNA-Y330A","")]:
            for route in ("can29","can29_11","can11"):
                result=identify(route,(cal,))
                self.assertEqual((result["hint"],result["selected"]),(gear,"Auto"))
        self.assertTrue(identify("can29_11",("37805-RNA-Y330",))["mismatch"])
        self.assertEqual(identify("can29",())["hint"],"")
    def test_only_calid_when_advertised(self):
        port=J2534.__new__(J2534)
        port.t=TRANSPORTS["can29"]
        for mask in (None,b"\x10",bytes(4),b"\x40\x00\x00\x00"):
            port._exchange=Mock(return_value=mask)
            self.assertEqual(port.read_calids(lambda:False),())
            self.assertEqual(port._exchange.call_count,1)
        port._exchange=Mock(side_effect=[b"\x10\0\0\0",b"\x01"+b"37805-RNA-Y330".ljust(16)])
        self.assertEqual(port.read_calids(lambda:False),("37805-RNA-Y330",))
        self.assertEqual([c.args[1] for c in port._exchange.call_args_list],[b"\x09\x00",b"\x09\x04"])
    def test_scope(self):
        p=J2534.__new__(J2534)
        p.set_advertised({0x77,0x42,0x0C,0x60})
        self.assertEqual(p.advertised,{0x42,0x0C})
        with self.assertRaises(ValueError):p.read_advertised(0x77)
        with self.assertRaises(ValueError):Session().start("auto",["at_da1d"],"CVT")
        with self.assertRaises(ValueError):Session().start("auto",["at_da1d"])
        with self.assertRaises(ValueError):Session().start("can29",["fd_da11"])
        self.assertEqual(candidates("auto",["fd_da11"]),("can29","can29_11","can29_0e","can11"))
        self.assertEqual(candidates("auto",["da0e"]),candidates("auto",[]))
    def test_auto_fallback_stationary(self):
        ready=Event()
        opened=[];closed=[];requests=[]
        class Port:
            path="fake"
            def __init__(self,t):self.t=t;opened.append(t.tx)
            def select_ecm(self,route):self.t=TRANSPORTS[route]
            def close(self):closed.append(self.t.tx)
            def read_pid(self,p,n):
                requests.append(p)
                if self.t.extended:return None
                if p==12:return bytes(2)
                return b"\xff"*4
            def read_calids(self,stop):return ("37805-RNA-Y330",)
            def read_advertised(self,p):
                requests.append(p)
                if p==12:ready.set()
                return bytes(4)
        with patch("logger_session.J2534",Port):
            s=Session()
            s.start("auto")
            try:
                self.assertTrue(ready.wait(2))
                state=s.snapshot()
                self.assertEqual(state["phase"],"live")
                self.assertEqual(state["scan"]["hint"],"MT")
                self.assertEqual(state["scan"]["route"],"can11")
                self.assertEqual(len(state["inventory"]),18)
                self.assertNotIn("0124",state["inventory"])
                self.assertIn("0149",state["inventory"])
                self.assertIn("010A",state["inventory"])
                self.assertNotIn(0x60,requests)
            finally:s.disconnect();s.worker.join(2)
            self.assertEqual(opened,[0x18DA10F1,0x7E0])
            self.assertEqual(closed,[0x18DA0EF1,0x7E0])
            self.assertFalse(state["scan"]["gear"])
    def test_cancel_and_no_reply(self):
        started=Event();finish=Event()
        port=Mock()
        def read(p,n):
            started.set();finish.wait(1)
        port.read_pid.side_effect=read
        with patch("logger_session.J2534",return_value=port) as op:
            s=Session();s.start("auto")
            self.assertTrue(started.wait(1));s.disconnect();finish.set();s.worker.join(2)
            self.assertEqual(s.snapshot()["phase"],"idle")
            self.assertEqual(op.call_count,1)
            port.close.assert_called_once()
            s.update(scan={"route":"old"})
            s.start("auto");s.worker.join(2)
            self.assertEqual(s.snapshot()["phase"],"error")
            self.assertEqual(s.snapshot()["scan"],{})
            self.assertEqual(port.close.call_count,3)
            port.read_calids.assert_not_called()

    def test_all_transmissions_and_swapped_tunes(self):
        from honda_scan import HONDA_PATHS,active_profiles
        examples={"can29":(0x18DA10F1,0x18DAF110,"MT","da10"),
                  "can29_11":(0x18DA11F1,0x18DAF111,"AT","fd_da11"),
                  "can29_0e":(0x18DA0EF1,0x18DAF10E,"CVT","da0e")}
        self.assertEqual(HONDA_PATHS,examples)
        for key,(tx,rx,gear,ref) in examples.items():
            self.assertEqual(active_profiles(key,[],True),[ref])
            self.assertEqual((TRANSPORTS[key].tx,TRANSPORTS[key].rx),(tx,rx))
            for cal in ((),("37805-RNA-Y330",),("37805-RNA-Y730",),("37805-RB7-Z530",)):
                scan=identify(key,cal)
                self.assertEqual(scan["gear"],gear)
                self.assertEqual(scan["mismatch"],bool(scan["hint"] and scan["hint"]!=gear))
        self.assertEqual(active_profiles("can29_0e",["at_da1d","fd_da11"],False),[])
        self.assertEqual(active_profiles("can11",["fuel_da60"],True),[])

    def test_route_match_conflict_and_partial(self):
        seen=[];ready=Event()
        class Fake:
            path="mock"
            def __init__(self,t):self.t=t;self.count=0
            def select_ecm(self,key):self.t=TRANSPORTS[key];self.count=0
            def close(self):pass
            def read_pid(self,pid,n):
                if pid==12:
                    self.count+=1;seen.append(self.t.tx)
                    if self.count<=responders.get(self.t.tx,0):return bytes(2)
                return None
            def read_calids(self,stop):return ("37805-RNA-Y330",)
            def read_advertised(self,p):
                ready.set()
                return bytes(2)
        with patch("logger_session.J2534",Fake):
            for responders in ({0x18DA10F1:2,0x18DA11F1:2},{0x18DA11F1:1,0x18DA0EF1:2}):
                s=Session();s.start("auto");s.worker.join(2)
                self.assertEqual(s.snapshot()["phase"],"error")
                self.assertIn("Multiple replies",s.snapshot()["message"])
                self.assertEqual(s.snapshot()["scan"],{})
                self.assertFalse(ready.is_set())
            for key in ("can29","can29_11","can29_0e"):
                seen.clear();ready.clear()
                responders={TRANSPORTS[key].tx:2}
                s=Session();s.start("auto")
                try:
                    self.assertTrue(ready.wait(1))
                    snap=s.snapshot()
                    self.assertEqual(snap["scan"]["route"],key)
                    self.assertEqual(set(seen),{0x18DA10F1,0x18DA11F1,0x18DA0EF1})
                finally:s.disconnect();s.worker.join(1)

    def test_j2534_current_physical_reply(self):
        from j2534 import make_msg,frame_data,EXTENDED
        p=J2534.__new__(J2534);p.t=TRANSPORTS["can29"];p.add_filter=Mock()
        p.select_ecm("can29_0e")
        p.add_filter.assert_called_once_with(TRANSPORTS["can29_0e"])
        for key in ("can29","can29_11","can29_0e"):
            msg=make_msg(TRANSPORTS[key].rx.to_bytes(4,"big")+bytes.fromhex("04410C0000000000"),EXTENDED)
            msg.RxStatus=EXTENDED
            self.assertEqual(frame_data(msg,p.t) is not None,key=="can29_0e")
        with self.assertRaises(ValueError):p.select_ecm("can11f")

class LocalLogTests(unittest.TestCase):
    def test_saved_log(self):
        with TemporaryDirectory() as d,patch.dict(os.environ,{"LOCALAPPDATA":d}):
            logs=[{"_t":t,"source":"ecu_obd","rpm":800+t,"battery_v":14.1} for t in (1,2)]
            a=record_store.save(logs);b=record_store.save(logs)
            self.assertNotEqual(a,b)
            self.assertTrue(a.is_relative_to(Path(d)))
            data=LogData.from_csv(a)
            self.assertEqual(data.columns["rpm"],[801,802])
            self.assertEqual(data.columns["battery_v"],[14.1,14.1])
            self.assertEqual(data.duration,1)
            with patch("record_store.os.fsync",side_effect=OSError):
                with self.assertRaises(OSError):record_store.save(logs)
            self.assertEqual(set(a.parent.iterdir()),{a,b})
