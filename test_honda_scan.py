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
        self.assertTrue(identify("can11",("37805-RNA-Y330",),"AT")["mismatch"])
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
        self.assertEqual(candidates("auto",["fd_da11"]),("can29_11",))
        self.assertEqual(candidates("auto",["da0e"]),("can29_0e",))
    def test_auto_fallback_stationary(self):
        ready=Event()
        opened=[];closed=[];requests=[]
        class Port:
            path="fake"
            def __init__(self,t):self.t=t;opened.append(t.tx)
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
                self.assertEqual(len(state["inventory"]),16)
                self.assertNotIn(0x60,requests)
            finally:s.disconnect();s.worker.join(2)
            self.assertEqual(opened,[0x18DA11F1,0x18DA10F1,0x7E0])
            self.assertEqual(closed,opened)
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
            self.assertEqual(port.close.call_count,4)
            port.read_calids.assert_not_called()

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
