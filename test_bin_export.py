"""Offline BIN export tests use synthetic inputs only."""
from dataclasses import replace
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock,patch

import bin_export as be
from desktop import Desktop
from desktop_model import Workspace
import kp_import, kp_editor
from ori_library import indexed_import
from test_ascii_sw import example
from test_kp_import import sample


class BinExportTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.original = bytes(example("Y330"))
        self.ws = indexed_import(self.original)
        self.dest = self.root/"new.bin"

    def pack_ws(self):
        b = bytearray(1<<20)
        b[8:16] = bytes.fromhex("97 ff 00 01 01 f5 01 22")
        w = Workspace.file_info("37805-RNA-J040",b,hashlib.sha256(b).hexdigest(),None,"Example")
        pack = kp_import.parse(sample())
        a = replace(pack.maps[0],order=1,width=1,factor=1,decimals=0,signed=False)
        pack = replace(pack,maps=(a,replace(a,signed=True),replace(a,width=2,order=2),
            replace(a,width=4,order=5,rows=1,cols=1),
            replace(a,width=2,order=3,signed=True,address=12,rows=1),
            replace(a,factor=128,inverse=True,rows=1,cols=1)))
        kp_editor.attach(w,pack)
        w.kp_session=(w.sha,"sample.kp",pack)
        return w

    def test_exact_and_preserve_saved_draft(self):
        w=self.ws
        w.edit("plus",.1,"offline","idle")
        w.choose(2)
        w.edit("plus",1,"offline","idle")
        w.saved_edits=w.changes()
        expected=bytearray(self.original)
        expected[81045]+=1
        expected[76126]+=1
        out=be.prepare(w)
        self.assertEqual(out.changed_bytes,2)
        be.write_new(out,self.dest)
        self.assertEqual(self.dest.read_bytes(),expected)
        self.assertEqual(w.raw,self.original)
        self.assertFalse(w.unsaved())

    def test_mixed_width_and_byte_order(self):
        w=self.pack_ws()
        w.choose(5)
        w.edit("plus",.001,"offline","idle")
        w.choose(1)
        w.select(0,1,0,1)
        w.edit("set",-2,"offline","idle")
        w.choose(4)
        w.edit("set",-1234,"offline","idle")
        expected=bytearray(w.raw)
        expected[8:10]=bytes([150,254])
        expected[12:14]=(-1234).to_bytes(2,"little",signed=True)
        self.assertEqual(be.prepare(w).image,expected)
        w.revert("offline","idle")
        self.assertEqual(be.prepare(w).changed_bytes,2)
        w.choose(3)
        w.edit("set",0x12345678,"offline","idle")
        self.assertEqual(be.prepare(w).image[8:12],bytes.fromhex("78 56 34 12"))

    def test_inconsistent_alias_and_out_of_bounds(self):
        w=self.pack_ws()
        w.maps[0].cells[0]=150
        with self.assertRaisesRegex(ValueError,"overlapping"):be.prepare(w)
        w.maps[1].cells[0]=-103
        with self.assertRaisesRegex(ValueError,"conflicting"):be.prepare(w)
        self.ws.edit("plus",.1,"offline","idle")
        self.ws.active.offset=len(self.original)-1
        with self.assertRaisesRegex(ValueError,"outside"):be.prepare(self.ws)

    def test_save_as_exclusive(self):
        w=self.ws
        w.edit("plus",.1,"offline","idle")
        out=be.prepare(w)
        with self.assertRaises(ValueError):be.write_new(out,self.dest,self.dest)
        with self.assertRaises(ValueError):be.write_new(out,self.dest.with_suffix(".kp"))
        self.dest.write_bytes(b"preserve")
        with self.assertRaises(ValueError):be.write_new(out,self.dest)
        self.assertEqual(self.dest.read_bytes(),b"preserve")
        other=self.root/"other.bin"
        with patch("bin_export.os.fsync",side_effect=OSError("disk full")):
            with self.assertRaises(OSError):be.write_new(out,other)
        self.assertEqual(list(self.root.iterdir()),[self.dest])

    def test_reject_simulation_protected_unchanged_corrupt(self):
        for w in (Workspace(),self.ws):
            with self.assertRaises(ValueError):be.prepare(w)
        self.ws.edit("plus",.1,"offline","idle")
        for name,value in (("protected",True),("ram_sim",object()),("raw",bytes(1<<20)),("raw",b"short")):
            with patch.object(self.ws,name,value),self.assertRaises(ValueError):be.prepare(self.ws)

    def test_menu_action_and_idle_guard(self):
        w=self.ws
        w.edit("plus",.1,"offline","idle")
        ui=Mock(ws=w,inline=None,phase="live",drag=None,ori_queue=None,bin_path=self.root/"my.bin",update_busy=False)
        ui.points.drag=None
        with patch("desktop.filedialog.asksaveasfilename",return_value=str(self.dest)) as choose,patch("desktop.messagebox") as box:
            Desktop.export_edited_bin(ui)
            choose.assert_not_called()
            ui.phase="idle"
            Desktop.export_edited_bin(ui)
            self.assertEqual(choose.call_args.kwargs["initialfile"],"my_MOD_UNCHECKED.bin")
            box.showerror.assert_not_called()
            self.assertIn("Checksum",box.showinfo.call_args.args[1])
            self.assertEqual(self.dest.read_bytes(),be.prepare(w).image)
            self.assertTrue(w.unsaved())
            Desktop.export_edited_bin(ui)
            box.showerror.assert_called_once()
