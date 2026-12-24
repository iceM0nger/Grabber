"""yt-dlp arguments for the quick controls and the editable command view."""
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
from urllib.parse import urlsplit

from ai_audio import Job
from media_tools import TOOLS, tool

VIDEO = ("Original", "MP4", "MKV", "WebM")
FORMATS = (*VIDEO, "Audio only", "MP3", "M4A", "Opus", "FLAC", "WAV")
HEIGHTS = (0, 4320, 2160, 1440, 1080, 720, 480, 360)
RATES = ("Best", "320K", "256K", "192K", "128K", "96K")
PROGRESS = "GRABBER-PROGRESS "
SAVED = "GRABBER-FILE "


@dataclass(frozen=True)
class Track:
    code: str
    video: bool
    audio: bool
    label: str
    size: int = 0
    vcodec: str = ""
    acodec: str = ""


def tracks(data):
    found = []
    for f in reversed(data.get("formats") or [data]):
        code = str(f.get("format_id") or "")
        if not code or f.get("has_drm") or f.get("ext") in ("mhtml","html") or f.get("protocol")=="mhtml":
            continue
        video = f.get("vcodec") != "none" and bool(f.get("vcodec") or f.get("height"))
        audio = f.get("acodec") != "none" and bool(f.get("acodec") or f.get("abr") or f.get("asr"))
        if not (video or audio):
            continue
        fields = [code, str(f.get("ext") or "?").upper()]
        if video:
            if f.get("height"):
                fields.append(str(f["height"])+"p")
            if f.get("fps"):
                fields.append(f'{f["fps"]:g} fps')
            fields.append(f.get("vcodec") or "video")
        if audio:
            fields.append(("+" if video else "")+(f.get("acodec") or "audio"))
            if f.get("language"):
                fields.append(f["language"])
            if f.get("audio_channels"):
                fields.append(f'{f["audio_channels"]}ch')
        rate = f.get("tbr") or f.get("abr") or f.get("vbr")
        if rate:
            fields.append(f"{rate:.0f} kb/s")
        if f.get("format_note"):
            fields.append(f["format_note"])
        size = f.get("filesize") or f.get("filesize_approx") or 0
        if size:
            fields.append(("" if f.get("filesize") else "≈")+f"{size/1048576:.1f} MiB")
        found.append(Track(code,video,audio," · ".join(fields),size,
                           f.get("vcodec") or "",f.get("acodec") or ""))
    return found


def selector(track):
    if not re.fullmatch(r"[a-zA-Z0-9._:-]+",track.code):
        raise ValueError("Unusual format ID. Use All options to select this track.")
    return "b*[format_id="+track.code+"]"


@dataclass(frozen=True)
class Options:
    output: str = "Original"
    height: int = 0
    rate: str = "Best"
    playlist: bool = False
    items: str = ""
    start: str = ""
    end: str = ""
    subs: str = ""
    automatic: bool = False
    thumbnail: bool = False
    metadata: bool = False
    video: Track | None = None
    audio: Track | None = None
    additional: tuple[Track, ...] = ()


def address(url):
    url = url.strip()
    parsed = urlsplit(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname or any(c.isspace() for c in url):
        raise ValueError("Paste one HTTP or HTTPS video URL.")
    return url


def seconds(text):
    if not re.fullmatch(r"(?:[0-9]+:)?[0-9]+:[0-5][0-9]|[0-9]+", text):
        raise ValueError("Use seconds, MM:SS or HH:MM:SS for clips.")
    parts = list(map(int, text.split(":")))
    if len(parts) == 3 and parts[1] >= 60:
        raise ValueError("Minutes must be below 60 in HH:MM:SS.")
    return sum(value * 60**i for i, value in enumerate(reversed(parts)))


def arguments(o, progress=False):
    if o.output not in FORMATS or o.height not in HEIGHTS or o.rate not in RATES:
        raise ValueError("Unknown format or quality.")
    args = ["--ignore-config", "--no-overwrites"]
    if tool("ffmpeg") == str(TOOLS/"ffmpeg"):
        args += ["--ffmpeg-location", str(TOOLS)]
    if o.playlist:
        if o.items and not re.fullmatch(r"[1-9]\d*(?:[-:][1-9]\d*)?(?:,[1-9]\d*(?:[-:][1-9]\d*)?)*",o.items):
            raise ValueError("Enter playlist numbers like 1-4,7 or leave blank for all.")
        args += ["--yes-playlist"]
        if o.items:
            args += ["--playlist-items", o.items]
    else:
        args += ["--no-playlist", "--playlist-items", "1"]
    extra = []
    if o.playlist and (o.video or o.audio):
        raise ValueError("Single-item track IDs cannot be applied to a playlist.")
    if o.additional:
        if o.output not in VIDEO or not o.audio:
            raise ValueError("Choose a video container and a primary audio track first.")
        audio_tracks = (o.audio, *o.additional)
        if any(t.video or not t.audio for t in audio_tracks):
            raise ValueError("Only audio-only streams can be added.")
        if len({t.code for t in audio_tracks}) != len(audio_tracks):
            raise ValueError("Choose each audio track only once.")
        args.append("--audio-multistreams")
    if o.output in VIDEO:
        limit = f"[height<={o.height}]" if o.height else ""
        best_audio = "ba"
        best_video = "bv"+limit
        if o.output == "WebM":
            for track in (o.video,o.audio,*o.additional):
                if not track:
                    continue
                if ((track.video and not track.vcodec.startswith(("vp8","vp9","vp0","av01","av1"))) or
                        (track.audio and not track.acodec.startswith(("opus","vorbis")))):
                    raise ValueError("This track is incompatible with WebM. Choose MKV or select VP8/VP9/AV1 and Opus/Vorbis.")
            best_audio += "[acodec~='^(opus|vorbis)']"
            best_video += "[vcodec~='^(vp8|vp9|vp0|av01|av1)']"
        sound = "+".join(selector(t) for t in (o.audio,*o.additional)) if o.audio else best_audio
        if o.video:
            if o.video.audio and o.audio:
                raise ValueError("Choose a video-only track to add separate audio.")
            spec = selector(o.video)
            extra.append("v"+o.video.code)
            if not o.video.audio:
                spec += "+"+sound
            args += ["-f",spec]
        elif o.audio:
            args += ["-f",best_video+"+"+sound]
        elif o.output == "WebM":
            args += ["-f",best_video+"+"+best_audio+"/b[ext=webm]"+limit]
        elif limit:
            args += ["-f", f"bv*{limit}+ba/b{limit}/bv{limit}"]
        if o.audio and o.audio.video:
            raise ValueError("Select an audio-only stream for merging.")
        if o.height and not o.video:
            extra.append(f"max{o.height}p")
        if o.output != "Original":
            args += ["--merge-output-format",o.output.lower(),"--remux-video",o.output.lower()]
            if o.output == "MP4":
                args += ["-S","res,fps,vcodec:h264,acodec:aac"]
    else:
        codec = "best" if o.output == "Audio only" else o.output.lower()
        args += ["-f",selector(o.audio) if o.audio else "ba/b","-x","--audio-format",codec]
        extra.append("audio")
        if codec in ("mp3","m4a","opus"):
            args += ["--audio-quality","0" if o.rate == "Best" else o.rate]
            extra.append(o.rate)
    if o.audio:
        extra.extend("a"+t.code for t in (o.audio,*o.additional))
    if o.start or o.end:
        start, end = seconds(o.start or "0"), seconds(o.end) if o.end else None
        if end is not None and end <= start:
            raise ValueError("The clip must end after it starts.")
        clip = f"{start}-{end if end is not None else 'inf'}"
        args += ["--download-sections", "*"+clip]
        extra.append(clip)
    if o.subs:
        if not re.fullmatch(r"[A-Za-z0-9_-]+(?:,[A-Za-z0-9_-]+)*",o.subs):
            raise ValueError("Use subtitle language codes like en,bg,ru.")
        args += ["--write-subs","--sub-langs",o.subs,"--convert-subs","srt"]
        if o.automatic:
            args += ["--write-auto-subs"]
    if o.thumbnail:
        args += ["--write-thumbnail"]
    if o.metadata:
        args += ["--embed-metadata","--embed-chapters","--no-embed-info-json"]
    prefix = "%(playlist_index)03d - " if o.playlist else ""
    suffix = "".join(" ["+part+"]" for part in extra)
    args += ["-o",prefix+"%(title).140B [%(id)s]"+suffix+".%(ext)s"]
    if progress:
        args += ["--no-simulate","--newline","--progress","--progress-delta","0.4",
                 "--progress-template","download:"+PROGRESS+"%(progress._percent_str)s | %(progress._speed_str)s | ETA %(progress._eta_str)s",
                 "--print","after_move:"+SAVED+"%(filepath)j"]
    return args


def probe(job,url):
    raw = job.run([tool("yt-dlp"),"--ignore-config","--no-playlist","--playlist-items","1",
                   "--no-download","--dump-single-json","--",address(url)],timeout=120)
    data = json.loads(raw)
    if "entries" in data:
        data = next((e for e in data["entries"] if e),None)
    if not data:
        raise ValueError("No accessible video found.")
    heights = sorted({f["height"] for f in data.get("formats",[]) if f.get("height") and not f.get("has_drm")
                      and f.get("vcodec") != "none"},reverse=True)
    fields = [str(data.get("title") or "Untitled")[:140],data.get("uploader"),data.get("duration_string")]
    if heights:
        fields.append(" / ".join(f"{h}p" for h in heights[:10]))
    languages = list(data.get("subtitles") or {})
    if languages:
        fields.append("Subs: "+", ".join(languages[:10]))
    if data.get("automatic_captions"):
        fields.append("Auto captions")
    return " · ".join(filter(None,fields)), tracks(data)


def catalogue(text):
    """Preserve yt-dlp's own groups, multiline descriptions and preset aliases."""
    group = ""
    rows = []
    for line in text.splitlines():
        if re.match(r"^  \S.*:$",line):
            group = line.strip()[:-1]
        elif line.startswith("    -"):
            parts = re.split(r"\s{2,}",line.strip(),maxsplit=1)
            syntax = parts[0]
            flag = re.sub(r"^-., ","",syntax)
            token = flag if flag.startswith("-t ") else flag.split()[0]
            rows.append([group,syntax,token,parts[1] if len(parts)>1 else ""])
        elif rows and line.startswith("      "):
            rows[-1][-1] = (rows[-1][-1]+" "+line.strip()).strip()
    if not rows:
        raise ValueError("No options found in yt-dlp --help.")
    return rows


def option_args(syntax,token,value):
    if token.startswith("-t "):
        return shlex.split(token)
    count = len(syntax.split(", ")[-1].split())-1
    if not count:
        return [token]
    values = shlex.split(value) if count > 1 else [value] if value else []
    if len(values) != count:
        raise ValueError(f"{syntax} needs {count} argument(s). Quote values containing spaces separately.")
    return [token,*values]


def custom_command(text):
    args = shlex.split(text)
    if not args:
        raise ValueError("Enter options or a URL.")
    return [tool("yt-dlp"), *args]


class MediaJob(Job):
    def stream(self, args, folder, report, env=None):
        self.check()
        folder.mkdir(parents=True,exist_ok=True)
        with subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT,start_new_session=True,
                              cwd=folder,env=env) as proc:
            self.process = proc
            try:
                if self.stopped.is_set():
                    self.stop()
                last = ""
                while chunk := proc.stdout.readline(65536):
                    line = chunk.decode(errors="replace").strip()
                    if line:
                        if not line.startswith((PROGRESS,SAVED)):
                            last = line
                        report(line)
                code = proc.wait()
                self.check()
                if code:
                    raise RuntimeError(last[:350] or f"yt-dlp exited with status {code}")
            except Exception:
                self.stop()
                raise
            finally:
                self.process = None


def transfer(job,url,folder,options,report,saved):
    folder = folder.expanduser().resolve()
    args = [tool("yt-dlp"),*arguments(options,True),"--",address(url)]
    env = encoder_environment(job,args)
    paths = []
    def line(text):
        if text.startswith(SAVED):
            path = (folder/Path(json.loads(text[len(SAVED):]))).resolve()
            if not path.is_relative_to(folder) or not path.is_file():
                raise ValueError("Cannot locate the downloaded file inside the selected folder.")
            paths.append(path)
            saved(path)
        elif text.startswith(PROGRESS):
            report(text[len(PROGRESS):])
    job.stream(args,folder,line,env)
    if not paths:
        raise RuntimeError("No media was downloaded.")
    return paths


def encoder_environment(job,args):
    env = os.environ.copy()
    if ("--audio-format=mp3" in args or any(a in ("-t","--preset-alias","--audio-format") and b=="mp3"
            for a,b in zip(args,args[1:]))):
        encoders = [tool("ffmpeg"),"-hide_banner","-encoders"]
        if b"libmp3lame" not in job.run(encoders):
            env["GRABBER_BUNDLED_FFMPEG"] = "1"
            if b"libmp3lame" not in job.run(encoders,env):
                raise ValueError("MP3 encoder unavailable. Choose M4A or update FFmpeg.")
    return env
