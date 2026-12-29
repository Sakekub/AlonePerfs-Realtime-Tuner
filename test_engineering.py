import tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from log_model import LogData
from engineering_model import *
from project_vault import Vault
from desktop_model import Workspace
from test_flash_preflight import fixture,MockPort,FastStop
import flash_integrity as fi
import flash_preflight as f
import ecu_reader as reader

class AnalysisTests(unittest.TestCase):
    def log(self):
        l=LogData("test")
        for i in range(7):l.append({"rpm":2000,"map":50,"lambda":1.1,"lambda_target":1,"knock":1.25,"tps":20,"source":"simulation"},i*.1)
        l.append({"rpm":99999,"map":50,"lambda":1.2,"lambda_target":1,"tps":20},.7)
        l.append({"rpm":2000,"map":50,"lambda":0,"lambda_target":1,"tps":20},.8)
        return l
    def test_mixture_quality_and_cap(self):
        r=analyze(self.log(),[1000,2000,3000],[30,50,70],min_hits=5,max_suggestion=4)
        self.assertEqual(r.accepted,7);self.assertEqual(r.skipped,2);self.assertAlmostEqual(r.cells[4]["median"],10);self.assertEqual(r.cells[4]["suggestion"],4)
        self.assertIsNone(r.cells[0]["suggestion"])
        r=analyze(self.log(),[1000,2000,3000],[30,50,70],min_hits=8)
        self.assertIsNone(r.cells[4]["suggestion"])
    def test_no_target_no_analysis(self):
        l=LogData();l.append({"rpm":1000,"map":50,"lambda":1},0)
        with self.assertRaises(ValueError):analyze(l,[500,1500],[30,70])
    def test_hit_and_knock(self):
        l=self.log()
        for kind in ("hits","knock"):
            r=analyze(l,[1000,2000,3000],[30,50,70],kind=kind)
            self.assertGreater(r.cells[4]["hits"],0);self.assertIsNone(r.cells[4]["suggestion"])
    def test_align_missing_and_collision(self):
        l=LogData();e=LogData()
        l.append({"rpm":1000},0);l.append({"rpm":2000},1);l.append({"rpm":3000},2)
        e.append({"lambda":.9},5);e.append({"lambda":1.1},7)
        out,n=merge_logs(l,e,0,.15,["lambda"])
        self.assertEqual(out.columns["lambda"],[.9,None,1.1]);self.assertEqual(n,2)
        with self.assertRaises(ValueError):merge_logs(out,e,0,.15,["lambda"])
    def test_afr_explicit_basis(self):
        l=LogData();l.append({"afr":14},0);l.append({"rpm":2000},1)
        m=afr_to_lambda(l,14)
        self.assertEqual(m.columns["lambda"],[1,None]);self.assertNotIn("lambda",l.columns)
        with self.assertRaises(ValueError):afr_to_lambda(l,float("nan"))
    def test_map_batch_undo_and_blank(self):
        w=Workspace();w.demo();orig=[m.cells[:] for m in w.maps]
        w.apply_many({0:{0:15},1:{0:25}});self.assertEqual(w.maps[0].cells[0],15);self.assertEqual(w.maps[1].cells[0],25)
        w.revert();self.assertEqual([m.cells for m in w.maps],orig)
        with self.assertRaises(ValueError):w.apply_many({0:{0:1},1:{-1:2}})
        self.assertEqual(w.maps[0].cells,orig[0])
        w.demo("RNA-Y330 blank");self.assertEqual(smooth(w.active,[0,1]),{})
    def test_can_import(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"can.csv";p.write_text("elapsed_s,can_id,data_hex\n0,700,00 64\n1,701,00 FF\n2,700,00 C8\n")
            out=decode_can_csv(p,CanField(0x700,0,2,"big",False,.01,0,"lambda"))
            self.assertEqual(out.columns["lambda"],[1,2])
    def test_capture_start_and_simulation_provenance(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"can.csv";p.write_text("elapsed_s,can_id,data_hex\n0,701,00 FF\n1,700,00 64\n2,700,00 C8\n")
            e=decode_can_csv(p,CanField(0x700,0,2,"big",False,.01,0,"lambda"))
            self.assertEqual(e.times,[1.,2.])
            l=LogData();l.append({"rpm":2000,"source":"simulation"},0);l.append({"rpm":3000,"source":"simulation"},1)
            out,n=merge_logs(l,e,0,.1,["lambda"])
            self.assertEqual(out.columns["lambda"],[None,1.])
            self.assertIn("Simulation",out.source)
            p=Path(d)/"export.csv";export_log(p,out)
            self.assertIn("Simulation",LogData.from_csv(p).source)
    def test_grid_export_exclusive(self):
        r=analyze(self.log(),[1000,2000,3000],[30,50,70])
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"out.csv";export_grid(p,r);self.assertIn("suggestion_pct",p.read_text(encoding="utf-8-sig"))
            with self.assertRaises(FileExistsError):export_grid(p,r)
    def test_suggested_demo_cannot_fill_blanks_or_ign(self):
        w=Workspace();w.demo("RNA-Y330 blank");l=LogData()
        for i in range(10):l.append({"rpm":w.active.x[1],"map":w.active.y[1],"lambda":1.1,"lambda_target":1},i)
        r=analyze(l,w.active.x,w.active.y)
        self.assertEqual(suggested_demo_cells(r,w.active),{})
        with self.assertRaises(ValueError):suggested_demo_cells(r,w.maps[2])
    def test_vault_versions_verified(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"in.bin";p.write_bytes(b"stock")
            v=Vault(Path(d)/"vault");id=v.create("Customer","FD","Y330")
            ver=v.import_file(id,"Original BIN",p)
            p.write_bytes(b"change");ver2=v.import_file(id,"Modified BIN",p)
            self.assertEqual(v.open_verified(ver)[1],b"stock");self.assertEqual(v.open_verified(ver2)[1],b"change")
            out=Path(d)/"restore.bin";v.export(ver,out);self.assertEqual(out.read_bytes(),b"stock")
            with self.assertRaises(FileExistsError):v.export(ver2,out)
            row,_=v.open_verified(ver);(v.assets/row["sha"]).write_bytes(b"bad")
            with self.assertRaises(OSError):v.open_verified(ver)
    def test_integrity_virtual_and_ff(self):
        p,b=fixture()
        with patch.object(f,"PROFILES",{p.key:p}):
            x=bytearray(b);x[0x9000]=5;raw,_=f.correct(b,bytes(x))
            rep=fi.inspect(b,raw);self.assertEqual(len(rep["rows"]),16)
            self.assertTrue(fi.virtual(b,raw,scope="changed")["readback_byte_exact"])
            self.assertFalse(fi.virtual(b,raw,scope="full")["flash_authorized"])
            q=fi.inspect(b,b"\xff"*0x8000+b[0x8000:]);self.assertEqual(q["prefix"],"ALL_FF_PREFIX")
            self.assertFalse(q["eligible_for_offline_sum8_correction"])
            self.assertTrue(fi.external(b,bytes(x),raw)["status"].startswith("EXACT"))
    def test_cvn_observation(self):
        p,b=fixture()
        class Port(MockPort):
            def exchange(self,payload):
                if payload==reader.CVN_REQUEST:return b"\x49\x06\x01\x11\x22\x33\x44"
                return super().exchange(payload)
        with patch.object(f,"PROFILES",{p.key:p}):
            t=reader.ReadTrace(Port(p,b));r=reader.identify(t,b)
            self.assertEqual(r["cvn"]["values"],["11223344"])
            self.assertFalse(r["flash_authorized"]);self.assertTrue(all(not x["request"].startswith("23") for x in t.first))
if __name__=="__main__":unittest.main()
