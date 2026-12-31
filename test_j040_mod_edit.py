"""Reopen a modified J040, edit both ignition maps and export again."""
import json
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock,patch
import bin_export
import kp_editor
import kp_import as kp
from desktop import Desktop
from test_j040_mod_axes import sample,load
from test_kp_import import sample as kp_sample
from dataclasses import replace


class ModifiedIgnition(unittest.TestCase):
    def test_reopen_roundtrip(self):
        b=bytes(sample())
        w=load(b)
        expected=bytearray(b)
        for i in range(2):
            w.choose(i)
            m=w.active
            old=m.cells[0]
            self.assertEqual(m.page_step,.1)
            self.assertTrue(w.editable("offline","idle"))
            self.assertTrue(w.editable("hardware","idle"))
            self.assertFalse(w.editable("hardware","live"))
            self.assertFalse(w.editable("hardware","connecting"))
            self.assertFalse(w.editable("hardware","error"))
            w.edit("plus",.1,"offline","idle")
            struct.pack_into(">H",expected,m.offset,round(old*10)+1)
        doc=json.loads(json.dumps(w.draft()))
        copy=load(b)
        copy.restore_draft(doc,"offline","idle")
        self.assertEqual(copy.changes(),w.changes())
        with TemporaryDirectory() as td:
            dest=Path(td)/"edited.bin"
            export=bin_export.prepare(copy)
            self.assertEqual(export.image,expected)
            bin_export.write_new(export,dest)
            again=load(dest.read_bytes())
            self.assertEqual(again.bin_badge,"MOD BIN")
            again.choose(1)
            self.assertEqual(again.active.cells,w.active.cells)
            again.edit("plus",.1,"hardware","idle")
            struct.pack_into(">H",expected,again.active.offset,round(again.active.cells[0]*10))
            self.assertEqual(bin_export.prepare(again).image,expected)
            with self.assertRaises(ValueError):again.start_ram_sim("offline","idle")

    def test_native_and_kp_alias(self):
        w=load(bytes(sample()))
        p=kp.parse(kp_sample())
        entry=replace(p.maps[0],address=w.maps[1].offset,cols=20,rows=10,
                      width=2,order=2,factor=.1,signed=False)
        p=replace(p,maps=(entry,))
        binding=kp_editor.attach(w,p)
        w.choose(binding.targets[0])
        w.edit("plus",.1,"offline","idle")
        self.assertEqual(w.active.cells,w.maps[1].cells)
        self.assertEqual(bin_export.prepare(w).changed_bytes,1)
        before=bin_export.prepare(w).image
        old=w.draft()
        old["changes"]=[c for c in old["changes"] if c["map"].startswith("kp_")]
        reopened=load(bytes(sample()))
        kp_editor.attach(reopened,p)
        reopened.restore_draft(old,"offline","idle")
        self.assertEqual(bin_export.prepare(reopened).image,before)

    def test_status_text_matches_edit_permission(self):
        w=load(sample())
        ui=Mock(ws=w,phase="idle",mode="offline",prefs={"trace_delay_ms":0,"trace_enabled":True},
                last_cursor=None,trace_cells={})
        ui.jtrace.position.return_value=(None,"Disconnected")
        ui.points.canvas.return_value=None
        Desktop.j040_cursor(ui)
        self.assertIn("Local draft",ui.map_sub.config.call_args.kwargs["text"])
        ui.phase="live"
        ui.mode="hardware"
        Desktop.j040_cursor(ui)
        self.assertIn("Read only",ui.map_sub.config.call_args.kwargs["text"])

    def test_protection_and_menu(self):
        w=load(sample())
        ui=Mock(ws=w,phase="idle",mode="offline")
        self.assertTrue(Desktop.can_save_tuning_draft(ui))
        w.protected=True
        self.assertFalse(w.editable("offline","idle"))
        self.assertFalse(Desktop.can_save_tuning_draft(ui))
        with self.assertRaises(ValueError):bin_export.prepare(w)
        w.protected=False
        w.choose(2)
        self.assertTrue(w.editable("offline","idle"))
        self.assertTrue(Desktop.can_save_tuning_draft(ui))
