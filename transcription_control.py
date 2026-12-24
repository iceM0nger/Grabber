"""Pause only the subprocess owned by the file transcription worker."""
import signal
import subprocess
from threading import Condition


class FileControl:
    def __init__(self):
        self.paused = False
        self._changed = Condition()
        self._process = None

    def set_paused(self, paused):
        with self._changed:
            if self._process is not None:
                self._process.send_signal(signal.SIGSTOP if paused else signal.SIGCONT)
            self.paused = paused
            self._changed.notify_all()

    def run(self, args, *, check=False, **kwargs):
        # Serialize process handoff with pause so a conversion cannot start
        # Whisper while the queue is paused.
        with self._changed:
            self._changed.wait_for(lambda: not self.paused)
            self._process = proc = subprocess.Popen(args, **kwargs)
        try:
            with proc:
                stdout, stderr = proc.communicate()
        finally:
            with self._changed:
                self._process = None
                self._changed.wait_for(lambda: not self.paused)
        result = subprocess.CompletedProcess(args, proc.returncode, stdout, stderr)
        if check:
            result.check_returncode()
        return result
