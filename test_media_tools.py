import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import media_tools as media


class MediaTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_local_first_then_system(self):
        with patch.object(media, "TOOLS", self.root), patch("shutil.which", return_value="/usr/bin/ffmpeg"):
            launcher = self.root/"ffmpeg"
            launcher.touch(mode=0o755)
            self.assertEqual(media.tool("ffmpeg"), "/usr/bin/ffmpeg")
            (self.root/"libexec").mkdir()
            (self.root/"libexec/ffmpeg").touch(mode=0o755)
            self.assertEqual(media.tool("ffmpeg"), str(launcher))

    def test_reject_invalid_urls(self):
        job = Mock()
        for value in ("", "--help", "file:///tmp/test", "https://", "https://a https://b"):
            with self.assertRaises(ValueError):
                media.download(job, value, self.root)
        job.run.assert_not_called()

    def test_download_path_and_flags(self):
        path = self.root/"София [clip].mp4"
        path.touch()
        job = Mock()
        job.run.return_value = json.dumps(str(path)).encode()
        url = "https://example.org/a?x=3&y=4"
        self.assertEqual(media.download(job,url,self.root),path)
        args = job.run.call_args.args[0]
        self.assertEqual(args[-2:], ["--", url])
        for arg in ("--ignore-config", "--no-overwrites", "--no-playlist"):
            self.assertIn(arg, args)
        with self.assertRaises(ValueError):
            media.download(job,url,self.root/"other")

    def test_probe_details_and_play(self):
        job = Mock()
        path = self.root/"demo file.mp4"
        job.run.return_value = json.dumps({"format":{"duration":"3.5"},"streams":[
            {"codec_type":"video","codec_name":"h264","width":640,"height":480},
            {"codec_type":"audio","codec_name":"aac"}]}).encode()
        self.assertEqual(media.details(job,path), "demo file.mp4 · 640×480 h264 · aac · 3.5 s")
        media.play(job,path)
        self.assertEqual(job.run.call_args.args[0][-1],path)

    def test_cancel_job(self):
        try:
            import grabber
        except (ImportError, ValueError) as exc:
            self.skipTest(str(exc))
        panel = Mock()
        grabber.VideoTools.cancel(panel)
        panel.job.stop.assert_called_once()
