"""Synthetic indexed RNA ignition regression, including legacy .dts.json."""
import json
import struct
import unittest
from desktop_model import Workspace, DEFS, PROFILE_HASHES, Y730_HASH


class IndexedIgnitionTests(unittest.TestCase):
    def example(self,profile,source="Fresh ORI"):
        raw=bytearray(1048576)
        _,offsets,lam=DEFS[profile]
        for offset,word in zip(offsets,(290,370)):
            struct.pack_into(">3H",raw,offset,word,325,193)
        raw[lam]=117
        ws=Workspace()
        ws._load_tables(bytes(raw),profile,profile,source)
        return ws

    def test_display_and_edit(self):
        for profile in (PROFILE_HASHES["RNA-Y330"],Y730_HASH):
            for source in (None,"Fresh ORI","Imported ECU BIN","ECU ×2"):
                w=self.example(profile,source)
                base=w.raw
                for i,first in enumerate((29.,37.)):
                    w.choose(i)
                    m=w.active
                    self.assertEqual(m.cells[:3],[first,32.5,19.3])
                    self.assertEqual((m.unit,m.dp,m.page_step,m.hi),("°",1,.1,6553.5))
                    self.assertEqual(w.copy_text(),f"{first:.1f}")
                    self.assertFalse(getattr(m,"file_ignition",False))
                    self.assertEqual(w.editable("offline","idle"),bool(source))
                    if not source:continue
                    w.edit("plus",m.page_step,"offline","idle")
                    self.assertEqual(m.cells[0],first+.1)
                    w.revert("offline","idle")
                    self.assertEqual(m.cells,m.original)
                    self.assertEqual(w.raw,base)
                if source:self.assertEqual(w.maps[2].cells[0],117)

    def test_legacy_file_and_resave(self):
        w=self.example(Y730_HASH)
        legacy=dict(format="DidisTuningSuite.tables.v1",calibration=w.name,source="Fresh ORI",sha256=w.sha,
            changes=[dict(map="ign0",row=1,column=1,original=290,value=291),
                     dict(map="ign1",row=1,column=3,original=193,value=185),
                     dict(map="lambda1",row=1,column=1,original=117,value=118)])
        w.restore_draft(legacy,"offline","idle")
        self.assertEqual([w.maps[0].cells[0],w.maps[1].cells[2],w.maps[2].cells[0]],[29.1,18.5,118])
        self.assertEqual(json.loads(json.dumps(w.draft())),legacy)
        self.assertFalse(w.unsaved())
        for bad in (-1, True, 0.1, 65536, None):
            broken=json.loads(json.dumps(legacy))
            broken["changes"][1]["value"]=bad
            with self.assertRaises(ValueError):w.restore_draft(broken,"offline","idle")
            self.assertEqual(w.draft(),legacy)

    def test_desktop_save_and_reopen(self):
        from unittest.mock import Mock,patch
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from desktop import Desktop
        w=self.example(Y730_HASH)
        ui=Mock(ws=w,mode="offline",phase="idle")
        w.edit("plus",.1,"offline","idle")
        with TemporaryDirectory() as folder:
            dest=Path(folder)/"test.dts.json"
            with patch("desktop.filedialog.asksaveasfilename",return_value=str(dest)):
                Desktop.tuning_draft(ui)
            self.assertFalse(w.unsaved())
            self.assertEqual(json.loads(dest.read_text())["changes"][0]["value"],291)
            w.edit("plus",.1,"offline","idle")
            self.assertTrue(w.unsaved())
            with patch("desktop.filedialog.askopenfilename",return_value=str(dest)),patch("desktop.ask_dark",return_value=True):
                Desktop.tuning_draft(ui,True)
            self.assertFalse(w.unsaved())
            self.assertEqual(w.active.cells[0],29.1)
