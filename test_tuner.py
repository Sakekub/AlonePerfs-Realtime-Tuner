import math
import struct
import threading
import time
import unittest
from unittest.mock import patch
from j2534 import *
from logger_session import Session

class ProtocolTests(unittest.TestCase):
    def test_request_mode01(self):
        for t in TRANSPORTS.values():
            b=request_bytes(t,0x0C)
            self.assertEqual(len(b),12)
            self.assertEqual(int.from_bytes(b[:4],"big"),t.tx)
            self.assertEqual(b[4:7],bytes([2,1,0x0C]))
        with self.assertRaises(ValueError): request_bytes(TRANSPORTS["can11"],0xFF)
    def test_reply(self):
        for t in TRANSPORTS.values():
            m=make_msg(struct.pack(">I",t.rx)+bytes([4,0x41,0x0C,0x0B,0xB8,0,0,0]),0)
            m.RxStatus=EXTENDED if t.extended else 0
            b=parse_reply(m,t,0x0C,2)
            self.assertEqual(b,bytes([0x0B,0xB8]))
            self.assertEqual(PID_DEFS[0x0C][2](b),750)
            self.assertIsNone(parse_reply(m,t,0x0B,1))
            m.RxStatus|=1
            self.assertIsNone(parse_reply(m,t,0x0C,2))
    def test_bad_frames(self):
        t=TRANSPORTS["can11"]
        for payload in (bytes([0x10,0x41,0x0C,0,0]),bytes([3,0x41,0x0C,0,0]),bytes([4,0x7F,0x0C,0,0]),bytes([4,0x41,0x0C])):
            m=make_msg(struct.pack(">I",t.rx)+payload,0)
            self.assertIsNone(parse_reply(m,t,0x0C,2))
    def test_decoders(self):
        self.assertEqual(PID_DEFS[0x0B][2](bytes([42])),42)
        self.assertEqual(PID_DEFS[0x06][2](bytes([128])),0)
        self.assertEqual(PID_DEFS[0x0E][2](bytes([135])),3.5)
        self.assertEqual(PID_DEFS[0x05][2](bytes([126])),86)
    def test_mask(self):
        bits=(1<<(32-0x0C))|(1<<(32-0x0B))
        self.assertEqual(set(supported_pids(bits.to_bytes(4,"big"))),{0x0C,0x0B})
    def test_mock_session(self):
        class Fake:
            path="mock"
            def __init__(self,t): self.closed=False
            def close(self): self.closed=True
            def read_pid(self,pid,n):
                if pid==0x0C:return b"\x0b\xb8"
                if pid==0:return ((1<<(32-0x0C))|(1<<(32-0x0B))).to_bytes(4,"big")
                if pid==0x0B:return bytes([42])
                return None
        with patch("logger_session.J2534",Fake):
            s=Session();s.start("can11")
            limit=time.monotonic()+2
            while "map" not in s.snapshot()["data"] and time.monotonic()<limit: time.sleep(.02)
            self.assertEqual(s.snapshot()["data"],{"rpm":750,"map":42})
            self.assertEqual(s.snapshot()["phase"],"live")
            s.disconnect();s.worker.join(2)
            self.assertEqual(s.snapshot()["phase"],"idle")
            self.assertEqual(s.snapshot()["data"],{})
    def test_reject_unknown_transport(self):
        with self.assertRaises(ValueError): Session().start("unknown")

if __name__=="__main__":unittest.main(verbosity=2)
