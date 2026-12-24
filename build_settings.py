"""Whisper hardware, compiler and rollback controls for Grabber."""
from pathlib import Path
from threading import Thread
import json

from gi.repository import Adw, Gio, GLib, Gtk
from build_whisper import BACKENDS, DEFAULTS, JOBS, LOG, Build, configuration
from hardware import inspect_hardware
from whisper_runtime import (BUNDLED, ROOT, runtime_folder, RUNTIME, incompatible_cuda, metadata,
                             select_runtime, selection, write_json)


def settings_values(path):
    options = DEFAULTS.copy()
    try:
        values = json.loads(path.read_text())
        if isinstance(values, dict):
            for key, default in DEFAULTS.items():
                if type(values.get(key)) is type(default):
                    options[key] = values[key]
    except (OSError, ValueError):
        pass
    if options["backend"] not in BACKENDS:
        options["backend"] = "Automatic"
    return options


def description(folder):
    if folder == ROOT:
        return "Bundled Whisper"
    info = metadata(folder)
    suffix = f" sm_{info['arch']}" if info.get("backend") == "CUDA" and "arch" in info else ""
    return f"Whisper {info.get('version', '?')} · {info.get('backend', '?')}{suffix}"


class BuildSettings:
    def __init__(self, window, dialog, page, footer, config):
        self.window, self.dialog, self.config = window, dialog, config
        self.job = None
        self.closed = False
        options = settings_values(config)
        hardware = Adw.PreferencesGroup(title="Graphics & libraries")
        page.add(hardware)
        self.report = Gtk.Label(xalign=0, wrap=True, selectable=True, css_classes=["feedback"])
        hardware.add(self.report)
        self.scan = Gtk.Button(label="Check hardware", margin_top=8)
        self.scan.connect("clicked", self.detect)
        hardware.add(self.scan)
        self.form = Adw.PreferencesGroup(title="Build Whisper",
            description="Select a trusted whisper.cpp checkout. Grabber builds a private copy and tests it before switching on the next launch.")
        page.add(self.form)
        self.source = self.location("Source folder", options["source"])
        self.backend = Adw.ComboRow(title="Acceleration", model=Gtk.StringList.new(BACKENDS),
                                     selected=BACKENDS.index(options["backend"]))
        self.form.add(self.backend)
        self.toolkit = self.location("CUDA toolkit folder", options["toolkit"])
        self.arch = Adw.EntryRow(title="CUDA target · auto or 120", text=options["arch"])
        self.form.add(self.arch)
        self.backend.connect("notify::selected", self.backend_changed)
        self.backend_changed()
        self.jobs = Gtk.SpinButton.new_with_range(1, JOBS, 1)
        self.jobs.set_value(options["jobs"])
        self.jobs.set_valign(Gtk.Align.CENTER)
        jobs = Adw.ActionRow(title="Parallel jobs", subtitle="Lower this to reduce memory use")
        jobs.add_suffix(self.jobs)
        self.form.add(jobs)
        self.native = Adw.SwitchRow(title="Optimize for this CPU", active=options["native"])
        self.form.add(self.native)
        self.runtime = Adw.PreferencesGroup(title="Runtime")
        page.add(self.runtime)
        self.restore = Gtk.Button(label="Restore previous runtime", margin_top=8)
        self.restore.connect("clicked", self.rollback)
        self.runtime.add(self.restore)
        self.refresh()
        self.status = Gtk.Label(xalign=0, wrap=True, selectable=True, max_width_chars=44)
        footer.append(self.status)
        buttons = Gtk.Box(spacing=8, homogeneous=True)
        footer.append(buttons)
        self.log = Gtk.Button(label="Build log", sensitive=LOG.exists())
        self.log.connect("clicked", self.open_log)
        buttons.append(self.log)
        self.build = Gtk.Button(label="Build & test", css_classes=["suggested-action"])
        self.build.connect("clicked", self.start)
        buttons.append(self.build)
        dialog.connect("closed", self.close)
        self.detect()

    def location(self, title, path):
        entry = Adw.EntryRow(title=title, text=path)
        button = Gtk.Button(icon_name="folder-open-symbolic", tooltip_text=title,
                            valign=Gtk.Align.CENTER, css_classes=["flat"])
        def choose(*_):
            chooser = Gtk.FileDialog(title=title)
            initial = Path(entry.get_text()).expanduser()
            if initial.is_dir():
                chooser.set_initial_folder(Gio.File.new_for_path(str(initial)))
            def selected(file_dialog, result):
                folder = self.window.selection(file_dialog.select_folder_finish, result)
                if folder:
                    entry.set_text(str(folder))
            chooser.select_folder(self.window, None, selected)
        button.connect("clicked", choose)
        entry.add_suffix(button)
        self.form.add(entry)
        return entry

    def backend_changed(self, *_):
        for entry in (self.toolkit, self.arch):
            entry.set_visible(self.backend.get_selected() in (0, 1))

    def options(self):
        return dict(source=self.source.get_text().strip(), toolkit=self.toolkit.get_text().strip(),
                    backend=BACKENDS[self.backend.get_selected()], arch=self.arch.get_text().strip(),
                    jobs=self.jobs.get_value_as_int(), native=self.native.get_active())

    def close(self, *_):
        self.closed = True
        try:
            write_json(self.config, self.options())
        except OSError as exc:
            self.window.alert("Could not save build settings", str(exc))

    def refresh(self):
        state = selection()
        current = description(RUNTIME) if BUNDLED else "System Whisper"
        if RUNTIME == ROOT and BUNDLED and incompatible_cuda():
            current += " · incompatible CUDA disabled"
        target = runtime_folder(state["active"]) if state["active"] else ROOT
        if target != RUNTIME:
            current += "\nNext launch · " + description(target)
        self.runtime.set_description(current)
        self.restore.set_sensitive(not self.job and state["active"] != state["previous"])

    def rollback(self, *_):
        try:
            select_runtime(selection()["previous"])
            self.refresh()
            self.status.set_text("Selection restored. Restart Grabber to apply it.")
        except (OSError, ValueError) as exc:
            self.status.set_text(str(exc))

    def detect(self, *_):
        self.scan.set_sensitive(False)
        self.report.set_text("Checking graphics cards, drivers and libraries…")
        options = self.options()
        def work():
            try:
                hw = inspect_hardware(options["toolkit"])
                msg = hw["report"] + "\nAutomatic choice · " + hw["backend"]
                try:
                    configuration(options, hw)
                except ValueError as exc:
                    msg += "\n" + str(exc)
            except Exception as exc:
                msg = str(exc)
            GLib.idle_add(self.detected, msg)
        Thread(target=work, daemon=True).start()

    def detected(self, text):
        if not self.closed:
            self.report.set_text(text)
            self.scan.set_sensitive(not self.job)

    def open_log(self, *_):
        Gtk.FileLauncher.new(Gio.File.new_for_path(str(LOG))).launch(self.window, None, None)

    def start(self, *_):
        if self.job:
            self.job.cancelled.set()
            self.build.set_sensitive(False)
            self.status.set_text("Cancelling…")
            return
        opts = self.options()
        try:
            write_json(self.config, opts)
        except OSError as exc:
            self.status.set_text(str(exc))
            return
        def report(message):
            GLib.idle_add(self.progress, message)
        self.job = Build(opts, report)
        self.window.build_running = True
        self.dialog.set_can_close(False)
        self.scan.set_sensitive(False)
        self.form.set_sensitive(False)
        self.restore.set_sensitive(False)
        self.build.set_label("Cancel build")
        self.build.remove_css_class("suggested-action")
        self.build.add_css_class("destructive-action")
        def work():
            try:
                result = self.job.execute()
            except Exception as exc:
                result = str(exc)
            GLib.idle_add(self.finished, result)
        Thread(target=work, daemon=True).start()

    def progress(self, text):
        self.status.set_text(text)
        self.log.set_sensitive(LOG.exists())

    def finished(self, result):
        self.job = None
        self.window.build_running = False
        self.dialog.set_can_close(True)
        self.form.set_sensitive(True)
        self.scan.set_sensitive(True)
        self.build.set_label("Build & test")
        self.build.set_sensitive(True)
        self.build.remove_css_class("destructive-action")
        self.build.add_css_class("suggested-action")
        self.refresh()
        self.progress(result)
