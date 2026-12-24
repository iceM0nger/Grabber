"""Grabber AI audio jobs. All input files are read-only."""
from collections import Counter
import array
import difflib
import json
import math
import os
from pathlib import Path
from media_tools import tool
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import wave

from storage import HOME, PORTABLE
from mounted_models import find_weights, MISTRAL
from whisper_runtime import BUNDLED, WHISPER_CLI, environment

ROOT = HOME/"modules"
WORKER = Path(__file__).with_name("ai_worker.py")
DEPS = {
    "Chat": ["transformers>=4.51,<5"],
    "Vocals": ["demucs==4.0.1", "soundfile", "torchaudio==2.8.0"],
    "Instruments": ["transformers>=4.51,<5", "soundfile", "torchaudio==2.8.0", "scipy"],
    "Speakers": ["pyannote.audio>=4,<5", "soundfile", "torchaudio==2.8.0"],
}


class Job:
    def __init__(self):
        self.stopped = threading.Event()
        self.process = None

    def stop(self):
        self.stopped.set()
        proc = self.process
        if proc and proc.poll() is None:
            try:
                os.killpg(proc.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass

    def check(self):
        if self.stopped.is_set():
            raise RuntimeError("Cancelled.")

    def run(self, args, env=None, data=None, timeout=3600, success=(0,), cwd=None):
        self.check()
        with subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, env=env, cwd=cwd, start_new_session=True) as proc:
            self.process = proc
            try:
                if self.stopped.is_set():
                    self.stop()
                out, err = proc.communicate(data, timeout=timeout)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid, signal.SIGKILL)
                proc.communicate()
                raise RuntimeError("Operation timed out.") from None
            finally:
                self.process = None
        self.check()
        if proc.returncode not in success:
            lines = err.decode(errors="replace").strip().splitlines()
            raise RuntimeError((lines[-1][-300:] if lines else f"{Path(args[0]).name} failed."))
        return out


def module_env(folder, install=False):
    env = os.environ.copy()
    if PORTABLE:
        env.update(UV_PYTHON_INSTALL_DIR=str(HOME/"python"), UV_CACHE_DIR=str(HOME/"cache/uv"))
    for key in ("HF_TOKEN","OPENAI_API_KEY","ANTHROPIC_API_KEY","GEMINI_API_KEY"):
        env.pop(key, None)
    env.update(TORCH_HOME=str(folder/"weights"), HF_HOME=str(folder/"hf"),
               HF_HUB_OFFLINE="0" if install else "1", HF_HUB_DISABLE_TELEMETRY="1",
               PYANNOTE_METRICS_ENABLED="0", PYTHONNOUSERSITE="1")
    return env


def requirements(name, weights):
    if name == "Chat" and weights and weights.name == MISTRAL:
        return ["llama-cpp-python>=0.3.38,<0.4"]
    packages = ["torch==2.8.0", *DEPS[name]]
    if weights and name == "Vocals":
        packages.append("safetensors")
    return packages


def module(job, name, action, source="", dest="", token="", data=None):
    if name not in DEPS:
        raise ValueError("Choose a module.")
    folder = ROOT/name
    if folder.is_symlink():
        raise ValueError("Refusing to modify a linked module folder.")
    ready = folder/"ready"
    python = folder/"env/bin/python"
    if action == "Remove":
        if folder.is_dir():
            shutil.rmtree(folder)
        return "Removed " + name
    install = action == "Install"
    env = module_env(folder, install)
    if install:
        weights = find_weights(name)
    elif ready.is_file():
        saved = ready.read_text().strip()
        weights = Path(saved) if saved else None
        if weights and not weights.exists():
            raise ValueError(f"Reconnect the model mount or reinstall {name}. Missing {weights}")
    else:
        raise ValueError(f"Open Modules and install {name} first.")
    if weights:
        env.update(GRABBER_WEIGHTS=str(weights), HF_HUB_OFFLINE="1")
        if name == "Speakers" and not (weights/"config.yaml").is_file():
            # Older installations stored the hub directory.
            env["HF_HUB_CACHE"] = str(weights)
            env.pop("GRABBER_WEIGHTS")
    else:
        env.pop("GRABBER_WEIGHTS", None)
    if install:
        if not shutil.which("uv"):
            raise ValueError("Install uv to manage AI modules.")
        if name == "Speakers" and not token and not weights:
            raise ValueError("Accept pyannote/speaker-diarization-community-1 on Hugging Face and enter your token.")
        folder.mkdir(parents=True, exist_ok=True)
        ready.unlink(missing_ok=True)
        if not python.is_file():
            job.run(["uv","venv","--python","3.11",python.parents[1]],env)
        packages = requirements(name, weights)
        env.setdefault("CMAKE_BUILD_PARALLEL_LEVEL", "4")
        job.run(["uv","pip","install","--python",python,*packages],env)
        if name == "Speakers" and not weights:
            env["HF_TOKEN"] = token

    try:
        job.run([python, WORKER, name, "install" if install else "run", source, dest],env,data)
    except RuntimeError as exc:
        if token:
            raise RuntimeError(str(exc).replace(token, "[hidden]")) from None
        raise
    if install:
        ready.write_text(str(weights) if weights else "")
        return "Installed " + name + (f" · {weights}" if weights else "")


def pcm(job, source, dest, stereo=False, duration=None):
    args = [tool("ffmpeg"),"-v","error","-nostdin","-i",source,"-vn"]
    if duration:
        args += ["-t",str(duration)]
    job.run(args + ["-ac","2" if stereo else "1","-ar","44100" if stereo else "16000",
                    "-c:a","pcm_s16le",dest])


def tempo(path):
    # Positive energy changes in 10 ms frames. Compare candidate beat intervals.
    onset, prev = [], 0
    with wave.open(str(path)) as f:
        for _ in range(12000):
            chunk = f.readframes(160)
            if not chunk:
                break
            samples = array.array("h",chunk)
            if sys.byteorder == "big":
                samples.byteswap()
            rms = math.sqrt(sum(x*x for x in samples)/len(samples))
            onset.append(max(0, rms-prev))
            prev = rms
    if len(onset) < 400 or not any(onset):
        return "No reliable beat detected."
    energy = sum(x*x for x in onset)
    score, lag = max((sum(a*b for a,b in zip(onset,onset[i:]))/energy,i) for i in range(30,101))
    if score < .14:
        return "No reliable beat detected."
    return f"Estimated tempo · {6000/lag:.1f} BPM"


def decode(job, source, model, base):
    if not model or not shutil.which(WHISPER_CLI):
        raise ValueError("Choose a Whisper file model and install whisper-cli.")
    lang = "en" if str(model).endswith(".en.bin") else "auto"
    job.run([WHISPER_CLI,"-m",model,"-l",lang,"-oj","-np","-of",base,source],environment(BUNDLED))
    rows = json.loads(Path(str(base)+".json").read_text())["transcription"]
    return [(s["offsets"]["from"],s["offsets"]["to"],s["text"].strip()) for s in rows if s["text"].strip()]


def timestamp(ms):
    cs = round(ms/10)
    return f"[{cs//6000:02d}:{cs//100%60:02d}.{cs%100:02d}]"


def lyrics(rows):
    return "\n".join(timestamp(a)+text for a,_,text in rows)


def speakers(rows, turns):
    result = []
    for a,b,text in rows:
        counts = Counter()
        for start,end,who in turns:
            overlap = min(b,end*1000)-max(a,start*1000)
            if overlap>0:
                counts[who] += overlap
        name = counts.most_common(1)[0][0] if counts else "Unknown"
        result.append(f"{timestamp(a)} {name} · {text}")
    return "\n".join(result)


def recover(original, isolated):
    """Only add whole vocal segments inside uncovered time, preserving repeated choruses."""
    rows = list(original)
    occupied_until = -1
    index = 0
    for start, end, phrase in isolated:
        while index < len(original) and original[index][0] < end:
            occupied_until = max(occupied_until, original[index][1])
            index += 1
        if start >= occupied_until and end > start:
            rows.append((start, end, phrase))
            occupied_until = end
    return lyrics(sorted(rows))


def compare(original, isolated):
    a,b = (lyrics(rows).splitlines() for rows in (original, isolated))
    return "\n".join(difflib.unified_diff(a,b,"Original mix","Isolated vocals",lineterm="")) or "Both passes match."


def analyze(job, action, source, model, output, report):
    with tempfile.TemporaryDirectory(prefix="grabber-ai-") as tmp:
        work = Path(tmp)
        mono = work/"source.wav"
        if action in ("Tempo","Instruments"):
            pcm(job,source,mono,duration=120)
            bpm = tempo(mono)
            if action == "Tempo":
                return bpm
            report("Classifying instruments…")
            module(job,"Instruments","Run",mono,work/"tags")
            return bpm+"\n"+(work/"tags").read_text()
        if action in ("Vocals","Compare","Vocal lyrics","Recover gaps"):
            report("Separating vocals locally…")
            stereo, vocals = work/"stereo.wav",work/"vocals.wav"
            pcm(job, source, stereo, stereo=True)
            module(job,"Vocals","Run",stereo,vocals)
            if action == "Vocals":
                output.mkdir(parents=True,exist_ok=True)
                dest = output/(source.stem+"-vocals.wav")
                with dest.open("xb") as writer, vocals.open("rb") as reader:
                    shutil.copyfileobj(reader,writer)
                return "Saved vocals to "+str(dest)
            report("Transcribing isolated vocals…")
            pcm(job,vocals,work/"isolated.wav")
            isolated = decode(job,work/"isolated.wav",model,work/"vocals")
            if action == "Vocal lyrics":
                return lyrics(isolated)
        report("Transcribing the original mix…")
        pcm(job,source,mono)
        rows = decode(job,mono,model,work/"mix")
        if action == "Recover gaps":
            return recover(rows, isolated)
        if action == "Compare":
            return compare(rows,isolated)
        if action == "Speakers":
            report("Identifying speaker turns…")
            module(job,"Speakers","Run",mono,work/"turns")
            return speakers(rows,json.loads((work/"turns").read_text()))
        if action == "Timed lyrics":
            return lyrics(rows)
        return "\n".join(t for _,_,t in rows)


def take_setup_request(request=WORKER.with_name(".install-essentials-once")):
    """Consume a local setup request exactly once, including after cancellation."""
    try:
        request.unlink()
    except FileNotFoundError:
        return False
    return True


def essentials(job, report):
    failures = []
    names = ["Instruments", "Vocals", "Chat"]
    if (ROOT/"Speakers"/"ready").is_file() or find_weights("Speakers"):
        names.append("Speakers")
    for name in names:
        job.check()
        if (ROOT/name/"ready").is_file():
            continue
        report(f"Installing {name} · checking mounts and setting up dependencies…")
        try:
            module(job, name, "Install")
        except (RuntimeError, ValueError, OSError) as exc:
            job.check()
            failures.append(f"{name} · {str(exc)[:95]}")
    if failures:
        raise RuntimeError("Retry with Install essentials. " + " / ".join(failures))
    return "Ready · " + ", ".join(names)
