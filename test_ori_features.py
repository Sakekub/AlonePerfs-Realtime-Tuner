"""Synthetic files only. Feature metadata must never change the reference or enable writes."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import flash_preflight as f
import ori_features as features
import ori_library as lib
from desktop_model import Workspace
from test_flash_preflight import fixture


class FeatureTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.enterContext(patch("appearance.program_directory",return_value=self.root))
        p,raw=fixture()
        self.name=p.cal_id
        self.stock=b'X'+raw[1:]
        self.digest=f.sha(self.stock)
        self.enterContext(patch.dict(lib.CATALOG,{self.name:self.digest}))
        self.enterContext(patch.dict(lib.DEFS,{self.digest:(self.name,(81044,81484),76126)}))
        self.ori=self.root/'SD PW DTC OFF.bin'
        self.ori.write_bytes(self.stock)
        self.variant=self.root/'original.bin'
        self.mod=self.stock[:-1]+b'Y'
        self.variant.write_bytes(self.mod)
        self.vault=self.root/'library'
        lib.import_originals(self.vault,self.ori)
        self.review=lib.Review.manual(self.vault,self.name)

    def mark(self,sd=True,dtc=True):
        return features.register(self.variant,speed_density_direct_pw=sd,dtc_off=dtc)

    def check_pair(self,review,use_ecu,keys):
        expected=review.features(use_ecu)
        self.assertEqual(expected.keys,keys)
        self.assertEqual(expected,features.from_workspace(review.tune_workspace(use_ecu)))

    def test_stock_and_variant_same_calibration_no_name_guess(self):
        self.check_pair(self.review,False,("lambda","ignition"))
        self.review.import_readback(self.variant)
        self.check_pair(self.review,True,("lambda","ignition"))
        self.mark()
        self.check_pair(self.review,True,tuple(features.LABELS))
        self.check_pair(self.review,False,("lambda","ignition","dtc_off"))
        self.assertEqual(self.review.features(True).labels,("LAMBDA TABLE AVAILABLE",
                         "IGNITION TABLE AVAILABLE","SPEED DENSITY AVAILABLE","DTC OFF AVAILABLE"))
        self.assertFalse(self.review.report["flash_authorized"])
        self.assertEqual(self.variant.read_bytes(),self.mod)
        self.assertEqual(self.ori.read_bytes(),self.stock)

    def test_single_feature_and_replacement(self):
        path=self.mark(False,True)
        self.review.import_readback(self.variant)
        self.check_pair(self.review,True,("lambda","ignition","dtc_off"))
        self.assertEqual(path.parent,self.root/'Settings'/'ORI_Profiles')
        old=features.profile(f.sha(self.mod))
        features.register(self.variant,speed_density_direct_pw=True,dtc_off=False,previous=old)
        self.check_pair(self.review,True,("lambda","ignition","speed_density_direct_pw"))
        with self.assertRaises(ValueError):
            features.register(self.variant,speed_density_direct_pw=True,dtc_off=True,previous=old)

    def test_demo_never_leaks_to_stock_or_closed_workspace(self):
        w=Workspace()
        for key in lib.rna_tout.PROFILES:
            w.demo(key)
            self.assertEqual(features.from_workspace(w),features.Features("DEMO",("lambda","ignition","speed_density_direct_pw")))
        w.demo()
        self.assertEqual(features.from_workspace(w).keys,("lambda","ignition"))
        w.load(self.stock)
        self.assertEqual(features.from_workspace(w),self.review.features())
        w.close_bin()
        self.assertEqual(features.from_workspace(w),features.Features(""))
        self.assertEqual(lib.Review().features().keys,())

    def test_no_tables_or_unmatched_boot(self):
        lib.DEFS[self.digest]=(self.name,(),None)
        self.check_pair(self.review,False,())
        self.variant.write_bytes(b'Z'+self.mod[1:])
        self.mark()
        self.review.import_readback(self.variant)
        self.check_pair(self.review,True,())
        with self.assertRaises(ValueError):self.review.save_variant(self.vault)
        with self.assertRaises(ValueError):lib.Review.variant(self.vault,self.variant.read_bytes(),"bad.bin")

    def test_unregistered_change_does_not_copy_extra_flags(self):
        self.mark()
        self.variant.write_bytes(self.mod[:-1]+b'W')
        self.review.import_readback(self.variant)
        self.check_pair(self.review,True,("lambda","ignition"))
        with self.assertRaises(ValueError):
            features.register(self.variant,speed_density_direct_pw=True,dtc_off=False,expected=f.sha(self.mod))
        self.assertIsNone(lib.Review.variant(self.vault,self.variant.read_bytes(),"original.bin"))
        self.review.clear_readback()
        self.assertEqual(self.review.features(True).keys,())

    def test_no_stock_replacement_or_untrusted_sidecar(self):
        self.mark()
        with self.assertRaises(ValueError):lib.import_originals(self.vault,self.variant)
        with self.assertRaises(ValueError):Workspace().load(self.mod)
        fresh=lib.Review.variant(self.vault,self.mod,self.variant.name)
        version=fresh.save_variant(self.vault)
        self.assertEqual(version,fresh.save_variant(self.vault))
        self.assertEqual(len(self.review.saved_variants(self.vault)),1)
        loaded=lib.Review.scanned(self.vault,{"calids":[self.name]})
        self.assertEqual(loaded.reference,self.stock)
        choice=loaded.open_variant(self.vault,version)
        self.assertIsNone(loaded.readback)
        self.assertEqual(choice.readback,self.mod)
        self.check_pair(choice,True,tuple(features.LABELS))
        self.assertEqual(lib.lookup(self.vault,self.name),self.stock)
        (self.vault/'objects'/f.sha(self.mod)).write_bytes(b"broken")
        with self.assertRaises(OSError):loaded.open_variant(self.vault,version)

    def test_multiple_variants_keep_the_current_readback_in_place(self):
        self.mark(True,False)
        first=lib.Review.variant(self.vault,self.mod,"first.bin").save_variant(self.vault)
        second_data=self.mod[:-3]+b"ABC"
        self.variant.write_bytes(second_data)
        self.mark(False,True)
        second=lib.Review.variant(self.vault,second_data,"second.bin").save_variant(self.vault)
        self.review.import_readback(self.ori)
        self.assertEqual({r["id"] for r in self.review.saved_variants(self.vault)},{first,second})
        a=self.review.open_variant(self.vault,first)
        b=self.review.open_variant(self.vault,second)
        self.check_pair(a,True,tuple(features.LABELS))
        self.check_pair(a,False,("lambda","ignition","dtc_off"))
        self.check_pair(b,True,("lambda","ignition","dtc_off"))
        self.assertEqual(self.review.readback,self.stock)
        self.assertEqual(self.review.reference,self.stock)

    def test_profile_validation(self):
        path=self.mark()
        self.review.import_readback(self.variant)
        saved=json.loads(path.read_text())
        for change in (dict(dtc_off="true"),dict(calibration="other"),dict(sha256=self.digest),
                       dict(format=None),dict(offset=1),dict(speed_density_direct_pw=1)):
            path.write_text(json.dumps(dict(saved,**change)))
            self.check_pair(self.review,True,("lambda","ignition"))
        path.write_text("broken")
        self.check_pair(self.review,True,("lambda","ignition"))
        path.unlink()
        self.variant.with_suffix('.json').write_text(json.dumps(saved))
        self.check_pair(self.review,True,("lambda","ignition"))

    def test_independent_editable_tables_and_flags(self):
        for ign,lam,expected in [((81044,),None,("ignition",)),((),76126,("lambda",))]:
            lib.DEFS[self.digest]=(self.name,ign,lam)
            self.check_pair(self.review,False,expected)
        self.mark(True,False)
        self.review.import_readback(self.variant)
        self.review.readback=self.stock
        self.assertEqual(self.review.features(True).keys,())
        with self.assertRaises(ValueError):self.review.tune_workspace(True)

    def test_shared_from_ori_to_sd_and_back(self):
        features.register(self.ori,speed_density_direct_pw=False,dtc_off=True)
        features.register(self.variant,speed_density_direct_pw=True)
        r=self.review
        r.import_readback(self.variant)
        self.check_pair(r,False,("lambda","ignition","dtc_off"))
        self.check_pair(r,True,tuple(features.LABELS))
        old=features.profile(f.sha(self.mod))
        features.register(self.variant,speed_density_direct_pw=True,dtc_off=False,previous=old)
        self.check_pair(r,False,("lambda","ignition"))
        self.check_pair(r,True,("lambda","ignition","speed_density_direct_pw"))
        self.assertFalse(features.profile(self.digest)["dtc_off"])
        self.assertEqual((self.ori.read_bytes(),self.variant.read_bytes()),(self.stock,self.mod))

    def test_separate_calibration_and_boot_do_not_share(self):
        self.mark()
        name="37805-RNA-Y710"
        raw=bytearray(self.stock)
        pos=lib.APPLICATION_IDS[name]
        raw[pos:pos+len(name)]=name.encode()
        other=self.root/"Y710.bin"
        other.write_bytes(raw)
        digest=f.sha(raw)
        with patch.dict(lib.CATALOG,{name:digest}),patch.dict(lib.DEFS,{digest:(name,(81044,),76126)}):
            r=lib.Review(name,bytes(raw))
            self.check_pair(r,False,("lambda","ignition"))
            features.register(other,speed_density_direct_pw=False,dtc_off=False)
        self.check_pair(self.review,False,("lambda","ignition","dtc_off"))
        altered=self.root/"other-boot.bin"
        altered.write_bytes(b'Q'+self.mod[1:])
        features.register(altered,speed_density_direct_pw=True,dtc_off=False)
        self.review.import_readback(altered)
        self.check_pair(self.review,True,())
        self.check_pair(self.review,False,("lambda","ignition","dtc_off"))

    def test_shared_setting_does_not_authorize_arbitrary_files(self):
        features.register(self.ori,speed_density_direct_pw=False,dtc_off=True)
        self.review.import_readback(self.variant)
        self.check_pair(self.review,True,("lambda","ignition"))
        self.assertIsNone(lib.Review.variant(self.vault,self.mod,"SD.bin"))
        with self.assertRaises(ValueError):self.review.save_variant(self.vault)
        with self.assertRaises(ValueError):Workspace().load(self.mod)
        self.assertFalse(self.review.report["flash_authorized"])

    def test_legacy_profile_and_explicit_override(self):
        digest=f.sha(self.mod)
        old=features.folder()/(digest+".json")
        old.parent.mkdir(parents=True)
        old.write_text(json.dumps(dict(format=features.LEGACY,sha256=digest,calibration=self.name,
                                       speed_density_direct_pw=True,dtc_off=True)))
        self.review.import_readback(self.variant)
        self.check_pair(self.review,True,tuple(features.LABELS))
        self.check_pair(self.review,False,("lambda","ignition","dtc_off"))
        features.register(self.ori,speed_density_direct_pw=False,dtc_off=False)
        self.check_pair(self.review,False,("lambda","ignition"))
        self.check_pair(self.review,True,("lambda","ignition","speed_density_direct_pw"))
        self.assertEqual(json.loads(old.read_text())["format"],features.LEGACY)

    def test_damaged_layout_ignores_only_dtc(self):
        self.mark()
        self.review.import_readback(self.variant)
        path=next((features.folder()/"DTC").rglob("*.json"))
        original=json.loads(path.read_text())
        for bad in ("oops",json.dumps(dict(original,dtc_off=1)),json.dumps(dict(original,calibration="another"))):
            path.write_text(bad)
            self.check_pair(self.review,True,("lambda","ignition","speed_density_direct_pw"))
            self.check_pair(self.review,False,("lambda","ignition"))

    def test_stale_shared_selection_rejected(self):
        self.mark()
        with self.assertRaises(ValueError):
            features.register(self.ori,speed_density_direct_pw=False,dtc_off=False,expected_shared=False)
        self.assertIsNone(features.profile(self.digest))
        self.check_pair(self.review,False,("lambda","ignition","dtc_off"))
