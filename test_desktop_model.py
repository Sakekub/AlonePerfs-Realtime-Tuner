import math,unittest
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
if __name__=="__main__":unittest.main()
