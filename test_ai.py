import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
import wave

import ai_audio as audio
import ai_text as text
from ai_worker import choose_device


class AI(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.db = self.folder / "db"
        self.enterContext(patch("mounted_models.LOCAL_MODELS", self.folder/"project-models"))

    def test_library(self):
        text.library("Save", "Track", "Музика и текст", self.db)
        self.assertIn("#1", text.library("Search", "муз*", path=self.db))
        self.assertEqual(text.library("Open", "1", path=self.db), "Музика и текст")
        text.library("Delete", "1", path=self.db)
        with self.assertRaises(ValueError):
            text.library("Open", "1", path=self.db)

    def test_playlist(self):
        tracks = [self.folder / name for name in ("Име 1.wav", "2.ogg")]
        for track in tracks:
            track.touch()
            text.playlist("Set", track, self.db)
        self.assertEqual(text.playlist("Set", path=self.db).splitlines(),
                         ["#EXTM3U", *map(str, tracks)])
        with self.assertRaises(ValueError):
            text.playlist("Other", path=self.db)

    def test_local_highlights(self):
        self.assertEqual(text.highlights("Song line.\nSong line.\nChorus"), "Song line.\nChorus")

    @patch("ai_text.send")
    def test_local(self, send):
        send.return_value = {"remote_host": "outside"}
        with self.assertRaises(ValueError):
            text.chat("Ollama", "alias", "", "", "private", "ask")
        self.assertNotIn("private", str(send.call_args_list))
        send.reset_mock()
        send.return_value = {"choices": [{"message": {"content": "OK"}}]}
        self.assertEqual(text.chat("llama.cpp","local","secret","https://example.com","x","q"), "OK")
        self.assertNotIn("secret", str(send.call_args))
        self.assertIn("127.0.0.1", send.call_args.args[0])

    @patch("ai_text.send")
    def test_online(self, send):
        with self.assertRaises(ValueError):
            text.chat("Compatible API","m","k","http://example.org","x","q")
        send.assert_not_called()
        send.return_value = {"content": [{"type":"text", "text":"answer"}]}
        self.assertEqual(text.chat("Claude","m","TEST_SECRET_97a","","x","q"), "answer")
        self.assertEqual(send.call_args.args[2]["x-api-key"], "TEST_SECRET_97a")
        self.assertNotIn("TEST_SECRET_97a", json.dumps(send.call_args.args[1]))

    @patch("ai_text.send")
    def test_fingerprint(self, send):
        send.return_value = {"status":"ok","results":[{"score":1,"recordings":[
            {"title":"Track","artists":[{"name":"Artist"}],"releasegroups":[{"title":"Album"}]}]}]}
        result = text.identify({"duration":120,"fingerprint":"xyz","filename":"private.wav"}, "key")
        self.assertIn("Artist — Track\nAlbum", result)
        self.assertNotIn("private", str(send.call_args))

    def test_timing(self):
        rows = [(59999,62000,"♪ chorus"),(65000,66000,"♪ chorus")]
        self.assertEqual(audio.lyrics(rows), "[01:00.00]♪ chorus\n[01:05.00]♪ chorus")
        self.assertIn("Unknown", audio.speakers(rows, [(60,62,"First")]))
        self.assertIn("First", audio.speakers(rows, [(60,62,"First")]))
        self.assertIn("+[01:05.00]", audio.compare(rows[:1],rows))

    def test_tempo(self):
        path = self.folder / "test.wav"
        with wave.open(str(path),"wb") as stream:
            stream.setparams((1,2,16000,0,"NONE",""))
            stream.writeframes((b"\x00\x40"*160 + bytes(15680))*16)
        self.assertIn("120.0 BPM", audio.tempo(path))

    def test_job_cancel(self):
        job = audio.Job()
        job.stop()
        with self.assertRaisesRegex(RuntimeError, "Cancelled"):
            job.run(["never-start"])

    def test_device(self):
        torch = Mock()
        for free, device in [(3,"cpu"),(8,"cuda")]:
            torch.cuda.mem_get_info.return_value = (free*1024**3, 16*1024**3)
            self.assertEqual(choose_device(torch, 6), device)

    @patch("ai_audio.find_weights", return_value=None)
    def test_install(self, _find):
        job = Mock()
        with patch.object(audio,"ROOT",self.folder), patch("shutil.which",return_value="uv"):
            audio.essentials(job, Mock())
            for name in ("Chat","Vocals","Instruments"):
                self.assertTrue((self.folder/name/"ready").exists())
            job.reset_mock()
            audio.essentials(job, Mock())
            job.run.assert_not_called()
            audio.module(job,"Chat","Run")
            self.assertEqual(job.run.call_args.args[1]["HF_HUB_OFFLINE"], "1")
            audio.module(job,"Chat","Remove")
            self.assertFalse((self.folder/"Chat").exists())
            with self.assertRaises(ValueError):
                audio.module(job,"Speakers","Install")
            job.run.side_effect = RuntimeError("failed")
            with self.assertRaises(RuntimeError):
                audio.module(job,"Chat","Install")
            self.assertFalse((self.folder/"Chat"/"ready").exists())

    def test_request_confirmation(self):
        try:
            import grabber
            import ai_studio as ui
        except (ValueError, ImportError) as exc:
            self.skipTest(str(exc))
        studio = ui.Studio.__new__(ui.Studio)
        studio.source = grabber.Gtk.TextBuffer()
        studio.source.set_text("source")
        studio.revision, studio.history, studio.prefs = 0, [], {}
        studio.start, studio.confirm, studio.status = Mock(), Mock(), Mock()
        studio.question, studio.language, studio.provider = Mock(), Mock(), Mock()
        studio.model, studio.key, studio.endpoint = Mock(), Mock(), Mock()
        studio.key.get_text.return_value = "PRIVATE"
        studio.model.get_text.return_value = "model"
        with patch.object(ui,"current",return_value="OpenAI"), patch.object(ui,"write_json") as write:
            studio.ask("Summarize")
            studio.confirm.assert_called_once()
            studio.start.assert_not_called()
            write.assert_not_called()
            studio.confirm.call_args.args[-1]()
            studio.forget()
            studio.start.call_args.args[-1]("stale answer")
            studio.status.set_text.assert_called_once()
        with patch.object(ui,"current",return_value="Ollama"), patch.object(ui,"write_json") as write:
            studio.settings()
            self.assertNotIn("PRIVATE", str(write.call_args))

    def test_gap_recovery(self):
        mix = [(0, 1000, "verse"), (2400, 3000, "chorus")]
        vocals = [(900, 1100, "partial"), (1200, 2200, "chorus"), (2400, 3000, "duplicate")]
        self.assertEqual(audio.recover(mix, vocals),
                         "[00:00.00]verse\n[00:01.20]chorus\n[00:02.40]chorus")
        self.assertEqual(len(mix), 2)

    def test_live_translation_clear(self):
        try:
            import grabber
            import ai_studio as ui
        except (ValueError, ImportError) as exc:
            self.skipTest(str(exc))
        studio = ui.Studio.__new__(ui.Studio)
        studio.source, studio.result = grabber.Gtk.TextBuffer(), grabber.Gtk.TextBuffer()
        studio.session, studio.pending, studio.job = 1, ui.deque(), None
        studio.stream, studio.language = ("Ollama", "local", "", ""), Mock()
        studio.start = Mock()
        with patch.object(ui, "current", return_value="Bulgarian"):
            studio.caption("one")
            studio.start.call_args.args[2]("едно")
            self.assertEqual(ui.read(studio.result), "едно\n")
            studio.caption("two")
            studio.clear_live()
            studio.start.call_args.args[2]("две")
            self.assertEqual(ui.read(studio.result), "")
            self.assertEqual(ui.read(studio.source), "")

    def test_shared_models(self):
        import mounted_models as mounted
        local = self.folder/"ai"
        nas = local/"Ai-DATA"
        vocals = local/"ComfyUI/models/audio/Demucs"/mounted.DEMUCS
        chat = nas/"ComfyUI/models/llm_gguf"/mounted.MISTRAL
        for path in (vocals, chat):
            path.parent.mkdir(parents=True)
            path.write_bytes(b"GGUF")
        with patch.object(mounted,"roots",return_value=[local, nas]), \
                patch.object(audio,"ROOT",self.folder/"modules"), patch("shutil.which",return_value="uv"):
            for name, path in (("Chat", chat), ("Vocals", vocals)):
                job = Mock()
                audio.module(job, name, "Install")
                env = job.run.call_args.args[1]
                self.assertEqual(env["GRABBER_WEIGHTS"], str(path))
                self.assertEqual(env["HF_HUB_OFFLINE"], "1")
                audio.module(job, name, "Run")
                self.assertEqual(job.run.call_args.args[1]["GRABBER_WEIGHTS"], str(path))
                path.rename(path.with_suffix(".offline"))
                with self.assertRaisesRegex(ValueError, "Reconnect"):
                    audio.module(job, name, "Run")
                path.with_suffix(".offline").rename(path)
                audio.module(job, name, "Remove")
                self.assertEqual(path.read_bytes(), b"GGUF")

    def test_local_huggingface(self):
        import mounted_models as mounted
        folder = self.folder/"hf_downloads"/mounted.AST
        folder.mkdir(parents=True)
        (folder/"config.json").touch()
        with patch.object(mounted, "roots",return_value=[self.folder]):
            self.assertIsNone(mounted.find_weights("Instruments"))
            (folder/"model.safetensors").touch()
            self.assertEqual(mounted.find_weights("Instruments"), folder)

    def test_setup_request_is_one_shot(self):
        request = self.folder/".install-essentials-once"
        self.assertFalse(audio.take_setup_request(request))
        request.touch()
        self.assertTrue(audio.take_setup_request(request))
        self.assertFalse(audio.take_setup_request(request))

    @patch("ai_audio.find_weights", return_value=None)
    def test_setup_continues_after_failure(self, _find):
        with patch.object(audio, "ROOT", self.folder), patch.object(audio, "module") as install:
            install.side_effect = [RuntimeError("Offline"), None, None]
            with self.assertRaisesRegex(RuntimeError, "Instruments"):
                audio.essentials(audio.Job(), Mock())
            self.assertEqual([call.args[1] for call in install.call_args_list],
                             ["Instruments", "Vocals", "Chat"])

    def test_speakers_queued_only_when_complete(self):
        import mounted_models as mounted
        cache = self.folder/"hf_downloads/hub"/("models--"+mounted.SPEAKERS.replace("/", "--"))
        (cache/"refs").mkdir(parents=True)
        (cache/"refs/main").write_text("a"*40)
        snapshot = cache/"snapshots"/("a"*40)
        with patch.object(mounted,"roots",return_value=[self.folder]), \
                patch.object(audio,"ROOT",self.folder/"modules"), patch("shutil.which",return_value="uv"):
            for item in mounted.SPEAKER_FILES:
                self.assertIsNone(mounted.find_weights("Speakers"))
                path = snapshot/item
                path.parent.mkdir(parents=True,exist_ok=True)
                path.write_bytes(b"fixture")
            self.assertEqual(mounted.find_weights("Speakers"),snapshot)
            job = Mock()
            self.assertIn("Speakers", audio.essentials(job, Mock()))
            env = job.run.call_args.args[1]
            self.assertEqual(env["GRABBER_WEIGHTS"], str(snapshot))
            self.assertEqual(env["HF_HUB_OFFLINE"], "1")
            self.assertNotIn("HF_TOKEN",env)

    def test_project_models_without_mounts(self):
        import mounted_models as mounted
        for name, items in {
            "Chat": [mounted.MISTRAL],
            "Vocals": [mounted.DEMUCS],
            "Speakers": mounted.SPEAKER_FILES,
            "Instruments": ["config.json","model.safetensors","preprocessor_config.json"],
        }.items():
            folder = mounted.LOCAL_MODELS/name
            for item in items:
                path = folder/item
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b"GGUF")
            with patch.object(mounted,"roots",side_effect=AssertionError("mount accessed")):
                self.assertTrue(mounted.find_weights(name).is_relative_to(folder))
