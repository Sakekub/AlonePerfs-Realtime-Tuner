"""Private definition import plus compatibility with existing protected collections."""
import hashlib,json,os,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile
import protected_bin as lib
import rna_phase5 as phase5
from test_collection import FakeAccount
import updater

class PrivateCatalogTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);self.account=FakeAccount()
        self.coll=lib.Collection(self.root/"app",self.account)
        self.catalog=json.dumps({"schema":"didis-rna-phase5-definitions-v1","write_policy":"READ_ONLY","profiles":{}}).encode()
        self.key=os.urandom(32)
        self.addCleanup(phase5.catalog.cache_clear)
        self.patch=patch.object(phase5,"CATALOG_SHA",hashlib.sha256(self.catalog).hexdigest())
        self.patch.start();self.addCleanup(self.patch.stop)
    def zip(self,payload,defs):
        path=self.root/"kit.zip"
        with ZipFile(path,"w") as z:
            z.writestr("Source/assets/"+lib.RESOURCE,lib._seal(payload,self.key,lib.PORTABLE))
            z.writestr("Source/assets/"+lib.SETUP,self.key)
            if defs is not None:z.writestr(lib.PROFILE_MEMBER,defs)
            z.writestr("Source/ignore.py","raise SystemExit")
        return path
    def test_import_profile_and_legacy_upgrade(self):
        old=b"old legacy fixture"
        new=lib.PAYLOAD_HEADER+b"expanded fixture"
        with patch.object(lib,"_record",side_effect=lambda payload,i:bytes([i])):
            self.assertTrue(self.coll.import_zip(self.zip(old,None)))
            previous=self.coll.path.read_bytes()
            self.assertFalse(self.coll.profile.exists())
            self.assertTrue(self.coll.import_zip(self.zip(new,self.catalog)))
            self.assertNotEqual(previous,self.coll.path.read_bytes())
            self.assertEqual(self.coll._prepare(),new)
            self.assertEqual(self.coll.read_profile(),self.catalog)
            self.assertNotIn(self.catalog,self.coll.profile.read_bytes())
            self.assertFalse(self.coll.import_zip(self.zip(new,self.catalog)))
            with self.assertRaises(ValueError):self.coll.import_zip(self.zip(old,None))
        with patch("appearance.program_directory",return_value=self.root/"app"),patch.object(lib,"Collection",return_value=self.coll),patch("bundled_mappack.RESOURCE",self.root/"missing.rsc"):
            phase5.catalog.cache_clear();self.assertEqual(phase5.catalog(),{})
    def test_invalid_catalog_never_updates(self):
        new=lib.PAYLOAD_HEADER+b"expanded fixture"
        with patch.object(lib,"_record",return_value=b"test"):
            with self.assertRaises(ValueError):self.coll.import_zip(self.zip(new,self.catalog+b"bad"))
        self.assertFalse(self.coll.path.exists());self.assertFalse(self.coll.profile.exists())
    def test_old_client_detects_version_one(self):
        tag="v1.0.0-build.49.1";name="AlonePerfs_Realtime_Tuner_v1.0_Setup_x86.exe"
        releases=[{"tag_name":tag,"draft":False,"assets":[{"name":name},{"name":"SHA256SUMS.txt"}]}]
        with patch.object(updater,"current_key",return_value=(0,7,37,48,1)),patch.object(updater,"_json",return_value=releases):
            self.assertEqual(updater.find_update(),(tag,name))

