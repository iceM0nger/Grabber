"""Use the project's whisper.cpp build and models before system installations."""
from pathlib import Path
from functools import lru_cache
import hashlib
import json
import tempfile
import os
import subprocess
from hardware import nvidia_cards
from storage import DATA, OLD_DATA

ROOT = Path(__file__).resolve().parent / "whisper.cpp"
STATE = DATA / "selection.json"


def selection():
    try:
        # Runtime probing happens before the GUI imports old settings on startup.
        state = STATE if STATE.exists() else OLD_DATA / "selection.json"
        values = json.loads(state.read_text())
        if isinstance(values, dict) and all(isinstance(values.get(k), str) and
                Path(values[k]).name == values[k] and values[k] not in (".", "..")
                for k in ("active", "previous")):
            return values
    except (OSError, ValueError):
        pass
    return {"active": "", "previous": ""}


def write_json(path, values):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as out:
        json.dump(values, out, indent=2)
    Path(out.name).replace(path)


def runtime_folder(name):
    # Existing builds can be large. Keep them in place, including rollback targets.
    folder = DATA / name
    return folder if folder.exists() else OLD_DATA / name


def select_runtime(name):
    old = selection()["active"]
    if name and (not name.startswith("build-") or Path(name).name != name or
                 not (runtime_folder(name) / "build.json").is_file()):
        raise ValueError("Selected build is missing.")
    if name != old:
        write_json(STATE, {"active": name, "previous": old})


def metadata(folder):
    try:
        value = json.loads((folder / "build.json").read_text())
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}


TURBO = "ggml-large-v3-turbo.bin"
LARGE = "ggml-large-v3.bin"
BASE = "ggml-base.en.bin"
LABELS = {TURBO: "Large V3 Turbo", LARGE: "Large V3", BASE: "Base (English)"}


@lru_cache(maxsize=1)
def incompatible_cuda():
    # This particular binary has sm_89 cubins only, without forward-compatible
    # PTX. A replacement CUDA build should be eligible again automatically.
    cuda = ROOT / "lib/libggml-cuda.so"
    try:
        cards = nvidia_cards()
        if not cards or cards[0][1] == "89":
            return False
        with cuda.open("rb") as stream:
            checksum = hashlib.file_digest(stream, "sha256").hexdigest()
        return checksum == "55165736122fdd96355e3dc5acb3b6a992ebb723ec4d5d0bce362dbbd55139b6"
    except OSError:
        return False


def environment(bundled, runtime=None):
    env = os.environ.copy()
    runtime = runtime or RUNTIME
    if bundled and runtime == ROOT and incompatible_cuda():
        # Leave Vulkan and CPU available to Whisper only.
        env["CUDA_VISIBLE_DEVICES"] = ""
    paths = [runtime / "lib"] if bundled else [Path("/usr/local/lib")]
    if bundled:
        toolkit = Path(metadata(runtime).get("toolkit") or "/opt/cuda")
        paths.extend([toolkit / "lib64", toolkit / "lib"])
    env["LD_LIBRARY_PATH"] = os.pathsep.join(
        [str(p) for p in paths if p.is_dir()] +
        [p for p in env.get("LD_LIBRARY_PATH", "").split(os.pathsep) if p])
    return env


def available(folder):
    info = metadata(folder)
    if info.get("backend") == "CUDA":
        cards = nvidia_cards()
        if not cards or cards[0][1] != info.get("arch"):
            return False
    cli = folder / "bin/whisper-cli"
    if not cli.is_file() or not (folder / "lib/libwhisper.so").is_file():
        return False
    try:
        result = subprocess.run([str(cli), "--help"], env=environment(True, folder),
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5)
        return result.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def choose_runtime():
    state = selection()
    for name in dict.fromkeys((state["active"], state["previous"] if state["active"] else "")):
        folder = runtime_folder(name)
        if name.startswith("build-") and (folder / "bin/live-whisper").is_file() and available(folder):
            return folder
    return ROOT


RUNTIME = choose_runtime()
LIB = RUNTIME / "lib"
BUNDLED = RUNTIME != ROOT or available(ROOT)
WHISPER_CLI = str(RUNTIME / "bin/whisper-cli") if BUNDLED else "whisper-cli"


def find_whisper_models():
    files = {}
    for folder in (ROOT / "models", Path.home() / ".local/share/whisper.cpp/models",
                   Path.home() / ".DEV/.github/whisper.cpp/models"):
        for path in sorted(folder.glob("ggml-*.bin")):
            if path.is_file() and not path.name.startswith(("ggml-silero", "ggml-parakeet")):
                files.setdefault(path.name, str(path))
    return list(files.values())


def preferred_index(models, live):
    names = [Path(path).name for path in models]
    order = (TURBO, LARGE, BASE) if live else (LARGE, TURBO, BASE)
    return next((names.index(name) for name in order if name in names), 0)
