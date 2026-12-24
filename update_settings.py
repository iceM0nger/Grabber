"""Nonblocking, per-component updates for the Settings dialog."""
from threading import Thread

from gi.repository import Adw, Gio, GLib, Gtk, Pango

import updates as up
from ai_audio import Job


def label(text):
    return Gtk.Label(label=text, xalign=0, wrap=True, wrap_mode=Pango.WrapMode.WORD_CHAR)


class Updates(Gtk.Box):
    def __init__(self, window, dialog, build, switcher):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=10,
                         margin_start=16, margin_end=16, margin_top=12, margin_bottom=14)
        self.window, self.dialog, self.build, self.switcher = window, dialog, build, switcher
        self.job = None
        self.rows, self.results, self.system = {}, {}, {}
        self.closed = False
        self.initialized = False
        dialog.connect("closed", self.close)
        top = Gtk.Box(spacing=8)
        self.append(top)
        top.append(label("yt-dlp"))
        self.channel = Gtk.DropDown.new_from_strings(list(up.CHANNELS))
        self.channel.set_selected(list(up.CHANNELS).index(up.current_channel())
                                  if up.current_channel() in up.CHANNELS else 0)
        self.channel.set_tooltip_text("Stable · standard releases\nNightly · daily preview\nMaster · experimental builds")
        top.append(self.channel)
        top.append(label("FFmpeg"))
        self.ff_channel = Gtk.DropDown.new_from_strings(list(up.FF_CHANNELS))
        self.ff_channel.set_selected(int(bool(up.ff_commit())))
        self.ff_channel.set_tooltip_text("CachyOS · installed system package\nDevelopment · build latest upstream snapshot")
        top.append(self.ff_channel)
        top.append(Gtk.Box(hexpand=True))
        self.check_button = Gtk.Button(label="Check for updates", css_classes=["suggested-action"])
        self.check_button.connect("clicked",lambda *_: self.scan(up.ITEMS, system=True))
        top.append(self.check_button)
        self.cancel = Gtk.Button(label="Cancel",sensitive=False)
        self.cancel.connect("clicked", self.stop)
        top.append(self.cancel)
        self.status = label("Check first, then choose individual updates.")
        self.status.set_max_width_chars(75)
        self.append(self.status)
        self.bar = Gtk.ProgressBar(visible=False)
        self.append(self.bar)
        self.grid = Gtk.Grid(column_spacing=12,row_spacing=7,hexpand=True)
        self.grid.add_css_class("update-table")
        scroll = Gtk.ScrolledWindow(child=self.grid, vexpand=True, min_content_height=180)
        self.append(scroll)
        self.line = 0
        self.heading("Media tools")
        for name in up.MEDIA:
            self.add(name)
        self.heading("Speech and AI engines")
        for name in (up.RUNTIME,*up.ENGINES):
            self.add(name)
        self.heading("Local models · file fingerprints")
        for name in up.MODELS:
            self.add(name)
        self.heading("System packages · managed by Pala")
        self.system_hint = label("Checking the local package list…")
        self.grid.attach(self.system_hint,0,self.line,6,1)
        self.line += 1
        self.token = Gtk.PasswordEntry(placeholder_text="Optional Hugging Face read token for Pyannote")
        extra = Gtk.Expander(label="Model access and update sources")
        info = Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=6)
        info.append(label("yt-dlp and Whisper use GitHub releases. The FFmpeg suite syncs from CachyOS or builds an upstream development snapshot. AI engines use uv. Model files are checked against Hugging Face. The token stays in this dialog."))
        info.append(self.token)
        extra.set_child(info)
        self.append(extra)
        self.channel.connect("notify::selected", self.channel_changed,up.MEDIA[0])
        self.ff_channel.connect("notify::selected", self.channel_changed,up.MEDIA[1])
        self.refresh()
        Thread(target=self.inventory,daemon=True).start()

    def heading(self,title):
        section = label(title)
        section.add_css_class("heading")
        section.set_margin_top(8)
        self.grid.attach(section,0,self.line,6,1)
        self.line += 1
        for col,text in enumerate(("Tool","Current version","","New version","","")):
            item = label(text)
            item.add_css_class("dim-label")
            self.grid.attach(item,col,self.line,1,1)
        self.line += 1

    def add(self,name):
        current = self.system.get(name) or up.installed(name)
        if name in up.ENGINES:
            current = current.split()[-1] if not current.startswith("Install") else "Missing"
        if name==up.MEDIA[1]:
            current = "…"
        title = label(name)
        title.set_hexpand(True)
        old,new = label(current),label("—")
        button = Gtk.Button(label="Pala…" if name in self.system else "Update",sensitive=False)
        button.connect("clicked",lambda *_: self.choose(name))
        restore = Gtk.Button(icon_name="edit-undo-symbolic",tooltip_text="Restore previous copy",visible=False)
        restore.connect("clicked",lambda *_: self.choose(name,True))
        for col,widget in enumerate((title,old,label("→"),new,button,restore)):
            self.grid.attach(widget,col,self.line,1,1)
        self.rows[name] = old,new,button,restore
        self.line += 1

    def inventory(self):
        try:
            system = up.system_installed(Job())
        except Exception:
            system = {}
        try:
            ff = up.ff_current(Job())
        except Exception:
            ff = "Unavailable"
        GLib.idle_add(self.show_inventory,system,ff)

    def show_inventory(self,system,ff):
        if self.closed:
            return
        self.system = system
        self.initialized = True
        if up.MEDIA[1] not in self.results:
            self.rows[up.MEDIA[1]][0].set_text(ff)
        self.system_hint.set_text("After Pala finishes, click Check for updates again."
                                  if system else "No system packages found. Check that Pala is available.")
        for name in system:
            self.add(name)
        self.refresh()

    def close(self,*_):
        self.closed = True
        self.token.set_text("")

    def refresh(self):
        busy = bool(self.job)
        self.check_button.set_sensitive(not busy and self.initialized)
        self.cancel.set_sensitive(busy)
        self.channel.set_sensitive(not busy and self.initialized)
        self.ff_channel.set_sensitive(not busy and self.initialized)
        self.bar.set_visible(busy)
        for name,(_,_,button,restore) in self.rows.items():
            result = self.results.get(name)
            button.set_sensitive(not busy and bool(result and result.plan))
            restore.set_sensitive(not busy)
            if name in up.ITEMS and name!=up.RUNTIME:
                restore.set_visible(up.previous(up.target(name)).exists())

    def channel_changed(self,widget,pspec,name):
        if self.job:
            return  # Syncing the selector after restoring a local copy.
        self.results.pop(name,None)
        self.rows[name][2].remove_css_class("suggested-action")
        self.rows[name][1].set_text("—")
        self.scan([name])

    def stop(self,*_):
        if self.job:
            self.job.stop()
            self.status.set_text("Cancelling…")

    def run(self,worker):
        if self.job or self.window.build_running:
            return
        self.job = job = Job()
        self.window.build_running = True
        self.dialog.set_can_close(False)
        self.switcher.set_sensitive(False)
        self.refresh()
        self.bar.set_fraction(0)
        def report(text):
            GLib.idle_add(self.status.set_text,text)
        def finish(message):
            self.job = None
            self.window.build_running = False
            self.dialog.set_can_close(True)
            self.switcher.set_sensitive(True)
            self.status.set_text(message)
            self.build.refresh()
            self.refresh()
        def execute():
            try:
                message = worker(job,report)
            except Exception as exc:
                message = "Cancelled." if job.stopped.is_set() else str(exc)[:350]
            GLib.idle_add(finish,message)
        Thread(target=execute,daemon=True,name="grabber-updates").start()

    def result(self,name,data):
        old,new,button,_ = self.rows[name]
        if isinstance(data,str):
            self.results.pop(name,None)
            new.set_text("Check failed")
            note = data
        else:
            self.results[name] = data
            old.set_text(data.current)
            new.set_text(data.latest)
            note = data.note or "Up to date"
        for widget in (old,new,button):
            widget.set_tooltip_text(note)
        button.remove_css_class("suggested-action")
        if name in self.results and self.results[name].plan:
            button.add_css_class("suggested-action")

    def scan(self,names,system=False):
        token = self.token.get_text().strip()
        channel = self.channel.get_selected_item().get_string()
        ff_channel = self.ff_channel.get_selected_item().get_string()
        packages = dict(self.system) if system else {}
        def work(job,report):
            errors,cache = [],{}
            count = 0
            for index,name in enumerate(names):
                job.check()
                report("Checking "+name+"…")
                GLib.idle_add(self.bar.set_fraction,index/(len(names)+bool(packages)))
                try:
                    data = up.check(job,name,token,cache,channel,ff_channel)
                    count += bool(data.plan)
                except Exception as exc:
                    job.check()
                    data = str(exc)[:250]
                    errors.append(name+" · "+data)
                GLib.idle_add(self.result,name,data)
            if packages:
                report("Checking system packages with Pala…")
                try:
                    changes = up.system_check(job,packages)
                except Exception as exc:
                    job.check()
                    errors.append("System · "+str(exc)[:150])
                    changes = dict.fromkeys(packages,str(exc))
                for name,data in changes.items():
                    count += bool(getattr(data,"plan",None))
                    GLib.idle_add(self.result,name,data)
            return f"{count} available" + (f" · {len(errors)} checks failed. {errors[0]}" if errors else " · Checks complete.")
        self.run(work)

    def choose(self,name,restore=False):
        if name in self.system:
            try:
                command = up.pala_command()
            except ValueError as exc:
                self.status.set_text(str(exc))
                return
            dialog = Adw.AlertDialog(heading="Update the whole system with Pala?",
                body=f"{name} has an update. This opens pala -Syu in a terminal to review all system, AUR and Flatpak updates.")
            dialog.add_response("cancel","Cancel")
            dialog.add_response("open","Open Pala")
            dialog.set_close_response("cancel")
            def launch(_,reply):
                if reply != "open":
                    return
                try:
                    Gio.Subprocess.new(command,Gio.SubprocessFlags.NONE)
                    self.status.set_text("After Pala finishes, click Check for updates again.")
                except GLib.Error as exc:
                    self.status.set_text(f"Could not open Pala. Run pala -Syu in a terminal. {exc.message}")
            dialog.connect("response",launch)
            dialog.present(self.dialog)
            return
        if self.window.ai.job or self.window.video_tools.job or self.window.rec_proc or self.window.saving or self.window.busy:
            self.status.set_text("Finish recording, playback, downloads and AI jobs before applying updates.")
            return
        data = self.results.get(name)
        action = "Restore" if restore else "Update"
        if restore:
            detail = "Switch back to the previous copy. The current copy will remain available."
        else:
            detail = f"{data.current} → {data.latest}\n{data.note}"
            if name == up.MEDIA[1]:
                detail += "\nFFmpeg, FFplay and FFprobe will change together."
            if name == up.RUNTIME:
                detail += "\nRestore the previous runtime in General."
        dialog = Adw.AlertDialog(heading=f"{action} {name}?",body=detail)
        dialog.add_response("cancel","Cancel")
        dialog.add_response("ok",action)
        dialog.set_close_response("cancel")
        dialog.connect("response", lambda _,reply: self.install(name,data,restore) if reply=="ok" else None)
        dialog.present(self.dialog)

    def install(self,name,data,restore):
        options = self.build.options()
        token = self.token.get_text().strip()
        def work(job,report):
            report(("Restoring " if restore else "Updating ")+name+"…")
            if restore:
                path = up.target(name)
                job.check()
                up.exchange(path,up.previous(path))
                message = name+" restored."
            else:
                message = up.apply(job,name,data,report,token,options)
            current = None
            if restore and name == up.MEDIA[1]:
                try:
                    current = up.ff_current(Job())
                except (OSError, RuntimeError, IndexError):
                    current = "Unavailable"
            GLib.idle_add(self.updated,name,restore,current)
            return message
        self.run(work)

    def updated(self,name,restore,current):
        old,new,button,_ = self.rows[name]
        result = self.results.pop(name,None)
        if restore:
            current = current or up.installed(name)
            if name == up.MEDIA[1]:
                self.ff_channel.set_selected(int(bool(up.ff_commit())))
            elif name == up.MEDIA[0]:
                channel = up.current_channel()
                self.channel.set_selected(list(up.CHANNELS).index(channel) if channel in up.CHANNELS else 0)
        else:
            current = result.latest.split(" +")[0]
        for widget in (old,new,button):
            widget.set_tooltip_text(None)
        old.set_text(current)
        new.set_text("—")
        button.remove_css_class("suggested-action")
