"""The DTC screen is a private selection draft, isolated from firmware and ECU I/O."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import dtc_preview as dtc
import test_ori_features as profiles
import flash_preflight as f
from desktop_model import Workspace


class SelectionTests(unittest.TestCase):
    def setUp(self):
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch("appearance.program_directory",return_value=self.root))
        self.source=dtc.Sources("Test","a"*64,"b"*64)
        self.draft=dtc.Draft(self.source)

    def test_independent_and_both(self):
        d=self.draft
        self.assertFalse(d.dirty)
        self.assertFalse(d.path.exists())
        d.set_code("P0101",1,True)
        d.set_code("P0103",None,True)
        d.set_code("P0107",0,True)
        d.set_code("P0113",1,True)
        self.assertEqual(d.off,[{"P0103","P0107"},{"P0101","P0103","P0113"}])
        self.assertEqual(len(d.selected),4)
        self.assertEqual(len(d.rows("mass AIR",True)),2)
        self.assertEqual(len(d.rows(" Air intake ",True)),3)
        self.assertEqual(len(d.rows("p0107",True)),1)
        d.set_code("P0103",None,False)
        self.assertNotIn("P0103",d.selected)
        d.undo()
        d.reset()
        self.assertFalse(d.rows(only_off=True))
        d.undo()
        self.assertEqual(len(d.selected),4)

    def test_local_save_reload_and_undo(self):
        d=self.draft
        code=d.add(" p1234 ")
        self.assertEqual(code,"P1234")
        self.assertEqual(d.rows("custom")[0][0],code)
        d.add(code)
        d.set_code(code,1,True)
        d.save()
        self.assertFalse(d.dirty)
        self.assertEqual(d.path.parent,self.root/"Settings"/"DTC_Preview"/"Files")
        self.assertEqual(list(d.path.parent.iterdir()),[d.path])
        self.assertIs(json.loads(d.path.read_text())["preview_only"],True)
        self.assertEqual(dtc.Draft(self.source).snapshot(),d.snapshot())
        d.undo()
        self.assertTrue(d.dirty)
        d.undo()
        self.assertNotIn(code,d.custom)
        self.assertIn(code,dtc.Draft(self.source).off[1])

    def test_alternate_versions_retain_separate_choices(self):
        self.draft.set_code("P0103",None,True)
        self.draft.save()
        alternate=dtc.Draft(dtc.Sources("Test","a"*64,"c"*64))
        self.assertEqual(alternate.off,[{"P0103"},set()])
        alternate.set_code("P0107",1,True)
        alternate.save()
        single=dtc.Draft(dtc.Sources("Test","a"*64))
        self.assertEqual(single.off,[{"P0103"}])
        single.reset()
        single.save()
        self.assertEqual(dtc.Draft(self.source).off,[set(),{"P0103"}])
        self.assertEqual(dtc.Draft(alternate.sources).off,[set(),{"P0107"}])
        self.assertEqual(dtc.Draft(dtc.Sources("Test","d"*64)).off,[set()])

    def test_demo_and_file_folders_are_separate(self):
        src=dtc.Sources.simulation("Test")
        d=dtc.Draft(src)
        d.set_code("P0101",None,True)
        d.save()
        self.assertEqual(d.path.parent.name,"Demo")
        real=dtc.Draft(dtc.Sources(src.name,src.reference,src.variant))
        self.assertFalse(real.selected)
        self.assertFalse(real.path.exists())

    def test_invalid_input_and_single_column(self):
        for bad in ["A0000","P123","P9999","P0101.txt","X$%","P00Q1","", "P0101\nP0102"]:
            with self.assertRaises(ValueError):self.draft.add(bad)
        d=dtc.Draft(dtc.Sources("Test","a"*64))
        with self.assertRaises(ValueError):d.set_code("P0101",1,True)
        with self.assertRaises(ValueError):d.set_code("P1001",0,True)
        with self.assertRaises(ValueError):dtc.Sources("Test","a"*64,"a"*64)
        with self.assertRaises(ValueError):dtc.Sources("Test","../foo")
        self.assertFalse(d.dirty)

    def test_conflicting_or_malformed_save_preserves_draft(self):
        other=dtc.Draft(self.source)
        d=self.draft
        d.set_code("P0101",1,True)
        d.save()
        other.set_code("P0102",0,True)
        with self.assertRaises(ValueError):other.save()
        self.assertEqual(dtc.Draft(self.source).snapshot(),d.snapshot())
        for bad in ({"reference":"b"*64},{"preview_only":False},{"off":{"a"*64:["P1001"]}},
                    {"custom":["broken"]},{"off":{"test":[]}}):
            d.path.write_text(json.dumps({**d.doc,**bad}))
            with self.assertRaises(ValueError):dtc.Draft(self.source)
        d.path.write_text("{{")
        with self.assertRaises(ValueError):d.save()
        self.assertEqual(d.path.read_text(),"{{")

    def test_failed_replace_keeps_existing_json(self):
        d=self.draft
        d.save()
        before=d.path.read_bytes()
        d.set_code("P0102",None,True)
        with patch.object(Path,"replace",side_effect=PermissionError),self.assertRaises(PermissionError):d.save()
        self.assertTrue(d.dirty)
        self.assertEqual(d.path.read_bytes(),before)
        self.assertEqual(list(d.path.parent.iterdir()),[d.path])


class PairTests(unittest.TestCase):
    setUp=profiles.FeatureTests.setUp
    mark=profiles.FeatureTests.mark

    def test_paired_sources_from_either_workspace(self):
        self.mark()
        self.review.import_readback(self.variant)
        src=dtc.for_review(self.review)
        self.assertEqual(src.columns,(("ORI",self.digest),("SD",f.sha(self.mod))))
        d=dtc.Draft(src)
        d.set_code("P0103",None,True)
        d.save()
        for second in (False,True):
            ws=self.review.tune_workspace(second)
            linked=dtc.for_workspace(ws,self.review)
            self.assertEqual(linked,src)
            self.assertEqual(dtc.Draft(linked).snapshot(),d.snapshot())
            self.assertFalse(ws.unsaved())
        self.assertEqual(self.ori.read_bytes(),self.stock)
        self.assertEqual(self.variant.read_bytes(),self.mod)
        self.assertFalse(self.review.report["flash_authorized"])

    def test_unconfirmed_or_unrelated_files(self):
        with self.assertRaises(ValueError):dtc.for_review(self.review)
        with self.assertRaises(ValueError):dtc.for_workspace(self.review.tune_workspace(False))
        self.mark()
        self.review.import_readback(self.variant)
        self.review.clear_readback()
        self.assertEqual(dtc.for_review(self.review).columns,(("ORI",self.digest),))
        altered=self.root/"unlisted.bin"
        altered.write_bytes(self.mod[:-1]+b"K")
        self.review.import_readback(altered)
        self.assertEqual(dtc.for_review(self.review).columns,(("ORI",self.digest),))
        ws=Workspace()
        ws.close_bin()
        with self.assertRaises(ValueError):dtc.for_workspace(ws,self.review)

    def test_variant_without_direct_pw_uses_neutral_label(self):
        self.mark(sd=False)
        self.review.import_readback(self.variant)
        self.assertEqual(dtc.for_review(self.review).columns[1],("BIN",f.sha(self.mod)))
