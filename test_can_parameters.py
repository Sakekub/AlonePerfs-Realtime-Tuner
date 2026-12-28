import time,unittest
from unittest.mock import patch
from can_parameters import *
from j2534 import IsoTpResponse,request_bytes,TRANSPORTS,honda_transport,J2534
from logger_session import Session
from display_config import METRIC_BY_KEY,SERIES_BY_KEY,fraction,groups,tabs,widget
from log_model import LogData
import appearance

def mask(base,*ids):
    return sum(1<<(32-(p-base)) for p in ids).to_bytes(4,"big")
class CanCatalogTests(unittest.TestCase):
    def test_discover_continuation(self):
        calls=[]
        pages={0:mask(0,12,32),32:mask(32,51,64),64:mask(64,66,96),96:mask(96,98,119)}
        def read(pid,n):calls.append(pid);return pages.get(pid)
        ids,found=discover(read);self.assertEqual(calls,[0,32,64,96]);self.assertEqual(ids,{12,51,66,98,119});self.assertEqual(len(found),4)
    def test_discovery_no_blind_poll(self):
        calls=[]
        self.assertEqual(discover(lambda p,n:(calls.append(p),None)[1]),(set(),{}));self.assertEqual(calls,[0])
    def test_all_catalog_keys_reachable(self):
        self.assertEqual(len(ALL_FIELDS),139)
        self.assertEqual(len(STANDARD),77)
        self.assertTrue(set(ALL_FIELDS)<=set(METRIC_BY_KEY))
        self.assertTrue(set(ALL_FIELDS)-{"loop"}<=set(SERIES_BY_KEY))
        self.assertAlmostEqual(fraction("o2_eq_i_1",1),.5)
        self.assertAlmostEqual(STANDARD[0x42].decode(bytes.fromhex("3700"))["battery_v"],14.08)
        self.assertEqual(STANDARD[0x34].decode(bytes.fromhex("80008000")),{"o2_eq_i_1":1.,"wideband_ma_1":0.})
        self.assertEqual(STANDARD[0x34].decode(b"\x80\x00"),{})
    def test_honda_profile_distinct_scalars(self):
        q=next(q for q in HONDA["fd_da11"] if q.code==0x2662)
        b=bytearray(29);b[10]=255;b[28]=128;b[12:14]=b"\x01\x90"
        vals=q.decode(b);self.assertAlmostEqual(vals["h_fd_da11_knock_control"],1.99)
        self.assertAlmostEqual(vals["h_fd_da11_vtc_duty"],128*100/255)
        self.assertEqual(vals["h_fd_da11_cat"],0)
        self.assertEqual(q.decode(b[:10]),{})
        self.assertRaises(ValueError,profile_list,["fd_da11","da10"])
        self.assertRaises(ValueError,Session().start,"can11",["fd_da11"])
        self.assertEqual(honda_transport(0x11).rx,0x18DAF111)
        self.assertEqual(honda_transport(0x11).tx,0x18DA11F1)
    def test_multiframe(self):
        payload=b"\x62\x26\x62"+bytes(range(48))
        iso=IsoTpResponse(b"\x62\x26\x62")
        self.assertEqual(iso.feed(bytes((0x10,len(payload)))+payload[:6]),(None,True))
        result=None
        for i,start in enumerate(range(6,len(payload),7),1):
            result,flow=iso.feed(bytes((0x20|(i&15),))+payload[start:start+7])
            self.assertFalse(flow)
        self.assertEqual(result,payload)
        self.assertEqual(IsoTpResponse(b"\x41\x42").feed(bytes.fromhex("0441423700000000")),(bytes.fromhex("41423700"),False))
    def test_bad_multiframe(self):
        iso=IsoTpResponse(b"\x62\x26\x62")
        self.assertEqual(iso.feed(b"\x10\x15\x62\x26\x62\x00\x00\x00"),(None,True))
        self.assertEqual(iso.feed(b"\x22"+b"\x00"*7),(None,False));self.assertTrue(iso.bad)
        iso=IsoTpResponse(b"\x62\x26\x62")
        self.assertEqual(iso.feed(b"\x10\x15\x62\x26\x63\x00\x00\x00"),(None,False))
    def test_allowlist(self):
        p=J2534.__new__(J2534);p.advertised={0x77};p.honda_queries={}
        with self.assertRaises(ValueError):p.read_advertised(0x66)
        with self.assertRaises(ValueError):p.read_honda(0x11,0x9999)
        for bitmap in BITMAPS:self.assertEqual(request_bytes(TRANSPORTS["can11"],bitmap)[5:7],bytes((1,bitmap)))
    def test_preferences_and_log_fields(self):
        key="h_fd_da11_knock_control"
        p=appearance.normalize({"telemetry_signals":["battery_v",key],"graph_groups":[{"name":"new","channels":["battery_v",key]}],"runtime_tabs":[{"name":"new","widgets":[widget(key)]}],"honda_profiles":["fd_da11"]})
        self.assertEqual(p["telemetry_signals"],["battery_v",key]);self.assertEqual(p["honda_profiles"],["fd_da11"])
        self.assertEqual(p["graph_groups"][0]["channels"],["battery_v",key]);self.assertEqual(p["runtime_tabs"][0]["widgets"],[widget(key)])
        d=LogData.from_records([{"_t":1,"source":"ecu_obd","battery_v":13.5,key:.99},{"_t":2,"source":"ecu_obd","battery_v":14,key:1.1}])
        self.assertEqual(d.columns[key],[.99,1.1]);self.assertIn("Honda REF",d.source)
    def test_mock_discovery_raw_honda_all(self):
        class Fake:
            path="mock"
            def __init__(self,t):self.allowed=set();self.profiles=[];self.closed=False
            def close(self):self.closed=True
            def set_advertised(self,ids):self.allowed=ids
            def configure_honda(self,profiles):self.profiles=profiles
            def read_pid(self,p,n):
                return {12:b"\x0b\xb8",0:mask(0,12,32),32:mask(32,51,64),64:mask(64,66,96),96:mask(96,119)}.get(p)
            def read_advertised(self,p):
                assert p in self.allowed
                return {12:b"\x0b\xb8",51:b"\x65",66:b"\x37\x00",119:b"\x12\x34\x56\x78\x90\xab"}.get(p)
            def read_honda(self,module,did):
                assert self.profiles==["fd_da11"]
                if did!=0x2662:return None
                b=bytearray(29);b[10]=128;b[28]=128;return bytes(b)
        with patch("logger_session.J2534",Fake):
            s=Session();s.start("can29",["fd_da11"]);end=time.monotonic()+4
            try:
                collected=[]
                while time.monotonic()<end:
                    state=s.snapshot();collected.extend(s.drain_samples())
                    if any(e["sample_request"]=="0177" and e["response_raw"]=="1234567890AB" for e in collected) and "h_fd_da11_knock_control" in state["data"]:break
                    time.sleep(.015)
                self.assertIn("battery_v",state["data"]);self.assertIn("h_fd_da11_knock_control",state["data"])
                self.assertEqual(state["inventory"]["0177"]["status"],"Raw only")
                self.assertEqual(len(state["bitmap_pages"]),4)
                self.assertTrue(any(e["sample_request"]=="0177" and e["response_raw"]=="1234567890AB" for e in collected))
            finally:s.disconnect();s.worker.join(2)
            self.assertEqual(s.snapshot()["phase"],"idle")
if __name__=="__main__":unittest.main()
