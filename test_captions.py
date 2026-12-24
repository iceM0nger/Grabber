"""Regression tests for the live Whisper pipe. No hardware or models required."""
import io
import unittest
from unittest.mock import ANY, Mock, patch

from live_transcript import Captions


def helper(reply):
    return Mock(stdin=io.BytesIO(), stdout=io.BytesIO(b"ready\n" + reply))


class CaptionProtocol(unittest.TestCase):
    def setUp(self):
        self.session = Captions("ggml-large-v3-turbo.bin", Mock())
        self.session.binary = "helper"
        self.session.cpu = False

    def test_debugger_line_retries_same_audio_on_cpu(self):
        first = helper(b"[New LWP 2811535 (id 2)]\n")
        retry = helper(b"caption\tHello again\n")
        with patch("live_transcript.subprocess.Popen", side_effect=[first, retry]) as spawn:
            self.session._launch()
            frames = [bytes(33000)]
            self.assertEqual(self.session.recognize(frames), "Hello again")
            self.assertEqual(spawn.call_args.args[0][-1], "cpu")
            self.assertEqual(retry.stdin.getvalue()[4:], frames[0])

    def test_no_infinite_retry_or_partial_debug_text(self):
        with patch("live_transcript.subprocess.Popen",
                   side_effect=[helper(b""), helper(b"caption\ttruncated")]) as spawn:
            self.session._launch()
            with self.assertRaises(RuntimeError):
                self.session.recognize([bytes(1024)])
            self.assertEqual(spawn.call_count, 2)

    def test_empty_and_multilingual_results(self):
        with patch("live_transcript.subprocess.Popen",
                   return_value=helper("caption\t\ncaption\tЗдравей!\n".encode())):
            self.session._launch()
            self.assertEqual(self.session.recognize([]), "")
            self.assertEqual(self.session.recognize([]), "Здравей!")

    def test_clear_discards_old_audio_without_reloading_model(self):
        from live_transcript import STEP
        self.session.feed(b"old", 0)
        self.session.clear()
        for _ in range(STEP):
            self.session.feed(b"new", 0)
        def recognize(frames):
            self.session.stop.set()
            self.assertEqual(frames, [b"new"] * STEP)
            return "fresh"
        self.session.recognize = recognize
        self.session.consume()
        self.session.publish.assert_called_once_with("partial", "fresh", 1, ANY)

    def test_musical_notes_survive_live_protocol_and_lyrics(self):
        from caption_export import CaptionTiming
        lyric = "♪ Здравей, свят ♫"
        proc = helper(("caption\t" + lyric + "\n").encode())
        with patch("live_transcript.subprocess.Popen", return_value=proc):
            self.session._launch()
            text = self.session.recognize([])
        self.assertEqual(text, lyric)
        timing = CaptionTiming()
        timing.update(text, timing.origin, True)
        self.assertEqual(timing.lyrics(text), "[00:00.00]" + lyric + "\n")

    def test_refresh_only_old_helper_with_selected_runtime(self):
        import os
        import tempfile
        from pathlib import Path
        import live_transcript as live
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            runtime = root/"build-cuda-test"
            packaged = runtime/"bin/live-whisper"
            packaged.parent.mkdir(parents=True)
            packaged.write_bytes(b"old")
            os.utime(packaged, (1, 1))
            def compile_helper(args, **kwargs):
                self.assertIn("-I" + str(runtime/"include"), args)
                self.assertIn("-L" + str(runtime/"lib"), args)
                Path(args[-1]).write_bytes(b"new")
                return Mock(returncode=0)
            with patch.multiple(live, RUNTIME=runtime, LIB=runtime/"lib", BUNDLED=True,
                                CACHE=root/"cache"), patch.object(live.subprocess, "run",
                                side_effect=compile_helper) as compiler:
                target = live.build_helper()
                self.assertEqual(target.read_bytes(), b"new")
                self.assertEqual(live.build_helper(), target)
                self.assertEqual(packaged.read_bytes(), b"old")
                compiler.assert_called_once()

    def test_language_lock_protocol_and_manual_selection(self):
        self.session.language = "ru"
        with patch("live_transcript.subprocess.Popen", return_value=helper(b"caption\tOK\n")) as spawn:
            self.session._launch()
            self.assertEqual(spawn.call_args.args[0][-2], "ru")
        self.session.language = "stable"
        proc = helper("language\tru\ncaption\tЗдравствуй!\n".encode())
        with patch("live_transcript.subprocess.Popen", return_value=proc):
            self.session._launch()
            self.assertEqual(self.session.recognize([]), "Здравствуй!")
            self.assertEqual(self.session.language, "ru")
