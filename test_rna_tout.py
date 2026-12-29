"""TOUT archive regression checks. No ECU image needed."""
from collections import Counter
import hashlib, struct, unittest
from desktop_model import Workspace, DEFS
import rna_tout as demo

class TOUTDemoTests(unittest.TestCase):
    def test_archived_values_and_axes(self):
        self.assertEqual(tuple(demo.BIN_SHA256),("Y330","Y710","Y730","Y750","Y820","Y830","Y840"))
        self.assertTrue(set(demo.BIN_SHA256.values()).isdisjoint(DEFS))
        self.assertEqual(Counter(demo.ORIGINS),dict(L=258,I=51,P=91))
        self.assertEqual(len(demo.TRIPLETS),400)
        w=Workspace()
        for profile,cal in demo.PROFILES.items():
            w.demo(profile)
            self.assertEqual(w.tout_cal,cal)
            self.assertIsNone(w.raw)
            self.assertIsNone(w.sha)
            self.assertFalse(w.changes())
            for m in w.maps[:2]:
                raw=struct.pack(">400H",*(round(x*1000) for x in m.cells))
                self.assertEqual(hashlib.sha256(raw).hexdigest(),"6057e16f9d23de7e4fec4d57b519c9258f04099d005fdf7323d8b22952a991b2")
                self.assertEqual((m.x[11],m.y[13],m.cells[271]),(3000,66.5,7.296))
                self.assertEqual(demo.cell_note(m,271),"TOUT median · 16 samples")
                self.assertEqual(demo.cell_note(m,122),"Interpolated")
                self.assertEqual(demo.cell_note(m,399),"P3 model")
            with self.assertRaises(ValueError):w.save_bin_copy("forbidden.bin")

    def test_independent_cams_undo_and_blank_profiles(self):
        w=Workspace()
        w.demo("RNA-Y330 SD PW")
        w.select(13,11,13,11)
        w.edit("set",1.5)
        self.assertEqual(demo.cell_note(w.active,271),"Edited in demo")
        self.assertEqual(w.maps[1].cells[271],7.296)
        w.revert()
        self.assertFalse(w.changes())
        w.edit_axes([490]+w.active.x[1:],w.active.y)
        self.assertEqual(demo.cell_note(w.active,271),"Demo axes changed")
        self.assertEqual(w.maps[1].x[0],500)
        w.choose(2)
        self.assertIsNone(w.tout_cal)
        for name in ("RNA-Y330 blank","RB7-Z530 SD PW"):
            w.demo(name)
            self.assertFalse(w.tout_cal)
            self.assertEqual(w.active.cells,[0.]*400)

    def test_unknown_files_never_classified(self):
        for data in (b"",bytes(1048576)):
            self.assertIsNone(demo.identify(data))
            with self.assertRaises(ValueError):Workspace().load(data)
