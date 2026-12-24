"""Look up project weights before shared weights at install time, never on the GTK main loop."""
from pathlib import Path

LOCAL_MODELS = Path(__file__).resolve().parent / "models"
MISTRAL = "Mistral-7B-Instruct-v0.3.Q4_K_M.gguf"
DEMUCS = "htdemucs.safetensors"
AST = "MIT/ast-finetuned-audioset-10-10-0.4593"
SPEAKERS = "pyannote/speaker-diarization-community-1"
TEXT = "Qwen/Qwen2.5-1.5B-Instruct"
REPOS = {"Chat": TEXT, "Instruments": AST, "Speakers": SPEAKERS}


SPEAKER_FILES = ("config.yaml", "segmentation/pytorch_model.bin",
                 "embedding/pytorch_model.bin", "plda/plda.npz", "plda/xvec_transform.npz")


def speaker_snapshot(folder):
    return all((folder/item).is_file() and (folder/item).stat().st_size > 0
               for item in SPEAKER_FILES)


def roots():
    # Distrobox can give the app a different home from the host.
    homes = [Path.home()]
    for parent in Path(__file__).resolve().parents:
        if parent.name == ".DEV":
            homes.append(parent.parent)
            break
    for home in dict.fromkeys(homes):
        base = home/"mnt/ai"
        for root in (base, base/"Ai-DATA", base/"AI-DATA"):
            if root.is_dir():
                yield root


def project_weights(name):
    folder = LOCAL_MODELS/name
    if name == "Chat":
        path = folder/MISTRAL
        if path.is_file():
            with path.open("rb") as f:
                if f.read(4) == b"GGUF":
                    return path
    elif name == "Vocals" and (folder/DEMUCS).is_file():
        return folder/DEMUCS
    elif name == "Instruments" and all((folder/item).is_file() for item in
            ("model.safetensors", "preprocessor_config.json", "config.json")):
        return folder
    elif name == "Speakers" and speaker_snapshot(folder):
        return folder
    return None


def find_weights(name):
    local = project_weights(name)
    if local:
        return local
    repo = REPOS.get(name, "")
    for root in roots():
        if name == "Chat":
            for folder in ("ComfyUI/models/llm_gguf", "models", "cloudroom-local-models"):
                path = root/folder/MISTRAL
                if path.is_file():
                    with path.open("rb") as f:
                        if f.read(4) == b"GGUF":
                            return path
        if name == "Vocals":
            for folder in ("ComfyUI/models/audio/Demucs", "models/Demucs", "Demucs"):
                path = root/folder/DEMUCS
                if path.is_file():
                    return path
        if not repo:
            continue
        for base in ("hf_downloads", "models", "huggingface", ".cache/huggingface"):
            folder = root/base
            for candidate in (folder/repo, folder/repo.split("/")[-1]):
                if name == "Speakers" and speaker_snapshot(candidate):
                    return candidate
                if name != "Speakers" and (candidate/"config.json").is_file() and any(
                        candidate.glob("*.safetensors")):
                    return candidate
            for hub in (folder, folder/"hub"):
                cache = hub/("models--"+repo.replace("/", "--"))
                ref = cache/"refs/main"
                if not ref.is_file():
                    continue
                revision = ref.read_text().strip()
                if len(revision) != 40 or not all(c in "0123456789abcdef" for c in revision):
                    continue
                snapshot = cache/"snapshots"/revision
                if name == "Speakers":
                    if speaker_snapshot(snapshot):
                        return snapshot
                    continue
                if (snapshot/"config.json").is_file() and any(snapshot.glob("*.safetensors")):
                    return snapshot
    return None
