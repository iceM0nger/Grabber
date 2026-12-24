"""Private Grabber settings, diagnostics and generated files."""
import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
import shutil

APP_ID = "io.github.snippy.Grabber"
CONFIG = Path(os.getenv("XDG_CONFIG_HOME") or Path.home() / ".config")
PROJECT = Path(__file__).resolve().parent
PORTABLE = (PROJECT / ".grabber").is_dir()
HOME = PROJECT / ".grabber" if PORTABLE else CONFIG / "grabber-and-more"
CACHE = HOME / "cache"
LOGS = HOME / "logs"
DATA = (PROJECT if PORTABLE else HOME) / "runtimes"
OLD_DATA = Path(os.getenv("XDG_DATA_HOME") or Path.home() / ".local/share") / "grabber/runtimes"
OLD_CACHE = Path(os.getenv("XDG_CACHE_HOME") or Path.home() / ".cache") / "grabber"
logger = logging.getLogger("grabber")


def copy_setting(source, target):
    if target.exists() or not source.is_file():
        return
    try:
        with source.open("rb") as src, target.open("xb") as dst:
            shutil.copyfileobj(src, dst)
    except FileExistsError:
        pass
    except OSError as exc:
        logger.warning("Could not import %s: %s", source.name, exc)


def initialize():
    for folder in HOME, CACHE, LOGS, DATA:
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    if not logger.handlers:
        handler = RotatingFileHandler(LOGS / "grabber.log", maxBytes=512_000,
                                      backupCount=2, encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
    for app in APP_ID, "io.github.snippy.AudioGrabber":
        for name in "opacity", "window-state", "build.json":
            copy_setting(CONFIG / app / name, HOME / name)
    copy_setting(OLD_CACHE / "whisper-build.log", LOGS / "whisper-build.log")
    copy_setting(OLD_DATA / "selection.json", DATA / "selection.json")


def install_launcher():
    """Register this checkout once. Respect existing entries and later removal."""
    marker = HOME / "launcher-installed"
    if marker.exists():
        return
    root = Path(__file__).resolve().parent
    template = root / f"{APP_ID}.desktop"
    apps = Path(os.getenv("XDG_DATA_HOME") or Path.home() / ".local/share") / "applications"
    target = apps / template.name
    if not target.exists():
        # Resolve the portable template against the current checkout.
        executable = str(root / "grabber.py")
        if any(c in executable for c in '\n\r'):
            raise ValueError("Invalid launcher path")
        quoted = executable.replace('%', '%%')
        for char in ('\\', '"', '$', '`'):
            quoted = quoted.replace(char, '\\' + char)
        fields = {'Exec': '/usr/bin/python3 "' + quoted.replace('\\', '\\\\') + '"',
                  'Icon': str(root / f"{APP_ID}.png").replace('\\', '\\\\')}
        lines = template.read_text().splitlines()
        apps.mkdir(parents=True, exist_ok=True)
        with target.open("x") as out:
            for line in lines:
                key = line.partition('=')[0]
                print(f"{key}={fields[key]}" if key in fields else line, file=out)
    marker.touch()


def install_panel():
    """Offer the widget in Plasma's chooser without changing the panel layout."""
    marker = HOME / "panel-installed"
    if marker.exists():
        return
    base = Path(os.getenv("XDG_DATA_HOME") or Path.home() / ".local/share")
    target = base / "plasma/plasmoids/io.github.snippy.grabber.meter"
    if not target.exists() and not target.is_symlink():
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(Path(__file__).resolve().parent / "panel", target)
    marker.touch()
