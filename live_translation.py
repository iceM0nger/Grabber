"""One private Chat process per live translation session, started on demand."""
import json
import subprocess
from pathlib import Path
from threading import Lock, Thread

from ai_audio import ROOT, WORKER, module_env
from direct_audio import MODEL as GEMMA
from mounted_models import MISTRAL


class Translator:
    def __init__(self):
        folder = ROOT / "Chat"
        try:
            weights = (folder / "ready").read_text().strip()
        except OSError:
            raise ValueError("Install Chat in AI → Modules and downloads first.") from None
        self.env = module_env(folder)
        self.env.pop("GRABBER_WEIGHTS", None)
        # The Mistral installation includes llama-cpp-python. Gemma can
        # translate text with the same runtime, without its audio projector.
        self.name = "Chat"
        if Path(weights).name == MISTRAL and GEMMA.is_file():
            weights = str(GEMMA)
            self.name = "Gemma"
        if weights:
            if not Path(weights).exists():
                raise ValueError("Reconnect the Chat model drive or reinstall Chat.")
            self.env["GRABBER_WEIGHTS"] = weights
        self.command = [folder / "env/bin/python", WORKER, "Chat", "stream", "", ""]
        self.lock = Lock()
        self.process = None
        self.closed = False

    def translate(self, text, language):
        # The Studio queue serializes requests. Never block close() on inference.
        with self.lock:
            if self.closed:
                raise RuntimeError("Translation stopped.")
            if self.process is None:
                self.process = subprocess.Popen(
                    self.command, env=self.env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL, text=True, encoding="utf-8", bufsize=1)
            proc = self.process
        try:
            proc.stdin.write(json.dumps([language, text]) + "\n")
            answer = json.loads(proc.stdout.readline())
            if not isinstance(answer, str) or not answer.strip():
                raise ValueError
            return answer.strip()
        except (ValueError, OSError):
            raise RuntimeError("Local translation failed. Check the Chat module in AI.") from None

    def close(self):
        with self.lock:
            self.closed = True
            proc, self.process = self.process, None
        if proc is not None:
            proc.terminate()

            def reap():
                try:
                    proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
                finally:
                    proc.stdout.close()
                    proc.stdin.close()

            Thread(target=reap, daemon=True).start()
