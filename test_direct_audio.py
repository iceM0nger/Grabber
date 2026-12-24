import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
import wave

import ai_audio
import direct_audio as audio


def sample(seconds=1):
    out = io.BytesIO()
    with wave.open(out, "wb") as stream:
        stream.setparams((1, 2, 16000, 0, "NONE", ""))
        stream.writeframes(bytes(32000 * seconds))
    return out.getvalue()


class DirectAudioTests(unittest.TestCase):
    def test_limit_and_corrupt_clip(self):
        self.assertEqual(audio.duration(sample(20)), 20)
        for clip in (b"", sample(0), sample(21), sample()[:-1]):
            with self.assertRaises(ValueError):
                audio.duration(clip)

    def test_capture_is_monitor_only(self):
        job = Mock()
        with self.assertRaises(ValueError):
            audio.capture(job, monitor="microphone")
        job.run.assert_not_called()
        def record(args, timeout):
            self.assertEqual(args[args.index("-i")+1], "sink.monitor")
            self.assertEqual(args[args.index("-t")+1], "20")
            args[-1].write_bytes(sample())
        job.run.side_effect = record
        self.assertEqual(audio.capture(job, monitor="sink.monitor"), sample())
        self.assertFalse(job.run.call_args.args[0][-1].exists())

    def test_replay_raw(self):
        job = Mock()
        audio.replay(job, sample())
        self.assertEqual(job.run.call_args.kwargs["data"], bytes(32000))

    def test_audio_is_independent_of_whisper(self):
        clip, job = sample(), Mock()
        with patch("ai_audio.analyze", return_value="private transcript"), \
                patch("direct_audio.ask_clip", return_value="heard words") as ask:
            result = audio.compare_clip(job, Mock(), clip, "whisper")
            self.assertEqual(result, ("private transcript","heard words",""))
            ask.assert_called_once_with(job,clip,audio.TRANSCRIBE)
            self.assertNotIn("private transcript", str(ask.call_args))

    def test_local_worker_files_and_cleanup(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/"Chat").mkdir()
            (root/"Chat/ready").touch()
            def worker(args, env, data, timeout):
                self.assertEqual(env["HF_HUB_OFFLINE"], "1")
                self.assertEqual(args[-2].read_bytes(), sample())
                self.assertEqual(data, b"question")
                args[-1].write_text("answer")
            job = Mock()
            job.run.side_effect = worker
            with patch.object(ai_audio, "ROOT",root), patch.object(audio,"MODEL",root/"Chat/ready"), \
                    patch.object(audio,"ENCODER",root/"Chat/ready"):
                self.assertEqual(audio.ask_clip(job, sample(), "question"), "answer")
                self.assertFalse(job.run.call_args.args[0][-2].exists())

    def test_whisper_survives_missing_gemma(self):
        with patch("ai_audio.analyze", return_value="original"), \
                patch("direct_audio.ask_clip", side_effect=ValueError("missing")):
            self.assertEqual(audio.compare_clip(Mock(),Mock(),sample(),"model"),
                             ("original", "", "missing"))

    def test_tone_marker_independent_of_model(self):
        import math
        import struct
        self.assertEqual(audio.tone_ranges(sample()), [])
        clip = bytearray(sample())
        for i in range(3200,12800):
            struct.pack_into("<h",clip,44+2*i,int(12000*math.sin(2*math.pi*i/16)))
        self.assertEqual(audio.tone_ranges(clip), [(0.2,0.8)])
