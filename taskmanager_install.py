"""Install a local Plasma alternative. Never write Plasma's live panel config."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile

PLUGIN = "org.frostlion.taskmanager"
SOURCE = Path(__file__).resolve().parent / "frostlion-taskmanager"


def panel_pins(config):
    """Import the manager next to Grabber Live, or the sole icons-only manager."""
    if not config.is_file():
        return []
    sections = {}
    current = {}
    for line in config.read_text().splitlines():
        if line.startswith("["):
            current = sections.setdefault(line.strip(), {})
        elif line.startswith(("plugin=", "launchers=")):
            k, _, v = line.partition("=")
            current[k] = v
    widgets = [s for s, values in sections.items()
               if values.get("plugin") == "io.github.snippy.grabber.meter"]
    managers = [s for s, values in sections.items()
                if values.get("plugin") == "org.kde.plasma.icontasks"]
    if len(managers) > 1:
        managers = [s for s in managers if any(w.split("[Applets]")[0] ==
                    s.split("[Applets]")[0] for w in widgets)]
    if len(managers) != 1:
        return []
    raw = sections.get(managers[0] + "[Configuration][General]", {}).get("launchers", "")
    return [url.replace("\0", ",") for url in raw.replace("\\,", "\0").split(",") if url]


# Only patch known, unmodified releases. Defaults.js contains the user's pins.
ORIGINAL = {
    "contents/ui/TaskStrip.qml": "577be67143b54e288ba8d72fc9853a965ec19176cdcccbae05f79198f73ec128",
    "metadata.json": "85d5c85077ed4af98c55968bfdffc7e55fdc3f122a6631689381350d0c4cea21",
}


PREVIOUS = {
    "contents/ui/TaskStrip.qml": "054afc6c9f706588e24adb08d37ccb2ba29e910cb2e95f75863e0a321c275189",
    "metadata.json": "bfd4a7635ed22214a341b52f5a8e118078829e90d146275f8e8f4ed9aea96ee1",
}


RELEASE_012 = {
    "contents/ui/TaskStrip.qml": "eda992119b4676ec8b9690f57a88687bbe22fe775a7a56b731e1993c1e22abba",
    "metadata.json": "fd91fd7edef4e0c9e36ffaf121c2ea1cedbb56479679a0075ab01b45911664ed",
}
RELEASE_013 = {
    "metadata.json": "4ef2280255ccbc059bccf01367b05211f068c640c6bc1ba2887a3fd048246db4",
    "contents/ui/WindowList.qml": "c48a5d8f7f9583cdfed36dab4cbaaa0dc35dad537ad62b19df3721e248920db3",
    "contents/ui/WindowPreview.qml": "ae79db74ca2015e8600edaccc910968b0baf0cc002e949f7b5174ee9a0fe7d71",
}
RELEASE_014 = {
    "metadata.json": "d84c931969c2d50dd8f739e45d0dbceb4f1f8baba56de2b1b13a4e7649b43218",
    "contents/ui/WindowList.qml": "7ef4f8607849fb9792e29dfc233715776e5a1200bd1d3b291dffe479b67c773f",
}
RELEASE_015 = {
    "contents/ui/TaskStrip.qml": "3f369d16396bb34cdc59308daf254f81b349cc876a930c4ad2189df76e36d6cc",
    "contents/ui/main.qml": "f81ee615ea16726f19e07b5588b6754d598830e1de6af19a70ac8d8ec547c36d",
    "contents/config/main.xml": "32c2736614249d6fdb6a27c7855ff4990bd0ee638064b1cebf4a981a75ad33fe",
    "metadata.json": "32703a7e0aebe48f0c4d0ca879bef5dcaf25c7fc862af05a4e973695846575ee",
}
WINDOW_FILES = ("contents/ui/Windows.js", "contents/ui/WindowPreview.qml", "contents/ui/WindowList.qml")
# New in 0.2.0. Installed when absent, never written over a different file.
ANIMATION_FILES = (
    *(f"contents/icons/{art}.png" for art in ("cable", "spectacle", "volume", "wifi", "zen-orbit", "zen-ripple")),
    *(f"contents/ui/{name}" for name in ("Animations.js", "NetworkState.qml", "VolumeState.qml", "AnimatedIcon.qml",
                                         "config/ConfigAnimations.qml")),
    "contents/config/config.qml",
)
NEW_FILES = (*WINDOW_FILES, *ANIMATION_FILES)
# Files that every release has. The strip and its settings go last.
CHANGED_FILES = ("contents/config/main.xml", "contents/ui/TaskStrip.qml", "contents/ui/main.qml", "metadata.json")


def update_manager(target):
    pending = []
    # Install dependencies before publishing a strip that imports them.
    for name in NEW_FILES:
        dest = target / name
        if dest.is_symlink() or dest.resolve() != dest:
            return
        data = (SOURCE / name).read_bytes()
        if dest.exists():
            if not dest.is_file():
                return
            current = dest.read_bytes()
            if current == data:
                continue
            if hashlib.sha256(current).hexdigest() not in (RELEASE_013.get(name), RELEASE_014.get(name)):
                return
        pending.append((dest, data))
    for name in CHANGED_FILES:
        dest = target / name
        if not dest.is_file() or dest.resolve() != dest:
            return
        current = dest.read_bytes()
        new = (SOURCE / name).read_bytes()
        if current == new:
            continue
        if hashlib.sha256(current).hexdigest() not in (ORIGINAL.get(name), PREVIOUS.get(name), RELEASE_012.get(name), RELEASE_013.get(name),
                                                         RELEASE_014.get(name), RELEASE_015.get(name)):
            return
        pending.append((dest, new))
    for dest, data in pending:
        dest.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
            replacement = Path(tmp) / dest.name
            replacement.write_bytes(data)
            replacement.replace(dest)


def install_manager(config_dir, state_dir):
    base = Path(os.getenv("XDG_DATA_HOME") or Path.home() / ".local/share")
    target = base / "plasma/plasmoids" / PLUGIN
    marker = state_dir / "taskmanager-installed"
    if marker.exists() and target.is_dir() and not target.is_symlink():
        update_manager(target)
        return
    if marker.exists() or target.exists() or target.is_symlink():
        return
    pins = panel_pins(config_dir / "plasma-org.kde.plasma.desktop-appletsrc")
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        package = Path(tmp) / PLUGIN
        shutil.copytree(SOURCE, package)
        if pins:
            # Personal launcher URLs belong only in the user's local installation.
            before = next((p for p in pins if p.endswith("com.sgtaziz.lianlilinux.desktop")), "")
            defaults = package / "contents/ui/Defaults.js"
            defaults.write_text(".pragma library\nvar pins = " + json.dumps(pins)
                                + "\nvar before = " + json.dumps(before) + "\n")
        package.rename(target)
    marker.touch()


def upgrade_installed():
    """Update an existing user widget without starting Grabber or touching panel settings."""
    base = Path(os.getenv("XDG_DATA_HOME") or Path.home() / ".local/share")
    target = base / "plasma/plasmoids" / PLUGIN
    if not base.is_absolute() or target.is_symlink() or not target.is_dir():
        raise ValueError(f"No local FrostLion Task Manager installation at {target}")
    update_manager(target)
    for name in (*NEW_FILES, *CHANGED_FILES):
        path = target / name
        if path.resolve() != path or not path.is_file() or path.read_bytes() != (SOURCE / name).read_bytes():
            raise ValueError(f"Could not verify {path}. Check for local edits before reloading Plasma.")
    version = json.loads((target / "metadata.json").read_text())["KPlugin"]["Version"]
    print(f"Verified FrostLion Task Manager {version} in {target}")


if __name__ == "__main__":
    try:
        upgrade_installed()
    except (OSError, ValueError) as exc:
        raise SystemExit(f"Update stopped. {exc}")
