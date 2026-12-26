#!/usr/bin/env python3
"""Grabber • GTK 4.10+ and Libadwaita 1.5+.

CachyOS: sudo pacman -S gtk4 libadwaita python-gobject python-cairo ffmpeg libpulse
Live captions: gcc, whisper.cpp with headers and shared libraries, and a ggml model.
File transcription: whisper-cli.
"""
from collections import deque
from pathlib import Path
from media_tools import tool
from threading import Thread
from caption_export import CaptionTiming, save_snapshot
from taskmanager_install import install_manager
from storage import APP_ID, CONFIG, HOME, initialize, install_launcher, install_panel, logger
from transcription_control import FileControl
from live_transcript import Captions, BLOCK, RATE
from whisper_runtime import (BUNDLED, LABELS, WHISPER_CLI, environment,
                             find_whisper_models, preferred_index)
import sys

__version__ = "0.62.0"
TITLE = "Grabber"
SPOKEN = {"Auto · lock": "stable", "Auto · mixed": "auto", "English": "en",
          "Русский": "ru", "Български": "bg", "Deutsch": "de", "Français": "fr",
          "Español": "es", "Italiano": "it", "Українська": "uk", "日本語": "ja"}

if __name__ == "__main__" and sys.argv[1:] == ["--version"]:
    print(f"{TITLE} {__version__}")
    sys.exit(0)

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
gi.require_foreign("cairo")
import cairo
from gi.repository import Adw, Gdk, Gio, GLib, GObject, Gtk
from help_flow import diagram
from follow_text import FollowText
from ai_studio import Studio, LANGUAGES
from caption_view import CaptionView, MODES
from video_tools import VideoTools
from update_settings import Updates
from panel_meter import PanelMeter
from studio import draw_mark, draw_monitor, draw_ribbon, draw_emblem
from build_settings import BuildSettings
import math
import os
import shutil
import signal
import struct
import subprocess
import tempfile
import time
from datetime import datetime

OPACITY_FILE = HOME / "opacity"
WINDOW_FILE = HOME / "window-state"


def load_window_state():
    try:
        width, height, maximized = map(int, WINDOW_FILE.read_text().split())
        if 0 < width <= 32768 and 0 < height <= 32768 and maximized in (0, 1):
            return width, height, bool(maximized)
    except (OSError, ValueError):
        pass
    return 620, 790, False

SAMPLE_RATE = RATE
METER_CHUNK_BYTES = BLOCK * 2
CHUNK_DURATION = (METER_CHUNK_BYTES / 2) / SAMPLE_RATE
DB_FLOOR = -90.0

# --- auto-split tuning (these are just the UI's starting defaults now --
# actual values used are read live from the spin boxes in the window) ---
SILENCE_DB_THRESHOLD_DEFAULT = -42.0
SILENCE_GAP_SECONDS_DEFAULT = 1.3
MIN_SEGMENT_SECONDS_DEFAULT = 4.0

DEFAULT_OUTPUT_DIR = os.path.expanduser("~/Music/SnippyGrabs")

# --- transcription (whisper.cpp) ---
# extensions whisper-cli reads natively; everything else (mkv, mp4, ...) is
# converted to wav with ffmpeg first
WHISPER_NATIVE_EXTS = {".flac", ".wav", ".mp3", ".ogg", ".m4a"}


def lyric_line(text):
    if not text or text.startswith("[Audio skipped") or any(c in text for c in "♪♫♬♩"):
        return text
    return f"♪ {text} ♫"


def detect_monitor_source():
    try:
        output = subprocess.check_output(["pactl", "get-default-sink"], text=True, timeout=3).strip()
        if output.lower().startswith("default sink name:"):
            sink_name = output.split(":", 1)[1].strip()
        else:
            sink_name = output
        return sink_name + ".monitor"
    except Exception as e:
        raise RuntimeError(f"Could not detect default sink monitor via pactl:\n\n{e}")


def transcribe(source, model, control):
    with tempfile.TemporaryDirectory(prefix="grabber_tx_") as folder:
        audio = source
        if audio.suffix.lower() not in WHISPER_NATIVE_EXTS:
            audio = Path(folder) / "audio.wav"
            control.run([tool("ffmpeg"), "-nostdin", "-v", "error", "-i", str(source),
                            "-ac", "1", "-ar", "16000", str(audio)], check=True)
        base = Path(folder) / "transcript"
        env = environment(BUNDLED)
        lang = "en" if model.endswith(".en.bin") else "auto"
        result = control.run([WHISPER_CLI, "-l", lang, "-m", model, "-of", str(base),
                                 "-otxt", "-np", str(audio)], env=env, text=True,
                                stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        if result.returncode:
            raise RuntimeError((result.stderr.strip() or "whisper-cli failed").splitlines()[-1])
        txt = base.with_suffix(".txt")
        dest = source.with_suffix(".txt")
        if dest == source:
            raise ValueError("Choose an audio or video file")
        shutil.copyfile(txt, dest)
        return f"Saved {dest.name}"


def box(vertical=False, spacing=10, margin=0):
    widget = Gtk.Box(orientation=Gtk.Orientation.VERTICAL if vertical else Gtk.Orientation.HORIZONTAL,
                     spacing=spacing, margin_start=margin, margin_end=margin,
                     margin_top=margin, margin_bottom=margin)
    return widget


def button(label, callback, style=None):
    widget = Gtk.Button(label=label, hexpand=True)
    if style:
        widget.add_css_class(style)
    widget.connect("clicked", lambda *_: callback())
    return widget


def transport(label, icon, callback, style):
    control = button(label, callback, style)
    content = box(spacing=8)
    content.set_halign(Gtk.Align.CENTER)
    content.append(Gtk.Image.new_from_icon_name(icon))
    content.append(Gtk.Label(label=label))
    control.set_child(content)
    return control


def spin(low, high, step, value):
    widget = Gtk.SpinButton.new_with_range(low, high, step)
    widget.set_value(value)
    return widget


def row(group, title, control, subtitle=""):
    item = Adw.ActionRow(title=title, subtitle=subtitle)
    control.set_valign(Gtk.Align.CENTER)
    item.add_suffix(control)
    item.set_activatable_widget(control)
    group.add(item)
    return item


class Grabber(Adw.ApplicationWindow):
    def __init__(self, app):
        app.get_style_manager().set_color_scheme(Adw.ColorScheme.FORCE_DARK)
        width, height, maximized = load_window_state()
        super().__init__(application=app, title=TITLE, default_width=width, default_height=height)
        if maximized:
            self.maximize()
        self.rec_proc = self.monitor_proc = self.tmpfile = self.last_saved = None
        self.build_running = False
        self.segment = 0
        self.history = deque([0.0] * 120, maxlen=120)
        self.jobs = deque()
        self.busy = self.closing = self.saving = False
        self.models = find_whisper_models()
        self.connect("close-request", self.on_close)

        self.view = Adw.ToolbarView()
        self.view.add_css_class("studio")
        self.add_css_class("grabber")
        css = Gtk.CssProvider()
        css.load_from_path(str(Path(__file__).with_name("studio.css")))
        Gtk.StyleContext.add_provider_for_display(self.get_display(), css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        self.set_content(self.view)
        try:
            opacity = int(OPACITY_FILE.read_text())
        except (OSError, ValueError):
            opacity = 100
        self.view.set_opacity(max(30, min(100, opacity)) / 100)
        header = Adw.HeaderBar()
        self.audio_tab = Gtk.ToggleButton(label="Audio Grabber", active=True,
                                          tooltip_text="Show or hide audio recording controls")
        self.video_tab = Gtk.ToggleButton(label="Video Grabber",
                                          tooltip_text="Show or hide screen recording controls")
        self.audio_tab.connect("toggled", self.select_capture, self.video_tab)
        self.video_tab.connect("toggled", self.select_capture, self.audio_tab)
        header_tabs = box()
        header_tabs.add_css_class("tabs")
        header_tabs.append(self.audio_tab)
        header_tabs.append(self.video_tab)
        header.set_title_widget(Gtk.Box())
        header_tabs.add_css_class("capture-tabs")
        header_tabs.set_halign(Gtk.Align.CENTER)
        header_tabs.set_valign(Gtk.Align.END)
        header_tabs.set_vexpand(True)
        brand = box(spacing=10)
        brand.set_margin_start(8)
        self.emblem = Gtk.DrawingArea(content_width=40, content_height=40, valign=Gtk.Align.CENTER)
        self.emblem.set_draw_func(self.draw_icon)
        brand.append(self.emblem)
        brand.append(Gtk.Label(label=TITLE, css_classes=["brand"]))
        header.pack_start(brand)
        menu = Gio.Menu()
        for name, label, callback, shortcut in [
            ("settings", "Settings", self.settings, "<Control>comma"),
            ("help", "Help", self.help, "F1"),
        ]:
            action = Gio.SimpleAction.new(name, None)
            action.connect("activate", callback)
            self.add_action(action)
            menu.append(label, "win." + name)
            app.set_accels_for_action("win." + name, [shortcut])
        header.pack_end(Gtk.MenuButton(icon_name="open-menu-symbolic", menu_model=menu,
                                       tooltip_text="Main menu"))
        self.ribbon_time = self.ribbon_energy = 0.0
        self.last_frame = 0
        ribbon = Gtk.DrawingArea(content_height=104, can_target=False)
        ribbon.set_draw_func(self.draw_header)
        ribbon.add_tick_callback(self.animate_header)
        banner = Gtk.Overlay(child=ribbon)
        header_rows = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        header_rows.append(header)
        header_rows.append(header_tabs)
        banner.add_overlay(header_rows)
        banner.set_measure_overlay(header_rows, True)
        self.view.add_top_bar(banner)
        # Keep the waveform and recording buttons above the scrolling workspace.
        panel = box(True, 14)
        panel.set_margin_top(6)
        panel.set_margin_bottom(14)
        self.view.add_top_bar(Adw.Clamp(child=panel, maximum_size=870, tightening_threshold=670,
                                        margin_start=20, margin_end=20))
        self.monitor_card = box(True, 7)
        self.monitor_card.add_css_class("monitor")
        panel.append(self.monitor_card)
        status = box()
        self.status = Gtk.Label(valign=Gtk.Align.CENTER, css_classes=["status"])
        self.clock = Gtk.Label(label="00:00", hexpand=True, xalign=1, css_classes=["clock", "numeric"])
        status.append(self.status)
        status.append(self.clock)
        self.monitor_card.append(status)
        self.wave = Gtk.DrawingArea(content_height=148, tooltip_text="Recent system audio levels")
        self.wave.set_draw_func(self.draw_wave)
        self.monitor_card.append(self.wave)
        levels = box(spacing=12)
        levels.append(Gtk.Label(label="SYSTEM AUDIO", css_classes=["source"]))
        self.bar = Gtk.ProgressBar(hexpand=True, valign=Gtk.Align.CENTER, css_classes=["meter"])
        self.volume = Gtk.Label(label="No signal", width_chars=15, xalign=1,
                                css_classes=["readout", "numeric"])
        levels.append(self.bar)
        levels.append(self.volume)
        self.monitor_card.append(levels)
        controls = box()
        controls.add_css_class("transport")
        self.start = transport("Record", "media-record-symbolic", self.begin, "record")
        self.next = transport("Save & Continue", "document-save-symbolic",
                              lambda: self.finish("next"), "continue")
        self.stop = transport("Stop", "media-playback-stop-symbolic",
                              lambda: self.finish("stop"), "stop")
        for control in (self.start, self.next, self.stop):
            controls.append(control)
        panel.append(controls)
        video_controls = box(True, 6)
        video_buttons = box()
        video_buttons.add_css_class("transport")
        video_buttons.set_homogeneous(True)
        for mode, title, icon in (("screen", "Screen", "video-display-symbolic"),
                                  ("window", "Window", "window-symbolic"),
                                  ("region", "Region", "edit-select-all-symbolic")):
            control = transport(title, icon, lambda m=mode: self.record_video(m), "record")
            control.set_tooltip_text(f"Record a {mode} with KDE Spectacle")
            video_buttons.append(control)
        video_controls.append(video_buttons)
        video_controls.append(Gtk.Label(label="Choose what to record. Stop and save in KDE Spectacle.",
                                        wrap=True, css_classes=["feedback"]))
        self.video_tab.bind_property("active", video_controls, "visible",
                                     GObject.BindingFlags.SYNC_CREATE)
        panel.append(video_controls)

        workspace = box(True, 12)
        workspace.add_css_class("workspace")
        scroll = Gtk.ScrolledWindow(child=workspace, hscrollbar_policy=Gtk.PolicyType.NEVER)
        self.view.set_content(Adw.Clamp(child=scroll, maximum_size=870, tightening_threshold=670,
                                        margin_start=20, margin_end=20, margin_bottom=18))
        capture = Adw.PreferencesGroup()
        for widget in (controls, capture):
            self.audio_tab.bind_property("active", widget, "visible", GObject.BindingFlags.SYNC_CREATE)

        self.pages = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE,
                               transition_duration=150, vexpand=True, vhomogeneous=False)
        tabs = box(spacing=4)
        tabs.set_homogeneous(True)
        tabs.add_css_class("tabs")
        navigation = box()
        tabs.set_hexpand(True)
        navigation.append(tabs)
        self.live_paused = False
        self.file_control = FileControl()
        self.pause_button = button("Pause", self.toggle_pause, "pause")
        navigation.append(self.pause_button)
        self.clear_button = button("Clear", self.clear_captions, "pause")
        self.clear_button.set_tooltip_text("Clear live text and reset the lyrics timer. Saved files are kept.")
        self.caption_timing = CaptionTiming()
        self.save_captions = Gtk.MenuButton(label="Save", tooltip_text="Save current captions")
        self.save_captions.add_css_class("caption-save")
        options = box(True, 4, 6)
        formats = Gtk.Popover(child=options)
        self.save_captions.set_popover(formats)
        for label, ext in (("Plain text (.txt)", ".txt"), ("Timed lyrics (.lrc)", ".lrc")):
            options.append(button(label, lambda suffix=ext: self.export_captions(suffix), "flat"))
        navigation.append(self.save_captions)
        navigation.append(self.clear_button)
        self.video_tools = VideoTools(self)
        self.video_tab.bind_property("active", self.video_tools, "visible",
                                     GObject.BindingFlags.SYNC_CREATE)
        workspace.append(self.video_tools)
        workspace.append(capture)
        workspace.append(navigation)
        workspace.append(self.pages)
        sections = []
        first = None
        for title in ("Captions", "Files", "AI"):
            section = box(True, 12)
            sections.append(section)
            self.pages.add_named(section, title)
            tab = Gtk.ToggleButton(label=title, hexpand=True)
            if title == "Files":
                self.files_tab = tab
            if first is None:
                first = tab
                tab.set_active(True)
            else:
                tab.set_group(first)
            tab.connect("toggled", self.select_page, title)
            if title == "AI":
                tab.set_tooltip_text("AI Studio · Audio tools, translation and Ask Snippy")
            tabs.append(tab)
        captions_page, files_page, ai_page = sections
        self.captions = None
        self.partial_start = 0
        captions = Adw.PreferencesGroup()
        captions_page.append(captions)
        self.live = Adw.SwitchRow(title="Live captions", active=bool(self.models),
                                  sensitive=bool(self.models), subtitle="System audio · No recording needed")
        self.spoken = Gtk.DropDown.new_from_strings(list(SPOKEN))
        self.spoken.set_tooltip_text("Spoken language · Auto lock stays with the detected language until restarted")
        self.spoken.set_valign(Gtk.Align.CENTER)
        self.lyric_mode = Gtk.ToggleButton(label="♪ Lyrics", valign=Gtk.Align.CENTER)
        self.lyric_mode.set_tooltip_text("Decorate new live captions and exports with musical notes")
        self.live.add_suffix(self.lyric_mode)
        self.live.add_suffix(self.spoken)
        captions.add(self.live)
        self.transcript = Gtk.TextView(editable=False, wrap_mode=Gtk.WrapMode.WORD_CHAR,
                                       left_margin=18, right_margin=18, top_margin=15, bottom_margin=15,
                                       pixels_below_lines=5, css_classes=["transcript"])
        self.caption_view = CaptionView(self.transcript.get_buffer(), self.caption_timing)
        self.caption_mode = Gtk.DropDown.new_from_strings(list(MODES))
        self.caption_mode.set_tooltip_text("Show original captions, translations or both")
        self.target = Gtk.DropDown.new_from_strings(list(LANGUAGES))
        self.target.set_tooltip_text("Translate new phrases into this language")
        controls = box()
        controls.append(self.caption_mode)
        controls.append(self.target)
        self.translation_row = row(captions, "Show", controls, "Translate new phrases locally")
        self.caption_scroll = Gtk.ScrolledWindow(child=self.transcript, min_content_height=146,
                                                vexpand=True)
        paper = Gtk.Overlay(child=self.caption_scroll, vexpand=True, css_classes=["paper"])
        paper.set_overflow(Gtk.Overflow.HIDDEN)
        self.waiting = box(True, 10)
        self.waiting.set_valign(Gtk.Align.CENTER)
        self.waiting.set_can_target(False)
        self.waiting.add_css_class("waiting")
        mark = Gtk.DrawingArea(content_width=44, content_height=32, halign=Gtk.Align.CENTER)
        mark.set_draw_func(draw_mark)
        self.waiting.append(mark)
        self.hint = Gtk.Label(label="Play speech to see captions here.", wrap=True,
                              justify=Gtk.Justification.CENTER)
        self.waiting.append(self.hint)
        paper.add_overlay(self.waiting)
        latest = Gtk.Button(label="↓ Latest", halign=Gtk.Align.END, valign=Gtk.Align.START,
                            margin_top=6, margin_end=16, css_classes=["suggested-action"])
        latest.set_tooltip_text("Jump to live captions and resume automatic scrolling")
        paper.add_overlay(latest)
        self.follow_text = FollowText(self.caption_scroll.get_vadjustment(), latest)
        self.transcript.get_buffer().connect("changed", self.caption_visibility)
        captions_page.append(paper)
        self.format = Gtk.DropDown.new_from_strings(["FLAC", "WAV"])
        row(capture, "Audio format", self.format)
        self.folder = Adw.EntryRow(title="Output folder", text=DEFAULT_OUTPUT_DIR)
        browse = Gtk.Button(icon_name="folder-open-symbolic", tooltip_text="Choose folder",
                            valign=Gtk.Align.CENTER, css_classes=["flat"])
        browse.connect("clicked", self.browse)
        self.folder.add_suffix(browse)
        capture.add(self.folder)
        self.split = Adw.ExpanderRow(title="Split on silence", subtitle="Save each segment automatically",
                                     show_enable_switch=True, enable_expansion=True)
        capture.add(self.split)
        for key, title, control in [
            ("threshold", "Silence threshold (dB)", spin(-80, -10, 1, SILENCE_DB_THRESHOLD_DEFAULT)),
            ("gap", "Silence duration (s)", spin(.2, 10, .1, SILENCE_GAP_SECONDS_DEFAULT)),
            ("minimum", "Minimum segment (s)", spin(1, 60, 1, MIN_SEGMENT_SECONDS_DEFAULT)),
        ]:
            setattr(self, key, control)
            item = Adw.ActionRow(title=title)
            control.set_valign(Gtk.Align.CENTER)
            item.add_suffix(control)
            self.split.add_row(item)

        decoder = Adw.PreferencesGroup()
        captions_page.append(decoder)
        tx = Adw.PreferencesGroup()
        files_page.append(tx)
        labels = [LABELS.get(Path(m).name, Path(m).name) for m in self.models] or ["No models found"]
        self.live_model = Gtk.DropDown.new_from_strings(labels)
        self.file_model = Gtk.DropDown.new_from_strings(labels)
        self.live_model.set_selected(preferred_index(self.models, live=True))
        self.file_model.set_selected(preferred_index(self.models, live=False))
        row(decoder, "Caption model", self.live_model)
        row(tx, "Transcription model", self.file_model)
        self.auto = Adw.SwitchRow(title="Save transcript beside audio", active=True)
        tx.add(self.auto)
        self.live.connect("notify::active", self.restart_captions)
        self.live_model.connect("notify::selected", self.restart_captions)
        self.spoken.connect("notify::selected", self.restart_captions)
        actions = box()
        actions.add_css_class("file-actions")
        actions.set_homogeneous(True)
        actions.append(button("Transcribe last recording", self.transcribe_last))
        actions.append(button("Open audio or video…", self.open_file))
        files_page.append(actions)
        self.message = Gtk.Label(wrap=True, xalign=0, selectable=True, margin_top=8)
        self.message.add_css_class("feedback")
        files_page.append(self.message)
        if not self.models:
            self.message.set_text("No Whisper models found. See Help for setup.")
        elif not shutil.which(WHISPER_CLI):
            self.message.set_text("Install whisper-cli for file transcription.")
        files_available = bool(self.models and shutil.which(WHISPER_CLI))
        self.auto.set_sensitive(files_available)
        self.video_tools.transcribe_button.set_visible(files_available)
        actions.set_sensitive(files_available)
        if not self.models:
            self.live.set_subtitle("No Whisper model found. See Help for setup.")
        self.ai = Studio(self, ai_page, detect_monitor_source)
        self.ai.language.bind_property("selected", self.target, "selected",
            GObject.BindingFlags.BIDIRECTIONAL | GObject.BindingFlags.SYNC_CREATE)
        self.caption_mode.connect("notify::selected", self.change_caption_mode)
        self.ai.live.connect("toggled", self.sync_translation)
        self.live.connect("notify::active", self.live_changed)
        self.caption_mode.set_sensitive(self.live.get_active())
        self.caption_visibility(self.transcript.get_buffer())
        self.update_controls()
        self.tick_id = GLib.timeout_add(250, self.tick)
        # A minimized window no longer receives GTK frame-clock callbacks.
        self.panel_meter = None
        if "KDE" in os.environ.get("XDG_CURRENT_DESKTOP", "").split(":"):
            bus = app.get_dbus_connection()
            if bus:
                try:
                    self.panel_meter = PanelMeter(bus)
                except GLib.Error as exc:
                    logger.warning("Panel meter unavailable: %s", exc)
        self.task_phase = 0.0
        self.task_icon_active = False
        self.task_timer = GLib.timeout_add(125, self.update_task_icon)
        self.monitor()
        self.update_pause()

    def select_capture(self, tab, other):
        # Both sets of controls can be collapsed for caption-only use.
        if tab.get_active():
            other.set_active(False)

    def record_video(self, mode):
        try:
            Gio.Subprocess.new(["spectacle", "--record", mode], Gio.SubprocessFlags.NONE)
        except GLib.Error as exc:
            self.alert("Cannot start KDE Spectacle", exc.message)

    def select_page(self, tab, title):
        if tab.get_active():
            self.pages.set_visible_child_name(title)
            self.update_pause()

    def update_pause(self):
        live = self.pages.get_visible_child_name() == "Captions"
        self.pause_button.set_visible(self.pages.get_visible_child_name() != "AI")
        self.clear_button.set_visible(live)
        self.save_captions.set_visible(live)
        paused = self.live_paused if live else self.file_control.paused
        available = self.captions is not None if live else self.busy
        self.pause_button.set_sensitive(paused or available)
        self.pause_button.set_label("Resume" if paused else "Pause")
        self.pause_button.set_tooltip_text(
            "Pause live captions and skip incoming speech" if live and not paused else
            "Resume from live audio" if live else
            "Resume file transcription" if paused else "Pause file transcription and queue")
        if paused:
            self.pause_button.add_css_class("paused")
        else:
            self.pause_button.remove_css_class("paused")

    def toggle_pause(self):
        if self.pages.get_visible_child_name() == "Captions":
            self.live_paused = not self.live_paused
            self.restart_captions()
        else:
            self.file_control.set_paused(not self.file_control.paused)
            if self.file_control.paused:
                self.message.set_text(f"Paused · {self.current_file}")
            elif self.busy:
                self.message.set_text(f"Transcribing {self.current_file}…")
            else:
                self.pump()
            self.update_pause()

    def live_changed(self, *_):
        self.caption_mode.set_sensitive(self.live.get_active())
        if not self.live.get_active():
            self.ai.live.set_active(False)

    def sync_translation(self, *_):
        if not self.ai.live.get_active():
            self.caption_mode.set_selected(0)
        elif self.caption_mode.get_selected() == 0:
            self.caption_mode.set_selected(2)

    def change_caption_mode(self, *_):
        mode = MODES[self.caption_mode.get_selected()]
        self.ai.live.set_active(mode != "Original")
        if mode != "Original" and not self.ai.live.get_active():
            self.caption_mode.set_selected(0)
            return
        self.caption_view.show(mode)
        self.caption_visibility(self.transcript.get_buffer())

    def translated_caption(self, index, text, musical):
        if musical:
            text = lyric_line(text)
        self.partial_start += self.caption_view.insert(index, text)
        self.caption_visibility(self.transcript.get_buffer())

    def clear_captions(self):
        self.ai.clear_live()
        self.follow_text.resume()
        if self.captions:
            self.captions.clear()
        self.partial_start = 0
        self.caption_timing.reset()
        self.transcript.get_buffer().set_text("")

    def export_captions(self, extension):
        self.save_captions.popdown()
        buf = self.transcript.get_buffer()
        text = buf.get_text(*buf.get_bounds(), False)
        if not text:
            return
        # Freeze the text and timestamps together before opening the native dialog.
        content = self.caption_timing.lyrics(text, self.caption_view.mode) if extension == ".lrc" else text
        name = f"Captions-{datetime.now():%Y-%m-%d_%H-%M-%S}{extension}"
        chooser = Gtk.FileDialog(title="Save current captions", initial_name=name)
        if self.directory().is_dir():
            chooser.set_initial_folder(Gio.File.new_for_path(str(self.directory())))

        def selected(dialog, result):
            path = self.selection(dialog.save_finish, result)
            if path:
                try:
                    save_snapshot(path, extension, content)
                except (OSError, ValueError) as exc:
                    self.alert("Could not save captions", str(exc))

        chooser.save(self, None, selected)

    def caption_visibility(self, buf):
        self.clear_button.set_sensitive(buf.get_char_count() > 0 or self.live.get_active())
        visible = (bool(self.caption_timing.translated) if self.caption_view.mode == "Translation"
                   else buf.get_char_count() > 0)
        self.save_captions.set_sensitive(visible)
        self.waiting.set_visible(not visible)
        self.hint.set_text("Live captions paused." if self.live_paused else
                           "Waiting for a completed phrase to translate…" if self.caption_view.mode == "Translation" else
                           "Play speech to see captions here." if self.live.get_active()
                           else "Live captions are off.")

    def dialog(self, title, width):
        dialog = Adw.Dialog(title=title, content_width=width, content_height=695)
        view = Adw.ToolbarView()
        view.add_top_bar(Adw.HeaderBar())
        body = box(True, 14, 20)
        view.set_content(Gtk.ScrolledWindow(child=body, hscrollbar_policy=Gtk.PolicyType.NEVER))
        dialog.set_child(view)
        return dialog, body

    def settings(self, *_):
        if self.get_visible_dialog():
            return
        dialog = Adw.Dialog(title="Settings", content_width=750, content_height=695)
        view = Adw.ToolbarView()
        stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE)
        switcher = Gtk.StackSwitcher(stack=stack)
        header = Adw.HeaderBar()
        header.set_title_widget(switcher)
        view.add_top_bar(header)
        page = Adw.PreferencesPage()
        stack.add_titled(page, "general", "General")
        view.set_content(stack)
        dialog.set_child(view)
        body = Adw.PreferencesGroup()
        page.add(body)
        label = Gtk.Label(xalign=0, css_classes=["heading"])
        slider = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 30, 100, 1)
        slider.set_value(round(self.view.get_opacity() * 100))
        slider.set_tooltip_text("Window opacity")
        def changed(scale):
            value = round(scale.get_value())
            label.set_text(f"Window opacity    {value}%")
            self.view.set_opacity(value / 100)
        def save(*_):
            try:
                OPACITY_FILE.parent.mkdir(parents=True, exist_ok=True)
                OPACITY_FILE.write_text(str(round(slider.get_value())))
            except OSError as exc:
                self.alert("Could not save settings", str(exc))
        changed(slider)
        slider.connect("value-changed", changed)
        dialog.connect("closed", save)
        body.add(label)
        body.add(slider)
        footer = box(True, 8, 14)
        view.add_bottom_bar(footer)
        build = BuildSettings(self, dialog, page, footer, OPACITY_FILE.with_name("build.json"))
        stack.add_titled(Updates(self, dialog, build, switcher), "updates", "Updates")
        stack.connect("notify::visible-child-name",
                      lambda *_: footer.set_visible(stack.get_visible_child_name()=="general"))
        dialog.connect("notify::can-close", lambda *_: switcher.set_sensitive(dialog.get_can_close()))
        dialog.present(self)

    def help(self, *_):
        dialog, body = self.dialog(f"Help · {TITLE} {__version__}", 610)
        body.append(Gtk.Label(label="How Grabber processes audio", xalign=0, css_classes=["title-2"]))
        body.append(diagram())
        body.append(Gtk.Label(label="The original recording stays intact. Vocal isolation is optional. "
                             "Live captions can go straight to Whisper without recording.",
                             wrap=True, xalign=0, selectable=True))
        for title, text in [
            ("Follow live captions", "The text scrolls down as new lines arrive. Scroll up to read older lines. Press ↓ Latest or scroll to the bottom to follow along again."),
            ("Spoken language", "Live captions use Auto · lock to keep the same language after two matching detections. Choose Auto · mixed for changing languages, or select the spoken language directly for accented speech. Switching restarts the live decoder and keeps existing text."),
            ("Listen with Snippy", "Open AI beside Captions and Files. Press Listen 20 s for system output, or open a file and select First 20 s of file. Whisper and Gemma independently transcribe the same recording. Ask audio runs Gemma on the clip and your question locally, using the Chat environment. Replay checks the sound. Steady tones are flagged separately because a beep or music can mask words. Neither transcript can recover words that were removed. Clear clip releases the audio and keeps displayed text. Temporary files are used during processing. No sound is sent to ChatGPT. The separate Ask button uses only the text on the left. New chat clears the conversation. Highlights works without a language model."),
            ("Music and lyrics", "Turn on ♪ Lyrics by Live captions to add musical notes to new lines and their TXT and LRC exports. This is formatting for songs. For speech leave it off. Choose a file or the last recording. Timed lyrics uses Whisper segment timestamps. Vocal lyrics uses isolated vocals. Recover gaps inserts vocal lines only where Whisper left a whole time range empty. Review before saving. Compare shows the two passes with − for original and + for isolated lines. Save result with a .lrc suffix for a timed track. Speaker labels are estimates, not identities."),
            ("Library and playlists", "Save text under a title and search by words. To open or delete a match, enter its number. Choose audio files one by one and use Add track with the same playlist name. Export M3U8 saves links to the original files."),
            ("Models", "Expand Modules and downloads. Install essentials sets up Chat, Vocals and Instruments, plus Speakers if the complete Pyannote model is available. Setup checks the Grabber models folder first, then ~/mnt/ai and its Ai-DATA mount. Remove leaves these model files intact. Install Chat for offline Mistral or Qwen, Vocals for Demucs, Instruments for sound classification, or Speakers after accepting the model terms. These require uv, disk space and an internet connection during setup. Remove deletes only the selected module or Ollama model."),
            ("Translation","In Captions → Show, choose Original, Translation or Both. Pick the target language beside it. Completed phrases translate locally using the Chat module or the local server selected in AI. Both shows teal translations beneath the original. Translation hides untranslated speech. Save exports the visible languages with shared LRC timestamps. Choose Original to stop translating and use other AI tools."),
            ("Privacy", "Online chat is opt-in per request. Review the source first. A provider receives that text, your prompt and any listed chat history. AcoustID receives a fingerprint and duration. API keys stay in memory. Saved library entries remain in a local database until deleted."),
            ("Updates", "In Settings → Updates, check for updates and select the component to change. Stable, Nightly and Master apply to yt-dlp only. FFmpeg, FFplay and FFprobe update together. Choose CachyOS to copy the installed OS package or Development to compile an upstream snapshot. Channel changes check availability without installing anything. Model fingerprints identify file changes. Use the curved arrow to restore the previous local copy, or General to restore a Whisper runtime."),
            ("Select tracks", "Paste a link in Video Grabber and press Inspect. Open Video and Audio to select individual format IDs. Select a primary audio track to reveal Additional audio tracks when available. Tick any others to keep them in the same file. Enable Metadata & chapters for language labels when available. Choose MP4, MKV or WebM, then Merge & save. FFmpeg combines compatible streams without re-encoding. MKV accepts the widest range of codecs. A video that already includes sound uses its own audio."),
            ("Audio and files", "Select an audio format to extract the chosen sound track. Audio only keeps its original codec when possible. Bitrate applies when encoding. Save to… remembers your folder. Use Play or Transcribe on the selected file."),
            ("Playlists and clips", "Playlist uses automatic track selection for each item. Enter a range such as 1-4,7 or leave blank for all. Clips use seconds or HH:MM:SS and may start at a nearby keyframe. Subtitle codes such as en,bg,ru request separate SRT files when available."),
            ("All yt-dlp options", "Search the installed version’s help, choose an option and insert it into the editable arguments. Clear starts from scratch. Quote each URL or path containing spaces. Run here displays output in Grabber. Terminal is independent and supports prompts. Only run options you trust, especially --exec and configuration files."),
            ("Video Grabber", "Select Video Grabber in the top header, then Screen, Window or Region to start a recording with KDE Spectacle. Use Spectacle to stop and save. Select the active tab again to hide capture controls. Captions, Files and AI stay available."),
            ("Record system audio", "The Audio Grabber header tab shows or hides recording controls. Play audio through your default output, then press Record. Stop opens the save dialog. Save & Continue starts another segment after the dialog closes."),
            ("Split on silence", "Expand the row to adjust the threshold, gap and minimum length. Use the switch to turn automatic saving on or off."),
            ("Transcription", "Live captions use Large V3 Turbo by default. Saved recordings and imported files use Large V3. Both detect the language automatically. Choose models in Captions and Files. Add models to whisper.cpp/models and restart to refresh the list."),
            ("Save captions", "On Captions, choose Save for plain text or timed LRC lyrics. Clear just before starting a song to reset the clock. LRC times mark approximate phrase starts, including pauses. The current unfinished line is included."),
            ("Pause transcription", "Pause affects the selected tab. Captions keep the visible text and skip paused audio. Files resume from the same point. Closing the window resumes paused file jobs in the background. Recording continues independently."),
            ("FrostLion Task Manager", "On KDE, right-click an empty area of the task manager and choose Show Alternatives. Select FrostLion Task Manager, then remove the separate Grabber Live widget. Drag icons to rearrange them. To revert, select Icons-Only Task Manager in Show Alternatives."),
            ("Grabber Live", "In KDE panel edit mode, choose Add Widgets and drag Grabber Live beside your apps. The widget receives only the audio level over the session bus."),
            ("Settings and logs", str(HOME)),
            ("Window class / Wayland app ID", APP_ID),
            ("Shortcuts", "Ctrl+,   Settings        F1   Help"),
        ]:
            section = box(True, 4)
            section.append(Gtk.Label(label=title, xalign=0, css_classes=["heading"]))
            section.append(Gtk.Label(label=text, xalign=0, wrap=True, selectable=True))
            body.append(section)
        dialog.present(self)

    def alert(self, title, message):
        logger.warning("%s", title)
        dialog = Adw.AlertDialog(heading=title, body=message)
        dialog.add_response("ok", "OK")
        dialog.present(self)

    def directory(self):
        return Path(self.folder.get_text().strip() or DEFAULT_OUTPUT_DIR).expanduser()

    def browse(self, *_):
        chooser = Gtk.FileDialog(title="Choose output folder")
        if self.directory().is_dir():
            chooser.set_initial_folder(Gio.File.new_for_path(str(self.directory())))
        def selected(dialog, result):
            path = self.selection(dialog.select_folder_finish, result)
            if path:
                self.folder.set_text(str(path))
        chooser.select_folder(self, None, selected)

    def selection(self, finish, result):
        try:
            path = finish(result).get_path()
            if path:
                return Path(path)
            self.alert("Choose a local file", "Remote URLs are unsupported.")
        except GLib.Error as exc:
            if not exc.matches(Gtk.dialog_error_quark(), Gtk.DialogError.DISMISSED):
                self.alert("File dialog failed", exc.message)
        return None

    def open_file(self):
        def selected(dialog, result):
            path = self.selection(dialog.open_finish, result)
            if path:
                self.enqueue(path)
        Gtk.FileDialog(title="Choose audio or video").open(self, None, selected)

    def transcribe_last(self):
        if self.last_saved:
            self.enqueue(self.last_saved)
        else:
            self.message.set_text("No recording saved yet.")

    def restart_captions(self, *_):
        if self.captions:
            self.captions.close()
            self.captions = None
        buf = self.transcript.get_buffer()
        if buf.get_char_count() > self.partial_start:
            self.caption_timing.commit()
            buf.insert_with_tags(buf.get_end_iter(), "\n", self.caption_view.original)
            self.partial_start = buf.get_char_count()
        if not self.live.get_active():
            self.live_paused = False
        self.caption_visibility(buf)
        self.update_pause()
        if self.live_paused:
            self.live.set_subtitle("Paused · Resume to hear new speech")
            return
        if not self.live.get_active():
            self.live.set_subtitle("Off")
            return
        if not self.monitor_proc:
            self.live.set_subtitle("System audio unavailable")
            return
        model = self.models[self.live_model.get_selected()]
        self.live.set_subtitle("Loading Whisper…")

        if buf.get_char_count() == 0:
            self.caption_timing.reset()

        def publish(kind, text, generation=None, started=None):
            GLib.idle_add(self.caption_update, session, kind, text, generation, started)

        language = SPOKEN.get(self.spoken.get_selected_item().get_string(), "stable")
        if str(model).endswith(".en.bin") and language not in ("stable", "en", "auto"):
            self.live.set_subtitle("Select a multilingual caption model for this language.")
            return
        session = Captions(model, publish, language)
        self.captions = session
        session.start()
        self.update_pause()

    def caption_update(self, session, kind, text, generation=None, started=None):
        if session is not self.captions or self.closing:
            return
        if generation is not None and generation != session.generation:
            return
        if kind in ("status", "error"):
            self.live.set_subtitle(GLib.markup_escape_text(text))
            if kind == "error":
                logger.warning("Live captions stopped with an error")
                self.captions = None
                self.update_pause()
            return
        buf = self.transcript.get_buffer()
        text = " ".join(text.splitlines())
        raw_text = text
        if self.lyric_mode.get_active() is True:
            text = lyric_line(text)
        self.caption_timing.update(text, started if started is not None else time.monotonic(),
                                   kind == "final")
        buf.delete(buf.get_iter_at_offset(self.partial_start), buf.get_end_iter())
        if text:
            line = text + ("\n" if kind == "final" else "")
            buf.insert_with_tags(buf.get_end_iter(), line, self.caption_view.original)
        if kind == "final":
            self.partial_start = buf.get_char_count()
            if text:
                self.ai.caption(raw_text, len(self.caption_timing.starts) - 1, text != raw_text)

    def enqueue(self, path):
        if not self.models or not shutil.which(WHISPER_CLI):
            return
        self.jobs.append((path, self.models[self.file_model.get_selected()]))
        self.pump()

    def pump(self):
        if self.busy or self.file_control.paused or not self.jobs:
            return
        path, model = self.jobs.popleft()
        self.busy = True
        self.current_file = path.name
        self.update_pause()
        self.message.set_text(f"Transcribing {path.name}…")
        app = self.get_application()
        app.hold()

        def done(text):
            self.busy = False
            if not self.jobs:
                self.file_control.set_paused(False)
            self.update_pause()
            self.message.set_text(text)
            self.pump()
            app.release()

        def worker():
            try:
                text = transcribe(path, model, self.file_control)
            except Exception as exc:
                text = f"Transcription failed — {exc}"
            GLib.idle_add(done, text)
        Thread(target=worker, daemon=True).start()

    def update_task_icon(self):
        energy = math.sqrt(max(list(self.history)[-4:])) if self.monitor_proc else 0
        if self.panel_meter is not None:
            self.panel_meter.update(energy)
            return True
        surface = self.get_surface()
        if surface is None:
            return True
        try:
            if not self.get_settings().get_property("gtk-enable-animations"):
                if self.task_icon_active:
                    surface.set_icon_list([])
                    self.task_icon_active = False
                return True
            # Peak of the most recent four 32 ms blocks at eight frames/sec.
            self.task_phase += .125 * (.72 + energy)
            size = 96
            frame = cairo.ImageSurface(cairo.FORMAT_ARGB32, size, size)
            draw_emblem(cairo.Context(frame), size, size, self.task_phase, energy)
            fmt = (Gdk.MemoryFormat.B8G8R8A8_PREMULTIPLIED if sys.byteorder == "little"
                   else Gdk.MemoryFormat.A8R8G8B8_PREMULTIPLIED)
            pixels = GLib.Bytes.new(bytes(frame.get_data()))
            texture = Gdk.MemoryTexture.new(size, size, fmt, pixels, frame.get_stride())
            surface.set_icon_list([texture])
            self.task_icon_active = True
        except (AttributeError, TypeError, GLib.Error, cairo.Error) as exc:
            logger.warning("Window icon updates unavailable: %s", exc)
            self.task_timer = None
            return False
        return True

    def animate_header(self, area, clock):
        # The GTK frame clock suspends when the widget is unmapped.
        now = clock.get_frame_time()
        if now - self.last_frame < 33000:
            return True
        elapsed = min(.1, (now - self.last_frame) / 1_000_000)
        self.last_frame = now
        if not area.get_settings().get_property("gtk-enable-animations"):
            return True
        target = math.sqrt(self.history[-1]) if self.monitor_proc else 0
        rate = 16 if target > self.ribbon_energy else 4
        self.ribbon_energy += (target - self.ribbon_energy) * (1 - math.exp(-rate * elapsed))
        self.ribbon_time += elapsed * (.72 + self.ribbon_energy)
        self.emblem.queue_draw()
        area.queue_draw()
        return True

    def draw_icon(self, area, cr, width, height):
        draw_emblem(cr, width, height, self.ribbon_time, self.ribbon_energy)

    def draw_header(self, area, cr, width, height):
        draw_ribbon(cr, width, height, self.ribbon_time, self.ribbon_energy)

    def draw_wave(self, area, cr, width, height):
        draw_monitor(cr, width, height, self.history)

    def monitor(self):
        try:
            source = detect_monitor_source()
            proc = subprocess.Popen([tool("ffmpeg"), "-nostdin", "-f", "pulse", "-ac", "1",
                                     "-i", source, "-f", "s16le", "-ar", str(SAMPLE_RATE),
                                     "-ac", "1", "pipe:1"], stdout=subprocess.PIPE,
                                    stderr=subprocess.DEVNULL)
        except (RuntimeError, OSError) as exc:
            logger.warning("Meter unavailable: %s", exc)
            self.volume.set_text("Meter unavailable")
            self.volume.set_tooltip_text(str(exc))
            self.restart_captions()
            return
        self.monitor_proc = proc
        self.restart_captions()

        def read():
            with proc.stdout as stream:
                while chunk := stream.read(METER_CHUNK_BYTES):
                    n = len(chunk) // 2
                    if not n:
                        break
                    samples = struct.unpack(f"<{n}h", chunk[:2*n])
                    raw = math.sqrt(sum(s*s for s in samples) / n) / 32768
                    db = max(DB_FLOOR, 20 * math.log10(raw)) if raw else DB_FLOOR
                    session = self.captions
                    if session and proc is self.monitor_proc:
                        session.feed(chunk, db)
                    GLib.idle_add(self.level, proc, min(1., raw * 4), db, time.monotonic())
            proc.wait()
            GLib.idle_add(self.meter_stopped, proc)
        Thread(target=read, daemon=True).start()

    def meter_stopped(self, proc):
        if proc is self.monitor_proc:
            self.monitor_proc = None
            self.restart_captions()
            logger.warning("Audio meter stopped with exit code %s", proc.returncode)
            self.volume.set_text("Meter unavailable")
            self.bar.set_fraction(0)

    def level(self, proc, value, db, stamp):
        if proc is not self.monitor_proc:
            return
        self.history.append(value)
        self.wave.queue_draw()
        self.volume.set_text(f"{value:.0%}    {db:.1f} dB")
        self.bar.set_fraction(value)
        if not self.rec_proc or stamp < self.started:
            return
        if db >= self.threshold.get_value():
            self.heard = True
            self.quiet = 0
        elif self.heard:
            self.quiet += CHUNK_DURATION
        if (self.split.get_enable_expansion() and self.quiet >= self.gap.get_value()
                and stamp - self.started >= self.minimum.get_value()):
            self.finish("auto")

    def update_controls(self):
        active = self.rec_proc is not None
        # Stop must remain reachable throughout recording and segment changes.
        self.audio_tab.set_sensitive(not active and not self.saving)
        self.video_tab.set_sensitive(not active and not self.saving)
        self.start.set_sensitive(not active and not self.saving)
        self.format.set_sensitive(not active and not self.saving)
        self.next.set_sensitive(active)
        self.stop.set_sensitive(active)
        if active:
            self.monitor_card.add_css_class("recording")
        else:
            self.monitor_card.remove_css_class("recording")
        self.status.set_text(f"●  Recording · Segment {self.segment}" if active else
                             "Saving…" if self.saving else "●  Ready")
        self.clock.set_text("00:00")

    def begin(self, continuation=False):
        if self.rec_proc or self.saving or self.closing:
            return
        try:
            source = detect_monitor_source()
            if not self.monitor_proc:
                self.monitor()
            fmt = self.format.get_selected_item().get_string().lower()
            fd, name = tempfile.mkstemp(suffix="." + fmt, prefix="grabber_capture_")
            os.close(fd)
            self.tmpfile = Path(name)
            self.rec_proc = subprocess.Popen([tool("ffmpeg"), "-nostdin", "-y", "-f", "pulse",
                                              "-ac", "2", "-i", source, "-f", fmt, name],
                                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except (OSError, RuntimeError) as exc:
            if self.tmpfile:
                self.tmpfile.unlink(missing_ok=True)
                self.tmpfile = None
            self.alert("Could not start recording", str(exc))
            return
        self.started = time.monotonic()
        self.segment = self.segment + 1 if continuation else 1
        self.heard = False
        self.quiet = 0
        self.update_controls()

    def tick(self):
        if self.rec_proc:
            if self.rec_proc.poll() is not None:
                self.finish("error")
                return True
            now = time.monotonic()
            m, s = divmod(int(now - self.started), 60)
            self.clock.set_text(f"{m:02d}:{s:02d}")
        return True

    def finish(self, mode):
        if not self.rec_proc:
            return
        proc, path = self.rec_proc, self.tmpfile
        self.rec_proc = self.tmpfile = None
        self.saving = True
        self.update_controls()

        def finalize():
            if proc.poll() is None:
                proc.send_signal(signal.SIGINT)
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
            GLib.idle_add(self.save, path, mode, proc.returncode)
        Thread(target=finalize, daemon=True).start()

    def save(self, path, mode, code):
        def complete(dest=None, error=None):
            self.saving = False
            self.update_controls()
            if dest:
                self.last_saved = dest
                if self.auto.get_active():
                    self.enqueue(dest)
            if error:
                self.alert("Recording could not be saved", str(error))
            elif mode in ("next", "auto"):
                self.begin(True)
            elif mode == "quit" and dest:
                self.close()

        def move(dest):
            try:
                shutil.move(str(path), str(dest))
            except OSError as exc:
                complete(error=f"{exc}\nTemporary recording kept at {path}")
            else:
                complete(dest)

        def selected(dialog, result):
            dest = self.selection(dialog.save_finish, result)
            if dest:
                move(dest)
            else:
                complete(error=f"Save canceled. Temporary recording kept at {path}")

        try:
            if not path.stat().st_size:
                path.unlink()
                complete(error="No audio received. Check the default audio output and FFmpeg.")
                return
            if mode == "error" or code not in (0, 255):
                complete(error=f"FFmpeg stopped unexpectedly. Partial recording kept at {path}")
                return
            folder = self.directory()
            folder.mkdir(parents=True, exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            if mode == "auto":
                dest = folder / f"track_{stamp}{path.suffix}"
                if dest.exists():
                    dest = folder / f"track_{stamp}_{time.time_ns()}{path.suffix}"
                move(dest)
            else:
                chooser = Gtk.FileDialog(title="Save captured audio",
                                         initial_name=f"capture_{stamp}{path.suffix}",
                                         initial_folder=Gio.File.new_for_path(str(folder)))
                chooser.save(self, None, selected)
        except OSError as exc:
            complete(error=f"{exc}\nTemporary recording kept at {path}")

    def on_close(self, *_):
        if self.saving or self.build_running:
            return True
        if self.rec_proc:
            dialog = Adw.AlertDialog(heading="Stop recording and save?")
            dialog.add_response("cancel", "Keep recording")
            dialog.add_response("save", "Stop and save")
            dialog.set_close_response("cancel")
            dialog.connect("response", lambda _, choice: self.finish("quit") if choice == "save" else None)
            dialog.present(self)
            return True
        # Existing file jobs finish in the background when the window closes.
        if self.file_control.paused:
            self.file_control.set_paused(False)
            self.pump()
        self.closing = True
        self.ai.cancel()
        self.video_tools.cancel()
        if self.captions:
            self.captions.close()
            self.captions = None
        # GTK keeps the normal window size even while maximized.
        width, height = self.get_default_size()
        try:
            WINDOW_FILE.parent.mkdir(parents=True, exist_ok=True)
            WINDOW_FILE.write_text(f"{width} {height} {int(self.is_maximized())}\n")
        except OSError as exc:
            print(f"Could not save window size: {exc}", file=sys.stderr)
        GLib.source_remove(self.tick_id)
        if self.task_timer:
            GLib.source_remove(self.task_timer)
        if self.panel_meter is not None:
            self.panel_meter.close()
        if self.monitor_proc:
            self.monitor_proc.terminate()
            self.monitor_proc = None
        return False


def main():
    try:
        initialize()
        logger.info("Starting Grabber %s", __version__)
        install_launcher()
        if "KDE" in os.environ.get("XDG_CURRENT_DESKTOP", "").split(":"):
            install_panel()
            install_manager(CONFIG, HOME)
    except (OSError, ValueError) as exc:
        print(f"Could not initialize {HOME}: {exc}", file=sys.stderr)
    GLib.set_prgname(APP_ID)
    GLib.set_application_name(TITLE)
    app = Adw.Application(application_id=APP_ID)
    app.connect("activate", lambda app: (app.get_active_window() or Grabber(app)).present())
    return app.run(sys.argv)


if __name__ == "__main__":
    sys.exit(main())
