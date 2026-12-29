import unittest
from unittest.mock import patch
import threading, tempfile, struct
from pathlib import Path
import flash_preflight as f
import ecu_reader as r
from desktop_model import Workspace,SD_DEMOS

def fixture(key="RNA-Y330",offset=0x1ca74):
    cid="37805-"+key
    x=bytearray(f.ROM_SIZE);x[offset:offset+len(cid)]=cid.encode()
    x[f.CHECKSUM_OFFSET]=(-sum(x))%256
    b=bytes(x)
    p=f.Profile(key,cid,offset,f.sha(b),f.sha(b[:f.APPLICATION_START]),f.sha(b[f.APPLICATION_START:f.CHECKSUM_OFFSET]+b[f.CHECKSUM_OFFSET+1:f.HEADER_END]),b[f.CHECKSUM_OFFSET])
    return p,b

class FastStop:
    def is_set(self):return False
    def wait(self,t):return False
class MockPort:
    def __init__(self,p,b):
        self.profile=p;self.data=b;self.calls=[];self.error=False
    def exchange(self,payload):
        r.validate_request(payload);self.calls.append(payload)
        if payload==r.ID_REQUEST:return b"\x49\x04\x01"+self.profile.cal_id.encode().ljust(16,b"\x00")
        if payload==r.RPM_REQUEST:return b"\x41\x0c\x00\x00"
        if payload==r.SPEED_REQUEST:return b"\x41\x0d\x00"
        addr,n=struct.unpack(">IH",payload[2:])
        if self.error:raise OSError("negative")
        return b"\x63"+self.data[addr:addr+n]
class Tests(unittest.TestCase):
    def test_sum8_correction_both(self):
        for key,offset in (("RNA-Y330",0x1ca74),("RB7-Z530",0x1c13c)):
            p,b=fixture(key,offset)
            with patch.object(f,"PROFILES",{key:p}):
                self.assertTrue(f.inspect(b,b)["checks"]["sum8_zero"])
                x=bytearray(b);x[0x9001]=0x42
                out,audit=f.correct(b,bytes(x))
                self.assertEqual(sum(out)%256,0)
                self.assertEqual(sum(out[f.APPLICATION_START:])%256,0)
                self.assertEqual([i for i,(m,n) in enumerate(zip(x,out)) if m!=n],[f.CHECKSUM_OFFSET])
                self.assertFalse(audit["after"]["flash_authorized"])
    def test_boot_id_and_header_block(self):
        p,b=fixture()
        with patch.object(f,"PROFILES",{p.key:p}):
            for pos in (0,0x8010,p.cal_offset):
                x=bytearray(b);x[pos]^=1
                self.assertFalse(f.inspect(b,x)["eligible_for_offline_sum8_correction"])
                with self.assertRaises(ValueError):f.correct(b,x)
            self.assertFalse(f.recovery_review(b,b)["recovery_can_be_executed"])
            with self.assertRaises(ValueError):f.inspect(b,b[:-1])
    def test_output_exclusive(self):
        p,b=fixture()
        with patch.object(f,"PROFILES",{p.key:p}), tempfile.TemporaryDirectory() as d:
            out=Path(d)/"candidate_SUM8_UNVERIFIED_FLASH.bin"
            f.save_corrected(out,b,b);self.assertEqual(out.read_bytes(),b)
            with self.assertRaises(FileExistsError):f.save_corrected(out,b,b)
    def test_allowlist(self):
        self.assertEqual(r.rom_request(0,16),b"\x23\x24"+bytes(5)+b"\x10")
        for payload in (b"\x10\x02",b"\x27\x01",b"\x34",b"\x36",b"\x3d",b"\x11",b"\x23\x24"+struct.pack(">IH",0xffff0000,16)):
            with self.assertRaises(ValueError):r.validate_request(payload)
        self.assertIsNotNone(r.payload_from_msg(r.msg(struct.pack(">I",r.RX_ID)+b"\x49\x04\x01")))
    def test_probe_exact_calid(self):
        p,b=fixture()
        with patch.object(f,"PROFILES",{p.key:p}):
            port=MockPort(p,b);self.assertEqual(r.probe(port,b)["status"],"READ_PROBE_PASS_ONLY")
            port.data=bytes(len(b));port.calls.clear()
            with self.assertRaises(ValueError):r.probe(port,b)
            self.assertLess(len(port.calls),6)
            p2,_=fixture("RB7-Z530",0x1c13c);port=MockPort(p2,b)
            with self.assertRaises(ValueError):r.probe(port,b)
            self.assertTrue(all(x[:1]!=b"\x23" for x in port.calls))
    def test_two_reads_and_cancellation(self):
        p,b=fixture()
        with patch.object(f,"PROFILES",{p.key:p}):
            port=MockPort(p,b);raw,report=r.capture_full(port,b,FastStop())
            self.assertEqual(raw,b);self.assertEqual(report["status"],"TWO_READS_MATCH")
            self.assertFalse(report["flash_write_verified"])
            stop=threading.Event();stop.set()
            with self.assertRaises(InterruptedError):r.capture_full(MockPort(p,b),b,stop)
    def test_rejected_probe_stops(self):
        p,b=fixture()
        with patch.object(f,"PROFILES",{p.key:p}):
            port=MockPort(p,b);port.error=True
            with self.assertRaises(OSError):r.probe(port,b)
            self.assertEqual(sum(x[:1]==b"\x23" for x in port.calls),1)
    def test_sd_demo(self):
        for key in SD_DEMOS:
            w=Workspace();w.demo(key)
            self.assertEqual((w.active.rows,w.active.cols,w.active.bits),(20,20,"16-bit BE"))
            if w.tout_cal:self.assertEqual((min(w.active.cells),max(w.active.cells)),(.661,15.870))
            else:self.assertEqual(set(w.active.cells),{0.0})
            w.select(19,18,19,19);w.edit("set",2.123)
            self.assertEqual(w.active.cells[-2:],[2.123,2.123]);w.revert();self.assertFalse(w.changes())
            with self.assertRaises(ValueError):w.save_bin_copy("invalid.bin")
if __name__=="__main__":unittest.main()
