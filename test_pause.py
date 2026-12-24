"""Pause checks without audio hardware or a Whisper model."""
from pathlib import Path
import subprocess
import sys
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import Mock, patch

from transcription_control import FileControl


class PauseTests(unittest.TestCase):
    def test_running_child_stops_and_resumes(self):
        control = FileControl()
        with ThreadPoolExecutor(1) as pool:
            result = pool.submit(control.run, [sys.executable, "-c",
                                 "import time; time.sleep(.3); print('finished')"],
                                 stdout=subprocess.PIPE, text=True)
            deadline = time.monotonic() + 2
            while control._process is None and time.monotonic() < deadline:
                time.sleep(.005)
            try:
                control.set_paused(True)
                status = Path(f"/proc/{control._process.pid}/status")
                for _ in range(100):
                    if "T (stopped)" in status.read_text():
                        break
                    time.sleep(.005)
                else:
                    self.fail("Process was not paused")
            finally:
                control.set_paused(False)
            self.assertEqual(result.result(timeout=3).stdout, "finished\n")

    def test_pause_between_stages(self):
        control = FileControl()
        control.set_paused(True)
        with ThreadPoolExecutor(1) as pool:
            result = pool.submit(control.run, [sys.executable, "-c", "pass"], check=True)
            try:
                time.sleep(.05)
                self.assertIsNone(control._process)
                self.assertFalse(result.done())
            finally:
                control.set_paused(False)
            self.assertEqual(result.result(timeout=3).returncode, 0)

    def test_live_pause_retains_text_and_ignores_late_results(self):
        try:
            import grabber
        except (ImportError, ValueError) as exc:
            self.skipTest(str(exc))
        w = Mock(live_paused=False, partial_start=5, models=["test"], closing=False)
        w.pages.get_visible_child_name.return_value = "Captions"
        w.live_model.get_selected.return_value = 0
        w.live.get_active.return_value = True
        buf = w.transcript.get_buffer.return_value
        buf.get_char_count.return_value = 5
        w.restart_captions.side_effect = lambda: grabber.Grabber.restart_captions(w)
        old = w.captions
        grabber.Grabber.toggle_pause(w)
        old.close.assert_called_once()
        self.assertIsNone(w.captions)
        grabber.Grabber.caption_update(w, old, "final", "late text")
        buf.delete.assert_not_called()
        buf.insert.assert_not_called()
        with patch.object(grabber, "Captions") as session:
            grabber.Grabber.toggle_pause(w)
            session.return_value.start.assert_called_once()
        self.assertFalse(w.live_paused)
        w.rec_proc.terminate.assert_not_called()

    def test_clear_while_paused_and_late_result(self):
        try:
            import grabber
        except (ImportError, ValueError) as exc:
            self.skipTest(str(exc))
        w = Mock(live_paused=True, captions=None, partial_start=55, closing=False)
        buf = w.transcript.get_buffer.return_value
        grabber.Grabber.clear_captions(w)
        buf.set_text.assert_called_once_with("")
        self.assertTrue(w.live_paused)
        self.assertEqual(w.partial_start, 0)
        w.captions = Mock(generation=1)
        grabber.Grabber.caption_update(w, w.captions, "partial", "old", 0)
        buf.insert.assert_not_called()
