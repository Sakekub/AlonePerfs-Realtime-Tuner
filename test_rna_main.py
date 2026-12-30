import csv
import io
from unittest import TestCase
from unittest.mock import Mock,patch
from rna_main import CODES, GROUPS, IMMO, EVAP, O2, EGR, Summary, report
from rna_main_ui import MainReview
from test_flash_preflight import fixture
import flash_preflight as f
from rna_signals import LAYOUT

class MainTests(TestCase):
    def setUp(self):
        profile, raw=fixture()
        self.enterContext(patch.dict(f.PROFILES, {"RNA-Y330":profile}))
        _,_,start,end,_=LAYOUT[profile.cal_id]
        blob=bytearray(raw)
        blob[start:end]=bytes(end-start)
        words=bytes.fromhex("0137 0401 0401 0443 0101 0138")
        blob[start:start+len(words)]=words
        self.s=Summary.read(bytes(blob))

    def test_sample_categories(self):
        self.assertEqual([len(CODES[g]) for g in GROUPS],[6,14,5,0])
        self.assertEqual(self.s.stats(O2),(2,2))
        self.assertEqual(self.s.stats(EGR),(1,2))
        self.assertEqual(self.s.stats(EVAP),(1,1))
        self.assertIsNone(self.s.stats(IMMO))
        self.assertNotIn("P0101",self.s.counts)

    def test_no_dtc_inferred_for_immo(self):
        content=report([self.s]).decode("utf-8-sig")
        self.assertNotRegex(content.lower(),"0x|address|offset|location|position_in_file")
        rows=list(csv.DictReader(io.StringIO(content)))
        self.assertEqual(len(rows),26)
        self.assertEqual(rows[-1]['group'],IMMO)
        self.assertFalse(rows[-1]['dtc'] or rows[-1]['word_matches'])
        self.assertEqual(set(r['vehicle_tested'] for r in rows),{'NO'})

    def test_reject_invalid_second_file(self):
        p=Mock(base=self.s,other=None)
        MainReview.accept(p,b"bad",True)
        self.assertIs(p.base,self.s)
        self.assertIsNone(p.other)
        p.show.assert_not_called()

    def test_group_display(self):
        p=Mock()
        p.buttons={g:Mock() for g in GROUPS}
        p.table.winfo_width.return_value=850
        p.table.winfo_height.return_value=310
        p.px=lambda x:x
        for p.base,p.other in ((None,None),(self.s,None),(self.s,self.s)):
            for g in GROUPS:
                MainReview.show(p,g)
                p.text.reset_mock()
                MainReview.draw(p)
                texts=[call.args[3] for call in p.text.call_args_list]
                self.assertEqual([k for k in texts if k in self.s.counts],list(CODES[g]))
                self.assertNotIn('P0101',texts)
                if g==IMMO:
                    self.assertIn('Flag 15',texts)
                    self.assertNotIn('P0513',texts)

    def test_variant_has_no_archived_result(self):
        self.assertEqual(self.s.status(IMMO),"Pending")
        with self.assertRaises(ValueError):
            Summary.read(bytes(1048576))

    def test_csv_does_not_overwrite(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from rna_main_ui import save_new
        with TemporaryDirectory() as folder:
            path=Path(folder)/"report.csv"
            save_new(path,report([self.s]))
            with self.assertRaises(FileExistsError):
                save_new(path,b"new")
            self.assertEqual(path.read_bytes(),report([self.s]))
