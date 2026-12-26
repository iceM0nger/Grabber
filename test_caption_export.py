"""Live text snapshots and lyric timing, with no microphone or GPU."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from caption_export import CaptionTiming, save_snapshot
from live_transcript import BLOCK, STEP, Captions


class ExportTests(unittest.TestCase):
    def test_phrase_time_comes_from_audio(self):
        session = Captions("model", Mock())
        with patch("live_transcript.time.monotonic", return_value=42.032):
            for _ in range(STEP):
                session.feed(bytes(BLOCK * 2), -15)
        def recognize(_):
            session.stop.set()
            return "hello"
        session.recognize = recognize
        session.consume()
        self.assertAlmostEqual(session.publish.call_args.args[3], 42.)

    def test_revision_pause_blank_and_reset(self):
        timing = CaptionTiming()
        timing.origin = 100
        timing.update("Hi", 101.25, False)
        timing.update("Hi again", 102, False)
        timing.commit()
        timing.update("noise", 120, False)
        timing.update("", 121, True)
        timing.update("Здравей", 159.999, False)
        self.assertEqual(timing.lyrics("Hi again\nЗдравей"), "[00:01.25]Hi again\n[01:00.00]Здравей\n")
        timing.reset()
        timing.update("New", timing.origin - .001, True)
        self.assertEqual(timing.lyrics("New\n"), "[00:00.00]New\n")

    def test_filename_and_utf8(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp)/"проба"
            path = save_snapshot(dest, ".txt", "Здравей! 🎵")
            self.assertEqual(path.suffix, ".txt")
            with self.assertRaises(FileExistsError):
                save_snapshot(dest, ".txt", "overwrite")
            with self.assertRaises(ValueError):
                save_snapshot(path, ".lrc", "overwrite")
            self.assertEqual(path.read_bytes(), "Здравей! 🎵".encode())

    def test_live_text_frozen_before_save_dialog(self):
        try:
            import grabber
        except (ImportError, ValueError) as exc:
            self.skipTest(str(exc))
        w = Mock(partial_start=0, closing=False, caption_timing=CaptionTiming())
        buf = grabber.Gtk.TextBuffer()
        w.caption_view = grabber.CaptionView(buf, w.caption_timing)
        w.transcript.get_buffer.return_value = buf
        adj = w.caption_scroll.get_vadjustment.return_value
        adj.get_upper.return_value = adj.get_value.return_value = adj.get_page_size.return_value = 0
        w.caption_timing.origin = 10
        for kind, word, when in [('partial','one',11), ('final','one!',11), ('partial','две',14)]:
            grabber.Grabber.caption_update(w, w.captions, kind, word, started=when)
        with tempfile.TemporaryDirectory() as tmp, patch.object(grabber.Gtk, 'FileDialog') as dialog:
            w.directory.return_value = Path(tmp)
            for ext, expected in [('.txt','one!\nдве'), ('.lrc','[00:01.00]one!\n[00:04.00]две\n')]:
                grabber.Grabber.export_captions(w,ext)
                callback = dialog.return_value.save.call_args.args[-1]
                if ext == '.lrc':
                    grabber.Grabber.clear_captions(w)
                dest = Path(tmp)/('song'+ext)
                w.selection.return_value = dest
                callback(dialog.return_value, None)
                self.assertEqual(dest.read_text(), expected)
