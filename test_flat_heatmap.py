"""Flat numeric maps, empty samples and redraw after an edit."""
import unittest
from unittest.mock import patch
import desktop
from desktop import Desktop,heat_fill,heat_ink,hex_color
from ori_library import indexed_import
from test_rna_axes import fixture,draw
from rna_axes import LAYOUTS
from map_surface import highlight_color


def uniform_table(value=147):
    raw=fixture("Y730")
    base=LAYOUTS["37805-RNA-Y730"].lambda_base
    raw[base:base+200]=bytes([value])*200
    ws=indexed_import(raw)
    ws.choose(2)
    return ws


class FlatMapColors(unittest.TestCase):
    def test_numeric_tables_use_middle_of_palette(self):
        for palette,mid in (("Spectrum","#72dfad"),("Cool","#124457"),("Warm","#f7bb69")):
            with patch.object(desktop,"HEATMAP",palette):
                w=uniform_table()
                original=w.raw
                ui=draw(w)
                self.assertEqual(len(ui.grid_items),200)
                self.assertEqual({cell[3] for cell in ui.grid_items},{mid})
                self.assertNotEqual(mid,ui.map_colors.card)
                drawn=[kw for _,kw in ui.canvas.create_text.call_args_list if str(kw.get("tags","")).startswith("cell_")]
                self.assertEqual(len(drawn),200)
                self.assertEqual({item["text"] for item in drawn},{"147"})
                self.assertEqual({item["fill"] for item in drawn},{heat_ink()})
                self.assertEqual(w.raw,original)
                self.assertFalse(w.unsaved())

    def test_zero_is_data_and_missing_is_blank(self):
        self.assertEqual(heat_fill(0,0,0,"#17222d"),hex_color(.5))
        w=uniform_table(0)
        w.active.cells[0]=w.active.original[0]=None
        ui=draw(w)
        self.assertEqual(ui.grid_items[0][3],ui.map_colors.card)
        self.assertEqual(ui.grid_items[1][3],hex_color(.5))

    def test_edit_then_undo_and_full_repaint_agree(self):
        w=uniform_table()
        m=w.active
        ui=draw(w)
        ui.patch_grid=lambda *args:Desktop.patch_grid(ui,*args)
        ui.points.canvas.return_value=None
        ui.inline=None
        for op in ("plus","undo","minus","undo"):
            if op=="undo":w.revert("offline","idle")
            else:w.edit(op,1,"offline","idle")
            Desktop.paint_values(ui,m,{0},False)
            hues=[cell[3] for cell in ui.grid_items]
            self.assertEqual(hues,[cell[3] for cell in draw(w).grid_items])
            if op=="undo":self.assertEqual(set(hues),{hex_color(.5)})
            else:self.assertNotEqual(hues[0],hues[1])
        self.assertEqual(ui.active_changes,0)
        self.assertFalse(w.unsaved())

    def test_trace_uses_same_base(self):
        w=uniform_table()
        ui=draw(w)
        ui.prefs["trace_color"]="#f7ff36"
        ui.points.drag=ui.inline=None
        ui.trace_cells={(0,0):0}
        ui.canvas.create_rectangle.reset_mock()
        Desktop.paint_trace(ui,w.active,0,1)
        first=ui.canvas.create_rectangle.call_args_list[0].kwargs["fill"]
        self.assertEqual(first,highlight_color(hex_color(.5),"#f7ff36",.48)[0])
