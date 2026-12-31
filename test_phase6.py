import unittest,tempfile
from pathlib import Path
import phase6_scaling as s
import rna_phase5 as p
from desktop_model import Map,Workspace
from kp_editor import native_codec

class Phase6Tests(unittest.TestCase):
    def test_catalog_integrity_inventory_and_conflicts(self):
        catalog=s.catalog()
        self.assertEqual(set(catalog),p.SUPPORTED_SW)
        for sw,profile in p.catalog().items():
            rules=s.profile(sw,profile)
            self.assertEqual(len(rules),len(profile["descriptors"])+len(profile["raw_views"]))
            self.assertEqual(sum(r["z"]["state"]=="factor conflict" for r in rules.values()),4)
            self.assertEqual(sum(r["z"]["state"]=="sign conflict" for r in rules.values()),2)
    def test_resource_tamper(self):
        raw=s.RESOURCE.read_bytes()
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"x.rsc"
            for altered in (raw[:-1],raw[:48]+bytes([raw[48]^1])+raw[49:]):
                path.write_bytes(altered)
                with self.assertRaises(ValueError):s.load(path)
    def test_reference_example_inverse_and_signed(self):
        profile=p.catalog()["37805-RNA-Y330"]
        d=next(d for d in profile["descriptors"] if 66 in d["source_entries"])
        rule=s.profile("37805-RNA-Y330",profile)[d["id"]]
        raw=[40000,39000,38000,37000,36000,35000,34000,33000]
        axes=[[65436,65486,10,100,300,500,700,900]]
        m=p.make_review(d,raw,axes,"Descriptor candidate")
        s.apply_review(m,d,raw,axes,rule)
        self.assertEqual(m.x,[-10,-5,1,10,30,50,70,90])
        self.assertEqual(m.cells,[round(rule["z"]["factor"]/v,2) for v in raw])
        self.assertEqual((m.original,m.phase6_raw,m.dp,m.kp_axes),(m.cells,raw,2,("°C","Index")))
        self.assertFalse(Workspace()._can_edit_map(m,"offline","idle"))
        self.assertIsNone(s.number(0,128,True))
        self.assertFalse(s.signed_axis([32768,40000,65535]))
        self.assertFalse(s.signed_axis([65535,3,1]))
    def test_sign_conflict_and_factor_conflict(self):
        rule=dict(state="sign conflict",factor=.1,inverse=False,signed=False,unit="°",dp=1)
        self.assertEqual(s.describe_z(rule,[400],16)[0],[40.0])
        self.assertEqual(s.describe_z(rule,[65535],16)[1],"raw")
        rule=dict(state="factor conflict",signed=True,alternatives=[[.02,False,True],[1,False,True]])
        self.assertEqual(s.describe_z(rule,[65535,400],16)[:3],([-1,400],"raw",0))
    def test_native_lambda_encoding_all_nonzero_bytes(self):
        m=Map("lambda1","Lambda","8-bit","raw",0,255,0,[147],[147],20,[1],[1])
        s.native_lambda(m,[147],{"z":dict(state="scaled",factor=128,inverse=True,signed=False)})
        self.assertEqual(m.cells,[.871])
        c=native_codec(m)
        for raw in range(1,256):
            self.assertEqual(c.raw(s.lambda_decode(raw)),raw)
        self.assertEqual(s.lambda_quantize(m,.9),c.display(c.raw(.9),3))
