import unittest
import os
from unittest.mock import Mock,patch
import hexdump as hx
import bin_export
from desktop import Desktop
from desktop_model import Workspace
from test_j040_mod_axes import sample,load


class HexdumpTests(unittest.TestCase):
    def test_layout_and_bounds(self):
        row=hx.row(16,b"\x00A\xff 123456789abcd")
        self.assertEqual(row[:8],"00000010")
        self.assertEqual(row[hx.ASCII_POS:hx.ASCII_POS+4],".A. ")
        for i,p in enumerate(hx.HEX_POS):
            self.assertEqual(hx.byte_at_column(p),i)
        self.assertEqual(hx.row_count(b"x"*17),2)
        self.assertEqual(hx.clamp_top(100,20,5),15)
        self.assertEqual(hx.parse_offset("0x10",17),16)
        for s in ("","-1","0x","11","D0G"):
            with self.assertRaises(ValueError):hx.parse_offset(s,17)
    def test_find(self):
        data=b"ABABA"
        self.assertEqual(hx.pattern("41 42 41","HEX"),b"ABA")
        self.assertEqual(hx.pattern("ABA","ASCII"),b"ABA")
        self.assertEqual(hx.find(data,b"ABA"),0)
        self.assertEqual(hx.find(data,b"ABA",0),2)
        self.assertEqual(hx.find(data,b"ABA",2),0)
        self.assertEqual(hx.find(data,b"ABA",0,True),2)
        self.assertEqual(hx.find(data,b"ABA",2,True),0)
        self.assertIsNone(hx.find(data,b"Z"))
        for s in ("","Z0","1","10x2"):
            with self.assertRaises(ValueError):hx.pattern(s,"HEX")
    def test_snapshot(self):
        w=load(sample());w.choose(2)
        w.select(0,1,0,1)
        p,k=hx.selected_map_offset(w)
        self.assertEqual((p,k),(w.active.offset+1,1))
        snap=hx.Snapshot.from_workspace(w)
        self.assertIsNone(snap.preview)
        w.edit("plus",1,"offline","idle")
        snap=hx.Snapshot.from_workspace(w)
        self.assertEqual(snap.changed,(p,))
        self.assertEqual(snap.preview,bin_export.prepare(w).image)
        self.assertNotEqual(snap.original[p],snap.preview[p])
        self.assertEqual(w.raw,snap.original)
        w.protected=True
        with self.assertRaises(ValueError):hx.Snapshot.from_workspace(w)
        with self.assertRaises(ValueError):hx.Snapshot.from_workspace(Workspace())
    def test_action_guards(self):
        w=load(sample())
        ui=Mock(ws=w,update_busy=False)
        ui.root.grab_current.return_value=None
        with patch("desktop.hexdump_ui.HexdumpWindow") as win,patch("desktop.messagebox") as msg:
            Desktop.open_hexdump(ui)
            win.assert_called_once()
            w.protected=True
            Desktop.open_hexdump(ui)
            msg.showinfo.assert_called_once()
            ui.update_idle.return_value=False
            Desktop.open_hexdump(ui)
            win.assert_called_once()

    @unittest.skipUnless(os.name=="nt","Windows native Hexdump smoke test")
    def test_native_viewer(self):
        import tkinter as tk
        import desktop,hexdump_ui,appearance
        root=tk.Tk()
        self.addCleanup(root.destroy)
        w=load(sample())
        w.choose(2);w.edit("plus",1,"offline","idle")
        app=Mock(root=root,ws=w,bin_path=None,prefs=appearance.normalize({}))
        errs=[]
        root.report_callback_exception=lambda *a:errs.append(a)
        v=hexdump_ui.HexdumpWindow(app,desktop)
        root.update()
        self.assertEqual(v.text.cget("state"),"disabled")
        v.query.set(w.name);v.search()
        self.assertEqual(v.data[v.selection:v.selection+v.length],w.name.encode("ascii"))
        v.goto_map()
        self.assertEqual(v.selection,w.active.offset)
        v.toggle_preview()
        self.assertEqual(v.data,bin_export.prepare(w).image)
        self.assertFalse(errs)
        v.win.destroy()
