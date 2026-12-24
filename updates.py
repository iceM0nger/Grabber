"""User-requested updates, staged beside each private component on Linux."""
from contextlib import contextmanager
import ctypes
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile
from urllib import request, error, parse

from ai_audio import ROOT as MODULES, WORKER, module_env, requirements
from build_whisper import Build
from direct_audio import MODEL, ENCODER
from media_tools import TOOLS
from mounted_models import LOCAL_MODELS, AST, SPEAKERS, SPEAKER_FILES, MISTRAL, DEMUCS, roots
from whisper_runtime import ROOT as WHISPER, BASE, LARGE, TURBO, runtime_folder, metadata, selection

SYSTEM = Path("/usr")
FF = ("ffmpeg", "ffprobe", "ffplay")
LIBS = ("avcodec", "avformat", "avdevice", "avfilter", "avutil", "swresample", "swscale")


@dataclass(frozen=True)
class Model:
    repo: str
    target: Path
    files: tuple
    prefix: str = ""

    def local(self, filename):
        return self.target/filename if len(self.files)>1 else self.target


MODELS = {
    "Whisper Base EN": Model("ggerganov/whisper.cpp", WHISPER/"models"/BASE, (BASE,)),
    "Whisper Large V3": Model("ggerganov/whisper.cpp", WHISPER/"models"/LARGE, (LARGE,)),
    "Whisper Turbo": Model("ggerganov/whisper.cpp", WHISPER/"models"/TURBO, (TURBO,)),
    "Mistral 7B": Model("MaziyarPanahi/Mistral-7B-Instruct-v0.3-GGUF", LOCAL_MODELS/"Chat"/MISTRAL, (MISTRAL,)),
    "Gemma audio": Model("lmstudio-community/gemma-4-E4B-it-GGUF", MODEL.parent, (MODEL.name, ENCODER.name)),
    "Demucs": Model("set-soft/audio_separation", LOCAL_MODELS/"Vocals"/DEMUCS, (DEMUCS,), "Demucs/"),
    "AudioSet": Model(AST, LOCAL_MODELS/"Instruments", ("config.json","preprocessor_config.json","model.safetensors")),
    "Pyannote": Model(SPEAKERS, LOCAL_MODELS/"Speakers", SPEAKER_FILES),
}
ENGINES = ("Chat","Instruments","Vocals","Speakers")
MEDIA = ("yt-dlp", "FFmpeg suite")
RUNTIME = "Whisper engine"
ITEMS = (*MEDIA, RUNTIME, *ENGINES, *MODELS)


def target(name):
    if name in MODELS:
        return MODELS[name].target
    if name in ENGINES:
        return MODULES/name/"env"
    return {MEDIA[0]: TOOLS/"python", MEDIA[1]: TOOLS/"runtime"}[name]


def previous(path):
    return path.with_name(".grabber-old-"+path.name)


def exchange(a, b):
    if a.is_symlink() or b.is_symlink():
        raise ValueError("Cannot swap a symbolic link.")
    # RENAME_EXCHANGE keeps a working path available even if Grabber exits.
    if ctypes.CDLL(None, use_errno=True).renameat2(-100, os.fsencode(a), -100, os.fsencode(b), 2):
        raise OSError(os.strerror(ctypes.get_errno()))


@contextmanager
def stage(job, dest):
    if dest.is_symlink() or previous(dest).is_symlink():
        raise ValueError("Linked installation. Update the original instead.")
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".grabber-stage-", dir=dest.parent) as tmp:
        new = Path(tmp)/dest.name
        yield new
        job.check()
        if dest.exists():
            backup = previous(dest)
            if backup.exists():
                backup.rename(Path(tmp)/"older")
            try:
                exchange(new, dest)
            except Exception:
                if (Path(tmp)/"older").exists():
                    (Path(tmp)/"older").rename(backup)
                raise
            new.rename(backup)
        else:
            new.rename(dest)


def version(value):
    return tuple(map(int, re.findall(r"\d+",value)))


def packages(folder):
    result = {}
    for entry in folder.glob("*.dist-info"):
        name, _, number = entry.name[:-10].rpartition("-")
        result[re.sub(r"[-_.]+","-", name).lower()] = number
    return result


def installed(name):
    if name == RUNTIME:
        return metadata(runtime_folder(selection()["active"])).get("version","Bundled")
    if name in MODELS:
        model = MODELS[name]
        try:
            size = sum(model.local(f).stat().st_size for f in model.files)
            return f"{size/1e6:,.0f} MB"
        except OSError:
            return "Missing files"
    if name == MEDIA[1]:
        return "FFmpeg · FFplay · FFprobe"
    if name == MEDIA[0]:
        marker = target(name)/"VERSION"
        return marker.read_text().strip() if marker.is_file() else packages(target(name)).get("yt-dlp","Missing")
    info = packages(target(name)/"lib/python3.11/site-packages")
    return next((p+" "+info[p] for p in ("llama-cpp-python","pyannote-audio","demucs","transformers")
                 if p in info), "Install via AI → Modules")


class SecureRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if parse.urlsplit(newurl).scheme != "https":
            raise ValueError("Refusing an insecure redirect.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch(url, token=""):
    req = request.Request(url,headers={"User-Agent":"Grabber-updater"})
    if token and parse.urlsplit(url).hostname == "huggingface.co":
        req.add_unredirected_header("Authorization", "Bearer "+token)
    try:
        return request.build_opener(SecureRedirect()).open(req, timeout=25)
    except error.HTTPError as exc:
        if exc.code in (401,403) and parse.urlsplit(url).hostname == "huggingface.co":
            raise RuntimeError("Access denied. Check model access and the optional read token.") from None
        raise RuntimeError(f"HTTP {exc.code} from {parse.urlsplit(url).hostname}") from None


def api(url, token=""):
    with fetch(url,token) as result:
        return json.loads(result.read(16_000_000))


def fingerprint(job, path, algo):
    h = hashlib.new(algo)
    if algo == "sha1":
        h.update(f"blob {path.stat().st_size}\0".encode())
    with path.open("rb") as stream:
        while chunk := stream.read(4*1024*1024):
            job.check()
            h.update(chunk)
    return h.hexdigest()


def manifest(model, info):
    revision = info["sha"]
    if not re.fullmatch("[0-9a-f]{40}",revision):
        raise ValueError("Invalid model revision.")
    entries = {item["rfilename"]:item for item in info["siblings"]}
    result = {}
    for name in model.files:
        item = entries.get(model.prefix+name)
        if not item:
            raise ValueError(f"Source missing {name}. Local files unchanged.")
        lfs = item.get("lfs") or {}
        algo, digest = ("sha256",lfs.get("sha256")) if lfs else ("sha1",item.get("blobId"))
        size = item.get("size",0)
        if not size or (size>1000000 and not lfs) or not re.fullmatch(
                "[0-9a-f]{64}" if lfs else "[0-9a-f]{40}",digest or ""):
            raise ValueError(f"Missing size or digest for {name}.")
        result[name] = (size,algo,digest)
    return revision,result


def matches(job,path,entry):
    size,algo,digest = entry
    return path.is_file() and path.stat().st_size==size and fingerprint(job,path,algo)==digest


def cached(job, model, name, revision, entry):
    # Reuse only exact matches. Never write into a shared model directory.
    for root in roots():
        rel = model.prefix+name
        candidates = [root/"models"/name,root/"hf_downloads"/model.repo/rel,
                      root/"ComfyUI/models/audio"/rel,root/"ComfyUI/models/llm_gguf"/name,
                      root/"LM-Studio/.lmstudio/models"/model.repo/name]
        for base in ("hf_downloads/hub","huggingface/hub",".cache/huggingface/hub"):
            candidates.append(root/base/("models--"+model.repo.replace("/","--"))/"snapshots"/revision/rel)
        for candidate in candidates:
            job.check()
            if matches(job,candidate,entry):
                return candidate
    return None


def install_model(job, model, plan, token, report):
    revision, files = plan
    if model.repo != SPEAKERS:
        token = ""
    with stage(job, model.target) as new:
        if len(files)>1 and model.target.is_dir():
            shutil.copytree(model.target,new,symlinks=True,copy_function=os.link)
        for name, entry in files.items():
            job.check()
            old = model.local(name)
            dest = new/name if len(files)>1 else new
            if dest.is_symlink() or not dest.resolve().is_relative_to(new.resolve()):
                raise ValueError("Unexpected link in model directory.")
            if len(files)>1 and matches(job,old,entry):
                continue
            dest.parent.mkdir(exist_ok=True,parents=True)
            dest.unlink(missing_ok=True)
            report(f"Checking shared drives · {name}")
            shared = cached(job, model, name, revision, entry)
            url = f"https://huggingface.co/{model.repo}/resolve/{revision}/{model.prefix}{name}"
            if shutil.disk_usage(dest.parent).free < entry[0]:
                raise ValueError("Insufficient space to stage this model.")
            total = 0
            with (shared.open("rb") if shared else fetch(url,token)) as src, dest.open("xb") as out:
                while chunk := src.read(4*1024*1024):
                    job.check()
                    total += len(chunk)
                    if total>entry[0]:
                        raise ValueError("Unexpected download size.")
                    out.write(chunk)
                    report(f"{name} · {total/entry[0]:.0%}")
            if not matches(job,dest,entry):
                raise ValueError(f"Integrity check failed for {name}.")


def suite_sources():
    files = {"libexec/"+name:SYSTEM/"bin"/name for name in FF}
    for lib in LIBS:
        prefix = "lib"+lib+".so."
        library = (SYSTEM/"lib"/("lib"+lib+".so")).resolve(strict=True)
        if not library.name.startswith(prefix):
            raise ValueError(f"Unexpected system library {library.name}")
        files["lib/"+prefix+library.name[len(prefix):].split(".")[0]] = library
    return files


def suite_version(job, path):
    return job.run([path,"-version"],timeout=10).decode().splitlines()[0].split()[2]


FF_CHANNELS = ("CachyOS", "Development")
FF_REPO = "https://github.com/FFmpeg/FFmpeg.git"


def ff_commit():
    path = target(MEDIA[1])/"COMMIT"
    return path.read_text().strip() if path.is_file() else ""


def ff_current(job):
    commit = ff_commit()
    return "dev "+commit[:9] if commit else suite_version(job,TOOLS/"ffmpeg")


def ff_check(job,channel):
    try:
        current = ff_current(job)
    except (RuntimeError,OSError):
        current = "Unavailable"
    if channel == FF_CHANNELS[1]:
        raw = job.run(["git","ls-remote",FF_REPO,"refs/heads/master"],
                      dict(os.environ,GIT_TERMINAL_PROMPT="0"),timeout=30)
        commit = raw.decode().split()[0] if raw.strip() else ""
        if not re.fullmatch("[0-9a-f]{40}",commit):
            raise ValueError("Could not verify the FFmpeg development revision.")
        note = ("Build the FFmpeg development snapshot from source. This may take several minutes. "
                "Codec support may differ from CachyOS. The previous suite is kept for rollback.")
        if not shutil.which("nasm"):
            note += " NASM missing. CPU assembly optimizations will be disabled."
        return Result(current,"dev "+commit[:9],commit if ff_commit()!=commit else None,note)
    path = target(MEDIA[1])
    latest = suite_version(job,SYSTEM/"bin/ffmpeg")
    changed = bool(ff_commit()) or any(not (path/k).is_file() or fingerprint(job,path/k,"sha256") !=
                  fingerprint(job,v,"sha256") for k,v in suite_sources().items())
    if not ff_commit() and version(current)>version(latest):
        return Result(current,latest,None,"System copy is older.")
    return Result(current,latest,"system" if changed else None,
                  "Copy the installed CachyOS binaries and libraries. Apply OS updates first.")


def build_preview(job,new,commit,report):
    for program in ("git","make","cc","pkg-config"):
        if not shutil.which(program):
            raise ValueError("Missing build tool · "+program)
    if not re.fullmatch("[0-9a-f]{40}",commit):
        raise ValueError("Invalid FFmpeg revision.")
    src = new.parent/"source"
    report("Getting FFmpeg development snapshot…")
    env = dict(os.environ,GIT_TERMINAL_PROMPT="0")
    job.run(["git","init","-q",src],env)
    job.run(["git","fetch","--depth=1",FF_REPO,commit],env,cwd=src,timeout=300)
    job.run(["git","checkout","--detach","FETCH_HEAD"],env,cwd=src)
    if job.run(["git","rev-parse","HEAD"],env,cwd=src).decode().strip()!=commit:
        raise ValueError("FFmpeg source revision changed.")
    flags = ["--disable-doc","--disable-debug","--enable-gpl","--enable-version3",
             "--enable-libpulse","--enable-ffplay","--enable-ffprobe","--enable-ffmpeg",
             "--disable-shared","--enable-static"]
    if not shutil.which("nasm"):
        flags.append("--disable-x86asm")
    for package,feature in (("x264","libx264"),("x265","libx265"),("opus","libopus"),("lame","libmp3lame"),
                            ("vorbisenc","libvorbis"),("libass","libass"),("gnutls","gnutls"),
                            ("dav1d","libdav1d"),("ffnvcodec","nvenc"),("ffnvcodec","nvdec")):
        try:
            job.run(["pkg-config","--exists",package])
        except RuntimeError:
            job.check()
        else:
            flags.append("--enable-"+feature)
    report("Configuring FFmpeg and checking codecs…")
    job.run(["./configure",*flags],env,cwd=src,timeout=600)
    report("Compiling FFmpeg, FFplay and FFprobe…")
    job.run(["make",f"-j{min(os.cpu_count() or 2,8)}","-s",*FF],env,cwd=src,timeout=5400)
    (new/"libexec").mkdir(parents=True)
    (new/"lib").mkdir()
    for name in FF:
        shutil.copy2(src/name,new/"libexec"/name)
    (new/"COMMIT").write_text(commit)


def install_suite(job,plan,report):
    with stage(job,target(MEDIA[1])) as new:
        if plan=="system":
            for name,src in suite_sources().items():
                job.check()
                (new/name).parent.mkdir(parents=True,exist_ok=True)
                shutil.copy2(src,new/name)
        else:
            build_preview(job,new,plan,report)
        report("Testing all three FFmpeg tools and PulseAudio…")
        versions = set()
        for name in FF:
            launcher = new.parent/name
            shutil.copy2(TOOLS/"ffmpeg",launcher)
            versions.add(suite_version(job,launcher))
        if len(versions)!=1:
            raise ValueError("Mixed FFmpeg versions.")
        if b"pulse" not in job.run([new.parent/"ffmpeg","-hide_banner","-devices"]):
            raise ValueError("This FFmpeg lacks PulseAudio support.")
        sample = new.parent/"check.wav"
        job.run([new.parent/"ffmpeg","-v","error","-f","lavfi","-i","anullsrc","-t","0.1",sample])
        job.run([new.parent/"ffprobe","-v","error","-show_streams",sample])


def model_summary(model, plan):
    _,files = plan
    primary = max(files,key=lambda key:files[key][0])
    return files[primary][2][:9]


def engine_plan(job,name):
    folder = MODULES/name
    path = (folder/"ready").read_text().strip()
    if not path or not Path(path).exists():
        raise ValueError("Install a local model via AI → Modules first.")
    with tempfile.TemporaryDirectory() as tmp:
        raw = job.run(["uv","pip","install","--no-config","--dry-run","--upgrade",
                       "--output-format","json","--python",folder/"env/bin/python",
                       "--target",tmp,*requirements(name,Path(path))],module_env(folder,True),timeout=180)
    data = json.loads(raw)
    if not data.get("dry_run") or not data.get("changes"):
        raise ValueError("Update uv to enable dependency checks.")
    return {entry["name"]:entry["version"] for entry in data["changes"]}


def install_engine(job,name,plan,report):
    folder = MODULES/name
    weights = (folder/"ready").read_text().strip()
    env = module_env(folder,True)
    env.setdefault("CMAKE_BUILD_PARALLEL_LEVEL","4")
    with stage(job,target(name)) as new:
        job.run(["uv","venv","--no-config","--relocatable","--python","3.11",new],env)
        python = new/"bin/python"
        job.run(["uv","pip","install","--no-config","--python",python,
                 *(f"{key}=={number}" for key,number in plan.items())],env)
        job.run(["uv","pip","check","--python",python],env)
        report("Testing "+name+" against its local model…")
        env = module_env(folder)
        env["GRABBER_WEIGHTS"] = weights
        job.run([python,WORKER,name,"install","",""],env)
        if name == "Chat" and MODEL.exists():
            job.run([python,"-c","from llama_cpp.llama_chat_format import Gemma4ChatHandler"],env)


CHANNELS = {"Stable":"yt-dlp","Nightly":"yt-dlp-nightly-builds","Master":"yt-dlp-master-builds"}


def current_channel():
    marker = target(MEDIA[0])/"CHANNEL"
    return marker.read_text().strip() if marker.is_file() else "Stable"


def github_release(data,channel="Stable"):
    tag = data["tag_name"]
    if (channel=="Stable" and data.get("prerelease")) or data.get("draft") or not re.fullmatch(r"\d{4}\.\d{2}\.\d{2}(?:\.\d+)?",tag):
        raise ValueError("Invalid yt-dlp release.")
    asset = next((a for a in data["assets"] if a["name"]=="yt-dlp"), {})
    digest = (asset.get("digest") or "").removeprefix("sha256:")
    if not re.fullmatch("[0-9a-f]{64}",digest) or not 0 < asset.get("size",0) < 100_000_000:
        raise ValueError("Missing GitHub asset digest or invalid size.")
    return tag,asset["size"],digest,channel


def install_downloader(job,plan):
    tag,size,digest,channel = plan
    url = f"https://github.com/yt-dlp/{CHANNELS[channel]}/releases/download/{tag}/yt-dlp"
    with stage(job,target(MEDIA[0])) as new:
        new.mkdir()
        archive = new/"yt-dlp"
        with fetch(url) as src, archive.open("xb") as out:
            while chunk := src.read(1048576):
                job.check()
                if out.tell()+len(chunk)>size:
                    raise ValueError("Unexpected yt-dlp download size.")
                out.write(chunk)
        if not matches(job,archive,(size,"sha256",digest)):
            raise ValueError("yt-dlp checksum failed.")
        launcher = new.parent/"yt-dlp"
        shutil.copy2(TOOLS/"yt-dlp",launcher)
        found = job.run([sys.executable,launcher,"--ignore-config","--version"],timeout=20).decode().strip()
        if found != tag:
            raise ValueError("Staged yt-dlp failed validation.")
        (new/"VERSION").write_text(tag)
        (new/"CHANNEL").write_text(channel)


@dataclass
class Result:
    current: str
    latest: str
    plan: object = None
    note: str = ""


def check(job,name,token="",cache=None,channel="Stable",ff_channel="CachyOS"):
    job.check()
    if name == MEDIA[1]:
        return ff_check(job,ff_channel)
    if name == MEDIA[0]:
        plan = github_release(api(f"https://api.github.com/repos/yt-dlp/{CHANNELS[channel]}/releases/latest"),channel)
        current = installed(name)
        switch = current_channel()!=channel
        return Result(current,plan[0],plan if switch or version(plan[0])>version(current) else None,
                      f"Official GitHub release · {current_channel()} → {channel}. Includes EJS.")
    if name == RUNTIME:
        tag = api("https://api.github.com/repos/ggml-org/whisper.cpp/releases/latest")["tag_name"]
        if not re.fullmatch(r"v\d+\.\d+\.\d+",tag):
            raise ValueError("Unexpected release tag.")
        current = installed(name)
        return Result(current,tag[1:],tag if version(tag)>version(current) else None,
                      "Builds and tests the official release using General settings. Restart to activate.")
    if name in MODELS:
        model = MODELS[name]
        cache = {} if cache is None else cache
        if model.repo not in cache:
            cache[model.repo] = api("https://huggingface.co/api/models/"+model.repo+"?blobs=true",
                                    token if model.repo == SPEAKERS else "")
        plan = manifest(model,cache[model.repo])
        _,files = plan
        changed = []
        primary = max(files,key=lambda k:files[k][0])
        current = "Missing"
        for key,(size,algo,digest) in files.items():
            path = model.local(key)
            local = fingerprint(job,path,algo) if path.is_file() else ""
            if key == primary and local:
                current = local[:9]
            if local != digest:
                changed.append(key)
        latest = model_summary(model,plan)
        if changed and latest == current:
            latest += " + files"
        size = sum(files[k][0] for k in changed)
        return Result(current,latest,plan if changed else None,
                      f"{model.repo} · revision {plan[0][:9]} · {size/1e6:,.1f} MB changed")
    if name in ENGINES:
        folder = target(name)
        if not (folder.parent/"ready").exists():
            return Result("Missing","—",None,"Install in AI → Modules and downloads.")
        old = packages(folder/"lib/python3.11/site-packages")
        new = engine_plan(job,name)
        changed = [p for p,v in new.items() if old.get(p)!=v]
        main = next(p for p in ("llama-cpp-python","pyannote-audio","demucs","transformers") if p in new)
        latest = new[main]
        if changed and old.get(main) == latest:
            latest += " + deps"
        return Result(old.get(main,"Missing"),latest,new if changed else None,
                      "Changed packages · "+", ".join(changed) if changed else "Compatible dependencies current.")
    raise ValueError("Unknown component")


def apply(job,name,result,report,token="",options=None):
    if not result.plan:
        raise ValueError("Check for updates first.")
    if name == MEDIA[0]:
        install_downloader(job,result.plan)
    elif name == MEDIA[1]:
        install_suite(job,result.plan,report)
    elif name in MODELS:
        install_model(job,MODELS[name],result.plan,token,report)
    elif name in ENGINES:
        install_engine(job,name,result.plan,report)
    elif name == RUNTIME:
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp)/"source"
            job.run(["git","clone","--depth","1","--branch",result.plan,
                     "https://github.com/ggml-org/whisper.cpp.git",src],
                    dict(os.environ,GIT_TERMINAL_PROMPT="0"),timeout=300)
            build = Build(dict(options,source=str(src)),report)
            build.cancelled = job.stopped
            return build.execute()
    else:
        raise ValueError("Unknown component")
    return f"{name} updated." + (" Previous copy available under Restore." if previous(target(name)).exists() else "")


SYSTEM_PACKAGES = {
    "FFmpeg (OS)": "ffmpeg", "Spectacle": "spectacle", "Chromaprint": "chromaprint",
    "Deno": "deno", "uv": "uv", "Python": "python", "PyGObject": "python-gobject",
    "Cairo bindings": "python-cairo", "GTK": "gtk4", "Libadwaita": "libadwaita",
    "PulseAudio client": "libpulse", "PipeWire": "pipewire", "NVIDIA": "nvidia-utils",
    "CUDA": "cuda", "CMake": "cmake", "Ninja": "ninja", "GCC": "gcc", "Git": "git",
    "Ollama": "ollama", "llama.cpp": "llama.cpp", "Plasma": "plasma-workspace",
}


def pala_command():
    pala = shutil.which("pala")
    if not pala:
        raise ValueError("Pala was not found on PATH.")
    for terminal,hold in (("konsole","--hold"),("ghostty","--wait-after-command")):
        executable = shutil.which(terminal)
        if executable:
            return [executable,hold,"-e",pala,"-Syu"]
    raise ValueError("Open a terminal and run pala -Syu to update your system.")


def system_installed(job):
    if not shutil.which("pala"):
        return {}
    lines = job.run(["pala","-Q"],timeout=20).decode().splitlines()
    known = dict(line.split(maxsplit=1) for line in lines if " " in line)
    return {name:known[key] for name,key in SYSTEM_PACKAGES.items() if key in known}


def system_check(job, installed_versions):
    if not installed_versions:
        return {}
    packages = [SYSTEM_PACKAGES[name] for name in installed_versions]
    lines = job.run(["pala","-Qu",*packages],timeout=150,success=(0,1)).decode().splitlines()
    newer = {line.split()[0]:line.split()[-1] for line in lines if " -> " in line}
    return {name:Result(old,newer.get(SYSTEM_PACKAGES[name],old),
                        True if SYSTEM_PACKAGES[name] in newer else None,
                        "Pala updates the entire system with pala -Syu.")
            for name,old in installed_versions.items()}
