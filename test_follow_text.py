import unittest
from unittest.mock import Mock
from follow_text import FollowText


class FollowTest(unittest.TestCase):
    def setUp(self):
        try:
            import grabber
        except (ValueError, ImportError) as exc:
            self.skipTest(str(exc))
        self.adj = grabber.Gtk.Adjustment(lower=0, upper=100, page_size=100)
        self.button = Mock()
        self.follow = FollowText(self.adj, self.button)

    def test_follow_after_wrapping_and_resize(self):
        for size in (180, 400, 260, 850):
            self.adj.set_upper(size)
            self.assertEqual(self.adj.get_value(), size-100)
        self.adj.set_page_size(150)
        self.assertEqual(self.adj.get_value(), 700)

    def test_read_history_and_resume(self):
        self.adj.set_upper(500)
        self.adj.set_value(120)
        self.button.set_visible.assert_called_with(True)
        self.adj.set_upper(800)
        self.assertEqual(self.adj.get_value(), 120)
        self.button.connect.call_args.args[1]()
        self.assertEqual(self.adj.get_value(), 700)
        self.button.set_visible.assert_called_with(False)
        self.adj.set_value(250)
        self.adj.set_value(700)
        self.adj.set_upper(940)
        self.assertEqual(self.adj.get_value(), 840)
