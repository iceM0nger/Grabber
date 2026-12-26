"""Simulate revisions to one live phrase with no audio device or model."""
import unittest
from queue import Queue
from unittest.mock import Mock, patch

from live_transcript import BLOCK, LIMIT, PAUSE, STEP, Captions, reconcile_preview, remove_overlap


class Retention(unittest.TestCase):
    def test_revision_and_correction(self):
        old = "we crossed the river under a winter sky"
        self.assertEqual(reconcile_preview(old, ""), old)
        self.assertEqual(reconcile_preview(old, "we crossed the river"), old)
        self.assertEqual(reconcile_preview(old, "we crossed winter sky"), old)
        self.assertEqual(reconcile_preview(old, "under a winter sky tonight"), old+" tonight")
        self.assertEqual(reconcile_preview(old, "we crossed the river under a silver sky"),
                         "we crossed the river under a silver sky")
        self.assertEqual(reconcile_preview(old, "music"), old)
        self.assertEqual(reconcile_preview("one two three", "One, two three!"), "One, two three!")

    def test_repeated_refrain(self):
        line = "we crossed the river under a winter sky"
        self.assertEqual(remove_overlap(line, line), line)
        self.assertEqual(remove_overlap(line, "winter sky over the city"), "over the city")

    def test_empty_updates_at_silence_retain_visible_line_and_lyrics(self):
        try:
            import grabber
        except (ImportError, ValueError) as exc:
            self.skipTest(str(exc))
        from caption_export import CaptionTiming
        w = Mock(partial_start=0, closing=False, caption_timing=CaptionTiming())
        buf = grabber.Gtk.TextBuffer()
        w.caption_view = grabber.CaptionView(buf, w.caption_timing)
        w.transcript.get_buffer.return_value = buf
        adj = w.caption_scroll.get_vadjustment.return_value
        adj.get_upper.return_value = adj.get_value.return_value = adj.get_page_size.return_value = 0
        w.caption_timing.origin = 10
        def publish(kind, *args):
            grabber.Grabber.caption_update(w, session, kind, *args)
            if kind == "final":
                session.stop.set()
        session = w.captions = Captions("test", publish)
        def feed(count, db):
            for _ in range(count):
                session.feed(bytes(BLOCK * 2), db)
        def decode(frames):
            if len(frames) == STEP:
                feed(STEP, -15)
                return "Песента продължава и след паузата"
            if len(frames) == STEP * 2:
                feed(PAUSE, -90)
            return ""
        session.recognize = decode
        with patch("live_transcript.time.monotonic", return_value=11.282):
            feed(STEP, -15)
            session.consume()
        text = buf.get_text(*buf.get_bounds(), True)
        self.assertEqual(text, "Песента продължава и след паузата\n")
        self.assertEqual(w.caption_timing.lyrics(text), "[00:01.25]" + text)
        self.assertEqual(w.partial_start, len(text))

    def test_no_silence_and_truncated_final(self):
        results = []
        def publish(kind, text, *_):
            if kind == "final":
                results.append(text)
                session.stop.set()
        session = Captions("test", publish)
        def feed():
            for _ in range(STEP):
                session.feed(b"x", -10)
        def decode(frames):
            if len(frames) < LIMIT:
                feed()
                return "all the lines that were already here"
            return "already here"
        session.recognize = decode
        feed()
        session.consume()
        self.assertEqual(results, ["all the lines that were already here"])

    def test_overflow_preserves_accepted_blocks_and_marks_gap(self):
        results = []
        def publish(kind, text, *_):
            if kind == "final":
                results.append(text)
                if text.startswith("[Audio skipped"):
                    session.stop.set()
        session = Captions("test", publish)
        session.blocks = Queue(maxsize=STEP)
        for _ in range(STEP + 2):
            session.feed(b"a", -10)
        def decode(frames):
            self.assertEqual(len(frames), STEP)
            session.feed(b"b", -10)
            return "before gap"
        session.recognize = decode
        with self.assertLogs("grabber", level="WARNING") as logs:
            session.consume()
        self.assertIn("lost 2 blocks", logs.output[0])
        self.assertEqual(results[0], "before gap")
        self.assertEqual(len(results), 2)

    def test_short_chorus_and_shortened_phrases(self):
        self.assertEqual(remove_overlap("останись со мной", "со мной"), "со мной")
        self.assertEqual(remove_overlap("I believe", "I believe"), "I believe")
        self.assertEqual(reconcile_preview("не хочу", "хочу"), "не хочу")
        self.assertEqual(reconcile_preview("не хочу", "♪"), "не хочу")
        self.assertEqual(reconcile_preview("one two three four", "one two"), "one two three four")

    def test_runaway_retry(self):
        from live_transcript import looping
        runaway = "nekaterių " + "ir " * 220
        self.assertTrue(looping(runaway))
        self.assertTrue(looping("and so " * 9))
        self.assertFalse(looping("never never never give up"))
        session = Captions("test", Mock())
        session.recognize = Mock(side_effect=[runaway, runaway, "некоторых европейских государств"])
        self.assertEqual(session.decode_window([b"a"], False), "")
        with self.assertLogs("grabber", level="WARNING"):
            self.assertEqual(session.decode_window([b"a"], True), "некоторых европейских государств")

    def test_lyrics_decoration(self):
        try:
            from grabber import lyric_line
        except (ImportError, ValueError) as exc:
            self.skipTest(str(exc))
        self.assertEqual(lyric_line("Здравей"), "♪ Здравей ♫")
        self.assertEqual(lyric_line("♪ Здравей ♫"), "♪ Здравей ♫")
        self.assertEqual(lyric_line(""), "")
        self.assertEqual(lyric_line("[Audio skipped]"), "[Audio skipped]")
