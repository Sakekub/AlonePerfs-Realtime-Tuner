"""Offline regression of the normal editor without Tk or workshop firmware."""
import struct
import unittest
from unittest.mock import Mock
from test_ascii_sw import example
from map_surface import SurfaceMesh
from map_log import trace_axes,trace_cell
from desktop import Desktop
from ori_library import indexed_import
from rna_axes import LAYOUTS


def fixture(cal):
    raw=example(cal)
    layout=LAYOUTS["37805-RNA-"+cal]
    for i,start in enumerate(layout.rpm):
        struct.pack_into(">20H",raw,start,*(500+50*i+k*250 for k in range(20)))
    struct.pack_into(">10H",raw,layout.load,1000,1800,2300,3000,4000,5000,6000,7000,7300,10000)
    return raw


def draw(w):
    font=Mock()
    font.measure.side_effect=lambda t:7*len(t)
    font.metrics.return_value=14
    ui=Mock(ws=w,view="2D",prefs={"cell_zoom":100,"cell_font":10},table_fonts={10:font},axis_font=font)
    ui.root.tk.call.return_value=4/3
    ui.map_log.page=None
    ui.canvas.winfo_width.return_value=1320
    ui.canvas.winfo_height.return_value=500
    ui.map_colors.card="#122232";ui.map_colors.accent="#276499"
    ui.map_colors.line="#203545";ui.map_colors.fg="#ffffff";ui.map_colors.muted="#c1c4ca"
    Desktop.draw_map(ui)
    return ui


def labels(ui,tag):
    return [a.kwargs["text"] for a in ui.canvas.create_text.call_args_list if a.kwargs.get("tags")==tag]


class RnaAxisTests(unittest.TestCase):
    def test_each_map_reads_its_bank(self):
        for cal in ("Y330","Y730"):
            b=fixture(cal)
            w=indexed_import(b)
            for index,first in enumerate((500,550,550,500,550,500,500,550)):
                w.choose(index)
                m=w.active
                self.assertTrue(m.bin_axes)
                self.assertEqual((m.x[0],m.y[-1]),(first,133.0))
                self.assertEqual(trace_cell(trace_axes(w),first,133.0),(9,0))
                self.assertIsNone(trace_cell(trace_axes(w),first,134.0))
                self.assertFalse(w.changes())
                self.assertEqual(w.raw,b)
                self.assertEqual((m.original_x,m.original_y),(m.x,m.y))
                self.assertFalse(getattr(m,"j040",False))

    def test_grid_and_csv(self):
        w=indexed_import(fixture("Y330"))
        for i in (0,1,2,7):
            w.choose(i)
            ui=draw(w)
            self.assertEqual(labels(ui,"axis_corner"),["kPa / rpm"])
            self.assertEqual(labels(ui,"axis_rpm"),[f"{v:g}" for v in w.active.x])
            self.assertEqual(labels(ui,"axis_load"),[f"{v:g}" for v in w.active.y])
            Desktop.export_map(ui)
            csv=ui.export_csv.call_args.args[1]
            self.assertEqual(csv[0][1:],w.active.x)
            self.assertEqual([r[0] for r in csv[1:]],w.active.y)

    def test_bad_rpm_keeps_other_bank_working(self):
        b=fixture("Y730")
        struct.pack_into(">H",b,LAYOUTS["37805-RNA-Y730"].rpm[0]+2,500)
        w=indexed_import(b)
        self.assertIsNone(trace_axes(w))
        self.assertEqual(labels(draw(w),"axis_corner"),["INDEX"])
        w.choose(1)
        self.assertEqual(trace_axes(w)[0][0],550)
        self.assertFalse(w.changes())

    def test_bad_shared_load_does_not_invent_axes(self):
        b=fixture("Y330")
        struct.pack_into(">H",b,LAYOUTS["37805-RNA-Y330"].load+18,6000)
        w=indexed_import(b)
        self.assertFalse(any(m.bin_axes for m in w.maps))
        self.assertFalse(w.unsaved())

    def test_nonuniform_3d(self):
        w=indexed_import(fixture("Y330"))
        m=w.active
        v=SurfaceMesh(m.cells,10,20,*trace_axes(w)).vertices
        self.assertAlmostEqual(v[1,0][1]-v[0,0][1],(23.94-13.3)/(133-13.3))
        self.assertAlmostEqual(v[0,1][0]-v[0,0][0],1.5/19)
