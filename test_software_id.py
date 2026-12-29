"""Software identification via fake adapters. No ECU or workshop files required."""
import unittest
from unittest.mock import patch, Mock
from pathlib import Path
import struct
from honda_scan import parse_software_id,identify
from ori_library import CATALOG,Review
from logger_session import Session
from j2534 import J2534,TRANSPORTS,make_msg,EXTENDED

Y330 = "37805-RNA-Y330"
Y730 = "37805-RNA-Y730"


class SoftwareIdTests(unittest.TestCase):
    def test_exact_formats_and_whole_response(self):
        for name in CATALOG:
            self.assertEqual(parse_software_id(name.encode()+bytes(2)),name)
            self.assertEqual(parse_software_id(name.replace("-","").encode()),name)
        for b in (b"Y330",b"37805-RNA-Y33",b"37805-RNA-Y3309",b"37805-RNA,Y330",
                  b"x37805-RNA-Y330", b"37805-RNA-Y330\0X", b"37805-RNA-Y330\0\0\0",
                  b"37805-RNA-Y33037805-RNA-Y730", b"37805-RNA-\xff330",None):
            self.assertEqual(parse_software_id(b),"")

    def test_read_once_physical_routes_only(self):
        for key,t in TRANSPORTS.items():
            adapter=J2534.__new__(J2534)
            adapter.t=t
            adapter._exchange=Mock(return_value=Y330.encode()+bytes(2))
            self.assertEqual(adapter.read_software_id(lambda:True),("",""))
            adapter._exchange.assert_not_called()
            val=adapter.read_software_id(lambda:False)
            if key=="can11f":
                self.assertEqual(val,("",""))
                adapter._exchange.assert_not_called()
            else:
                self.assertEqual(val,(Y330,""))
                adapter._exchange.assert_called_once_with(t,b"\x22\xf1\x81",b"\x62\xf1\x81",.55)

    def test_multiframe_from_correct_module(self):
        a=J2534.__new__(J2534)
        a.t=TRANSPORTS["can29"]
        a._send=Mock()
        raw=b"\x62\xf1\x81"+Y330.encode()+bytes(2)
        frames=iter([(0x18DAF111,b"\x10\x13"+raw[:6]),(a.t.rx,b"\x10\x13"+raw[:6]),
                     (a.t.rx,b"\x21"+raw[6:13]),(a.t.rx,b"\x22"+raw[13:]+b"\0")])
        def response(channel,out,count,timeout):
            address,payload=next(frames)
            msg=make_msg(struct.pack(">I",address)+payload,EXTENDED)
            msg.RxStatus=EXTENDED
            import ctypes as c
            c.memmove(out,c.byref(msg),c.sizeof(msg))
            return 0
        a.dll=Mock()
        a.dll.PassThruReadMsgs.side_effect=response
        a.ch=0
        self.assertEqual(a.read_software_id(lambda:False),(Y330,""))
        self.assertEqual(a._send.call_count,2)

    def test_id_origin_without_fabricating_calid(self):
        for ids,app,origin in (((),Y330,"F181"),((Y330,),"","CALID"),
                                ((Y330.replace("-",""),),Y330,"CALID + F181")):
            s=identify("can29_11",ids,application=app)
            self.assertEqual(s["calids"],ids)
            self.assertEqual(s["identity_source"],origin)
            self.assertEqual(s["gear"],"AT")
            self.assertTrue(s["mismatch"])
            with patch("ori_library.lookup",return_value=b"reference") as lookup:
                review=Review.scanned(Path("."),s)
                lookup.assert_called_once_with(Path("."),Y330)
                self.assertEqual(review.name,Y330)
                self.assertIsNone(review.report)

    def test_conflicting_or_ambiguous_numbers_never_consult_archive(self):
        for ids,app,error in [((Y330,),Y730,""),((Y330,Y730),Y330,""),((),Y730,"Invalid CALID response"),
                               ((Y330,),"","Unrecognized F181 response"), ((),"",""),((),"37805-RNA-Y310","")]:
            s=identify("can29",ids,application=app,invalid=error)
            with patch("ori_library.lookup") as lookup:
                r=Review.scanned(Path("."),s)
                self.assertIsNone(r.reference)
                lookup.assert_not_called()

    def test_manual_id_scan_no_pid_sweep(self):
        adapter=Mock(spec=J2534)
        adapter.read_calids.return_value=()
        adapter.read_software_id.return_value=(Y330,"")
        with patch("logger_session.J2534",return_value=adapter):
            s=Session()
            s.start("can29_11",id_only=True)
            s.worker.join(2)
            self.assertFalse(s.worker.is_alive())
            self.assertEqual(s.snapshot()["scan"]["software_id"],Y330)
            self.assertEqual(s.snapshot()["phase"],"idle")
            adapter.read_pid.assert_not_called()
            adapter.close.assert_called_once()
            self.assertEqual(s.drain_samples(),[])

    def test_no_response_and_no_session_change(self):
        adapter=J2534.__new__(J2534)
        adapter.t=TRANSPORTS["can11"]
        adapter._exchange=Mock(return_value=None)
        self.assertEqual(adapter.read_software_id(lambda:False),("",""))
        self.assertEqual(adapter._exchange.call_count,1)

    def test_cancel_or_driver_fault_discards_identity(self):
        for fault in (True,False):
            adapter=Mock(spec=J2534)
            adapter.read_calids.return_value=(Y330,)
            s=Session()
            if fault:adapter.close.side_effect=OSError("cannot close")
            def identify_port(stop):
                if not fault:s.disconnect()
                return Y330,""
            adapter.read_software_id.side_effect=identify_port
            with patch("logger_session.J2534",return_value=adapter):
                s.start("can29",id_only=True)
                s.worker.join(2)
                self.assertFalse(s.worker.is_alive())
                self.assertEqual(s.snapshot()["scan"],{})
                self.assertEqual(s.snapshot()["close_failed"],fault)
                self.assertEqual(s.snapshot()["phase"],"error" if fault else "idle")
