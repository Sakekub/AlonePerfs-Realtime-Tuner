"""Synthetic protection, activation and error-path tests."""
import os,sys,unittest,tempfile
from pathlib import Path
from unittest.mock import Mock,patch
from desktop import Desktop
from desktop_model import Workspace
from windows_access import dpapi
import protected_bin as lib


class FakeAccount:
    def __init__(self):
        self._handles={}
    def __call__(self,value,*,decrypt):
        if not decrypt:
            token=os.urandom(64)
            self._handles[token]=value
            return token
        if value not in self._handles:raise OSError("Unknown account")
        return self._handles[value]


class CollectionTests(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root=Path(folder.name)
        self.account=FakeAccount()
        self.bundle=lib.Collection(self.root,self.account)
        self.bundle.path.parent.mkdir()
        self.data=lib.PAYLOAD_HEADER+os.urandom(65536)
        self.key=os.urandom(32)
        self.sealed=lib._seal(self.data,self.key,lib.PORTABLE)
        self.bundle.path.write_bytes(self.sealed)
        self.bundle.setup.write_bytes(self.key)

    def test_provision_and_reopen(self):
        with patch("protected_bin._record",return_value=b"test"):
            self.bundle.prepare()
        self.assertFalse(self.bundle.setup.exists())
        self.assertNotEqual(self.bundle.path.read_bytes(),self.sealed)
        self.assertNotIn(self.key,self.bundle.path.read_bytes())
        self.assertEqual(lib.Collection(self.root,self.account)._prepare(),self.data)
        with self.assertRaises(ValueError):lib.Collection(self.root,FakeAccount())._prepare()

    def test_failed_provision_does_not_replace_installation(self):
        with patch("protected_bin._record",return_value=b"test"),patch("protected_bin.save_blob",side_effect=PermissionError):
            with self.assertRaises(PermissionError):self.bundle.prepare()
        self.assertEqual(self.bundle.path.read_bytes(),self.sealed)
        self.assertEqual(self.bundle.setup.read_bytes(),self.key)

    def test_wrong_key_or_altered_data_rejected(self):
        with self.assertRaises(ValueError):lib._open(self.sealed,self.account,os.urandom(32))
        for i in (0,6,10,100,-1):
            data=bytearray(self.sealed)
            data[i]^=1
            with self.assertRaises(ValueError):lib._open(bytes(data),self.account,self.key)
        with self.assertRaises(ValueError):lib._open(self.sealed[:-1],self.account,self.key)

    def test_preserve_draft(self):
        self.bundle.setup.unlink()
        ui=Mock(ws=Workspace(),collection=self.bundle,ori_root=self.root)
        ui.ws.edit("plus",1)
        before=ui.ws.changes()
        with patch("desktop.filedialog.askopenfilename") as prompt,patch("desktop.messagebox.showerror") as error:
            Desktop.open_bin(ui,bundled=("SD","J040"))
            prompt.assert_not_called()
            error.assert_called_once()
            ui.enter_tuning.assert_not_called()
            self.assertEqual(ui.ws.changes(),before)

    def test_reject_bad_index_and_unknown_cal(self):
        with self.assertRaises(ValueError):lib._record(bytes(60),0)
        with self.assertRaises(ValueError):self.bundle.read("SD","Y010")

    @unittest.skipUnless(sys.platform=="win32","Windows only")
    def test_native_dpapi(self):
        blob=dpapi(self.key,decrypt=False)
        self.assertNotIn(self.key,blob)
        self.assertEqual(dpapi(blob,decrypt=True),self.key)

    def archive(self, ticket=None, content=None):
        from zipfile import ZipFile
        path=self.root/"private.zip"
        with ZipFile(path,"w") as archive:
            archive.writestr("Source/assets/"+lib.RESOURCE,self.sealed if content is None else content)
            archive.writestr("Source/assets/"+lib.SETUP,self.key if ticket is None else ticket)
            archive.writestr("Source/ignored.py","raise SystemExit")
        return path

    def test_import_zip(self):
        dest=self.root/"installed"
        account=dpapi if sys.platform=="win32" else self.account
        installed=lib.Collection(dest,account)
        path=self.archive()
        with patch("protected_bin._record",return_value=b"fixture") as verify:
            self.assertTrue(installed.import_zip(path))
            self.assertEqual(verify.call_count,len(lib.INDEX))
            before=installed.path.read_bytes()
            self.assertFalse(installed.import_zip(path))
            self.assertEqual(installed.path.read_bytes(),before)
        self.assertEqual([f for f in dest.rglob("*") if f.is_file()],[installed.path])
        self.assertNotIn(self.key,before)
        self.assertEqual(lib.Collection(dest,account)._prepare(),self.data)

    def test_invalid_zip_never_installs(self):
        installed=lib.Collection(self.root/"installed",self.account)
        for args in [dict(ticket=os.urandom(32)),dict(ticket=bytes(33)),dict(content=b"short"),{}]:
            with self.assertRaises(ValueError):installed.import_zip(self.archive(**args))
            self.assertFalse(installed.path.exists())
        with patch("protected_bin._record",return_value=b"fixture"):
            with self.assertRaises(ValueError):self.bundle.import_zip(self.archive())
        self.assertEqual(self.bundle.path.read_bytes(),self.sealed)
