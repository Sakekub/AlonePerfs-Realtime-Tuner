"""Check the installed and portable settings paths without touching a real installation."""
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

import appearance
import record_store
import recovery
import workspace_layout


class SettingsStorageTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.install = self.root / "Programs" / "Didis Tuning ทดสอบ"
        self.temp = self.root / "Temp"
        self.temp.mkdir()
        self.exe = self.install / "AlonePerfs_Realtime_Tuner.exe"
        self.install.mkdir(parents=True)
        self.exe.touch()
        local = self.root / "Local"
        self.enterContext(patch.dict(os.environ, {"LOCALAPPDATA": str(local),
                                                 "TEMP": str(self.temp), "TMP": str(self.temp)}))
        self.enterContext(patch.object(sys, "frozen", True, create=True))
        self.enterContext(patch.object(sys, "executable", str(self.exe)))
        self.enterContext(patch.object(sys, "_MEIPASS", str(self.temp / "extract"), create=True))
        self.enterContext(patch.object(appearance, "DRAFT", False))
        self.primary = self.install / "Settings" / "settings.json"
        self.backup = self.primary.with_name("settings.backup.json")
        self.legacy = local / "AlonePerfs" / "Realtime Tuner" / "settings.json"
        self.old = {
            "theme":"Light", "channel_colors":{"map":"#16af60"}, "trace_delay_ms":425,
            "telemetry_signals":["rpm","map","ign"], "cell_zoom":125,
            "graph_splits":{"width/Fuel":0.72}, "runtime_style":"Parameter List",
            "workspace_profiles":{"Dyno profile":workspace_layout.PRESETS["Dyno"]},
            "plot_signals":["rpm","map","ign","ect"], "auto_install":False,
            "graph_groups":[{"name":"Air","channels":["map","tps"]}],
        }

    def seed_legacy(self):
        self.legacy.parent.mkdir(parents=True)
        self.legacy.write_text(json.dumps(self.old),encoding="utf-8-sig")
        return self.legacy.read_bytes()

    def test_migration_preserves_original_and_uses_local_values_after_update(self):
        before = self.seed_legacy()
        self.assertEqual(appearance.settings_path(), self.primary)
        first = appearance.load(first_run=appearance.track_studio)
        self.assertEqual(first, appearance.normalize(self.old))
        self.assertEqual(self.primary.read_bytes(),self.backup.read_bytes())
        newer = {**first, "theme":"Track Hybrid", "plot_signals":["ign","rpm"],"trace_delay_ms":129}
        appearance.save(newer)
        self.exe.write_bytes(b"updated application")
        shutil.rmtree(self.temp)
        self.assertEqual(appearance.load(),newer)
        self.assertEqual(self.legacy.read_bytes(),before)
        self.assertEqual(record_store.log_dir(), self.legacy.parent/"Logs")
        self.assertEqual(recovery.folder(), self.legacy.parent/"Recovery")

    def test_corruption_and_missing_file_use_latest_local_backup_before_legacy(self):
        self.seed_legacy()
        fresh=appearance.load()
        fresh["font"]=13
        appearance.save(fresh)
        for damaged in (None, b"{",b"{}",b"[]",b"\xff"):
            if damaged is None:self.primary.unlink()
            else:self.primary.write_bytes(damaged)
            self.assertEqual(appearance.load(),fresh)
            self.assertEqual(self.primary.read_bytes(),self.backup.read_bytes())

    def test_startup_read_only_preserves_import_and_warns(self):
        before=self.seed_legacy()
        notes=[]
        with patch("appearance._replace",side_effect=PermissionError("blocked")):
            recovered=appearance.load(first_run=appearance.track_studio,warn=notes.append)
        self.assertEqual(recovered,appearance.normalize(self.old))
        self.assertEqual(len(notes),1)
        self.assertEqual(before,self.legacy.read_bytes())
        self.assertFalse(self.primary.exists())
        self.assertFalse(list(self.temp.iterdir()))

    def test_failed_replace_keeps_saved_values_and_cleans_staging(self):
        initial=appearance.load(first_run=appearance.track_studio)
        previous=self.primary.read_bytes()
        with patch("appearance.os.replace",side_effect=PermissionError):
            with self.assertRaises(PermissionError):appearance.save(self.old)
        self.assertEqual(self.primary.read_bytes(),previous)
        self.assertEqual(self.backup.read_bytes(),previous)
        self.assertEqual(appearance.load(),initial)
        self.assertEqual(set(self.primary.parent.iterdir()),{self.primary,self.backup})

    def test_independent_explicit_file_and_source_path(self):
        self.seed_legacy()
        custom=self.root/"independent.json"
        appearance.save({"theme":"Dark"},custom)
        self.assertEqual(appearance.load(custom)["theme"],"Dark")
        self.assertFalse(self.primary.exists())
        with patch.object(sys,"frozen",False),patch.object(appearance,"__file__",str(self.install/"appearance.py")):
            self.assertEqual(appearance.settings_path(),self.primary)
        with patch.object(appearance,"DRAFT",True):
            self.assertEqual(appearance.load(first_run=appearance.track_studio),appearance.track_studio())

    def test_graph_selection(self):
        for chosen,expected in [(["map","invalid","map",3,"ect"],["map","ect"]),([],[])]:
            appearance.save({"plot_signals":chosen})
            self.assertEqual(appearance.load()["plot_signals"],expected)

    def test_damaged_settings_are_not_reset_on_read(self):
        self.primary.parent.mkdir()
        self.primary.write_bytes(b"bad")
        notes=[]
        appearance.load(first_run=appearance.track_studio,warn=notes.append)
        self.assertTrue(notes)
        self.assertEqual(self.primary.read_bytes(),b"bad")
        self.assertFalse(self.backup.exists())


if __name__ == "__main__":
    unittest.main()
