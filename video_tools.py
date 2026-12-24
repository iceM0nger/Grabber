"""Video Grabber quick controls, file inspection and advanced yt-dlp tools."""
from pathlib import Path
import re
import shlex
from threading import Thread

from gi.repository import Adw, Gio, GLib, Gtk, Pango

from downloader import (FORMATS, HEIGHTS, RATES, VIDEO, MediaJob, Options, address,
                        arguments, catalogue, probe, transfer)
from media_tools import details, play, tool
from storage import HOME
from video_options import OptionsDialog


def row(*children):
    line = Gtk.Box(spacing=7)
    for child in children:
        line.append(child)
    return line


def button(label, callback):
    widget = Gtk.Button(label=label)
    widget.connect("clicked",lambda *_:callback())
    return widget


def column():
    return Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=8)


class TrackPicker(Gtk.Expander):
    def __init__(self,title,changed):
        super().__init__()
        self.title = title
        self.changed = changed
        self.selected = None
        self.caption = Gtk.Label(xalign=0,hexpand=True,ellipsize=Pango.EllipsizeMode.END,width_chars=20)
        self.set_label_widget(self.caption)
        self.set_tracks([])

    def set_tracks(self,tracks):
        self.selected = None
        self.caption.set_text(self.title+" · Automatic")
        self.set_expanded(False)
        self.buttons = {}
        choices = column()
        first = Gtk.CheckButton(label="Automatic",active=True)
        choices.append(first)
        first.connect("toggled",self.choose,None)
        for track in tracks:
            option = Gtk.CheckButton(group=first)
            text = Gtk.Label(label=track.label,xalign=0,wrap=True,wrap_mode=Pango.WrapMode.WORD_CHAR)
            option.set_child(text)
            option.connect("toggled",self.choose,track)
            self.buttons[track] = option
            choices.append(option)
        self.set_child(Gtk.ScrolledWindow(child=choices,hscrollbar_policy=Gtk.PolicyType.NEVER,
                       propagate_natural_height=True,max_content_height=180))
        self.set_visible(bool(tracks))

    def choose(self,widget,track):
        if widget.get_active():
            self.selected = track
            self.caption.set_text(self.title+" · "+(track.label if track else "Automatic"))
            self.set_expanded(False)
            self.changed()


class VideoTools(Gtk.Box):
    def __init__(self,window):
        super().__init__(orientation=Gtk.Orientation.VERTICAL,spacing=9)
        self.add_css_class("video-download")
        self.window = window
        self.job = self.path = None
        self.preference = HOME/"video-folder"
        self.folder = Path.home()/"Videos"/"SnippyGrabs"
        try:
            previous = Path(self.preference.read_text())
            if previous.is_absolute() and previous.is_dir():
                self.folder = previous
        except (OSError,ValueError):
            pass
        self.inputs = column()
        self.append(self.inputs)
        self.url = Gtk.Entry(placeholder_text="Video or playlist URL",hexpand=True,width_chars=12)
        self.url.connect("activate",lambda *_:self.analyze())
        self.analyze_button = button("Inspect",self.analyze)
        self.advanced = button("All options",self.all_options)
        self.inputs.append(row(self.url,self.analyze_button,self.advanced))
        self.info = Gtk.Label(xalign=0,wrap=True,selectable=True,visible=False,
                              wrap_mode=Pango.WrapMode.WORD_CHAR,css_classes=["feedback"])
        self.inputs.append(self.info)
        self.output = Gtk.DropDown.new_from_strings(list(FORMATS))
        self.output.set_tooltip_text("Original keeps the best available format. MP4 and MKV remux without re-encoding.")
        self.quality = Gtk.DropDown.new_from_strings(["Best available",*[f"Up to {h}p" for h in HEIGHTS[1:]]])
        self.rate = Gtk.DropDown.new_from_strings(list(RATES))
        self.inputs.append(row(Gtk.Label(label="Format"),self.output,Gtk.Label(label="Quality"),
                               self.quality,self.rate))
        self.video = TrackPicker("Video",self.refresh)
        self.audio = TrackPicker("Audio",self.refresh)
        self.track_list = []
        self.video_mode = True
        self.plan = Gtk.Label(xalign=0,wrap=True,css_classes=["feedback"])
        self.inputs.append(self.video)
        self.inputs.append(self.audio)
        self.more = Gtk.Expander(label="Additional audio tracks",visible=False)
        self.extra_buttons = {}
        self.inputs.append(self.more)
        self.inputs.append(self.plan)
        self.playlist = Gtk.CheckButton(label="Playlist")
        self.items = Gtk.Entry(placeholder_text="1-5,8 or blank for all",hexpand=True,width_chars=10)
        self.inputs.append(row(self.playlist,self.items))
        extras = column()
        self.start_time = Gtk.Entry(placeholder_text="Start · 0:30",hexpand=True,width_chars=8)
        self.end_time = Gtk.Entry(placeholder_text="End · 1:15",hexpand=True,width_chars=8)
        extras.append(row(Gtk.Label(label="Clip"),self.start_time,self.end_time))
        self.languages = Gtk.Entry(placeholder_text="en,bg,ru",hexpand=True,width_chars=8)
        self.auto = Gtk.CheckButton(label="Include auto")
        extras.append(row(Gtk.Label(label="SRT subtitles"),self.languages,self.auto))
        self.cover = Gtk.CheckButton(label="Save thumbnail")
        self.tags = Gtk.CheckButton(label="Metadata & chapters")
        extras.append(row(self.cover,self.tags))
        expander = Gtk.Expander(label="Clips, subtitles & extras")
        expander.set_child(extras)
        self.inputs.append(expander)
        self.folder_label = Gtk.Label(label=str(self.folder),xalign=0,hexpand=True,
                                      ellipsize=Pango.EllipsizeMode.MIDDLE,width_chars=10)
        self.folder_label.set_tooltip_text(str(self.folder))
        self.inputs.append(row(button("Save to…",self.choose_folder),self.folder_label,
                               button("Show folder",self.show_folder)))
        self.fetch_button = button("Download",self.fetch)
        self.fetch_button.add_css_class("suggested-action")
        self.cancel_button = button("Cancel",self.cancel)
        self.bar = Gtk.ProgressBar(hexpand=True)
        self.append(row(self.fetch_button,self.bar,self.cancel_button))
        self.status = Gtk.Label(label="Inspect a link, download directly or open a local file.",
                                wrap=True,xalign=0,selectable=True,wrap_mode=Pango.WrapMode.WORD_CHAR,
                                css_classes=["feedback"])
        self.append(self.status)
        self.paths = []
        self.files = Gtk.DropDown(visible=False)
        self.files.connect("notify::selected",self.select_file)
        self.append(self.files)
        self.open_button = button("Open file…",self.choose_video)
        self.play_button = button("Play",self.preview)
        self.transcribe_button = button("Transcribe",self.transcribe)
        self.append(row(self.open_button,self.play_button,self.transcribe_button))
        self.output.connect("notify::selected",self.mode_changed)
        self.playlist.connect("toggled",self.refresh)
        self.tags.connect("toggled",self.refresh)
        self.url.connect("changed",self.changed)
        self.refresh()

    def changed(self,*_):
        self.info.set_visible(False)
        self.track_list = []
        self.video.set_tracks([])
        self.audio.set_tracks([])
        self.extra_buttons = {}
        self.more.set_child(None)
        self.bar.set_fraction(0)
        self.refresh()

    def mode_changed(self,*_):
        video_mode = FORMATS[self.output.get_selected()] in VIDEO
        if video_mode != self.video_mode:
            self.load_tracks(self.track_list)
        else:
            self.refresh()

    def load_tracks(self,tracks):
        previous = self.audio.selected
        self.track_list = tracks
        video_mode = FORMATS[self.output.get_selected()] in VIDEO
        self.video_mode = video_mode
        self.video.set_tracks([t for t in tracks if t.video and video_mode])
        audio = [t for t in tracks if t.audio and (not video_mode or not t.video)]
        self.audio.set_tracks(audio)
        self.extra_buttons = {}
        self.more.set_expanded(False)
        choices = column()
        if video_mode and len(audio)>1:
            for track in audio:
                check = Gtk.CheckButton()
                check.set_child(Gtk.Label(label=track.label,xalign=0,wrap=True,
                                          wrap_mode=Pango.WrapMode.WORD_CHAR))
                check.connect("toggled",self.refresh)
                choices.append(check)
                self.extra_buttons[track] = check
        self.more.set_child(Gtk.ScrolledWindow(child=choices,hscrollbar_policy=Gtk.PolicyType.NEVER,
                            propagate_natural_height=True,max_content_height=180))
        if previous and previous in audio:
            self.audio.buttons[previous].set_active(True)
        self.refresh()

    def selections(self):
        if self.playlist.get_active():
            return None,None
        video = self.video.selected
        return video,None if video and video.audio else self.audio.selected

    def additional_tracks(self):
        _,primary = self.selections()
        if not primary or not self.video_mode:
            return ()
        return tuple(t for t,check in self.extra_buttons.items()
                     if t != primary and check.get_active())

    def refresh(self,*_):
        idle = self.job is None
        self.inputs.set_sensitive(idle)
        self.open_button.set_sensitive(idle)
        self.play_button.set_sensitive(idle and self.path is not None)
        self.transcribe_button.set_sensitive(idle and self.path is not None)
        self.cancel_button.set_sensitive(not idle)
        self.files.set_sensitive(idle)
        self.fetch_button.set_sensitive(idle and bool(self.url.get_text().strip()))
        self.analyze_button.set_sensitive(bool(self.url.get_text().strip()))
        self.items.set_sensitive(self.playlist.get_active())
        fmt = FORMATS[self.output.get_selected()]
        lossy = fmt in ("MP3","M4A","Opus")
        self.rate.set_visible(lossy)
        self.quality.set_visible(not lossy)
        video,audio = self.selections()
        playlist = self.playlist.get_active()
        self.video.set_sensitive(not playlist)
        self.audio.set_sensitive(not playlist and not (video and video.audio))
        self.more.set_visible(bool(audio and self.extra_buttons))
        for track,check in self.extra_buttons.items():
            check.set_visible(track != audio)
            if track == audio and check.get_active():
                check.set_active(False)
        additional = self.additional_tracks()
        self.more.set_label(f"Additional audio tracks ({len(additional)})")
        self.quality.set_sensitive(fmt in VIDEO and not video)
        self.plan.set_visible(bool(self.track_list))
        if playlist:
            message = "Playlist · automatic track selection for each item"
        elif fmt not in VIDEO:
            message = "Audio "+(audio.code if audio else "auto")+" → "+fmt
        elif video and video.audio:
            message = f"Track {video.code} already includes sound → {fmt}"
        else:
            sound = ", ".join(t.code for t in (audio,*additional)) if audio else "auto"
            message = "Video "+(video.code if video else "auto")+" + audio "+sound+" → "+fmt
            if additional and not self.tags.get_active():
                message += " · Enable Metadata & chapters for language labels"
        if not playlist and video and video.size and (video.audio or (audio and audio.size)) and all(t.size for t in additional):
            message += f" · ≈{(video.size+(audio.size if audio else 0)+sum(t.size for t in additional))/1048576:.1f} MiB source"
        self.plan.set_text(message)
        self.fetch_button.set_label("Merge & save" if (video and audio) or additional else "Download")

    def options(self):
        return Options(FORMATS[self.output.get_selected()],HEIGHTS[self.quality.get_selected()],
                       RATES[self.rate.get_selected()],self.playlist.get_active(),
                       self.items.get_text().strip(),self.start_time.get_text().strip(),
                       self.end_time.get_text().strip(),self.languages.get_text().strip(),
                       self.auto.get_active(),self.cover.get_active(),self.tags.get_active(),*self.selections(),
                       additional=self.additional_tracks())

    def analyze(self):
        url = self.url.get_text()
        def show(result):
            text,tracks = result
            self.load_tracks(tracks)
            self.info.set_text(text)
            self.info.set_visible(True)
            self.status.set_text("Choose tracks above or leave Automatic selected.")
        self.start("Reading the first item…",lambda job:probe(job,url),show)

    def all_options(self):
        def show(rows):
            try:
                args = arguments(self.options())
            except ValueError:
                args = ["--ignore-config"]
            url = self.url.get_text().strip()
            if url:
                args.extend(["--",url])
            self.status.set_text("Ready.")
            OptionsDialog(self,rows,shlex.join(args)).present(self.window)
        self.start("Reading installed yt-dlp options…",
                   lambda job:catalogue(job.run([tool("yt-dlp"),"--ignore-config","--help"],
                                                timeout=20).decode(errors="replace")),show)

    def choose_folder(self):
        def selected(dialog,result):
            path = self.window.selection(dialog.select_folder_finish,result)
            if path:
                self.folder = path
                self.folder_label.set_text(str(path))
                self.folder_label.set_tooltip_text(str(path))
                try:
                    self.preference.parent.mkdir(parents=True,exist_ok=True)
                    self.preference.write_text(str(path))
                except OSError as exc:
                    self.status.set_text(str(exc))
        Gtk.FileDialog(title="Video download folder").select_folder(self.window,None,selected)

    def show_folder(self):
        try:
            self.folder.mkdir(parents=True,exist_ok=True)
            Gtk.FileLauncher(file=Gio.File.new_for_path(str(self.folder))).launch(self.window,None,None)
        except (OSError,GLib.Error) as exc:
            self.status.set_text(str(exc))

    def choose_video(self):
        def selected(dialog,result):
            path = self.window.selection(dialog.open_finish,result)
            if path:
                self.paths = []
                self.files.set_visible(False)
                self.inspect(path)
        Gtk.FileDialog(title="Choose local audio or video").open(self.window,None,selected)

    def select_file(self,*_):
        index = self.files.get_selected()
        if not self.job and index < len(self.paths):
            self.inspect(self.paths[index])

    def inspect(self,path):
        self.path = path
        self.start("Reading file details…",lambda job:details(job,path),self.status.set_text)

    def fetch(self):
        try:
            url,options = address(self.url.get_text()),self.options()
            arguments(options)
        except ValueError as exc:
            self.status.set_text(str(exc))
            return
        if options.playlist and not options.items:
            dialog = Adw.AlertDialog(heading="Download the entire playlist?",
                                     body="This can use a lot of disk space. Enter a range to limit the download.")
            dialog.add_response("cancel","Cancel")
            dialog.add_response("ok","Download all")
            dialog.set_close_response("cancel")
            dialog.connect("response",lambda _,reply:self.download(url,options) if reply=="ok" else None)
            dialog.present(self.window)
        else:
            self.download(url,options)

    def download(self,url,options):
        folder = self.folder
        self.bar.set_fraction(0)
        self.paths = []
        self.path = None
        self.files.set_visible(False)
        def work(job):
            def progress(text):
                GLib.idle_add(self.progress,job,text)
            def saved(path):
                GLib.idle_add(self.saved,job,path)
            return transfer(job,url,folder,options,progress,saved)
        def done(paths):
            self.bar.set_fraction(1)
            if len(paths)==1:
                self.inspect(paths[0])
            else:
                self.status.set_text(f"{len(paths)} files ready. Select one to play or transcribe.")
        self.start("Starting yt-dlp…",work,done)

    def progress(self,job,text):
        if self.job is job:
            match = re.search(r"([0-9.]+)%",text)
            if match:
                self.bar.set_fraction(min(1,float(match[1])/100))
            else:
                self.bar.pulse()
            self.status.set_text(f"Item {len(self.paths)+1} · {text}")

    def saved(self,job,path):
        if self.job is job:
            self.path = path
            self.paths.append(path)
            if len(self.paths)==1:
                self.files.set_model(Gtk.StringList.new([]))
            self.files.get_model().append(path.name)
            self.files.set_selected(len(self.paths)-1)
            self.files.set_visible(len(self.paths)>1)

    def transcribe(self):
        if self.path:
            self.window.files_tab.set_active(True)
            self.window.enqueue(self.path)

    def preview(self):
        path = self.path
        if path:
            self.start("Playing "+path.name,lambda job:play(job,path),
                       lambda _:self.status.set_text("Playback finished · "+path.name))

    def cancel(self):
        if self.job:
            self.job.stop()

    def start(self,message,work,done,completion=None):
        if self.job:
            return
        self.job = job = MediaJob()
        self.status.set_text(message)
        self.refresh()

        def finish(result,error):
            self.job = None
            if self.window.closing:
                return
            self.refresh()
            if job.stopped.is_set():
                error = "Cancelled."
            if completion:
                completion(result,error)
                self.status.set_text(error or "Custom command finished.")
            elif error:
                self.status.set_text(error)
            else:
                done(result)

        def run():
            try:
                result = work(job)
            except Exception as exc:
                GLib.idle_add(finish,None,str(exc)[:350] or "Media tool failed.")
            else:
                GLib.idle_add(finish,result,None)
        Thread(target=run,daemon=True,name="grabber-media").start()
