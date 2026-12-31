"""Offline import tests. Package tests run only inside a private copy."""
from pathlib import Path
import tempfile,unittest
from unittest.mock import Mock,patch
from desktop import Desktop
from desktop_model import Workspace
from ori_library import open_candidate
from test_ascii_sw import example



class SpeedDensityTests(unittest.TestCase):
    def test_open_only_offers_bin_and_keeps_draft_on_unsupported_file(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/"example.dat"
            p.write_bytes(example("Y330"))
            ui=Mock(ws=Workspace(),ori_root=td,family_choices={})
            ui.ws.edit("plus",1)
            before=ui.ws.changes()
            with patch("desktop.filedialog.askopenfilename",return_value=str(p)) as ask,patch("desktop.messagebox.showerror") as error:
                Desktop.open_bin(ui)
                self.assertEqual(ask.call_args.kwargs["filetypes"],[("Firmware BIN","*.bin")])
                error.assert_called_once()
                ui.enter_tuning.assert_not_called()
                self.assertTrue(before)
                self.assertEqual(ui.ws.changes(),before)

    def test_sw_match_alone_cannot_enable_sd(self):
        with tempfile.TemporaryDirectory() as td:
            w=open_candidate(td,example("Y330"),"Speed_Density.bin")[1]
            self.assertFalse(w.sd_model)
            self.assertFalse(any(m.id.startswith("pw") for m in w.maps))
