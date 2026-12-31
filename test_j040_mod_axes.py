"""J040 modified ignition uses local axes and offline edits without ORI privileges."""
import struct
import tempfile
import unittest
from desktop import Desktop
from j040_trace import ID, RPM, PB, Tracker, AXES
from map_log import trace_axes
from ori_library import open_candidate
from test_ascii_sw import example
from test_rna_axes import draw,labels


def sample():
    b=example("Y730")
    b[0x1cdac:0x1cdba]=ID.encode()
    struct.pack_into(">20H",b,0x13d98,*RPM[:-1],7800)
    struct.pack_into(">20H",b,0x13f64,*RPM[:-1],8100)
    struct.pack_into(">10H",b,0x13dc0,*PB[:-1],12000)
    return b


def load(b):
    with tempfile.TemporaryDirectory() as td:
        return open_candidate(td,b,"sample.bin")[1]


class J040Comparison(unittest.TestCase):
    def test_edited_axes_from_selected_bin(self):
        raw=sample()
        w=load(raw)
        self.assertEqual(w.bin_badge,"MOD BIN")
        self.assertEqual(len(w.maps),8)
        for i,end in enumerate((7800,8100,8100,7800,8100,7800,7800,8100)):
            w.choose(i)
            m=w.active
            self.assertEqual((m.x[-1],m.y[-1]),(end,159.6))
            self.assertEqual(trace_axes(w),(tuple(m.x),tuple(m.y)))
            ui=draw(w)
            self.assertEqual(labels(ui,"axis_corner"),["kPa / rpm"])
            self.assertEqual(labels(ui,"axis_rpm")[-1],str(end))
            self.assertEqual(labels(ui,"axis_load")[-1],"159.6")
            Desktop.export_map(ui)
            csv=ui.export_csv.call_args.args[1]
            self.assertEqual((csv[0][-1],csv[-1][0]),(end,159.6))
            self.assertTrue(w.editable("offline","idle"))
            self.assertFalse(w.editable("hardware","live"))
        self.assertEqual((w.maps[0].cells[0],w.maps[1].cells[0]),(29.3,36.1))
        self.assertFalse(w.unsaved())
        self.assertEqual(w.raw,raw)
        with self.assertRaises(ValueError):w.start_ram_sim("offline","idle")

    def test_position_uses_selected_map(self):
        w=load(sample())
        t=Tracker()
        t.active=True
        t.samples.append((1,(8000,140)))
        self.assertIsNone(t.position(1,0,True,trace_axes(w))[0])
        w.choose(1)
        self.assertEqual(t.position(1,0,True,trace_axes(w))[0],(9,19))
        self.assertIsNone(t.position(1,0,True,AXES)[0])

    def test_invalid_bank_uses_indices_no_physical_trace(self):
        b=sample()
        struct.pack_into(">H",b,0x13d98+2,500)
        w=load(b)
        self.assertEqual(len(w.maps),8)
        self.assertFalse(w.editable("offline","idle"))
        self.assertIsNone(trace_axes(w))
        ui=draw(w)
        self.assertEqual(labels(ui,"axis_corner"),["INDEX"])
        Desktop.export_map(ui)
        self.assertEqual(ui.export_csv.call_args.args[1][0][0],"row")
        w.choose(1)
        self.assertEqual(trace_axes(w)[0][-1],8100)

    def test_damaged_layout_cannot_supply_coordinates_or_tables(self):
        for offset,reason in ((0xc7a8,"header"),(0xbf60+18,"pointer")):
            b=sample()
            b[offset]^=1
            w=load(b)
            self.assertFalse(w.maps)
            self.assertIn(reason,w.table_status)
