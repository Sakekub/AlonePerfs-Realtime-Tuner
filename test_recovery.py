import json, os, tempfile, unittest, subprocess, sys
from pathlib import Path
from unittest.mock import patch
import desktop_model as model
import recovery

class RecoveryTests(unittest.TestCase):
    def setUp(self):
        root=tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        setting=patch.dict(os.environ,{"LOCALAPPDATA":root.name})
        setting.start()
        self.addCleanup(setting.stop)

    def test_demo_backups(self):
        for profile in ["Stock Honda",*model.SD_DEMOS]:
            ws=model.Workspace()
            ws.demo(profile)
            self.assertIsNone(recovery.backup(ws))
            ws.edit("set",1)
            ws.edit_axes([ws.active.x[0]-1,*ws.active.x[1:]],ws.active.y)
            path=recovery.backup(ws)
            other=recovery.read_demo(path)
            self.assertEqual(other.changes(),ws.changes())
            self.assertFalse(other.unsaved())
            self.assertIsNone(other.raw)
            self.assertNotEqual(recovery.backup(ws),path)
            ws.close_bin()
            self.assertTrue(ws.empty)
            self.assertEqual(ws.changes(),[])
            self.assertFalse(ws.editable("demo","idle"))
            self.assertIsNone(ws.active)
            self.assertFalse(ws.undo)

    def test_bad_backup(self):
        ws=model.Workspace()
        ws.edit("set",4)
        path=recovery.backup(ws)
        doc=json.loads(path.read_text(encoding="utf-8"))
        doc["maps"][0]["cells"][0]=999999
        path.write_text(json.dumps(doc),encoding="utf-8")
        with self.assertRaises(ValueError):recovery.read_demo(path)

    def test_immediate_exit_only_in_child(self):
        # A non-daemon thread would keep a normal Python shutdown waiting.
        task="import updater,threading,time; threading.Thread(target=time.sleep,args=(45,)).start(); updater.exit_for_update(); raise SystemExit(1)"
        p=subprocess.run([sys.executable,"-c",task],cwd=Path(__file__).parent,timeout=10)
        self.assertEqual(p.returncode,0)
