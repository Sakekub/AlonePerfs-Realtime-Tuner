"""Private firmware is not required by these regression tests."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch,Mock
from zipfile import ZipFile

from test_flash_preflight import fixture,MockPort,FastStop
import flash_preflight as f
import ecu_reader
from project_vault import Vault
from logger_session import Session
from j2534 import J2534
import ori_library as lib


class OriginalTests(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.directory=Path(d.name)
        self.root=self.directory/"workshop"
        p,b=fixture()
        self.raw=b"X"+b[1:]
        self.name=p.cal_id
        self.sha=f.sha(self.raw)
        from dataclasses import replace
        self.p=replace(p,reference_sha=self.sha)
        self.enterContext(patch.dict(lib.CATALOG,{self.name:self.sha}))
        self.enterContext(patch.dict(lib.DEFS,{self.sha:(self.name,(),None)}))
        self.enterContext(patch.dict(f.PROFILES,{p.key:self.p}))
        self.file=self.directory/"misnamed-Y730.bin"
        self.file.write_bytes(self.raw)

    def lookup(self):
        return lib.Review.scanned(self.root,{"calids":(self.name,), "mismatch":True})

    def test_import_and_duplicate(self):
        self.assertIsNone(self.lookup().reference)
        for _ in range(2):
            self.assertEqual(lib.import_originals(self.root,self.file),(self.name,))
        review=self.lookup()
        self.assertTrue(review.scan["mismatch"])
        self.assertEqual(review.reference,self.raw)
        self.assertIsNone(review.report)
        v=Vault(self.root)
        self.assertEqual(len(v.versions(v.projects()[0]["id"])),1)
        (v.assets/self.sha).write_bytes(self.raw[:-1])
        self.assertIsNone(self.lookup().reference)

    def test_catalog_requires_one_full_identifier(self):
        self.assertEqual(set(lib.CATALOG),set(lib.APPLICATION_IDS))
        self.assertTrue(set(lib.CATALOG.values()).isdisjoint(lib.rna_tout.BIN_SHA256.values()))
        for n in lib.CATALOG:
            self.assertEqual(lib.resolve([n]),n)
            self.assertEqual(lib.resolve([n.lower().replace("-","")]),n)
        for ids in ([],[self.name,self.name],["Y330"],[self.name+"A"],["37805-RNA-Y310"],["37805-RNA--Y330"]):
            with self.assertRaises(ValueError):lib.resolve(ids)

    def test_zip_rejects_altered_member_before_import(self):
        z=self.directory/"pack.zip"
        with ZipFile(z,"w") as packet:
            packet.writestr("original.bin",self.raw)
            packet.writestr("changed.bin",self.raw[:-1]+b"X")
        with self.assertRaises(ValueError):lib.import_originals(self.root,z)
        self.assertFalse(self.root.exists())

    def test_project_originals_only(self):
        v=Vault(self.root)
        project=v.create("Civic")
        v.import_file(project,"Modified BIN",self.file)
        self.assertIsNone(self.lookup().reference)
        v.import_file(project,"Original BIN",self.file)
        self.assertEqual(self.lookup().reference,self.raw)

    def test_diff_tracks_first_and_last(self):
        lib.import_originals(self.root,self.file)
        r=self.lookup()
        x=bytearray(self.raw)
        for pos in (0,1,0x4ffff,len(x)-1):x[pos]^=2
        report=r.compare(bytes(x))
        self.assertEqual((report["changed_bytes"],report["first_offset"],report["last_offset"]),(4,0,len(x)-1))
        self.assertEqual(sum(n>0 for n in report["changed_by_block"]),3)
        self.assertEqual(report["source"],"IMPORTED_BIN")
        self.assertTrue(r.compare(self.raw)["identical"])
        self.assertEqual(self.raw,self.file.read_bytes())
        x[self.p.cal_offset]=0
        for invalid in (bytes(x),self.raw[:-1],b"\xff"*f.APPLICATION_START+self.raw[f.APPLICATION_START:]):
            with self.assertRaises(ValueError):r.compare(invalid)

    def test_manual_import_selects_the_actual_values_and_keeps_reference(self):
        lib.DEFS[self.sha]=(self.name,(81044,),76126)
        r=lib.Review(self.name,self.raw)
        candidate=bytearray(self.raw)
        candidate[81044:81046]=b"\x12\x34"
        candidate[76126]=99
        with patch.object(f,"read_bin",return_value=bytes(candidate)):r.import_readback("test.bin")
        ws=r.tune_workspace(True)
        fresh=r.tune_workspace(False)
        self.assertEqual(ws.active.cells[0],466.0)  # 0x1234 counts
        self.assertEqual(ws.maps[1].cells[0],99)
        self.assertEqual(fresh.raw,self.raw)
        self.assertNotEqual(fresh.active.cells[0],ws.active.cells[0])
        self.assertEqual(ws.sha,f.sha(candidate))
        self.assertEqual(ws.tune_source,"Imported ECU BIN")
        self.assertEqual(fresh.tune_source,"Fresh ORI")
        ws.edit("set",4,"hardware","live")
        self.assertEqual(ws.raw,bytes(candidate))
        self.assertFalse(fresh.changes())
        with self.assertRaises(ValueError):ws.edit_axes(ws.active.x,ws.active.y,"hardware","live")
        with self.assertRaises(ValueError):ws.save_bin_copy(self.directory/"bad.bin")
        with self.assertRaises(ValueError):fresh.load(bytes(candidate))
        self.assertFalse((self.directory/"bad.bin").exists())

    def test_missing_read_never_defaults_to_ori(self):
        r=lib.Review(self.name,self.raw)
        r.import_readback(self.file)
        self.assertIsNotNone(r.readback)
        r.clear_readback("ECU rejected read service")
        with self.assertRaises(ValueError):r.tune_workspace(True)
        self.assertEqual(r.tune_workspace(False).raw,self.raw)
        r.import_readback(self.file)
        with patch.object(f,"read_bin",return_value=b"partial"):
            with self.assertRaises(ValueError):r.import_readback(self.file)
        self.assertIsNone(r.readback)
        self.assertIsNone(r.report)
        with self.assertRaises(ValueError):r.tune_workspace(True)
        with self.assertRaises(ValueError):lib.Review().tune_workspace(False)

    def test_rejects_changed_report_or_wrong_boot_profile(self):
        r=lib.Review(self.name,self.raw)
        r.import_readback(self.file)
        r.report["source"]="BENCH_TWO_READS"
        with self.assertRaises(ValueError):r.tune_workspace(True)
        r.import_readback(self.file)
        r.readback=self.raw[:-1]+b"X"
        with self.assertRaises(ValueError):r.tune_workspace(True)
        self.assertFalse(r.tune_workspace(False).maps)
        lib.DEFS[self.sha]=(self.name,(81044,),None)
        altered=b"Z"+self.raw[1:]
        with patch.object(f,"read_bin",return_value=altered):r.import_readback("mock.bin")
        self.assertEqual(r.tune_workspace(True).raw,altered)
        self.assertFalse(r.tune_workspace(True).maps)
        self.assertTrue(r.tune_workspace(False).maps)

    def test_draft_roundtrip_and_wrong_source_guards(self):
        lib.DEFS[self.sha]=(self.name,(81044,),76126)
        r=lib.Review(self.name,self.raw)
        r.import_readback(self.file)
        fresh=r.tune_workspace(False)
        fresh.choose(1)
        fresh.edit("set",300,"offline","idle")
        self.assertEqual(fresh.active.cells[0],255)
        doc=json.loads(json.dumps(fresh.draft()))
        other=r.tune_workspace(True)
        with self.assertRaises(ValueError):other.restore_draft(doc,"offline","idle")
        self.assertFalse(other.unsaved())
        copy=r.tune_workspace(False)
        copy.restore_draft(doc,"offline","idle")
        self.assertFalse(copy.unsaved())
        self.assertEqual(copy.changes(),fresh.changes())
        copy.revert("offline","idle")
        self.assertTrue(copy.unsaved())
        self.assertFalse(copy.changes())
        for broken in (dict(doc,sha256="unknown"),dict(doc,changes=doc["changes"]*2),
                       dict(doc,changes=[dict(doc["changes"][0],value=256)]),dict(doc,changes=[{}])):
            with self.assertRaises(ValueError):copy.restore_draft(broken,"offline","idle")
            self.assertFalse(copy.changes())

    def test_verified_readback_saved_as_separate_pair(self):
        # Same stationary checks, two-pass mock and preflight as the bench reader.
        p,b=fixture()
        # Non-empty synthetic prefix with a zero sum.
        sample=b"\x01\xff"+b[2:]
        from dataclasses import replace
        p=replace(p,reference_sha=f.sha(sample),boot_sha=f.sha(sample[:f.APPLICATION_START]))
        lib.CATALOG[self.name]=p.reference_sha
        lib.DEFS[p.reference_sha]=(self.name,(),None)
        f.PROFILES[p.key]=p
        target=bytearray(sample)
        target[-2:]=bytes((1,255))
        raw,read=ecu_reader.capture_full(MockPort(p,bytes(target)),sample,FastStop())
        r=lib.Review(self.name,sample)
        evidence=dict(read_report=read,reference_sha256=p.reference_sha,channel_closed=True,error=None)
        dest=self.root/"Readbacks"
        for bad in (None,{},dict(evidence,channel_closed=False),dict(evidence,error="timeout"),dict(evidence,read_report=dict(read,reads_equal=False))):
            with self.assertRaises(ValueError):r.save_readback(dest,raw,bad)
            self.assertFalse(dest.exists())
        r.save_readback(dest,raw,evidence)
        self.assertEqual(r.saved.read_bytes(),bytes(target))
        ws=r.tune_workspace(True)
        self.assertEqual(ws.raw,bytes(target))
        self.assertEqual(ws.tune_source,"ECU ×2")
        self.assertEqual(r.tune_workspace(False).raw,sample)
        self.assertEqual(r.reference,sample)
        data=json.loads(r.saved.with_suffix(".json").read_text())
        self.assertEqual(data["changed_bytes"],2)
        self.assertEqual(data["source"],"BENCH_TWO_READS")
        self.assertFalse(data["flash_authorized"])

    def test_driver_close_errors_prevent_handoff(self):
        port=J2534.__new__(J2534)
        port.opened=port.connected=True
        port.ch=port.dev=1
        port.dll=Mock()
        port.dll.PassThruDisconnect.return_value=1
        port.dll.PassThruClose.return_value=0
        s=Session()
        port.read_pid=lambda *args:None
        with patch("logger_session.J2534",return_value=port):
            s.run("can11")
        port.dll.PassThruClose.assert_called_once()
        self.assertTrue(s.snapshot()["close_failed"])
        with self.assertRaises(OSError):s.start("can11")
