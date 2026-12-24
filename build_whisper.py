"""Isolated local whisper.cpp builds for Grabber. No system installation."""
from pathlib import Path
from threading import Event
import os
import re
import shlex
import shutil
import signal
import struct
import subprocess
import tempfile
import time
import wave

from hardware import inspect_hardware, default_toolkit
from storage import CACHE, DATA, LOGS
from whisper_runtime import BASE, find_whisper_models, environment, select_runtime, write_json

BACKENDS = ("Automatic", "CUDA", "Vulkan", "CPU")
JOBS = os.cpu_count() or 1
DEFAULTS = dict(source=str(Path.home()/".DEV/.github/whisper.cpp"), toolkit=default_toolkit(),
                backend="Automatic", arch="auto", jobs=min(8, JOBS), native=True)
LOG = LOGS / "whisper-build.log"


def configuration(opts, hw):
    backend = opts["backend"]
    if backend == "Automatic":
        backend = hw["backend"]
    if backend not in BACKENDS[1:]:
        raise ValueError("Select a supported backend.")
    missing = list(hw["tools"])
    if backend == "CUDA":
        missing.extend(hw["cuda_missing"])
    if backend == "Vulkan":
        missing.extend(hw["vk_missing"])
    if missing:
        raise ValueError("Missing build dependencies — " + ", ".join(missing))
    flags = ["-G", "Ninja", "-DCMAKE_BUILD_TYPE=Release", "-DCMAKE_SKIP_RPATH=ON",
             "-DBUILD_SHARED_LIBS=ON", "-DWHISPER_BUILD_TESTS=OFF",
             "-DWHISPER_BUILD_EXAMPLES=ON", "-DWHISPER_BUILD_SERVER=OFF",
             "-DGGML_NATIVE=" + ("ON" if opts["native"] else "OFF"),
             "-DGGML_CUDA=" + ("ON" if backend == "CUDA" else "OFF"),
             "-DGGML_VULKAN=" + ("ON" if backend == "Vulkan" else "OFF")]
    if backend == "CUDA":
        arch = opts["arch"].strip().lower().replace("sm_", "").replace(".", "")
        if arch in ("auto", ""):
            arch = hw["arch"]
        if not re.fullmatch(r"[0-9]{2,3}", arch):
            raise ValueError("Enter the CUDA target, for example 120 for an RTX 5080.")
        if hw["targets"] and arch not in hw["targets"]:
            raise ValueError(f"Your CUDA compiler does not support sm_{arch}.")
        if hw["arch"] and arch != hw["arch"]:
            raise ValueError(f"The detected GPU needs sm_{hw['arch']}. Use Auto to match it.")
        toolkit = Path(opts["toolkit"]).expanduser().resolve()
        flags += [f"-DCUDAToolkit_ROOT={toolkit}", f"-DCMAKE_CUDA_COMPILER={toolkit}/bin/nvcc",
                  f"-DCMAKE_CUDA_ARCHITECTURES={arch}"]
    return backend, flags


class Build:
    def __init__(self, options, report):
        self.opts = options.copy()
        self.report = report
        self.cancelled = Event()

    def check(self):
        if self.cancelled.is_set():
            raise InterruptedError("Build cancelled. Runtime unchanged.")

    def run(self, args, env=None, timeout=3600, packet=None):
        self.check()
        args = list(map(str, args))
        self.log.write(("\n$ " + shlex.join(args) + "\n").encode())
        self.log.flush()
        offset = self.log.tell()
        with tempfile.TemporaryFile() as feed:
            if packet:
                feed.write(packet)
                feed.seek(0)
            with subprocess.Popen(args, stdin=feed, stdout=self.log, stderr=subprocess.STDOUT,
                                  env=env, start_new_session=True, cwd=self.work) as proc:
                start = time.monotonic()
                while proc.poll() is None:
                    if self.cancelled.wait(.2) or time.monotonic()-start > timeout:
                        try:
                            os.killpg(proc.pid, signal.SIGTERM)
                            proc.wait(timeout=3)
                        except subprocess.TimeoutExpired:
                            os.killpg(proc.pid, signal.SIGKILL)
                        except ProcessLookupError:
                            pass
                        self.check()
                        raise RuntimeError(f"{Path(args[0]).name} timed out.")
        self.check()
        with LOG.open("rb") as reader:
            reader.seek(offset)
            output = reader.read().decode(errors="replace")
        if proc.returncode:
            raise RuntimeError(f"{Path(args[0]).name} exited with {proc.returncode}. See the build log.")
        return output

    def execute(self):
        CACHE.mkdir(parents=True, exist_ok=True)
        DATA.mkdir(parents=True, exist_ok=True)
        LOG.parent.mkdir(parents=True, exist_ok=True)
        with LOG.open("wb") as self.log, tempfile.TemporaryDirectory(dir=CACHE) as temp:
            self.work = Path(temp)
            self.report("Checking hardware and build tools…")
            source = Path(self.opts["source"]).expanduser().resolve()
            for item in ("CMakeLists.txt", "include/whisper.h", "ggml/include/ggml.h",
                         "samples/jfk.wav", "LICENSE"):
                if not (source/item).is_file():
                    raise ValueError(f"Select the full whisper.cpp source folder. Missing {item}.")
            if self.work.is_relative_to(source):
                raise ValueError("The source folder must be separate from Grabber's cache.")
            hw = inspect_hardware(self.opts["toolkit"])
            self.log.write((hw["report"] + "\n").encode())
            backend, flags = configuration(self.opts, hw)
            if backend == "CUDA":
                self.opts["arch"] = flags[-1].split("=")[1]
            models = sorted(find_whisper_models(), key=lambda p: (Path(p).name != BASE, Path(p).stat().st_size))
            if not models:
                raise ValueError("Install a Whisper model to test the build.")
            self.report(f"Configuring {backend} in a clean workspace…")
            src = self.work / "source"
            def skip_outputs(folder, names):
                skip = {".git", "build", "models", "__pycache__", ".venv"}
                skip.update(n for n in names if n.startswith(("build-", "cmake-build-"))
                            and (Path(folder)/n).is_dir())
                return skip
            shutil.copytree(source, src, symlinks=True, ignore=skip_outputs)
            build = self.work / "build"
            self.run(["cmake", "-S", src, "-B", build, *flags])
            target_name = f"CUDA sm_{self.opts['arch']}" if backend == "CUDA" else backend
            self.report(f"Compiling Whisper · {target_name} · {self.opts['jobs']} jobs")
            self.run(["cmake", "--build", build, "--target", "whisper-cli",
                      "--parallel", str(self.opts["jobs"])])
            with tempfile.TemporaryDirectory(dir=DATA) as stage:
                dest = Path(stage) / "runtime"
                self.package(src, build, dest, backend)
                self.verify(src, dest, models[0], backend)
                self.check()
                target = DATA / f"build-{backend.lower()}-{time.time_ns()}"
                dest.rename(target)
                select_runtime(target.name)
            return f"{backend} passed both tests. Restart Grabber to use it."

    def package(self, src, build, dest, backend):
        self.report("Linking the live caption helper…")
        for sub in ("bin", "lib", "include"):
            (dest/sub).mkdir(parents=True)
        shutil.copy2(src/"LICENSE", dest)
        shutil.copy2(build/"bin/whisper-cli", dest/"bin")
        for stem in ("libwhisper", "libggml"):
            for lib in build.rglob(stem + "*.so*"):
                if lib.is_file():
                    shutil.copy2(lib, dest/"lib"/lib.name, follow_symlinks=False)
        for header in [src/"include/whisper.h", *(src/"ggml/include").glob("*.h")]:
            shutil.copy2(header, dest/"include")
        if not (dest/"lib/libwhisper.so").exists():
            raise RuntimeError("The build did not produce a shared Whisper library.")
        version = next((p.name.split(".so.")[-1] for p in (dest/"lib").glob("libwhisper.so.*")
                        if not p.is_symlink()), "local")
        write_json(dest/"build.json", dict(self.opts, backend=backend, version=version,
                   toolkit=str(Path(self.opts["toolkit"]).expanduser().resolve()) if backend=="CUDA" else ""))
        self.run(["cc", "-O2", Path(__file__).resolve().with_name("live_whisper.c"),
                  "-I", dest/"include", "-L", dest/"lib", "-Wl,--allow-shlib-undefined",
                  "-lwhisper", "-o", dest/"bin/live-whisper"])

    def verify(self, src, dest, model, backend):
        self.report(f"Testing {backend} with {Path(model).name}…")
        env = environment(True, dest)
        env["GGML_NO_BACKTRACE"] = "1"
        sample = src/"samples/jfk.wav"
        out = self.work/"check"
        cli = self.run([dest/"bin/whisper-cli", "-m", model, "-l", "en", "-otxt",
                        "-of", out, "-f", sample], env, 180)
        text = out.with_suffix(".txt").read_text().lower()
        if "country" not in text:
            raise RuntimeError("File transcription failed the sample speech test.")
        with wave.open(str(sample)) as wav:
            pcm = wav.readframes(wav.getnframes())
        live = self.run([dest/"bin/live-whisper", model, "en", "auto"], env, 180,
                        struct.pack("<I", len(pcm)//2) + pcm)
        if not re.search(r"^caption\t.*country", live, re.I | re.M):
            raise RuntimeError("Live captions failed the sample speech test.")
        for output in (cli, live):
            verify_backend(backend, output)


def verify_backend(backend, output):
    if backend != "CPU" and not re.search(r"using " + backend + r"[^\n]* backend", output, re.I):
        raise RuntimeError(f"Could not verify {backend} acceleration. Check the build log.")
