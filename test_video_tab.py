import unittest
from unittest.mock import Mock, patch

try:
    import grabber
except (ImportError, ValueError):
    grabber = None


@unittest.skipUnless(grabber, "Requires GTK")
class VideoTabTests(unittest.TestCase):
    def test_select_and_collapse(self):
        tab, other = Mock(), Mock()
        tab.get_active.return_value = True
        grabber.Grabber.select_capture(Mock(), tab, other)
        other.set_active.assert_called_once_with(False)
        other.reset_mock()
        tab.get_active.return_value = False
        grabber.Grabber.select_capture(Mock(), tab, other)
        other.set_active.assert_not_called()

    def test_video_modes(self):
        with patch.object(grabber.Gio.Subprocess, "new") as launch:
            for mode in ("screen", "window", "region"):
                grabber.Grabber.record_video(Mock(), mode)
                launch.assert_called_with(["spectacle", "--record", mode],
                                          grabber.Gio.SubprocessFlags.NONE)

    def test_audio_stop_stays_reachable(self):
        window = Mock(saving=False)
        grabber.Grabber.update_controls(window)
        window.video_tab.set_sensitive.assert_called_once_with(False)
        window.stop.set_sensitive.assert_called_once_with(True)
