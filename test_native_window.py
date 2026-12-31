import unittest
from unittest.mock import Mock
import os
import appearance
from modern_ui import Chrome

class NativeWindowTests(unittest.TestCase):
    def test_legacy_settings_migrate(self):
        self.assertFalse(appearance.normalize({"modern_chrome":True})["modern_chrome"])
        self.assertFalse(appearance.DEFAULT["modern_chrome"])

    def test_minimize_never_changes_style(self):
        root=Mock();chrome=Chrome(root,Mock())
        chrome.set_enabled(True)
        self.assertFalse(chrome.enabled)
        root.overrideredirect.assert_called_once_with(False)
        chrome.minimize()
        chrome.on_map(Mock(widget=root))
        root.iconify.assert_called_once()
        root.overrideredirect.assert_called_once_with(False)
        root.after_idle.assert_not_called()

    @unittest.skipUnless(os.name=="nt","Windows native taskbar smoke test")
    def test_windows_caption(self):
        import tkinter as tk
        import time
        root=tk.Tk()
        self.addCleanup(root.destroy)
        chrome=Chrome(root,root.destroy)
        chrome.set_enabled(True)
        root.update()
        self.assertFalse(root.overrideredirect())
        chrome.minimize()
        until=time.monotonic()+2
        while root.state()!="iconic" and time.monotonic()<until:
            root.update();time.sleep(.05)
        self.assertEqual(root.state(),"iconic")
        root.deiconify()
        root.update()
        self.assertEqual(root.state(),"normal")
        self.assertFalse(root.overrideredirect())
