"""Check that the local installer leaves panel settings and custom edits intact."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from taskmanager_install import PLUGIN, SOURCE, install_manager, panel_pins


class TaskManagerTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.enterContext(patch.dict(os.environ, XDG_DATA_HOME=str(self.root)))
        self.file = self.root / 'plasma-org.kde.plasma.desktop-appletsrc'
        self.widget = self.root / 'plasma/plasmoids' / PLUGIN
        self.defaults = self.widget / 'contents/ui/Defaults.js'

    def test_import_only_matching_panel(self):
        original = r"""[Containments][9][Applets][50]
plugin=org.kde.plasma.icontasks
[Containments][9][Applets][50][Configuration][General]
launchers=applications:other.desktop
[Containments][2][Applets][7]
plugin=org.kde.plasma.icontasks
[Containments][2][Applets][7][Configuration][General]
launchers=file:///tmp/one\,two.desktop,applications:com.sgtaziz.lianlilinux.desktop
[Containments][2][Applets][8]
plugin=io.github.snippy.grabber.meter
"""
        self.file.write_text(original)
        self.assertEqual(panel_pins(self.file)[0], "file:///tmp/one,two.desktop")
        install_manager(self.root, self.root)
        self.assertEqual(self.file.read_text(), original)
        self.assertNotIn("other.desktop", self.defaults.read_text())
        self.assertIn("one,two.desktop", self.defaults.read_text())
        self.assertIn('var before = "applications:com.sgtaziz.lianlilinux.desktop"', self.defaults.read_text())
        self.defaults.write_text("custom")
        install_manager(self.root, self.root)
        self.assertEqual(self.defaults.read_text(), "custom")

    def test_fresh_install_and_removal(self):
        install_manager(self.root, self.root)
        self.assertEqual(self.defaults.read_bytes(), (SOURCE/'contents/ui/Defaults.js').read_bytes())
        metadata = json.loads((self.widget/'metadata.json').read_text())
        self.assertIn("org.kde.plasma.multitasking", metadata["X-Plasma-Provides"])
        self.assertEqual(metadata["KPlugin"]["Id"], PLUGIN)
        self.widget.rename(self.root / "removed")
        install_manager(self.root, self.root)
        self.assertFalse(self.widget.exists())

    def test_patch_preserves_pins_and_local_changes(self):
        import hashlib
        install_manager(self.root, self.root)
        strip = self.widget / 'contents/ui/TaskStrip.qml'
        expected = strip.read_bytes()
        strip.write_text("custom")
        self.defaults.write_text("personal")
        install_manager(self.root, self.root)
        self.assertEqual(strip.read_text(), "custom")
        old = hashlib.sha256(b"custom").hexdigest()
        with patch.dict("taskmanager_install.ORIGINAL", {"contents/ui/TaskStrip.qml": old}):
            install_manager(self.root, self.root)
        self.assertEqual(strip.read_bytes(), expected)
        self.assertEqual(self.defaults.read_text(), "personal")

    def test_upgrade_012_installs_window_dependencies_before_strip(self):
        import hashlib
        from taskmanager_install import WINDOW_FILES
        install_manager(self.root, self.root)
        for name in WINDOW_FILES:
            (self.widget / name).unlink()
        old = {}
        for name in ("contents/ui/TaskStrip.qml", "metadata.json"):
            (self.widget / name).write_bytes(b"old")
            old[name] = hashlib.sha256(b"old").hexdigest()
        self.defaults.write_text("personal")
        with patch.dict("taskmanager_install.RELEASE_012", old):
            install_manager(self.root, self.root)
        for name in (*WINDOW_FILES, *old):
            self.assertEqual((self.widget / name).read_bytes(), (SOURCE / name).read_bytes())
        self.assertEqual(self.defaults.read_text(), "personal")

    def test_direct_upgrade_refuses_custom_strip(self):
        from taskmanager_install import upgrade_installed
        with self.assertRaises(ValueError):
            upgrade_installed()
        install_manager(self.root, self.root)
        strip = self.widget / "contents/ui/TaskStrip.qml"
        strip.write_text("custom")
        with self.assertRaisesRegex(ValueError, "local edits"):
            upgrade_installed()
        self.assertEqual(strip.read_text(), "custom")

    def test_upgrade_015_adds_animations_and_keeps_pins(self):
        import hashlib
        from taskmanager_install import ANIMATION_FILES, CHANGED_FILES, upgrade_installed
        install_manager(self.root, self.root)
        for name in ANIMATION_FILES:
            (self.widget / name).unlink()
        (self.widget / "contents/icons").rmdir()
        for name in CHANGED_FILES:
            (self.widget / name).write_bytes(b"old")
        self.defaults.write_text("personal")
        old = hashlib.sha256(b"old").hexdigest()
        with patch.dict("taskmanager_install.RELEASE_015", dict.fromkeys(CHANGED_FILES, old)):
            upgrade_installed()
        for name in (*ANIMATION_FILES, *CHANGED_FILES):
            self.assertEqual((self.widget / name).read_bytes(), (SOURCE / name).read_bytes())
        self.assertEqual(self.defaults.read_text(), "personal")

    def test_every_packaged_file_can_be_upgraded(self):
        from taskmanager_install import CHANGED_FILES, NEW_FILES
        fixed = {"README.md", "contents/ui/Defaults.js", "contents/ui/Pins.js", "contents/ui/GrabberIcon.qml"}
        packaged = {str(p.relative_to(SOURCE)) for p in SOURCE.rglob("*") if p.is_file()}
        self.assertEqual(packaged, fixed | set(CHANGED_FILES) | set(NEW_FILES))
