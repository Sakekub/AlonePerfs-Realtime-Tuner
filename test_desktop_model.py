import math,unittest,tempfile,hashlib,json
from pathlib import Path
import appearance, updater
from unittest.mock import patch
from desktop_model import Workspace,DEFS
from bench_probe import PROFILE_HASHES

class DesktopModelTests(unittest.TestCase):
    def test_demo_edit_undo(self):
        w=Workspace();self.assertEqual(len(w.maps),10)
        self.assertTrue(all(len(m.cells)==200 for m in w.maps))
        w.select(1,2,2,3);w.edit("plus",1)
        self.assertEqual(len(w.changes()),4);w.revert();self.assertEqual(w.changes(),[])
    def test_hardware_lock(self):
        w=Workspace()
        with self.assertRaises(ValueError):w.edit("plus",1,"hardware","live")
        with self.assertRaises(ValueError):w.edit("set",math.inf)
    def test_exact_hash_gate(self):
        w=Workspace()
        with self.assertRaises(ValueError):w.load(bytes(1048576))
        self.assertEqual(w.name,"Demo · Honda CAN")
        class Fake:
            def hexdigest(self):return PROFILE_HASHES["RNA-Y330"]
        with patch("desktop_model.hashlib.sha256",return_value=Fake()):w.load(bytes(1048576))
        self.assertEqual(len(w.maps),8)
        self.assertEqual(w.active.offset,81044)
        self.assertFalse(w.editable("demo","idle"))
        with self.assertRaises(ValueError):w.edit("set",1)
    def test_z530_recognized_no_guessed_maps(self):
        w=Workspace()
        class Fake:
            def hexdigest(self):return PROFILE_HASHES["RB7-Z530"]
        with patch("desktop_model.hashlib.sha256",return_value=Fake()):w.load(bytes(1048576))
        self.assertEqual(w.name,"37805-RB7-Z530");self.assertEqual(w.maps,[])
        self.assertFalse(w.editable("demo","idle"))
    def test_bounds_and_zero(self):
        w=Workspace();w.choose(0);w.select(0,0,0,0)
        w.edit("set",800);self.assertEqual(w.active.cells[0],255)
        w.edit("set",-10);self.assertEqual(w.active.cells[0],0)
        with self.assertRaises(ValueError):w.select(0,0,10,20)
    def test_interpolate_uses_axis_spacing_and_corners(self):
        w=Workspace();w.choose(0);w.select(0,9,2,11)
        w.paste_text("10\t90\t40\n90\t90\t90\n30\t90\t60")
        w.interpolate()
        self.assertEqual(w.active.cells[9:12],[10,20,40])
        self.assertEqual(w.active.cells[29:32],[20,30,50])
        self.assertEqual(w.active.cells[49:52],[30,40,60])
        w.revert();self.assertEqual(w.active.cells[10],90)
    def test_copy_paste_fill_and_atomic_validation(self):
        w=Workspace();w.choose(4);w.select(1,1,2,2)
        w.paste_text("0.93");self.assertEqual(w.copy_text(),"0.930\t0.930\n0.930\t0.930")
        before=w.active.cells[:]
        with self.assertRaises(ValueError):w.paste_text("1.0\tnan")
        self.assertEqual(w.active.cells,before)
        with self.assertRaises(ValueError):w.paste_text("1\t2\n3")
        with self.assertRaises(ValueError):w.interpolate("hardware","live")
    def test_save_reference_copy_only(self):
        w=Workspace()
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"reference.bin"
            with self.assertRaises(ValueError):w.save_bin_copy(path)
            class Fake:
                def hexdigest(self):return PROFILE_HASHES["RNA-Y330"]
            data=bytes(1048576)
            with patch("desktop_model.hashlib.sha256",return_value=Fake()):w.load(data)
            w.save_bin_copy(path);self.assertEqual(path.read_bytes(),data)
            w.active.cells[0]=1
            with self.assertRaises(ValueError):w.save_bin_copy(path)
    def test_preferences_roundtrip(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"prefs.json"
            appearance.save({"theme":"Dark","font":99,"accent":"invalid","plot":False},path)
            cfg=appearance.load(path);self.assertEqual(cfg["theme"],"Dark")
            self.assertEqual(cfg["font"],13);self.assertEqual(cfg["accent"],appearance.DEFAULT["accent"])
            self.assertFalse(cfg["plot"])
    def test_updater_selects_newer_only(self):
        self.assertEqual(updater.version_key("v0.3.0-build.7.1"),(0,3,0,7,1))
        self.assertIsNone(updater.version_key("latest"))
        with patch("updater.current_key",return_value=(0,3,0,7,1)),patch("updater._json",return_value=json.loads('[{"tag_name":"v0.3.0-build.7.2","draft":false,"assets":[{"name":"AlonePerfs_Realtime_Tuner_v0.3_Setup_x86.exe"},{"name":"SHA256SUMS.txt"}]},{"tag_name":"v9.0.0-build.1.1","draft":true,"assets":[]}]')):
            self.assertEqual(updater.find_update(),("v0.3.0-build.7.2","AlonePerfs_Realtime_Tuner_v0.3_Setup_x86.exe"))
    def test_update_hash(self):
        with tempfile.TemporaryDirectory() as d:
            exe=Path(d)/"installer.exe";exe.write_bytes(b"test")
            man=Path(d)/"SHA256SUMS.txt";man.write_text(hashlib.sha256(b"test").hexdigest()+"  installer.exe\n",encoding="ascii")
            self.assertEqual(updater.verify_download(exe,man),hashlib.sha256(b"test").hexdigest())
            exe.write_bytes(b"tampered")
            with self.assertRaises(ValueError):updater.verify_download(exe,man)

if __name__=="__main__":unittest.main()
