import json
from pathlib import Path
import shlex
import tempfile
import unittest
from unittest.mock import Mock

import downloader as dl

FIXTURE = {"title":"Concert","duration_string":"5:45","subtitles":{"bg":[]},
           "formats":[
               dict(format_id="sb",vcodec="images",acodec="none",ext="mhtml"),
               dict(format_id="bad",has_drm=True,acodec="opus"),
               dict(format_id="137",height=1080,fps=60,vcodec="avc1",acodec="none",ext="mp4"),
               dict(format_id="a-en",vcodec="none",acodec="aac",language="en",abr=128,filesize=1048576),
               dict(format_id="18",vcodec="avc1",acodec="aac",height=360)]}
COMBINED,AUDIO,VIDEO = dl.tracks(FIXTURE)


class DownloaderTests(unittest.TestCase):
    def test_inspect(self):
        job = Mock()
        job.run.return_value=json.dumps({"entries":[FIXTURE]}).encode()
        info,tracks=dl.probe(job,"https://example.org/a")
        self.assertIn("Concert",info)
        self.assertIn("bg",info)
        self.assertEqual(len(tracks),3)
        self.assertIn("60 fps",VIDEO.label)
        self.assertIn("128 kb/s",AUDIO.label)
        self.assertIn("1.0 MiB",AUDIO.label)
        self.assertIn("en",AUDIO.label)
        self.assertIn("--no-playlist",job.run.call_args.args[0])

    def test_pair(self):
        for fmt in ("MP4","MKV"):
            args=dl.arguments(dl.Options(output=fmt,video=VIDEO,audio=AUDIO))
            self.assertEqual(args[args.index("-f")+1],"b*[format_id=137]+b*[format_id=a-en]")
            self.assertEqual(args[args.index("--merge-output-format")+1],fmt.lower())
            self.assertIn("--remux-video",args)

    def test_multilingual_merge(self):
        second = dl.Track("bg",False,True,"Bulgarian",acodec="aac")
        for video in (VIDEO,None):
            args = dl.arguments(dl.Options(output="MKV",video=video,audio=AUDIO,additional=(second,)))
            self.assertIn("--audio-multistreams",args)
            prefix = "b*[format_id=137]" if video else "bv"
            self.assertEqual(args[args.index("-f")+1],prefix+"+b*[format_id=a-en]+b*[format_id=bg]")
            self.assertIn("[aa-en] [abg]",args[args.index("-o")+1])
            self.assertNotIn("--embed-metadata",args)
        self.assertNotIn("--audio-multistreams",dl.arguments(dl.Options(audio=AUDIO)))

    def test_invalid_extra_tracks(self):
        opus = dl.Track("opus",False,True,"Opus",acodec="opus")
        for options in (dict(),dict(audio=AUDIO),dict(audio=COMBINED),
                        dict(audio=opus,output="MP3"),dict(audio=opus,output="WebM"),
                        dict(audio=opus,playlist=True),dict(audio=opus,video=COMBINED)):
            with self.subTest(options=options), self.assertRaises(ValueError):
                dl.arguments(dl.Options(additional=(AUDIO,),**options))

    def test_extra_track_selection(self):
        try:
            import grabber
        except (ImportError,ValueError) as exc:
            self.skipTest(str(exc))
        second = dl.Track("bg",False,True,"Bulgarian")
        panel = Mock(video_mode=True,extra_buttons={AUDIO:Mock(),second:Mock()})
        panel.selections.return_value = (VIDEO,AUDIO)
        self.assertEqual(grabber.VideoTools.additional_tracks(panel),(second,))
        panel.selections.return_value = (COMBINED,None)
        self.assertEqual(grabber.VideoTools.additional_tracks(panel),())

    def test_audio_and_quality(self):
        for fmt in ("Opus","MP3","M4A","FLAC","WAV","Audio only"):
            args=dl.arguments(dl.Options(output=fmt,audio=AUDIO,rate="192K"))
            self.assertEqual(args[args.index("-f")+1],"b*[format_id=a-en]")
            self.assertIn("-x",args)
            self.assertEqual("192K" in args,fmt in ("Opus","MP3","M4A"))

    def test_combined(self):
        args=dl.arguments(dl.Options(video=COMBINED))
        self.assertEqual(args[args.index("-f")+1],"b*[format_id=18]")
        with self.assertRaises(ValueError):
            dl.arguments(dl.Options(video=COMBINED,audio=AUDIO))

    def test_reject_incompatible_webm_and_invalid_selectors(self):
        with self.assertRaisesRegex(ValueError,"WebM"):
            dl.arguments(dl.Options(output="WebM",video=VIDEO,audio=AUDIO))
        with self.assertRaises(ValueError):
            dl.arguments(dl.Options(video=dl.Track("138/best",True,False,"invalid")))

    def test_playlist_clips_extras(self):
        args=dl.arguments(dl.Options(playlist=True,items="1-3,6",start="01:02",end="1:02:03",
                                     subs="en,bg,ru",automatic=True,metadata=True,thumbnail=True,height=720))
        for value in ("--yes-playlist","1-3,6","*62-3723","--write-auto-subs","--embed-chapters",
                      "--write-thumbnail","en,bg,ru","--no-overwrites"):
            self.assertIn(value,args)
        self.assertIn("height<=720",args[args.index("-f")+1])

    def test_reject_invalid_settings(self):
        for options in (dict(playlist=True,items="1--2"),dict(playlist=True,video=VIDEO),
                        dict(start="1:60"),dict(start="01:20",end="80"),dict(subs="--exec foo")):
            with self.assertRaises(ValueError):
                dl.arguments(dl.Options(**options))
        for bad in ("--version","file:///foo","foo bar"):
            with self.assertRaises(ValueError):
                dl.address(bad)

    def test_options(self):
        rows=dl.catalogue("  General Options:\n    -F, --list-formats   List available\n"
                          "                         formats\n  Preset Aliases:\n    -t mp4    Merge\n")
        self.assertEqual(rows[0][2:],["--list-formats","List available formats"])
        self.assertEqual(rows[-1][2],"-t mp4")
        args=["-o","space in name","--","https://example.org/?a=b&z=2"]
        self.assertEqual(dl.custom_command(shlex.join(args))[1:],args)

    def test_progress_and_output_boundary(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory=Path(tmp)
            path=directory/"song.mp4"
            path.touch()
            job=Mock()
            progress,saved=[],[]
            def stream(args,folder,callback,env):
                self.assertEqual(args[-2:],["--","https://example.org/"])
                callback(dl.PROGRESS+"25.2%")
                callback(dl.SAVED+json.dumps(str(path)))
            job.stream.side_effect=stream
            def download():
                return dl.transfer(job,"https://example.org/",directory,dl.Options(),progress.append,saved.append)
            self.assertEqual(download(),[path])
            self.assertEqual(saved,[path])
            self.assertEqual(progress,["25.2%"])
            path=Path(__file__).resolve()
            with self.assertRaises(ValueError):
                download()

    def test_selection_reset(self):
        try:
            import grabber
        except (ImportError,ValueError) as exc:
            self.skipTest(str(exc))
        panel=Mock()
        grabber.VideoTools.changed(panel)
        self.assertEqual(panel.track_list,[])
        panel.audio.set_tracks.assert_called_once_with([])
        panel.video.set_tracks.assert_called_once_with([])
        panel.playlist.get_active.return_value=True
        self.assertEqual(grabber.VideoTools.selections(panel),(None,None))

    def test_mp3_fallback(self):
        job=Mock()
        job.run.side_effect=[b"libopus",b"libmp3lame"]
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(RuntimeError,"No media"):
                dl.transfer(job,"https://example.org",Path(tmp),dl.Options(output="MP3"),Mock(),Mock())
            self.assertEqual(job.stream.call_args.args[-1]["GRABBER_BUNDLED_FFMPEG"],"1")

    def test_multi_value_and_preset(self):
        self.assertEqual(dl.option_args("--print-to-file TEMPLATE FILE","--print-to-file",
                                       "'%(title)s' 'file name.txt'"),
                         ["--print-to-file","%(title)s","file name.txt"])
        self.assertEqual(dl.option_args("-t mp4","-t mp4",""),["-t","mp4"])
        with self.assertRaises(ValueError):
            dl.option_args("--alias ALIASES OPTIONS","--alias","test")
