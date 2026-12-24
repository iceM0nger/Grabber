"""Offscreen checks for Grabber's audio-reactive artwork."""
import unittest

try:
    import cairo
except ImportError:
    cairo = None


@unittest.skipUnless(cairo, "Requires Pycairo")
class StudioTests(unittest.TestCase):
    def test_icon_moves_and_reacts(self):
        from studio import draw_emblem

        def frame(time, energy):
            surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, 40, 40)
            draw_emblem(cairo.Context(surface), 40, 40, time, energy)
            return bytes(surface.get_data())

        self.assertNotEqual(frame(0, 0), frame(.8, 0))
        self.assertNotEqual(frame(.8, 0), frame(.8, 1))

    def test_monitor_keeps_gaps_and_headroom(self):
        from studio import draw_monitor
        for width in (360, 570, 830):
            surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, width, 148)
            draw_monitor(cairo.Context(surface), width, 148, [1.] * 120)
            data = memoryview(surface.get_data()).cast("I")
            alpha = [int(p) >> 24 for p in data[35*width:36*width]]
            self.assertEqual(sum(a >= 190 and b < 190 for a, b in zip(alpha, alpha[1:])), 120)
            self.assertLess(max(int(p) >> 24 for p in data[:width]), 190)

    def test_running_window_icons(self):
        from unittest.mock import Mock
        try:
            import grabber
        except (ImportError, ValueError) as exc:
            self.skipTest(str(exc))
        win = Mock(panel_meter=None, history=[.5] * 120, task_phase=0., task_icon_active=False)
        enabled = win.get_settings.return_value.get_property
        enabled.return_value = True
        publish = win.get_surface.return_value.set_icon_list
        frames = []
        for _ in range(3):
            self.assertTrue(grabber.Grabber.update_task_icon(win))
            texture, = publish.call_args.args[0]
            self.assertEqual(texture.get_width(), 96)
            frames.append(texture.save_to_png_bytes().get_data())
        self.assertEqual(len(set(frames)), 3)
        enabled.return_value = False
        grabber.Grabber.update_task_icon(win)
        publish.assert_called_with([])
        self.assertFalse(win.task_icon_active)
