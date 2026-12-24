"""Searchable option reference and editable yt-dlp invocation."""
import shlex
import shutil
import subprocess

from gi.repository import Adw, GLib, Gtk, Pango

from downloader import custom_command, encoder_environment, option_args


def text_area(height, editable):
    area = Gtk.TextView(editable=editable, monospace=True, wrap_mode=Gtk.WrapMode.WORD_CHAR,
                        left_margin=8,right_margin=8,top_margin=6,bottom_margin=6)
    return area, Gtk.ScrolledWindow(child=area,min_content_height=height,has_frame=True)


class OptionsDialog(Adw.Dialog):
    def __init__(self, panel, rows, initial):
        super().__init__(title="yt-dlp options",content_width=750,content_height=690)
        self.panel, self.rows = panel, rows
        self.folder = panel.folder.expanduser().resolve()
        view = Adw.ToolbarView()
        view.add_top_bar(Adw.HeaderBar())
        self.set_child(view)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=8,
                      margin_start=16,margin_end=16,margin_top=8,margin_bottom=12)
        view.set_content(Gtk.ScrolledWindow(child=box,hscrollbar_policy=Gtk.PolicyType.NEVER))
        self.search = Gtk.SearchEntry(placeholder_text="Search flags and descriptions",hexpand=True)
        self.groups = ["All categories",*dict.fromkeys(r[0] for r in rows)]
        self.category = Gtk.DropDown.new_from_strings(self.groups)
        line = Gtk.Box(spacing=8)
        line.append(self.search)
        line.append(self.category)
        box.append(line)
        self.choice = Gtk.DropDown(hexpand=True)
        self.summary = Gtk.Label(wrap=True,xalign=0,selectable=True,wrap_mode=Pango.WrapMode.WORD_CHAR)
        self.count = Gtk.Label(css_classes=["dim-label"])
        line = Gtk.Box(spacing=8)
        line.append(self.choice)
        line.append(self.count)
        box.append(line)
        box.append(Gtk.ScrolledWindow(child=self.summary,min_content_height=65,
                                     hscrollbar_policy=Gtk.PolicyType.NEVER))
        self.value = Gtk.Entry(placeholder_text="One value, if required",hexpand=True)
        self.add = Gtk.Button(label="Insert option")
        self.add.connect("clicked",self.insert)
        self.value.connect("activate",self.insert)
        line = Gtk.Box(spacing=8)
        line.append(self.value)
        line.append(self.add)
        box.append(line)
        box.append(Gtk.Label(label="Arguments after yt-dlp · edit freely, quote URLs and paths",
                             xalign=0,css_classes=["heading"],wrap=True))
        self.editor, editor = text_area(106,True)
        self.editor.get_buffer().set_text(initial)
        box.append(editor)
        box.append(Gtk.Label(label=f"Working folder · {self.folder}",xalign=0,wrap=True,
                             wrap_mode=Pango.WrapMode.WORD_CHAR,selectable=True))
        box.append(Gtk.Label(label="Review before running. Options like --exec can run programs. Avoid pasting secrets. Use Terminal for prompts or interactive input.",
                             wrap=True,xalign=0,css_classes=["dim-label"]))
        self.actions = Gtk.Box(spacing=6)
        self.buttons = []
        for label,callback in (("Clear",self.clear),("Run here",self.run),
                               ("Terminal",self.terminal),("Cancel",lambda *_:panel.cancel())):
            button = Gtk.Button(label=label)
            button.connect("clicked",callback)
            self.actions.append(button)
            self.buttons.append(button)
        self.buttons[1].add_css_class("suggested-action")
        self.buttons[-1].set_sensitive(False)
        box.append(self.actions)
        self.log, log = text_area(105,False)
        log.set_vexpand(True)
        box.append(log)
        self.choice.connect("notify::selected",self.describe)
        self.search.connect("search-changed",self.filter_rows)
        self.category.connect("notify::selected",self.filter_rows)
        self.filter_rows()

    def filter_rows(self,*_):
        group = self.category.get_selected()
        query = self.search.get_text().casefold().split()
        self.matches = [r for r in self.rows if (not group or r[0]==self.groups[group])
                        and all(q in " ".join(r).casefold() for q in query)]
        self.choice.set_model(Gtk.StringList.new([r[2] for r in self.matches]))
        self.count.set_text(f"{len(self.matches)} / {len(self.rows)}")
        self.describe()

    def describe(self,*_):
        index = self.choice.get_selected()
        valid = index < len(self.matches)
        self.add.set_sensitive(valid and not self.panel.job)
        syntax = self.matches[index][1] if valid else ""
        self.summary.set_text(syntax+"\n"+self.matches[index][3] if valid else "No matching options.")
        self.value.set_text("")
        expected = syntax.split(", ")[-1].split()[1:]
        self.value.set_placeholder_text(" ".join(expected) or "No value required")
        self.value.set_sensitive(bool(expected) and not syntax.startswith("-t ") and not self.panel.job)

    def insert(self,*_):
        if not self.add.get_sensitive():
            return
        syntax,token = self.matches[self.choice.get_selected()][1:3]
        value = self.value.get_text()
        try:
            addition = shlex.join(option_args(syntax,token,value))
        except ValueError as exc:
            self.append_line(str(exc))
            self.value.grab_focus()
            return
        buf = self.editor.get_buffer()
        text = buf.get_text(*buf.get_bounds(),False)
        separator = text.find(" -- ")
        pos = separator if separator >= 0 else len(text)
        buf.insert(buf.get_iter_at_offset(pos),(" " if pos else "")+addition)
        self.value.set_text("")

    def clear(self,*_):
        self.editor.get_buffer().set_text("")
        self.log.get_buffer().set_text("")

    def command(self):
        buf = self.editor.get_buffer()
        return custom_command(buf.get_text(*buf.get_bounds(),False))

    def append_line(self,text):
        buf = self.log.get_buffer()
        buf.insert(buf.get_end_iter(),text[:8000]+"\n")
        if buf.get_char_count()>90000:
            buf.delete(buf.get_start_iter(),buf.get_iter_at_offset(20000))
        self.log.scroll_to_iter(buf.get_end_iter(),0,False,0,0)

    def running(self,busy):
        self.set_can_close(not busy)
        for widget in [self.editor,self.value,self.add,*self.buttons[:-1]]:
            widget.set_sensitive(not busy)
        self.buttons[-1].set_sensitive(busy)
        if not busy:
            self.describe()

    def run(self,*_):
        try:
            cmd = self.command()
        except ValueError as exc:
            self.append_line(str(exc))
            return
        self.running(True)
        self.log.get_buffer().set_text("")
        def work(job):
            def report(text):
                GLib.idle_add(self.append_line,text)
            job.stream(cmd,self.folder,report,encoder_environment(job,cmd))
        def finish(_,error):
            self.running(False)
            self.append_line(error or "Finished.")
        self.panel.start("Running custom yt-dlp command…",work,lambda _:None,finish)

    def terminal(self,*_):
        try:
            cmd = self.command()
            self.folder.mkdir(parents=True,exist_ok=True)
            for name,hold in (("konsole","--hold"),("ghostty","--wait-after-command")):
                app = shutil.which(name)
                if app:
                    subprocess.Popen([app,hold,"-e",*cmd],cwd=self.folder,start_new_session=True)
                    self.append_line("Started in "+name+". Control this job in the terminal.")
                    return
            self.append_line("Install Konsole or Ghostty to run interactive commands.")
        except (ValueError,OSError) as exc:
            self.append_line(str(exc))
