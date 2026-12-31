"""Offline precision checks. No firmware or USB device required."""
from dataclasses import replace
import json
import unittest
from unittest.mock import Mock, patch
from desktop import Desktop
from desktop_model import Workspace
from test_kp_import import sample
from test_rna_axes import draw, labels
import kp_editor
import kp_import as kp
import kp_ui


class DisplayTests(unittest.TestCase):
    def setUp(self):
        self.pack = kp.parse(sample())
        self.u8 = replace(self.pack.maps[0],width=1,order=1,factor=1,signed=False,unit="",decimals=6)
        self.raw = bytes.fromhex("03e8 07d0 0028 0050 97ff 8000 01f5 0122")

    def opened(self,*maps):
        pack = replace(self.pack,maps=maps)
        w = Workspace.file_info("37805-RNA-J040",self.raw,"demo",None,"Test")
        kp_editor.attach(w,pack)
        w.kp_session = w.sha,"sample.kp",pack
        return w

    def test_mixed_bytes_and_signed_word_aliases(self):
        word = replace(self.u8,width=2,order=2)
        w = self.opened(self.u8,replace(self.u8,signed=True),word,replace(word,order=3))
        self.assertEqual(w.active.cells,[151,255,128,0])
        self.assertEqual(w.maps[1].cells,[-105,-1,-128,0])
        self.assertEqual(labels(draw(w),"cell_0"),["151"])
        w.select(0,1,0,1)
        w.edit("set",254,"offline","idle")
        self.assertEqual(w.active.cells,[151,254,128,0])
        self.assertEqual(w.maps[1].cells,[-105,-2,-128,0])
        self.assertEqual(w.maps[2].cells,[0x97fe,0x8000,501,290])
        self.assertEqual(w.maps[3].cells,[0xfe97,0x0080,0xf501,0x2201])
        self.assertEqual(w.raw,self.raw)
        w.revert("offline","idle")
        self.assertFalse(w.changes())

    def test_format_grid_and_browser(self):
        for entry,expected in [
            (self.u8,"151"),(replace(self.u8,signed=True),"-105"),
            (replace(self.u8,factor=.1),"15.1"),
            (replace(self.u8,factor=128,inverse=True,rows=1),"0.848"),
            (replace(self.u8,width=2,order=2,address=14,cols=1,rows=1,factor=.1),"29.0"),
            (replace(self.u8,width=2,order=2,address=12,rows=1,factor=.004881),"2.445"),
        ]:
            with self.subTest(expected=expected):
                w=self.opened(entry)
                ui=draw(w)
                self.assertEqual(labels(ui,"cell_0"),[expected])
                Desktop.show_selection_value(ui)
                view=kp.preview(w,entry)
                self.assertIn(f"Raw {view.raw[0]} ",ui.selection.config.call_args.kwargs["text"])
                browser=Mock(pack=w.kp_session[2],current=0,view=view,source=w)
                with patch("tkinter.font.Font") as font:
                    font.return_value.measure.return_value=30
                    font.return_value.metrics.return_value=16
                    for raw in (True,False):
                        browser.raw=raw
                        browser.canvas.create_text.reset_mock()
                        kp_ui.Browser.draw(browser)
                        calls=browser.canvas.create_text.call_args_list
                        self.assertEqual(calls[-len(view.raw)].kwargs["text"],str(view.raw[0]) if raw else expected)

    def test_precision_is_not_persisted_from_preview(self):
        entry=replace(self.u8,width=2,order=2,rows=1,address=12,factor=.0006)
        w=self.opened(entry)
        self.assertEqual(w.copy_text(),"0.300600")
        ui=draw(w)
        self.assertEqual(labels(ui,"cell_0"),["0.301"])
        ui.mode,ui.phase="offline","idle"
        with patch("desktop.tk.Entry") as constructor:
            Desktop.begin_inline(ui,None)
            field=constructor.return_value
            field.insert.assert_called_once_with(0,"0.301")
            field.get.return_value="0.301"
            Desktop.commit_inline(ui,0,1)
            self.assertFalse(w.changes())
            field.get.return_value="0.3012"
            Desktop.commit_inline(ui,0,0)
        self.assertEqual(w.active.kp_codec.raw(w.active.cells[0]),502)
        new=self.opened(entry)
        new.restore_draft(json.loads(json.dumps(w.draft())),"offline","idle")
        self.assertEqual(new.active.cells[0],.3012)
        self.assertEqual(new.copy_text(),"0.301200")

    def test_filter_width_and_axis(self):
        p=replace(self.pack,maps=(self.u8,self.pack.maps[1]))
        for query,index in [("8-bit",0),("8bit",0),("16-bit",1)]:
            self.assertEqual(p.groups(query)[0].indices,(index,))
        self.assertEqual([kp.display(n) for n in (None,500,23.94,1.12345,-.00001)],["—","500","23.94","1.123","0"])
