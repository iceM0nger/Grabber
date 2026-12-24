#!/usr/bin/env python3
"""Render demo views of Grabber with no recording, account or model required."""
import ctypes as C
import math
import os
from pathlib import Path
import sys
import tempfile

root = Path(__file__).resolve().parents[1]
output = root / "docs/screenshots"
output.mkdir(parents=True, exist_ok=True)
sys.path.insert(0,str(root))
demo = tempfile.TemporaryDirectory(prefix="grabber-gallery-")
os.environ.update(HOME=demo.name, XDG_CONFIG_HOME=demo.name, XDG_DATA_HOME=demo.name,
                  XDG_CACHE_HOME=demo.name, XDG_CURRENT_DESKTOP="Demo",
                  GSETTINGS_BACKEND="memory", GSK_RENDERER="cairo", GTK_A11Y="none")
import storage
storage.HOME = Path(demo.name)
storage.DATA = storage.HOME/"runtimes"
storage.PORTABLE = False
import grabber as g
from gi.repository import Gtk, Adw, GLib, Gio
from downloader import Track

def wait(ms=550):
    loop=GLib.MainLoop()
    GLib.timeout_add(ms,lambda:loop.quit())
    loop.run()

def widgets(parent):
    child=parent.get_first_child()
    while child:
        yield child
        yield from widgets(child)
        child=child.get_next_sibling()

def shot(name):
    wait()
    w.set_focus(None)
    wait(150)
    paint=Gtk.WidgetPaintable.new(w)
    snap=Gtk.Snapshot.new()
    paint.snapshot(snap,w.get_width(),w.get_height())
    # GskRenderNode cannot be marshalled by some versions of PyGObject.
    gtk=C.CDLL("libgtk-4.so.1")
    gtk.gtk_snapshot_to_node.restype=C.c_void_p
    node=gtk.gtk_snapshot_to_node(C.c_void_p(hash(snap)))
    if not node:
        raise RuntimeError("The Grabber window is not mapped")
    gtk.gsk_renderer_render_texture.restype=C.c_void_p
    texture=gtk.gsk_renderer_render_texture(C.c_void_p(hash(w.get_renderer())),C.c_void_p(node),None)
    path=output/(name+".png")
    if not texture or not gtk.gdk_texture_save_to_png(C.c_void_p(texture),os.fsencode(path)):
        raise RuntimeError(f"Could not capture {name}")
    gtk.gsk_render_node_unref(C.c_void_p(node))
    C.CDLL("libgobject-2.0.so.0").g_object_unref(C.c_void_p(texture))
    print(path.name, flush=True)

if __name__ != "__main__":
    raise SystemExit
g.Grabber.monitor=lambda self:None
g.Grabber.restart_captions=lambda *args:None
g.load_window_state=lambda:(900,1060,False)
g.find_whisper_models=lambda:[Path("ggml-large-v3-turbo.bin"),Path("ggml-large-v3.bin")]
g.WHISPER_CLI="/usr/bin/true"
app=Adw.Application(application_id="org.example.GrabberGallery",flags=Gio.ApplicationFlags.NON_UNIQUE)
app.register()
w=g.Grabber(app)
w.folder.set_text("~/Music/Grabber")
w.video_tools.folder_label.set_text("~/Videos/Grabber")
w.history.extend([.07+.78*abs(math.sin(i*.183)*math.cos(i*.049))*(.67+.33*math.sin(11*i)) for i in range(120)])
w.bar.set_fraction(.64)
w.volume.set_text("−12.4 dB")
w.monitor_proc=True
w.transcript.get_buffer().set_text("Welcome to the field notes podcast. Today we’re high in the Rila mountains.\nThe wind has dropped, and the lake below us is perfectly still.")
w.present()
wait()
shot("audio")
w.split.set_expanded(True)
shot("silence")
w.split.set_expanded(False)
w.files_tab.set_active(True)
shot("files")
w.audio_tab.set_active(False)
for obj in widgets(w):
    if isinstance(obj,Gtk.ToggleButton) and obj.get_label()=="AI":
        obj.set_active(True)
        break
w.ai.source.set_text("The lake is perfectly still. We can hear the wind in the trees.")
w.ai.result.set_text("Езерото е съвсем спокойно. Чуваме вятъра в дърветата.")
w.ai.file_label.set_text("Rila · Field notes.flac")
shot("studio")
w.help()
shot("help")
w.get_visible_dialog().close()
wait()
w.settings()
wait()
dialog=w.get_visible_dialog()
for obj in widgets(dialog):
    if isinstance(obj,Gtk.StackSwitcher):
        obj.get_stack().set_visible_child_name("updates")
        break
shot("updates")
dialog.close()
wait()
w.video_tab.set_active(True)
v=w.video_tools
v.url.set_text("https://example.org/rila-field-notes")
v.output.set_selected(2)
v.info.set_text("Rila · Field notes  ·  12:46  ·  2160p / 1080p / 720p  ·  Subs: en, bg")
v.info.set_visible(True)
video=Track("137",True,False,"137 · MP4 · 1080p · 60 fps · H.264",0,"avc1")
audio=Track("140",False,True,"140 · M4A · AAC · en · 128 kb/s",0,"","aac")
extra=Track("251",False,True,"251 · WebM · Opus · bg · 160 kb/s",0,"","opus")
v.load_tracks([video,Track("313",True,False,"313 · WebM · 2160p · 30 fps · VP9"),audio,extra])
v.video.buttons[video].set_active(True)
v.audio.buttons[audio].set_active(True)
v.extra_buttons[extra].set_active(True)
v.status.set_text("Ready to merge the selected tracks.")
v.more.set_expanded(True)
shot("tracks")
v.more.set_expanded(False)
v.output.set_selected(4)
v.languages.set_text("en,bg")
v.start_time.set_text("00:30")
v.end_time.set_text("02:45")
v.tags.set_active(True)
v.status.set_text("Ready to export the selected audio.")
for obj in widgets(v):
    if isinstance(obj,Gtk.Expander) and "Clips" in (obj.get_label() or ""):
        obj.set_expanded(True)
shot("clips")
print("Gallery complete.")
