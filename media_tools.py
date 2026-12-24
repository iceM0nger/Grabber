"""Private Grabber media programs and commands for user-selected media."""
import json
import os
from pathlib import Path
import shutil
from urllib.parse import urlsplit

TOOLS = Path(__file__).resolve().parent / "tools"
NAMES = ("yt-dlp", "ffmpeg", "ffplay", "ffprobe")


def tool(name):
    if name not in NAMES:
        raise ValueError("Unknown media tool")
    launcher = TOOLS/name
    runtime = TOOLS/"runtime" if (TOOLS/"runtime").is_dir() else TOOLS
    payload = runtime/"libexec"/name
    if name == "yt-dlp":
        payload = TOOLS/"python/yt-dlp"
        if not payload.is_file():
            payload = TOOLS/"python/yt_dlp/__init__.py"
    if os.access(launcher, os.X_OK) and payload.is_file():
        return str(launcher)
    return shutil.which(name) or name


def download(job, url, directory):
    url = url.strip()
    parsed = urlsplit(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname or any(c.isspace() for c in url):
        raise ValueError("Paste one HTTP or HTTPS video URL.")
    directory = directory.expanduser().resolve()
    directory.mkdir(parents=True, exist_ok=True)
    job.check()
    args = [tool("yt-dlp"), "--ignore-config", "--no-playlist", "--playlist-items", "1",
            "--no-overwrites", "--no-progress", "--no-simulate",
            "--print", "after_move:%(filepath)j", "--paths", str(directory),
            "--output", "%(title).150B [%(id)s].%(ext)s"]
    if tool("ffmpeg") == str(TOOLS/"ffmpeg"):
        args += ["--ffmpeg-location", str(TOOLS)]
    result = job.run([*args, "--", url], timeout=86400)
    lines = result.decode().strip().splitlines()
    if not lines:
        raise RuntimeError("No media was downloaded.")
    path = Path(json.loads(lines[-1])).resolve()
    if not path.is_relative_to(directory) or not path.is_file():
        raise ValueError("Cannot locate the downloaded video in the selected folder.")
    return path


def details(job, path):
    raw = job.run([tool("ffprobe"), "-v", "error", "-protocol_whitelist", "file",
                   "-show_entries", "format=duration:stream=codec_type,codec_name,width,height",
                   "-of", "json", path.resolve()], timeout=30)
    info = json.loads(raw)
    fields = [path.name]
    for stream in info.get("streams", []):
        codec = stream.get("codec_name", "?")
        if stream.get("codec_type") == "video":
            fields.append(f'{stream.get("width", "?")}×{stream.get("height", "?")} {codec}')
        elif stream.get("codec_type") == "audio":
            fields.append(codec)
    seconds = info.get("format", {}).get("duration")
    if seconds and seconds != "N/A":
        fields.append(f"{float(seconds):.1f} s")
    return " · ".join(fields)


def play(job, path):
    job.run([tool("ffplay"), "-autoexit", "-nostats", "-loglevel", "error",
             "-protocol_whitelist", "file", path.resolve()], timeout=86400)
