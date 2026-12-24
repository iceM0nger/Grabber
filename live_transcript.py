"""Incremental system audio captions, independent of recording and file jobs."""
from collections import deque
from difflib import SequenceMatcher
from pathlib import Path
from queue import Queue, Empty, Full
from threading import Event, Thread
from storage import CACHE, logger
import struct
import sys
import subprocess
import tempfile
import time
from whisper_runtime import BUNDLED, LIB, ROOT, RUNTIME, environment

RATE = 16000
BLOCK = 512  # 32 ms of mono s16le
STEP = 20    # revise the current phrase every 640 ms
PAUSE = 19
LIMIT = 200  # Commit after 6.4 seconds even when music never goes quiet.


def build_helper():
    source = Path(__file__).with_name("live_whisper.c")
    if RUNTIME != ROOT:
        # Keep the installed CUDA libraries. Older builds contain a helper
        # that suppresses musical notes, so refresh just that small program.
        packaged = RUNTIME / "bin/live-whisper"
        if packaged.is_file() and packaged.stat().st_mtime_ns >= source.stat().st_mtime_ns:
            return packaged
    CACHE.mkdir(parents=True, exist_ok=True, mode=0o700)
    if BUNDLED:
        name = "project" if RUNTIME == ROOT else RUNTIME.name
        target = CACHE / f"live-whisper-{name}"
        includes = [RUNTIME / "include"]
        lib = LIB
    else:
        target = CACHE / "live-whisper-system"
        includes = [Path("/usr/local/include"), Path("/usr/include")]
        lib = Path("/usr/local/lib")
    inputs = [source, Path(__file__), lib / "libwhisper.so", *(d / "whisper.h" for d in includes)]
    if target.exists() and all(not p.exists() or p.stat().st_mtime_ns <= target.stat().st_mtime_ns
                               for p in inputs):
        return target
    with tempfile.TemporaryDirectory(dir=CACHE) as tmp:
        binary = Path(tmp) / "helper"
        result = subprocess.run(["cc", "-O2", str(source), *("-I" + str(d) for d in includes),
                                 "-L" + str(lib), "-Wl,--allow-shlib-undefined",
                                 "-lwhisper", "-o", str(binary)], capture_output=True, text=True)
        if result.returncode:
            raise RuntimeError("Cannot build live captions. Check whisper.cpp headers and library. "
                               + result.stderr[:250])
        binary.replace(target)
    return target


def tokens(words):
    return [word.casefold().strip(".,?!:;…—") for word in words]


def remove_overlap(previous, text):
    words = text.split()
    old, current = tokens(previous.split()), tokens(words)
    # Only one second of audio is replayed. Don't strip a whole long refrain.
    # A short repeated line is also a perfectly valid new chorus. Never
    # consume the entire new result, or match just one common word.
    if old == current:
        return text
    for n in range(min(4, len(old), len(words)-1), 1, -1):
        if old[-n:] == current[:n]:
            return " ".join(words[n:])
    return text


def looping(text):
    """Catch runaway decoder output within one short audio window."""
    words = tokens(text.split())
    for size in range(1, 7):
        repeats = 8 if size == 1 else 5
        for start in range(len(words) - repeats*size + 1):
            unit = words[start:start+size]
            if any(unit) and words[start:start+repeats*size] == unit * repeats:
                return True
    return False


def reconcile_preview(preview, revision):
    """Protect already displayed passages while allowing normal word corrections."""
    if not preview or not revision:
        return preview or revision
    before, after = preview.split(), revision.split()
    old, new = tokens(before), tokens(after)
    if any(c.isalnum() for c in preview) and not any(c.isalnum() for c in revision):
        return preview
    if len(new) < len(old) and (new == old[:len(new)] or new == old[-len(new):]):
        return preview
    if len(before) < 3:
        return revision
    if new[:len(old)] == old:
        return revision
    # Whisper re-decodes the entire growing window. It can return just the
    # beginning or end of the phrase, or skip a run of words in the middle.
    result = []
    matches = SequenceMatcher(None, old, new, autojunk=False)
    for op, i, j, a, b in matches.get_opcodes():
        if op == "delete" and (j - i >= 2 or i == 0 or j == len(old)):
            result.extend(before[i:j])
        elif op == "replace" and i == a == 0 and j == len(old) and b == len(new) and j >= b + 3:
            # A very short unrelated guess is poor evidence for erasing a line.
            return preview
        else:
            result.extend(after[a:b])
    return " ".join(result)


class Captions:
    def __init__(self, model, publish, language="stable"):
        self.language = language
        self.model = model
        self.publish = publish
        self.generation = 0
        self.blocks = Queue(maxsize=500)
        self.stop = Event()
        self.process = None
        self.sequence = 0

    def start(self):
        Thread(target=self.run, name="live-captions", daemon=True).start()

    def clear(self):
        # Discard queued audio and in-flight results without reloading Whisper.
        self.generation += 1

    def feed(self, pcm, db):
        if self.stop.is_set():
            return
        self.sequence += 1
        try:
            # Stamp input before queuing, so slow inference never shifts lyric timing.
            captured = time.monotonic() - len(pcm) / (2 * RATE)
            self.blocks.put_nowait((self.generation, self.sequence, pcm, db, captured))
        except Full:
            # The next accepted sequence number records the gap. Never discard
            # the already queued audio just to catch up with the live edge.
            pass

    def close(self):
        self.stop.set()
        proc = self.process
        if proc and proc.poll() is None:
            proc.terminate()

    def _shutdown(self):
        proc, self.process = self.process, None
        if proc is None:
            return
        if proc.poll() is None:
            proc.terminate()
        try:
            proc.wait(timeout=2)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
        proc.stdout.close()
        try:
            proc.stdin.close()
        except BrokenPipeError:
            pass

    def _launch(self):
        lang = "en" if self.model.endswith(".en.bin") else self.language
        env = environment(BUNDLED)
        env["GGML_NO_BACKTRACE"] = "1"
        mode = "cpu" if self.cpu else "auto"
        self.process = subprocess.Popen([str(self.binary), self.model, lang, mode],
                                        stdin=subprocess.PIPE, stdout=subprocess.PIPE, env=env)
        if self.stop.is_set():
            return
        ready = self.process.stdout.readline().strip().split(b"\t", 1)
        if ready[0] != b"ready":
            raise RuntimeError("Whisper failed to load the caption model.")
        device = ready[1].decode("ascii", "replace") if len(ready) == 2 else ""
        if self.cpu:
            device = "CPU fallback"
        self.listening = "Listening" + (f" · {device}" if device else "")
        self.publish("status", self.listening + (" · " + lang.upper() if lang not in ("stable", "auto") else ""))

    def _recover(self, error):
        self._shutdown()
        if self.stop.is_set() or self.cpu:
            raise error
        print(f"Whisper failed ({error}). Retrying on CPU.", file=sys.stderr)
        self.cpu = True
        self.publish("status", "Restarting captions on CPU…")
        self._launch()

    def run(self):
        try:
            self.binary = build_helper()
            self.cpu = False
            if self.stop.is_set():
                return
            try:
                self._launch()
            except RuntimeError as exc:
                self._recover(exc)
            self.consume()
        except Exception as exc:
            if not self.stop.is_set():
                self.publish("error", str(exc))
        finally:
            self.stop.set()
            self._shutdown()

    def _request(self, packet):
        self.process.stdin.write(packet)
        self.process.stdin.flush()
        result = self.process.stdout.readline()
        if result.startswith(b"language\t"):
            self.language = result.split(b"\t", 1)[1].strip().decode("ascii")
            self.publish("status", self.listening + " · " + self.language.upper() + " locked")
            result = self.process.stdout.readline()
        if not result.startswith(b"caption\t") or not result.endswith(b"\n"):
            raise RuntimeError("Whisper stopped or returned an invalid response.")
        return result[len(b"caption\t"):].decode("utf-8", errors="replace").strip()

    def recognize(self, frames):
        pcm = b"".join(frames).ljust(RATE * 2 + 640, b"\0")
        packet = struct.pack("<I", len(pcm) // 2) + pcm
        try:
            return self._request(packet)
        except (BrokenPipeError, RuntimeError) as exc:
            self._recover(exc)
            return self._request(packet) if not self.stop.is_set() else ""

    def decode_window(self, frames, final):
        text = self.recognize(frames)
        if not looping(text):
            return text
        if final:
            # Retry the very same audio with trailing silence to give the
            # decoder a different endpoint. Never show a runaway hypothesis.
            logger.warning("Retrying repetitive Whisper output")
            retry = self.recognize([*frames, bytes(RATE)])
            if not looping(retry):
                return retry
        return ""

    def consume(self):
        generation = self.generation
        started = None
        preroll = deque(maxlen=7)
        frames = []
        quiet = voiced = new = 0
        previous = preview = ""
        last_sequence = None
        while not self.stop.is_set():
            try:
                epoch, sequence, pcm, db, captured = self.blocks.get(timeout=.25)
            except Empty:
                if self.process.poll() is not None:
                    self._recover(RuntimeError("Whisper stopped unexpectedly."))
                continue
            if epoch != self.generation:
                continue
            gap = last_sequence is not None and sequence != last_sequence + 1
            if generation == epoch and gap:
                # Finalize the pre-gap phrase separately so the warning cannot
                # overwrite it or inherit its timestamp in the lyrics file.
                if voiced >= 4:
                    decoded = remove_overlap(previous, self.decode_window(frames, True))
                    preview = reconcile_preview(preview, decoded)
                if preview:
                    self.publish("final", preview, generation, started)
                logger.warning("Caption input lost %d blocks", sequence - last_sequence - 1)
                self.publish("final", "[Audio skipped — transcription fell behind]", generation, captured)
            last_sequence = sequence
            if generation != epoch or gap:
                generation = epoch
                started = None
                frames.clear()
                preroll.clear()
                previous = preview = ""
                quiet = voiced = new = 0
            if not frames and db < -50:
                preroll.append(pcm)
                continue
            if started is None:
                started = captured
            if not frames:
                frames.extend(preroll)
                preroll.clear()
            frames.append(pcm)
            new += 1
            if db >= -50:
                voiced += 1
                quiet = 0
            else:
                quiet += 1
            pause = quiet >= PAUSE
            forced = len(frames) >= LIMIT
            final = pause or forced
            if not final and (new < STEP or self.blocks.qsize() >= 3):
                continue
            text = self.decode_window(frames, final) if voiced >= 4 else ""
            if previous:
                text = remove_overlap(previous, text)
            revision = reconcile_preview(preview, text)
            if final and preview and revision != text:
                logger.info("Kept live caption after shorter final result (%d to %d characters)",
                            len(preview), len(text))
            if final or revision != preview:
                self.publish("final" if final else "partial", revision, generation, started)
            preview = revision
            new = 0
            if final:
                started = None
                # Carry a second across forced cuts so a word spanning the cut
                # can be decoded again. A real pause needs no overlap.
                previous = preview if not pause else ""
                preview = ""
                frames = frames[-32:] if not pause else []
                voiced = quiet = 0
