import struct
import unittest
from unittest.mock import patch
from bench_probe import *
from j2534 import make_msg, TRANSPORTS

class Fake:
    def __init__(self,rpm=0,map_kpa=100,ram_status="positive"):
        self.rpm=rpm
        self.map_kpa=map_kpa
        self.status=ram_status
        self.requests=[]
    def read_pid(self,pid,n):
        return {0x0C:(self.rpm*4).to_bytes(2,"big"),0x0D:b"\0",0x0B:bytes([self.map_kpa])}[pid]
    def read_fixed_ram(self,name):
        self.requests.append(name)
        if self.status!="positive":
            return {"status":self.status,"nrc":"0x31"}
        raw = self.rpm if name=="rpm" else round(self.map_kpa/.0133)
        return {"status":"positive","data":raw.to_bytes(2,"big").hex()}

class Tests(unittest.TestCase):
    def test_fixed_allowlist(self):
        self.assertEqual(memory_request(PHYSICAL,"rpm").hex(),"000007e0072314ffff289602")
        self.assertEqual(memory_request(PHYSICAL,"map").hex(),"000007e0072314ffff29b802")
        with self.assertRaises(ValueError): memory_request(PHYSICAL,"0xFFFF0000")
        with self.assertRaises(ValueError): memory_request(TRANSPORTS["can11f"],"rpm")
    def frame(self,payload,rx=0x7e8,flags=0):
        m=make_msg(struct.pack(">I",rx)+bytes(payload),0);m.RxStatus=flags;return m
    def test_z530_fixed_allowlist(self):
        self.assertEqual(memory_request(PHYSICAL,"rpm","RB7-Z530").hex(),"000007e0072314ffff2a6a02")
        self.assertEqual(memory_request(PHYSICAL,"map","RB7-Z530").hex(),"000007e0072314ffff2b9a02")
        for name, profile in [("0xFFFFA400", "RB7-Z530"), ("rpm", "unknown"), ("map", "RB7-Z530-modified")]:
            with self.assertRaises(ValueError): memory_request(PHYSICAL,name,profile)
        f=Fake()
        sample=capture(f, "RB7-Z530")
        self.assertEqual([r["address"] for r in sample["signals"]],["0xFFFF2A6A","0xFFFF2B9A"])
        self.assertEqual(classify([sample,capture(Fake(),"RNA-Y330")]),"STOP_PROFILE_MISMATCH")
        f.profile="RNA-Y330"
        with self.assertRaises(ValueError):capture(f,"RB7-Z530")
    def test_parser_strict(self):
        self.assertEqual(parse_memory_reply(self.frame([3,0x63,0x12,0x34]))["data"],"1234")
        self.assertEqual(parse_memory_reply(self.frame([3,0x7f,0x23,0x31]))["nrc"],"0x31")
        for m in [self.frame([3,0x63,0,0],rx=0x7e9),self.frame([3,0x63,0,0],flags=1),
                  self.frame([3,0x63,0,0],flags=0x100),self.frame([0x10,0x63,0,0]),
                  self.frame([2,0x63,0]),self.frame([3,0x7f,0x2e,0x31])]:
            self.assertIsNone(parse_memory_reply(m))
    def test_running_stops_without_probe(self):
        f=Fake(rpm=750);self.assertEqual(capture(f)["status"],"STOP_NOT_STATIONARY_OR_NO_RPM")
        self.assertEqual(f.requests,[])
    def test_refusal_no_retry(self):
        f=Fake(ram_status="negative")
        self.assertEqual(capture(f)["status"],"STOP_RAM_NEGATIVE")
        self.assertEqual(f.requests,["rpm"])
    def test_timeout_no_retry(self):
        f=Fake(ram_status="timeout")
        self.assertEqual(capture(f)["status"],"STOP_RAM_TIMEOUT")
        self.assertEqual(f.requests,["rpm"])
    def test_dynamic_vs_static(self):
        a,b=capture(Fake(map_kpa=100)),capture(Fake(map_kpa=70))
        self.assertEqual(a["status"],"SCALAR_BASELINE_MATCH_ONLY")
        self.assertEqual(classify([a]),"SCALAR_BASELINE_MATCH_ONLY")
        self.assertEqual(classify([a,a]),"SCALAR_BASELINE_MATCH_ONLY")
        self.assertEqual(classify([a,b]),"MAP_DYNAMIC_CORRELATION")
    def test_bad_bin_rejected(self):
        with patch("bench_probe.Path.read_bytes",return_value=b"not Y330"):
            with self.assertRaises(ValueError):validate_bin("fake.bin")
    def test_mismatch_stops(self):
        f=Fake()
        def wrong(name):
            f.requests.append(name)
            return {"status":"positive","data":"FFFF"}
        f.read_fixed_ram=wrong
        self.assertEqual(capture(f)["status"],"STOP_SCALAR_MISMATCH")
        self.assertEqual(f.requests,["rpm"])
if __name__=="__main__":unittest.main()
