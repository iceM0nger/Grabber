#!/usr/bin/env python3
"""Prepare a Grabber release, check its metadata or tag a reviewed commit."""
import argparse
from datetime import date
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parent
APP = ROOT / "grabber.py"
LOG = ROOT / "CHANGELOG.md"
VERSION = re.compile(r'^__version__ = "(\d+\.\d+\.\d+)"$', re.M)
HEADING = re.compile(r"^## \[(\d+\.\d+\.\d+)\] - (\d{4}-\d{2}-\d{2})$", re.M)


def check():
    source = APP.read_text(encoding="utf-8")
    log = LOG.read_text(encoding="utf-8")
    versions = VERSION.findall(source)
    entries = list(HEADING.finditer(log))
    if len(versions) != 1 or not entries or versions[0] != entries[0][1]:
        raise ValueError("The app version and latest changelog heading must match.")
    previous = None
    for i, entry in enumerate(entries):
        number = tuple(map(int, entry[1].split(".")))
        date.fromisoformat(entry[2])
        if previous is not None and number >= previous:
            raise ValueError("List releases newest first with no duplicate versions.")
        end = entries[i+1].start() if i+1 < len(entries) else len(log)
        if not re.search(r"^- \S", log[entry.end():end], re.M):
            raise ValueError(f"Missing change description for {entry[1]}.")
        previous = number
    return versions[0], source, log, entries


def prepare(kind, description):
    current, source, log, entries = check()
    major, minor, patch = map(int, current.split("."))
    version, section = {
        "patch": (f"{major}.{minor}.{patch+1}", "Changed"),
        "fix": (f"{major}.{minor}.{patch+1}", "Fixed"),
        "feature": (f"{major}.{minor+1}.0", "Added"),
        "major": (f"{major+1}.0.0", "Changed"),
    }[kind]
    if not description.strip() or len(description.splitlines()) != 1:
        raise ValueError("Supply a single nonempty line describing the change.")
    at = entries[0].start()
    note = f"## [{version}] - {date.today()}\n\n### {section}\n\n- {description.strip()}\n\n"
    try:
        LOG.write_text(log[:at] + note + log[at:], encoding="utf-8")
        APP.write_text(VERSION.sub(f'__version__ = "{version}"', source), encoding="utf-8")
        check()
    except (OSError, ValueError):
        LOG.write_text(log, encoding="utf-8")
        APP.write_text(source, encoding="utf-8")
        raise
    print(f"Prepared v{version}. Commit the change and release files together, then run ./release.py tag.")


def git(*args):
    result = subprocess.run(["git", *args], cwd=ROOT, text=True, capture_output=True)
    if result.returncode:
        raise ValueError(result.stderr.strip() or "Git command failed.")
    return result.stdout.strip()


def tag():
    version, _, log, entries = check()
    name = f"v{version}"
    if Path(git("rev-parse", "--show-toplevel")).resolve() != ROOT:
        raise ValueError("Run in Grabber's own Git repository.")
    git("ls-files", "--error-unmatch", APP.name, LOG.name)
    if git("status", "--porcelain"):
        raise ValueError("Commit or set aside outstanding changes before tagging.")
    if git("tag", "--list", name):
        raise ValueError(f"{name} already exists. Existing tags are never replaced.")
    end = entries[1].start() if len(entries) > 1 else len(log)
    body = log[entries[0].end():end].strip()
    git("tag", "-a", name, "-m", f"Grabber {name}", "-m", body, "HEAD")
    print(f"Created local annotated tag {name}.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("check", help="Validate the app version and release history")
    commands.add_parser("tag", help="Tag the current clean, committed release locally")
    for action, help_text in {
        "patch": "Small improvement or UI adjustment (+0.0.1)",
        "fix": "Bug fix (+0.0.1)",
        "feature": "Substantial new capability (minor release)",
        "major": "Explicitly requested major release",
    }.items():
        commands.add_parser(action, help=help_text).add_argument("description")
    args = parser.parse_args()
    try:
        if args.action == "check":
            print(f"Grabber v{check()[0]} matches CHANGELOG.md.")
        elif args.action == "tag":
            tag()
        else:
            prepare(args.action, args.description)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"Release error: {exc}\n")


if __name__ == "__main__":
    main()
