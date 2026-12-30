"""Local SW import regression with synthetic images, no private BINs."""
import json
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import Mock,patch

import ori_library as lib
import ori_features
from desktop_model import Workspace


def example(cal):
    b=bytearray(1<<20)
    b[0x674:0x682]=b"37805-RNA-Y310"
    if cal=="Y330":
        slot,desc,lam,first,second,base=0x1ca74,0xc738,0xbe88,81044,81484,76126
    else:
        slot,desc,lam,first,second,base=0x1cdac,0xc7a8,0xbef8,81364,81804,76446
    b[slot:slot+14]=("37805-RNA-"+cal).encode()
    for i,pos in enumerate([desc,desc+20,lam,lam+20,lam+40,lam+60,lam+84,lam+104]):
        start=[first,second][i] if i<2 else base+200*(i-2)
        struct.pack_into(">8sIII",b,pos,bytes.fromhex("14660a6666000000" if i<2 else "14660a6603000000"),
            (first-60,second-40)[i in (1,2,4,7)],first-20,start)
    struct.pack_into(">H",b,first,293)
    struct.pack_into(">H",b,second,361)
    b[base]=118
    return b


class AsciiSwTests(unittest.TestCase):
    def test_name_independent_and_stays_separate(self):
        with tempfile.TemporaryDirectory() as root:
            for cal in ("Y330","Y730"):
                raw=bytes(example(cal))
                with self.assertRaises(ValueError):Workspace().load(raw)
                with self.assertRaises(ValueError):lib.verified_name(raw)
                variant,w=lib.open_candidate(root,raw,"other-J040.bin")
                self.assertIsNone(variant)
                self.assertEqual(w.name,"37805-RNA-"+cal)
                self.assertTrue(w.indexed_sw)
                self.assertFalse(w.matching_boot)
                self.assertNotEqual(w.sha,w.layout_sha)
                self.assertEqual(ori_features.from_workspace(w).source,"SW MATCH")
                self.assertEqual((len(w.maps),w.active.cells[0],w.maps[1].cells[0],w.maps[2].cells[0]),(8,29.3,36.1,118))
                w.edit("plus",w.active.page_step,"offline","idle")
                self.assertEqual(w.active.cells[0],29.4)
                doc=json.loads(json.dumps(w.draft()))
                copy=lib.indexed_import(raw)
                copy.restore_draft(doc,"offline","idle")
                self.assertEqual(copy.active.cells[0],29.4)
                variant=bytearray(raw);variant[-1]=9
                with self.assertRaises(ValueError):lib.indexed_import(variant).restore_draft(doc,"offline","idle")
                self.assertEqual(w.raw,raw)
                with self.assertRaises(ValueError):w.save_bin_copy(Path(root)/"modified.bin")
                with self.assertRaises(ValueError):w.start_ram_sim("offline","idle")
                w.close_bin()
                self.assertFalse(w.indexed_sw)
            self.assertEqual(list(Path(root).iterdir()),[])

    def test_reject_stale_or_ambiguous_sw(self):
        b=example("Y330")
        b[0x674:0x682]=b"37805-RNA-Y730"
        self.assertEqual(lib.application_sw(b),"37805-RNA-Y330")
        b[0x1cdac:0x1cdba]=b"37805-RNA-Y730"
        with self.assertRaisesRegex(ValueError,"Conflicting"):lib.indexed_import(b)
        b[0x1ca74:0x1ca82]=bytes(14)
        with self.assertRaisesRegex(ValueError,"layout differs"):lib.indexed_import(b)
        b[0x1cdac:0x1cdba]=bytes(14)
        with self.assertRaisesRegex(ValueError,"No application"):lib.indexed_import(b)
        with self.assertRaises(ValueError):lib.application_sw(b[:-1])
        b[0x1bd54:0x1bd62]=b"37805-RNA-Y750"
        with self.assertRaisesRegex(ValueError,"Y750"):lib.indexed_import(b)

    def test_descriptor_changed_or_padded(self):
        for i in (0xc738,0xc74c+19,0xbe88+8,0xbef0+19):
            b=example("Y330");b[i]^=1
            with self.assertRaisesRegex(ValueError,"layout differs"):lib.indexed_import(b)
        b=example("Y730");b[:0x8000]=bytes(0x8000)
        with self.assertRaisesRegex(ValueError,"padded"):lib.indexed_import(b)

    def test_ctrl_o(self):
        from desktop import Desktop
        with tempfile.TemporaryDirectory() as root:
            path=Path(root)/"Y730.bin"
            path.write_bytes(example("Y330"))
            ui=Mock(ws=Workspace(),ori_root=root,family_choices={})
            with patch("desktop.filedialog.askopenfilename",return_value=str(path)),patch("desktop.messagebox.showerror") as error:
                Desktop.open_bin(ui)
                error.assert_not_called()
                ws,review=ui.enter_tuning.call_args.args
                self.assertEqual(ws.name,"37805-RNA-Y330")
                self.assertIsNone(review.reference)
                self.assertEqual(ui.mode,"offline")
                ui.switch_workspace.assert_called_with("Ignition",persist=False)
                path.write_bytes(bytes(1<<20))
                Desktop.open_bin(ui)
                error.assert_called_once()
                self.assertEqual(ui.enter_tuning.call_count,1)
