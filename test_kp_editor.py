"""Offline integration fixtures only. No firmware, adapter or personal MapPack."""
from dataclasses import replace
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock,patch

import kp_editor
import kp_import
import kp_ui
from desktop import Desktop
from desktop_model import Workspace
from test_kp_groups import grouped
from test_rna_axes import draw,labels


class EditorTests(unittest.TestCase):
    def setUp(self):
        self.pack=kp_import.parse(grouped(859))
        self.raw=bytes.fromhex("03e8 07d0 0028 0050 0172 0000 ffe7 011b")
        self.ws=self.opened()

    def opened(self,pack=None):
        ws=Workspace.file_info("37805-RNA-J040",self.raw,"test123",None,"Test")
        pack=pack or self.pack
        kp_editor.attach(ws,pack)
        ws.kp_session=(ws.sha,"demo.kp",pack)
        return ws

    def test_group_opens_real_grid(self):
        w=self.ws
        ui=Mock(ws=w,inline=None,mode="offline",phase="idle",map_focus=False,
                prefs={"active_page":"Ignition"},view="2D")
        ui.points.drag=None
        ui.nav.selection.return_value=("kp1",)
        ui.open_kp_table.side_effect=lambda i:Desktop.open_kp_table(ui,i)
        Desktop.select_map(ui)
        ui.browse_kp.assert_not_called()
        ui.switch_workspace.assert_called_once_with("Tuning",persist=False)
        ui.draw_map.assert_called_once()
        self.assertEqual(w.active.kp_number,1)
        self.assertEqual(w.active.kp_folder,"Fuel")
        self.assertEqual(w.active.cells,[37,0,-2.5,28.3])
        self.assertEqual(labels(draw(w),"axis_corner"),["kPa / rpm"])
        ui.step.set.assert_called_once_with("0.1")

    def test_undo_alias_and_modes(self):
        w=self.ws
        self.assertFalse(w.editable("hardware","live"))
        self.assertTrue(w.editable("hardware","idle"))
        self.assertFalse(w.editable("offline","connecting"))
        w.edit("plus",.1,"offline","idle")
        w.choose(1)
        self.assertEqual(w.active.cells[0],37.1)
        w.paste_text("38.5\t10.1","offline","idle")
        self.assertEqual(w.maps[0].cells[:2],[38.5,10.1])
        w.revert("offline","idle")
        self.assertEqual(w.maps[0].cells[0],37.1)
        w.revert("offline","idle")
        self.assertFalse(w.unsaved())
        self.assertEqual(w.raw,self.raw)
        with self.assertRaises(ValueError):w.save_bin_copy("forbidden.bin")

    def test_draft_file_and_pack_identity(self):
        w=self.ws
        w.edit("plus",.1,"offline","idle")
        doc=json.loads(json.dumps(w.draft()))
        self.assertEqual(doc["kp_sha256"],self.pack.digest)
        with TemporaryDirectory() as folder:
            ui=Mock(ws=w,mode="offline",phase="idle",inline=None)
            dest=Path(folder)/"draft.dts.json"
            with patch("desktop.filedialog.asksaveasfilename",return_value=str(dest)):
                Desktop.tuning_draft(ui)
            self.assertEqual(json.loads(dest.read_text()),doc)
            ui.ws=self.opened()
            with patch("desktop.filedialog.askopenfilename",return_value=str(dest)):
                Desktop.tuning_draft(ui,True)
            self.assertEqual(ui.ws.changes(),w.changes())
            self.assertFalse(ui.ws.unsaved())
        for key in ("sha256","kp_sha256"):
            with self.assertRaises(ValueError):self.opened().restore_draft(dict(doc,**{key:"wrong"}),"offline","idle")
        doc["changes"].pop()
        fresh=self.opened()
        with self.assertRaises(ValueError):fresh.restore_draft(doc,"offline","idle")
        self.assertFalse(fresh.changes())

    def test_reciprocal_step_and_unrelated_pack(self):
        a=replace(self.pack.maps[0],factor=128,width=1,order=1,signed=False,inverse=True,address=8,rows=1,cols=1)
        w=self.opened(replace(self.pack,maps=(a,)))
        self.assertTrue(w.edit("minus",.001,"offline","idle"))
        self.assertEqual(w.active.cells,[64])
        before=w.changes()
        with self.assertRaises(ValueError):kp_editor.attach(w,replace(self.pack,digest="different"))
        self.assertEqual(before,w.changes())
        self.assertEqual(w.raw,self.raw)

    def test_no_protected_range_or_synthetic_bin(self):
        w=Workspace()
        self.assertIsNone(kp_editor.attach(w,self.pack))
        w=Workspace.file_info("37805-RNA-J040",self.raw,"a",None,"Test")
        w.protected=True
        with self.assertRaises(ValueError):kp_editor.attach(w,self.pack)
        self.assertEqual(w.maps,[])
        self.assertIsNone(w.kp_binding)
