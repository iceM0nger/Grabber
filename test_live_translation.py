import unittest
from unittest.mock import Mock, patch

from caption_export import CaptionTiming
from caption_view import CaptionView
from live_translation import Translator

try:
    import grabber
    import ai_studio
except (ImportError, ValueError):
    grabber = None


@unittest.skipUnless(grabber, "Needs GTK")
class LiveTranslationTests(unittest.TestCase):
    def setUp(self):
        self.buf = grabber.Gtk.TextBuffer()
        self.timing = CaptionTiming()
        self.timing.origin = 10
        self.view = CaptionView(self.buf, self.timing)
        self.w = Mock(closing=False, partial_start=0, caption_view=self.view,
                      caption_timing=self.timing)
        self.w.transcript.get_buffer.return_value = self.buf
        self.w.lyric_mode.get_active.return_value = False

    def say(self, text, when, kind="final"):
        grabber.Grabber.caption_update(self.w, self.w.captions, kind, text, started=when)

    def answer(self, i, text, notes=False):
        grabber.Grabber.translated_caption(self.w, i, text, notes)

    def visible(self, mode):
        self.view.show(mode)
        return self.buf.get_text(*self.buf.get_bounds(), False)

    def test_delayed_answers_during_preview(self):
        self.say("Good morning", 11)
        self.say("Welcome", 12)
        self.say("Unfinished", 14, "partial")
        self.answer(0, "Добро утро")
        self.answer(1, "Добре дошли")
        self.say("Last", 15)
        self.assertEqual(self.visible("Original"), "Good morning\nWelcome\nLast\n")
        self.assertEqual(self.visible("Translation"), "Добро утро\nДобре дошли\n")
        self.assertEqual(self.timing.lyrics(self.visible("Translation"), "Translation"),
                         "[00:01.00]Добро утро\n[00:02.00]Добре дошли\n")
        self.assertEqual(self.timing.lyrics(self.visible("Both"), "Both"),
                         "[00:01.00]Good morning\n[00:01.00]Добро утро\n"
                         "[00:02.00]Welcome\n[00:02.00]Добре дошли\n[00:04.00]Last\n")

    def test_historical_gap_notes_and_clear(self):
        self.say("Earlier", 11)
        self.w.lyric_mode.get_active.return_value = True
        self.say("Moon", 12)
        self.w.ai.caption.assert_called_with("Moon", 1, True)
        self.answer(1, "Луна", True)
        self.assertEqual(self.visible("Both"), "Earlier\n♪ Moon ♫\n♪ Луна ♫\n")
        grabber.Grabber.clear_captions(self.w)
        self.answer(1, "stale")
        self.assertEqual(self.visible("Both"), "")
        self.assertFalse(self.timing.translated)

    def test_stream_is_local_only(self):
        studio = ai_studio.Studio.__new__(ai_studio.Studio)
        studio.win = Mock()
        studio.session, studio.pending, studio.job = 0, ai_studio.deque(), None
        studio.stream, studio.live, studio.provider, studio.status = None, Mock(), Mock(), Mock()
        studio.settings = Mock()
        with patch.object(ai_studio, "current", return_value="OpenAI"):
            studio.toggle_stream()
        studio.settings.assert_not_called()
        studio.live.set_active.assert_called_with(False)

    def test_mode_change_during_translation(self):
        self.view.show("Translation")
        self.say("Hello", 11)
        self.assertEqual(self.visible("Translation"), "")
        self.answer(0, "Здравей")
        self.assertEqual(self.visible("Translation"), "Здравей\n")
        self.say("Bye", 12)
        self.assertEqual(self.visible("Both"), "Hello\nЗдравей\nBye\n")


class WorkerTests(unittest.TestCase):
    def test_model_reused_and_closed(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp, patch("live_translation.ROOT", Path(tmp)), \
                patch("live_translation.subprocess.Popen") as spawn:
            (Path(tmp)/"Chat").mkdir()
            (Path(tmp)/"Chat/ready").touch()
            worker = Translator()
            spawn.return_value.stdout.readline.side_effect = ['"Здравей"\n', '"Добре"\n']
            self.assertEqual(worker.translate("Hello", "Bulgarian"), "Здравей")
            self.assertEqual(worker.translate("OK", "Bulgarian"), "Добре")
            spawn.assert_called_once()
            worker.close()
            spawn.return_value.terminate.assert_called_once()
            with self.assertRaises(RuntimeError):
                worker.translate("Stopped", "English")
