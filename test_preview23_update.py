import hashlib, io, shutil, unittest
from unittest.mock import patch
import updater

class PreviewUpdate(unittest.TestCase):
    def setUp(self):
        self.data=b'setup bytes'
        self.sha=hashlib.sha256(self.data).hexdigest()
        asset=dict(name=updater.PREVIEW_FILE, state='uploaded', id=123,
                   size=len(self.data),digest='sha256:'+self.sha)
        self.release=dict(tag_name=updater.PREVIEW_TAG,prerelease=True,draft=False,assets=[asset])

    def test_integrity(self):
        with patch.object(updater,'PREVIEW_SHA', self.sha), patch.object(updater,'_json',return_value=self.release), \
             patch.object(updater,'_open',side_effect=[io.BytesIO(self.data),io.BytesIO(b'wrong bytes'),io.BytesIO(b'short')]) as op:
            setup=updater.download_preview()
            try:
                self.assertEqual(setup.read_bytes(),self.data)
                self.assertEqual(op.call_args.args[0],updater.RELEASES+'/download/'+updater.PREVIEW_TAG+'/'+updater.PREVIEW_FILE)
                for _ in range(2):
                    with self.assertRaises(ValueError):updater.download_preview()
                with patch.object(updater,'preview_supported',return_value=True),patch('subprocess.Popen') as start:
                    updater.launch_preview(setup)
                    start.assert_called_once()
                    self.assertEqual(start.call_args.args[0],[str(setup)])
                    setup.write_bytes(b'bad')
                    with self.assertRaises(ValueError):updater.launch_preview(setup)
                    start.assert_called_once()
            finally:shutil.rmtree(setup.parent)

    def test_only_pinned_preview(self):
        for changes in ({},{'draft':True},{'assets':[]},{'prerelease':False},{'tag_name':'v1.0.0-build.1.1'}):
            with patch.object(updater,'_json',return_value={**self.release,**changes}),patch.object(updater,'_open') as op:
                with self.assertRaises(ValueError):updater.download_preview()
                op.assert_not_called()
        with patch.object(updater,'_json',return_value=[self.release]):
            self.assertIsNone(updater.find_update())
