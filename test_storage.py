"""Check first launch and updates without touching the user's files."""
import logging
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import storage
import whisper_runtime as runtime


class StorageTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.config = Path(tmp.name)
        self.home = self.config / "grabber-and-more"
        self.old = self.config / "legacy"
        self.old.mkdir()
        self.data = self.home / "runtimes"
        logger = logging.Logger("test")
        self.addCleanup(lambda: [h.close() for h in logger.handlers])
        self.enterContext(patch.multiple(storage, CONFIG=self.config, HOME=self.home,
                          DATA=self.data, CACHE=self.home/"cache", LOGS=self.home/"logs",
                          OLD_DATA=self.old, OLD_CACHE=self.old, logger=logger))
        self.enterContext(patch.multiple(runtime, DATA=self.data, OLD_DATA=self.old,
                                        STATE=self.data/"selection.json"))

    def test_import_and_restart(self):
        recent = self.config / storage.APP_ID
        legacy = self.config / "io.github.snippy.AudioGrabber"
        recent.mkdir()
        legacy.mkdir()
        (recent/"opacity").write_text("90")
        (legacy/"opacity").write_text("70")
        (legacy/"window-state").write_text("620 790 0")
        (recent/"build.json").write_text("{}")
        (self.old/"whisper-build.log").write_text("previous build")
        storage.initialize()
        self.assertEqual((self.home/"opacity").read_text(), "90")
        self.assertEqual((self.home/"window-state").read_text(), "620 790 0")
        self.assertEqual((self.home/"build.json").read_text(), "{}")
        self.assertEqual((storage.LOGS/"whisper-build.log").read_text(), "previous build")
        (self.home/"opacity").write_text("80")
        storage.initialize()
        self.assertEqual((self.home/"opacity").read_text(), "80")
        self.assertEqual((recent/"opacity").read_text(), "90")
        self.assertTrue((storage.LOGS/"grabber.log").is_file())
        self.assertEqual(self.home.stat().st_mode & 0o077, 0)

    def test_old_build_before_startup_and_after_rollback(self):
        runtime.write_json(self.old/"build-cuda/build.json", {})
        runtime.write_json(self.old/"selection.json", dict(active="build-cuda", previous=""))
        self.assertEqual(runtime.selection()["active"], "build-cuda")
        storage.initialize()
        runtime.write_json(self.data/"build-cpu/build.json", {})
        runtime.select_runtime("build-cpu")
        runtime.select_runtime(runtime.selection()["previous"])
        self.assertEqual(runtime.runtime_folder(runtime.selection()["active"]), self.old/"build-cuda")
        self.assertEqual(runtime.selection()["previous"], "build-cpu")

    def test_launcher_registers_once_and_respects_removal(self):
        storage.initialize()
        with patch.dict("os.environ", XDG_DATA_HOME=str(self.config)):
            storage.install_launcher()
            target = self.config / "applications" / f"{storage.APP_ID}.desktop"
            entry = target.read_text()
            self.assertIn("Terminal=false", entry)
            self.assertIn(f"StartupWMClass={storage.APP_ID}", entry)
            self.assertIn(str(Path(storage.__file__).with_name("grabber.py")), entry)
            self.assertTrue(Path(entry.split("Icon=")[1].splitlines()[0]).is_file())
            target.unlink()
            storage.install_launcher()
            self.assertFalse(target.exists())

    def test_widget_is_registered_without_replacing_custom_files(self):
        storage.initialize()
        with patch.dict("os.environ", XDG_DATA_HOME=str(self.config)):
            storage.install_panel()
            target = self.config/"plasma/plasmoids/io.github.snippy.grabber.meter"
            qml = target/"contents/ui/main.qml"
            self.assertIn("PlasmoidItem", qml.read_text())
            qml.write_text("custom")
            storage.install_panel()
            self.assertEqual(qml.read_text(), "custom")
