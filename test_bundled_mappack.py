"""The public definitions work without importing firmware or an account key."""
import tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import bundled_mappack as bundle
import rna_phase5 as phase5
from test_phase5 import fixture
from test_ascii_sw import example
import hashlib

class BundleTests(unittest.TestCase):
    def tearDown(self):phase5.catalog.cache_clear()

    def test_catalog_without_private_files_or_dpapi(self):
        phase5.catalog.cache_clear()
        with patch("protected_bin.Collection",side_effect=AssertionError("Private collection must not open")):
            profiles=phase5.catalog()
        self.assertEqual(set(profiles),phase5.SUPPORTED_SW)
        for profile in profiles.values():
            self.assertEqual(len(profile["entries"]),156)
        self.assertEqual(hashlib.sha256(bundle.load()).hexdigest(),phase5.CATALOG_SHA)

    def test_tamper_rejected(self):
        original=bundle.RESOURCE.read_bytes()
        self.assertNotIn(b"didis-rna-phase5-definitions-v1",original)
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"catalog.rsc"
            for altered in (original[:-1],original[:80]+bytes([original[80]^1])+original[81:]):
                path.write_bytes(altered)
                with self.assertRaises(ValueError):bundle.load(path)
            path.write_bytes(original)
            self.assertEqual(bundle.load(path),bundle.load())

    def test_changed_or_unknown_bin_not_promoted(self):
        w,p=fixture()
        phase5.catalog.cache_clear()
        self.assertFalse(phase5.attach(w))
        self.assertFalse(w.phase5_profile)
        self.assertEqual(len(w.maps),8)
