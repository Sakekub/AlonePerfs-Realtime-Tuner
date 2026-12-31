"""Synthetic KP records only. No customer maps or firmware are needed."""
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import Mock,patch
from pathlib import Path
import struct
import sys
import tempfile
import unittest
import zlib

import kp_import as kp
import kp_ui


def sample(version=859):
    modern = version == 859
    def string(text):
        return struct.pack("<I",len(text))+text+(b"" if modern else b"\0")
    def axis(unit,address):
        return (string(b"axis")+bytes(12 if modern else 0)+string(unit)
                +struct.pack("<ddIIII",1,0,1,address,2,2)+bytes(71 if modern else 35))
    record = (bytes(5)+string(b"note")+bytes(17 if modern else 1)+string(b"Test curve")
              +bytes(12 if modern else 0)+struct.pack("<6I",4,2,2,2,10,2)+string(b"test")
              +bytes(113 if modern else 57)+bytes([0,1,0,0])+struct.pack("<5I",2,2,0,0,1)
              +string(b"Value")+string(b"deg")+struct.pack("<ddII",0.1,0,8,16)
              +bytes(36 if modern else 32)+axis(b"rpm",0)+axis(b"kPa",4)
              +bytes(77)+b"\1\1\1"+bytes(72 if modern else 0))
    payload = struct.pack("<BI",0,2)+record+record
    stream = zlib.compress(payload)[2:-4]
    directory = struct.pack("<4s5H3I2H",b"PK\3\4",20,0,8,0,0,zlib.crc32(payload),
                            len(stream),len(payload),6,0)+b"intern"+stream
    data = bytearray(kp.MAGIC+bytes(80)+string(b"37805-RNA-J040.kp")+directory)
    struct.pack_into("<II",data,16,version,len(data))
    return bytes(data)


class TestKP(unittest.TestCase):
    def setUp(self):
        self.data = sample()
        self.pack = kp.parse(self.data)
        self.entry = self.pack.maps[0]
        self.ws = SimpleNamespace(raw=struct.pack(">4H4h",1000,2000,40,80,370,0,-25,283),
                                  name="37805-RNA-J040",protected=False,maps=[],sha="first")

    def test_both_formats(self):
        for version in (292,859):
            pack = kp.parse(sample(version))
            self.assertEqual(len(pack.maps),2)
            result = kp.preview(self.ws,pack.maps[1])
            self.assertEqual(result.values,(37.0,0.0,-2.5,28.3))
            self.assertEqual((result.x,result.y),((1000,2000),(40,80)))
            self.assertEqual(kp.display(result.values[0],1),"37.0")

    def test_reciprocal_and_little_endian(self):
        v = kp.preview(self.ws,replace(self.entry,inverse=True,factor=128))
        self.assertAlmostEqual(v.values[0],128/370)
        self.assertIsNone(v.values[1])
        self.assertEqual(kp.numbers(b"\x01\x02",0,1,3,2),(513,))
        self.assertEqual(kp.numbers(b"\x80",0,1,1,1,True),(-128,))

    def test_no_read_outside_bin(self):
        with self.assertRaises(ValueError):
            kp.preview(self.ws,replace(self.entry,address=12))
        axis = replace(self.entry.x,address=100000)
        self.assertEqual(kp.axis_labels(axis,2,self.ws.raw),((1,2),"Index"))

    def test_protected_only_matches_known_table(self):
        self.ws.protected = True
        with self.assertRaises(ValueError):
            kp.preview(self.ws,self.entry)
        self.ws.maps.append(SimpleNamespace(offset=8,cols=2,rows=2,bits="16-bit BE",log_axes=None))
        v = kp.preview(self.ws,self.entry)
        self.assertEqual(v.match,0)
        self.assertEqual(v.x_unit,"Index")
        with self.assertRaises(ValueError):
            kp.preview(self.ws,replace(self.entry,address=0))

    def test_wrong_id_and_corruption(self):
        with self.assertRaises(ValueError):
            kp.check_project(self.pack,"user.kp","37805-RNA-Y730")
        self.assertTrue(kp.check_project(self.pack,"user.kp",self.ws.name))
        for data in (self.data[:-2],bytes(180),self.data[:-3]+b"xyz",
                     self.data.replace(b"intern",b"config"),self.data[:16]+bytes(4)+self.data[20:]):
            with self.assertRaises(ValueError):
                kp.parse(data)

    def test_import_failure_keeps_session(self):
        from desktop_model import Workspace
        ui = Mock(ws=Workspace.file_info(self.ws.name,self.ws.raw,self.ws.sha,None,"Test"))
        with tempfile.TemporaryDirectory() as d,patch("kp_ui.Browser") as browser,patch("kp_ui.messagebox.showerror") as error:
            path = Path(d)/"test.kp"
            path.write_bytes(self.data)
            with patch("kp_ui.filedialog.askopenfilename",return_value=str(path)):
                kp_ui.choose(ui,Mock())
                session = kp_ui.current(ui.ws)
                self.assertEqual(session[2],self.pack)
                path.write_bytes(b"broken")
                kp_ui.choose(ui,Mock())
                error.assert_called_once()
                self.assertIs(kp_ui.current(ui.ws),session)
                browser.assert_not_called()
                ui.open_kp_table.assert_called_once_with(0)
                ui.ws.sha = "new"
                self.assertIsNone(kp_ui.current(ui.ws))


    @unittest.skipUnless(sys.platform == "win32", "Windows Tk integration")
    def test_native_map_browser(self):
        import desktop
        root = desktop.tk.Tk()
        self.addCleanup(root.destroy)
        root.update()
        self.ws.sd_model = False
        app = Mock(root=root,ws=self.ws,prefs={"theme":"Dark"})
        with patch.object(desktop, "titlebar_theme"):
            win = kp_ui.Browser(app,desktop,"demo.kp",self.pack)
            root.update()
            self.assertEqual(win.view.raw[0],370)
            self.assertEqual(win.view.values[0],37.0)
            win.toggle_raw()
            self.assertTrue(win.raw)
            win.query.set("no matches")
            self.assertEqual(win.indices,[])
            win.query.set("curve")
            self.assertEqual(len(win.indices),2)
            win.win.destroy()


if __name__ == "__main__":
    unittest.main()
