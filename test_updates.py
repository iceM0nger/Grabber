import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
import zipfile

from ai_audio import Job
import updates as up


def release(payload, tag="2026.12.22.010101"):
    asset = dict(name="yt-dlp", size=len(payload),
                 digest="sha256:"+hashlib.sha256(payload).hexdigest())
    return dict(tag_name=tag, assets=[asset])


class UpdateTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.job = Job()

    def test_swap_rollback_and_cancel(self):
        path = self.root/"suite"
        path.mkdir()
        (path/"version").write_text("1")
        with up.stage(self.job,path) as new:
            new.mkdir()
            (new/"version").write_text("2")
        self.assertEqual((path/"version").read_text(),"2")
        with self.assertRaises(RuntimeError):
            with up.stage(self.job,path) as new:
                new.mkdir()
                self.job.stop()
        self.assertEqual((path/"version").read_text(),"2")
        up.exchange(path,up.previous(path))
        self.assertEqual((path/"version").read_text(),"1")

    def test_no_link_replacement(self):
        active=self.root/"active"
        active.symlink_to(self.root/"elsewhere")
        with self.assertRaises(ValueError):
            with up.stage(self.job,active):
                self.fail("followed a link")

    def test_yt_channels_and_stable_return(self):
        with patch.object(up,"installed",return_value="2026.12.23"), \
                patch.object(up,"current_channel",return_value="Nightly"), \
                patch.object(up,"api",return_value=release(b"bytes","2026.12.12")) as api:
            for channel,repo in up.CHANNELS.items():
                result = up.check(self.job,"yt-dlp",channel=channel)
                self.assertIn("/"+repo+"/releases/latest",api.call_args.args[0])
                self.assertEqual(bool(result.plan),channel!="Nightly")

    def test_github_reject_unverified_assets(self):
        data = release(b"archive")
        data["assets"][0].pop("digest")
        with self.assertRaises(ValueError):
            up.github_release(data)
        with self.assertRaises(ValueError):
            up.github_release(release(b"a","../unexpected"))

    def test_yt_archive_activation_and_bad_download(self):
        stream = io.BytesIO()
        with zipfile.ZipFile(stream,"w") as archive:
            archive.writestr("__main__.py","print('2026.12.22.010101')")
        payload = stream.getvalue()
        plan = up.github_release(release(payload),"Master")
        tools = self.root/"tools"
        (tools/"python").mkdir(parents=True)
        (tools/"yt-dlp").write_bytes((up.TOOLS/"yt-dlp").read_bytes())
        with patch.object(up,"TOOLS",tools):
            with patch.object(up,"fetch",return_value=io.BytesIO(payload)) as fetch:
                up.install_downloader(self.job,plan)
                self.assertIn("yt-dlp-master-builds",fetch.call_args.args[0])
            self.assertEqual(up.current_channel(),"Master")
            self.assertEqual(up.installed("yt-dlp"),plan[0])
            with patch.object(up,"fetch",return_value=io.BytesIO(b"x"*len(payload))):
                with self.assertRaisesRegex(ValueError,"checksum"):
                    up.install_downloader(self.job,plan)
            self.assertEqual((tools/"python/yt-dlp").read_bytes(),payload)

    def test_ffmpeg_development_channel(self):
        job = Mock()
        job.run.return_value = b"b"*40+b"\trefs/heads/master\n"
        with patch.object(up,"ff_current",return_value="9.1"), patch.object(up,"ff_commit",return_value=""):
            result = up.check(job,"FFmpeg suite",ff_channel="Development")
            self.assertEqual(result.plan,"b"*40)
            self.assertIn("refs/heads/master",job.run.call_args.args[0])
        with patch.object(up,"ff_current",return_value="dev bbbbbbbbb"),patch.object(up,"ff_commit",return_value="b"*40):
            self.assertFalse(up.ff_check(job,"Development").plan)

    def test_ffmpeg_preview_activation_and_return(self):
        runtime = self.root/"runtime"
        runtime.mkdir()
        (runtime/"working").touch()
        (self.root/"ffmpeg").write_text("launcher")
        job = Mock()
        commit = "a"*40
        def run(args,*unused,**kwargs):
            if args[1]=="init":
                args[-1].mkdir()
            if args[1]=="rev-parse":
                return commit.encode()
            if args[0]=="make":
                for name in up.FF:
                    (kwargs["cwd"]/name).write_text(name)
            if args[1]=="-version":
                return b"ffmpeg version snapshot"
            return b"pulse"
        job.run.side_effect = run
        with patch.object(up,"TOOLS",self.root), patch.object(up.shutil,"which",return_value="found"):
            up.install_suite(job,commit,Mock())
            self.assertEqual(up.ff_current(job),"dev aaaaaaaaa")
            for name in up.FF:
                self.assertEqual((runtime/"libexec"/name).read_text(),name)
            up.exchange(runtime,up.previous(runtime))
            self.assertTrue((runtime/"working").is_file())
            self.assertFalse(up.ff_commit())

    def test_ffmpeg_rollback_on_failed_test(self):
        runtime = self.root/"runtime"
        runtime.mkdir()
        (runtime/"working").touch()
        with patch.object(up,"target",return_value=runtime), \
                patch.object(up,"build_preview",side_effect=RuntimeError("compile failed")):
            with self.assertRaises(RuntimeError):
                up.install_suite(self.job,"a"*40,Mock())
        self.assertTrue((runtime/"working").exists())

    def test_model_checksum_and_cache(self):
        dest=self.root/"current.bin"
        dest.write_bytes(b"old")
        source=self.root/"ai/models/weights"
        source.parent.mkdir(parents=True)
        source.write_bytes(b"new")
        model=up.Model("test/model",dest,("weights",))
        info={"sha":"a"*40,"siblings":[{"rfilename":"weights","size":3,
                "lfs":{"sha256":hashlib.sha256(b"new").hexdigest()}}]}
        plan=up.manifest(model,info)
        with patch.object(up,"roots",return_value=[]),patch.object(up,"fetch",return_value=io.BytesIO(b"bad")):
            with self.assertRaises(ValueError):
                up.install_model(self.job,model,plan,"",Mock())
        self.assertEqual(dest.read_bytes(),b"old")
        with patch.object(up,"roots",return_value=[self.root/"ai"]),patch.object(up,"fetch") as fetch:
            up.install_model(self.job,model,plan,"",Mock())
            fetch.assert_not_called()
        self.assertEqual(dest.read_bytes(),b"new")
        self.assertEqual(up.previous(dest).read_bytes(),b"old")
        self.assertTrue(source.is_file())

    def test_engine_check(self):
        folder = self.root/"Chat"
        folder.mkdir()
        (folder/"ready").write_text(str(self.root))
        job=Mock()
        job.run.return_value=json.dumps({"dry_run":True,"changes":[
            {"name":"llama-cpp-python","version":"0.3.40","action":"installed"}]}).encode()
        with patch.object(up,"MODULES",self.root):
            result=up.check(job,"Chat")
        self.assertEqual(result.latest,"0.3.40")
        self.assertIn("--dry-run",job.run.call_args.args[0])

    def test_system_is_read_only(self):
        job=Mock()
        job.run.return_value=b"spectacle 1:6.8.4-1 -> 1:6.8.5-1\n"
        values=up.system_check(job,{"Spectacle":"1:6.8.4-1","Deno":"1.0"})
        self.assertTrue(values["Spectacle"].plan)
        self.assertFalse(values["Deno"].plan)
        self.assertEqual(job.run.call_args.args[0],["pala","-Qu","spectacle","deno"])

    def test_pala_terminal(self):
        for terminal,flag in (("konsole","--hold"),("ghostty","--wait-after-command")):
            paths = {tool:"/usr/bin/"+tool for tool in ("pala",terminal,"octopi")}
            with patch.object(up.shutil,"which",side_effect=paths.get):
                self.assertEqual(up.pala_command(),[paths[terminal],flag,"-e",paths["pala"],"-Syu"])
        with patch.object(up.shutil,"which",return_value=None):
            with self.assertRaisesRegex(ValueError,"Pala"):
                up.pala_command()

    def test_pala_inventory(self):
        job = Mock()
        job.run.return_value = b"deno 2.9.9-2.1\n"
        with patch.object(up.shutil,"which",return_value="/usr/bin/pala"):
            self.assertEqual(up.system_installed(job),{"Deno":"2.9.9-2.1"})
        job.run.assert_called_once_with(["pala","-Q"],timeout=20)
