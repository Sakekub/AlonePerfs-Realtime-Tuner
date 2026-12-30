"""Local-only table editing and display regression tests with synthetic data."""
import unittest
from unittest.mock import patch
from desktop_model import Workspace
from tuning_channels import display_sample
import j040_trace as j


class IgnitionDraft(unittest.TestCase):
    def setUp(self):
        w=self.ws=Workspace()
        j.open_live(w)
        w.choose(1)
        w.active.cells[6]=w.active.original[6]=4.5
        live=j.maps()
        tables=[live[0],j.ignition(0,[201]*200,0),j.ignition(1,[305]*200,400),*live[1:]]
        with patch.object(j,"maps",return_value=tables):
            self.assertTrue(j.attach_original(w,b"fixture"))

    def test_edit_and_reconnect(self):
        w=self.ws
        self.assertEqual(w.active.name,"Ignition Low")
        self.assertEqual(w.maps[3].cells[6],4.5)
        for i,value in [(1,20.1),(2,30.5)]:
            w.choose(i)
            self.assertEqual((w.active.unit,w.active.page_step,w.active.cells[0]),("°",.1,value))
            w.edit("plus",.1,"hardware","live")
            self.assertEqual(w.active.cells[0],round(value+.1,1))
        before=w.draft()
        self.assertTrue(j.open_live(w))
        self.assertEqual(before,w.draft())
        self.assertFalse(j.attach_original(w,b"other"))
        self.assertEqual(w.raw,b"fixture")
        w.revert("offline","idle")
        self.assertEqual(w.active.cells[0],30.5)
        w.choose(0)
        w.restore_draft(before,"hardware","live")
        self.assertEqual(w.draft(),before)
        self.assertFalse(w.unsaved())

    def test_locks(self):
        w=self.ws
        for index in (0,3,4):
            w.choose(index)
            self.assertFalse(w.editable("hardware","live"))
            w.choose(1)
            with self.assertRaises(ValueError):w.apply_many({index:{0:1}},"offline","idle")
        w.edit("plus",.1,"offline","idle")
        for key,v in (("ignA",20.15),("ignLive",12),("lambdaLive",1)):
            doc=w.draft()
            doc["changes"][0].update(map=key,value=v)
            with self.assertRaises(ValueError):w.restore_draft(doc,"offline","idle")
            self.assertEqual(w.active.cells[0],20.2)
        with self.assertRaises(ValueError):j.maps(b"wrong")
        with self.assertRaises(ValueError):w.save_bin_copy(None)

    def test_stopped_loop_is_display_only(self):
        for rpm,status,expected in ((0,"0x00","OFF"),(800,"0x00","0x00"),(None,"0x00","0x00"),
                                    (0,None,None),(0,"OPEN","OPEN"),(950,"CLOSED","CLOSED")):
            data=dict(rpm=rpm,loop=status)
            self.assertEqual(display_sample(data)["loop"],expected)
            self.assertEqual(data["loop"],status)
