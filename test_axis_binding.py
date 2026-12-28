import unittest,struct,copy,tempfile
from pathlib import Path
from axis_model import Binding,digest
from desktop_model import Workspace
from flash_preflight import PROFILES,ROM_SIZE
class AxisTests(unittest.TestCase):
    def fixture(self,key="RNA-Y330"):
        p=PROFILES[key];data=bytearray(ROM_SIZE)
        data[p.cal_offset:p.cal_offset+len(p.cal_id)]=p.cal_id.encode()
        # Arbitrary synthetic file offsets; NOT addresses of real calibrations.
        a=struct.pack(">3H",500,1000,1500);b=struct.pack(">3H",200,400,600)
        data[0x30000:0x30006]=a;data[0x30010:0x30016]=b
        raw=bytes(data)
        base={"count":3,"size":2,"endian":"big","signed":False,"bias":0}
        d={"schema":"aloneperfs-axis-v1","profile":key,"source_sha256":digest(raw),"evidence":"synthetic fixture only",
           "axes":{"rpm":{**base,"offset":"0x30000","factor":1,"expected_hex":a.hex()},"map":{**base,"offset":"0x30010","factor":"0.1","expected_hex":b.hex()}}}
        return raw,d
    def test_both_identities_exact_patch(self):
        for key in ("RNA-Y330","RB7-Z530"):
            raw,d=self.fixture(key);binding=Binding(raw,d)
            self.assertEqual(binding.current()["map"],[20,40,60])
            out,r=binding.patch({"rpm":[500,1100,1500],"map":[20,42,60]})
            self.assertEqual(set(i for i,(a,b) in enumerate(zip(raw,out)) if a!=b),{0x30002,0x30003,0x30013})
            self.assertFalse(r["flash_authorized"]);self.assertFalse(r["checksum_corrected"])
    def test_reject_hash_expected_overlap_and_header(self):
        raw,d=self.fixture()
        for field,val in (("source_sha256","0"*64),("evidence","")):
            bad={**d,field:val}
            with self.assertRaises(ValueError):Binding(raw,bad)
        for key,val in (("expected_hex","00"*6),("offset","0x30010"),("offset","0x8400"),("offset","0x1CA74")):
            bad=copy.deepcopy(d);bad["axes"]["rpm"][key]=val
            with self.assertRaises(ValueError):Binding(raw,bad)
    def test_strict_ascending_exact_encoding(self):
        raw,d=self.fixture();b=Binding(raw,d)
        for points in ([20,20,60],[20,42.05,60],[20,42],[-1,42,60],[20,42,10000]):
            with self.assertRaises(ValueError):b.patch({"rpm":[500,1100,1500],"map":points})
    def test_exclusive_export(self):
        raw,d=self.fixture();b=Binding(raw,d)
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"test_AXIS_UNVERIFIED_FLASH.bin"
            b.save(p,{"rpm":[500,1100,1500],"map":[20,40,60]})
            self.assertTrue(p.with_suffix(".json").exists())
            with self.assertRaises(ValueError):b.save(p,{"rpm":[500,1100,1500],"map":[20,40,60]})
    def test_demo_axes_undo_atomic(self):
        w=Workspace();m=w.active;old=m.x[:];new=old[:];new[1]=775
        with self.assertRaises(ValueError):w.edit_axes(new,[1]*m.rows)
        self.assertEqual(m.x,old);w.edit_axes(new,m.y);self.assertEqual(w.changes()[0]["axis"],"rpm")
        w.revert();self.assertEqual(m.x,old);self.assertFalse(w.changes())
        with self.assertRaises(ValueError):w.edit_axes(new,m.y,mode="hardware")
if __name__=="__main__":unittest.main()
