"""SW first, ORI comparison, and immutable file identity. Synthetic bytes only."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock,patch
import ori_library as lib
import ori_features
from feature_ui import FeatureStrip,BIN_COLORS
from test_ascii_sw import example


class BinBadgeTests(unittest.TestCase):
    def setUp(self):
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.library=self.root/"workshop"
        self.data=bytes(example("Y330"))
        self.name="37805-RNA-Y330"
        self.digest=lib.f.sha(self.data)
        self.enterContext(patch.dict(lib.DEFS,{self.digest:(self.name,(81044,81484),76126)}))
        self.enterContext(patch.dict(lib.CATALOG,{self.name:self.digest}))
        self.file=self.root/"mentions-Y730.bin"
        self.file.write_bytes(self.data)
        self.changed=bytearray(self.data)
        self.changed[81045]+=1
        self.changed=bytes(self.changed)

    def inspect(self,b):
        return lib.open_candidate(self.library,b,self.file.name)

    def test_full_comparison_and_snapshot(self):
        lib.import_originals(self.library,self.file)
        r,w=self.inspect(self.data)
        self.assertEqual(w.bin_badge,"ORI BIN")
        self.assertIn("Identical",w.bin_note)
        self.assertEqual(w.active.cells[0],29.3)
        w.edit("plus",.1,"offline","idle")
        self.assertEqual(w.bin_badge,"ORI BIN")
        r,w=self.inspect(self.changed)
        self.assertEqual(r.reference,self.data)
        self.assertEqual(r.readback,self.changed)
        self.assertEqual(r.report["changed_bytes"],1)
        self.assertEqual(w.bin_badge,"MOD BIN")
        self.assertEqual(w.active.cells[0],29.4)
        self.assertTrue(w.matching_boot)
        w.edit("minus",.1,"offline","idle")
        self.assertEqual(w.active.cells[0],29.3)
        self.assertEqual(w.bin_badge,"MOD BIN")
        self.assertEqual(w.raw,self.changed)
        self.assertEqual(lib.lookup(self.library,self.name),self.data)
        w.close_bin()
        self.assertEqual(w.bin_badge,"")
        w.demo()
        self.assertEqual(w.bin_badge,"")

    def test_compare_outside_tables(self):
        lib.import_originals(self.library,self.file)
        r,w=self.inspect(self.data[:-1]+b"X")
        self.assertEqual(w.bin_badge,"MOD BIN")
        self.assertEqual(r.report["changed_bytes"],1)
        self.assertEqual(w.active.cells[0],29.3)

    def test_catalog_without_import(self):
        with patch.object(lib,"lookup",wraps=lib.lookup) as lookup:
            r,w=self.inspect(self.data)
            lookup.assert_called_once_with(self.library,self.name)
        self.assertEqual(w.bin_badge,"ORI BIN")
        self.assertIn("SHA-256",w.bin_note)
        r,w=self.inspect(self.changed)
        self.assertIsNone(r)
        self.assertEqual(w.bin_badge,"MOD BIN")
        self.assertTrue(w.indexed_sw)
        self.assertFalse(self.library.exists())

    def test_unmapped_is_not_a_mod(self):
        b=bytearray(self.data)
        b[0x1ca74:0x1ca82]=b"37805-RNA-Z999"
        r,w=self.inspect(b)
        self.assertEqual(w.name,"37805-RNA-Z999")
        self.assertEqual(w.bin_badge,"NO ORI")
        self.assertFalse(w.maps)
        self.assertIsNone(r)
        self.assertFalse(w.editable("offline","idle"))
        with self.assertRaises(ValueError):w.save_bin_copy(self.root/"copy.bin")

    def test_bad_slot_irrelevant_or_damaged_reference(self):
        with patch.object(lib,"lookup",side_effect=ValueError("Damaged archive")):
            r,w=self.inspect(self.changed)
        self.assertEqual(w.bin_badge,"MOD BIN")
        self.assertIsNone(r)
        self.assertIn("unavailable",w.bin_note)
        malformed=bytearray(self.changed);malformed[0xc738]^=1
        r,w=self.inspect(malformed)
        self.assertFalse(w.maps)
        self.assertIn("layout differs",w.table_status)
        self.assertEqual(w.bin_badge,"MOD BIN")
        lib.import_originals(self.library,self.file)
        _,w=self.inspect(b'X'+self.data[1:])
        self.assertEqual(w.bin_badge,"MOD BIN")
        self.assertFalse(w.maps)
        self.assertIn("Boot",w.table_status)

    def test_order_and_ambiguous_cannot_overwrite(self):
        with patch.object(lib,"lookup") as lookup:
            conflict=bytearray(self.data)
            conflict[0x1cdac:0x1cdba]=b"37805-RNA-Y730"
            with self.assertRaisesRegex(ValueError,"Conflicting"):self.inspect(conflict)
            lookup.assert_not_called()
        with self.assertRaises(ValueError):self.inspect(self.data[:-1])

    def test_badge_layout_and_cache(self):
        c=Mock(last=None,px=round,sw=self.name)
        c.small.measure.side_effect=lambda s:6*len(s)
        c.title.measure.side_effect=lambda s:7*len(s)
        c.title.metrics.return_value=16
        c.features=ori_features.Features("SW MATCH",("lambda","ignition"))
        for kind in ("ORI BIN","MOD BIN","NO ORI"):
            c.badge=kind
            c.create_text.reset_mock()
            FeatureStrip.redraw(c,860)
            calls=c.create_text.call_args_list
            self.assertEqual([a.kwargs["text"] for a in calls[:2]],[kind,self.name])
            self.assertEqual(calls[0].kwargs["fill"],BIN_COLORS[kind][1])
            self.assertEqual(calls[0].kwargs["tags"],"bin_badge")
        FeatureStrip.redraw(c,216)
        self.assertGreater(c.config.call_args.kwargs["height"],24)
