"""GTK controls for optional local and remote Grabber tools."""
from collections import deque
from datetime import datetime
import json
from pathlib import Path
import shutil
from threading import Thread

import direct_audio
from live_translation import Translator
from media_tools import NAMES, tool

from gi.repository import Adw, GLib, Gtk
from ai_audio import Job, ROOT, DEPS, analyze, module, essentials, take_setup_request
from ai_text import (LOCAL, PROVIDERS, MODELS, identify, highlights, library, playlist, ollama,
                     respond, ENDPOINTS)
from caption_export import save_snapshot
from storage import HOME
from whisper_runtime import write_json

AUDIO = ("Transcript","Timed lyrics","Vocals","Vocal lyrics","Recover gaps","Compare","Speakers",
         "Tempo","Instruments","Identify song")
LANGUAGES = ("Bulgarian","English","Russian","German","French","Spanish","Italian","Japanese")
ENGINES = ("On device", *PROVIDERS)
PREFS = HOME/"ai.json"


def box(vertical=True):
    return Gtk.Box(orientation=Gtk.Orientation.VERTICAL if vertical else Gtk.Orientation.HORIZONTAL,
                   spacing=8)


def label(text):
    return Gtk.Label(label=text, wrap=True, xalign=0)


def button(text, fn):
    btn = Gtk.Button(label=text, hexpand=True)
    btn.connect("clicked", lambda *_: fn())
    return btn


def row(*children):
    line = box(False)
    for child in children:
        line.append(child)
    return line


def options(items):
    return Gtk.DropDown.new_from_strings(list(items))


def current(drop):
    return drop.get_selected_item().get_string()


def entry(hint):
    return Gtk.Entry(placeholder_text=hint, hexpand=True)


def editor(parent, title):
    parent.append(label(title))
    view = Gtk.TextView(wrap_mode=Gtk.WrapMode.WORD_CHAR, left_margin=10, right_margin=10,
                        top_margin=8, bottom_margin=8, pixels_below_lines=3)
    parent.append(Gtk.ScrolledWindow(child=view, min_content_height=156, vexpand=True,
                  hscrollbar_policy=Gtk.PolicyType.NEVER,css_classes=["paper"]))
    return view.get_buffer()


def read(buf):
    return buf.get_text(*buf.get_bounds(),True)


def section(parent, title, expanded=False):
    inner = box()
    inner.set_margin_top(8)
    parent.append(Gtk.Expander(label=title, expanded=expanded, child=inner))
    return inner


class Studio:
    translator = None
    mirror = True

    def __init__(self, win, page, detector):
        self.win, self.detector = win, detector
        self.job = self.path = self.stream = None
        self.history = []
        self.revision = 0
        self.pending = deque()
        self.session = 0
        self.prefs = {}
        try:
            values = json.loads(PREFS.read_text())
            self.prefs = values if isinstance(values,dict) else {}
        except (ValueError,OSError):
            pass
        self.status = label("Local by default · Choose an input or paste text below.")
        self.status.add_css_class("feedback")
        self.status.set_hexpand(True)
        self.stop = button("Cancel", self.cancel)
        self.stop.set_sensitive(False)
        self.stop.set_hexpand(False)
        page.append(row(self.status,self.stop))

        self.clip = None
        listen = section(page, "Listen with Snippy · on device", True)
        listen.append(label("Compare Whisper on the left with Gemma listening directly on the right. "
                            "One clip stays in memory until replaced, cleared or closed."))
        listen.append(row(button("Listen 20 s", self.listen),
                          button("First 20 s of file", lambda: self.listen(True))))
        self.clip_info = label("No audio clip · records system output")
        listen.append(self.clip_info)
        self.audio_question = entry("Ask about the recording, voices or music…")
        self.audio_question.connect("activate", lambda *_: self.ask_audio())
        listen.append(row(self.audio_question, button("Ask audio", self.ask_audio)))
        self.clip_tools = row(button("Replay", self.play_clip),
                              button("Compare again", self.compare_audio),
                              button("Clear clip", self.clear_clip))
        self.clip_tools.set_sensitive(False)
        listen.append(self.clip_tools)
        audio = section(page,"Audio tools",True)
        self.file_label = label("No audio selected")
        self.action = options(AUDIO)
        self.action.set_hexpand(True)
        audio.append(row(button("Open file…",self.choose), button("Last recording",self.last)))
        audio.append(self.file_label)
        audio.append(row(self.action, button("Run",self.process)))
        self.describe = label("")
        audio.append(self.describe)
        self.action.connect("notify::selected",self.describe_action)
        self.describe_action()
        self.acoustid = Gtk.PasswordEntry(placeholder_text="AcoustID application key · session only")
        audio.append(self.acoustid)
        self.action.connect("notify::selected",lambda *_: self.acoustid.set_visible(current(self.action)=="Identify song"))
        self.acoustid.set_visible(False)

        controls = section(page,"Language model and privacy")
        self.provider = options(ENGINES)
        self.model = entry("Model name")
        self.endpoint = entry("Full HTTPS chat completions URL")
        self.key = Gtk.PasswordEntry(placeholder_text="Provider key · session only")
        self.privacy = label("")
        for widget in (self.provider,self.model,self.endpoint,self.key,self.privacy):
            controls.append(widget)
        self.language = options(LANGUAGES)
        lang = self.prefs.get("language")
        if lang in LANGUAGES:
            self.language.set_selected(LANGUAGES.index(lang))
        self.live = Gtk.ToggleButton(label="Live translation")
        self.live.set_tooltip_text("Translate completed phrases locally and show them in Captions")
        page.append(row(button("Use captions", self.use_captions),self.language,self.live))
        pair = box(False)
        left,right = box(),box()
        pair.set_homogeneous(True)
        pair.append(left)
        pair.append(right)
        self.source = editor(left,"Source text")
        self.result = editor(right,"Result")
        page.append(pair)
        self.question = entry("Ask Snippy about the source…")
        self.question.connect("activate", lambda *_: self.ask("Ask"))
        page.append(row(self.question,button("Ask",lambda:self.ask("Ask"))))
        page.append(row(*(button(name,lambda n=name:self.ask(n)) for name in
                          ("Translate","Summarize","Review lyrics"))))
        page.append(row(button("Highlights",self.extract),button("Save result…",self.save),
                        button("New chat", self.reset)))
        for field in (self.source, self.model, self.endpoint, self.key):
            field.connect("changed", self.forget)
        self.live.connect("toggled",self.toggle_stream)
        self.model.connect("changed", lambda *_: self.live.set_active(False))
        self.language.connect("notify::selected", self.change_language)
        provider = self.prefs.get("provider")
        if provider in ("On device",*LOCAL):
            self.provider.set_selected(ENGINES.index(provider))
        self.provider.connect("notify::selected",self.provider_changed)
        self.provider_changed()

        archive = section(page,"Local library and playlists")
        archive.append(label("Only saved entries are indexed. Search by words or leave empty for recent entries. To make a playlist, enter its name and add the selected track. Export by name."))
        self.term = entry("Title, search words or entry number")
        archive.append(self.term)
        for group in (("Save source","Save result","Search"),("Open","Delete")):
            archive.append(row(*(button(n,lambda action=n:self.archive(action)) for n in group)))

        archive.append(row(button("Add track", self.add_track), button("Export M3U8…", self.export_playlist)))

        tools = section(page,"Modules and downloads")
        tools.append(button("Install essentials",
                            lambda: self.start("Checking modules…", essentials, self.status.set_text)))
        self.modules = options((*DEPS,"Ollama"))
        self.modules.connect("notify::selected", self.describe_module)
        tools.append(self.modules)
        self.module_info = label("")
        tools.append(self.module_info)
        self.token = Gtk.PasswordEntry(placeholder_text="Hugging Face read token · session only")
        tools.append(self.token)
        self.ollama_name = entry("Ollama model")
        self.ollama_name.set_text(MODELS[0])
        tools.append(self.ollama_name)
        self.describe_module()
        tools.append(row(button("Install",lambda:self.manage("Install")),
                         button("List",lambda:self.manage("List")),
                         button("Remove",lambda:self.manage("Remove"))))
        tools.append(label("Installs Chat, Vocals and Instruments, plus Speakers when its model is available locally. Setup uses Grabber’s models folder first, then ~/mnt/ai and Ai-DATA. Missing dependencies and models can take several GB. Optional engines use uv and isolated Python environments. GPU memory is checked before inference. Close other GPU jobs if memory is low."))
        self.refresh = label("")
        tools.append(self.refresh)
        self.inventory()
        try:
            requested = take_setup_request()
        except OSError as exc:
            self.status.set_text(f"Could not start queued setup · {exc}")
        else:
            if requested:
                self.start("Starting queued module setup…", essentials, self.status.set_text)

    def describe_action(self,*_):
        self.describe.set_text({
            "Vocals":"Save a separate vocal WAV in the output folder. Requires Vocals.",
            "Vocal lyrics":"Transcribe isolated vocals with Whisper and time each line. Requires Vocals.",
            "Recover gaps":"Keep original lines and insert isolated vocal lines in empty time ranges. Check the result for errors.",
            "Compare":"Compare timed original and vocal transcripts. Requires Vocals.",
            "Speakers":"Label speaker turns with Whisper and the Speakers module.",
            "Tempo":"Estimate BPM from the first two minutes locally.",
            "Instruments":"Estimate tempo and classify sounds with the Instruments module.",
            "Identify song":"Online lookup sends a fingerprint and duration to AcoustID. Use a complete track.",
        }.get(current(self.action),"Local Whisper · Uses the model selected on Files. The original stays untouched."))

    def inventory(self):
        names = []
        for name in DEPS:
            try:
                saved = (ROOT/name/"ready").read_text().strip()
            except OSError:
                continue
            names.append(f"{name} ({Path(saved).name})" if saved else name)
        self.refresh.set_text("Installed modules · "+(", ".join(names) or "None")+
                              "\nAvailable tools · "+(", ".join(x for x in ("uv",*NAMES,"fpcalc","ollama")
                                                                   if shutil.which(tool(x) if x in NAMES else x)) or "None"))

    def describe_module(self,*_):
        name = current(self.modules)
        self.token.set_visible(name=="Speakers")
        self.ollama_name.set_visible(name=="Ollama")
        self.module_info.set_text({
            "Chat":"On-device chat · uses mounted Mistral 7B on CPU when available, otherwise Qwen2.5 1.5B.",
            "Vocals":"Demucs HT · separate singing from the mix.",
            "Instruments":"Audio Spectrogram Transformer · instrument and sound labels.",
            "Speakers":"A complete local Pyannote model needs no token. For downloads, accept access at huggingface.co/pyannote/speaker-diarization-community-1.",
            "Ollama":"Manage models on your local Ollama server at port 11434."}[name])

    def forget(self, *_):
        self.revision += 1
        self.history.clear()

    def provider_changed(self,*_):
        self.live.set_active(False)
        self.forget()
        name = current(self.provider)
        online = name not in ("On device",*LOCAL)
        self.key.set_text("")
        self.key.set_visible(online)
        self.endpoint.set_visible(name=="Compatible API")
        self.model.set_visible(name!="On device")
        if name!="On device":
            default = MODELS[PROVIDERS.index(name)]
            saved = self.prefs.get(name)
            self.model.set_text(saved if isinstance(saved,str) and saved else default)
        self.privacy.set_text("Online · Confirm each text request. Provider charges may apply." if online
                              else "Local · Install Chat under Modules." if name=="On device"
                              else "Local server · Use an installed model. Live translation is available.")

    def confirm(self, title, detail, action, callback):
        dlg = Adw.AlertDialog(heading=title, body=detail)
        dlg.add_response("cancel","Cancel")
        dlg.add_response("ok",action)
        dlg.set_close_response("cancel")
        dlg.connect("response", lambda _,reply:callback() if reply=="ok" else None)
        dlg.present(self.win)

    def start(self, title, worker, done=None, streaming=False):
        if self.job or (self.stream and not streaming):
            self.status.set_text("Stop live translation or wait for the current job.")
            return
        session = self.session
        self.job = job = Job()
        self.stop.set_sensitive(True)
        self.status.set_text(title)
        def report(text):
            def show():
                if self.job is job:
                    self.status.set_text(text)
            GLib.idle_add(show)
        def finish(data, failure):
            if self.win.closing or self.job is not job:
                return
            self.job = None
            self.stop.set_sensitive(False)
            if streaming and session != self.session:
                self.status.set_text("Listening for new completed captions…")
                self.win.translation_row.set_subtitle(self.stream_name + " · Listening")
                self.drain()
                return
            if not streaming:
                self.inventory()
            if job.stopped.is_set():
                self.status.set_text("Cancelled.")
            elif failure:
                if streaming:
                    self.translation_error(failure)
                self.status.set_text(failure)
            else:
                self.status.set_text("Done")
                if done:
                    done(data)
                else:
                    self.result.set_text(data or "No result.")
            self.drain()
        def execute():
            try:
                result = worker(job, report)
                job.check()
            except Exception as exc:
                GLib.idle_add(finish,None,str(exc)[:400] or "Operation failed.")
            else:
                GLib.idle_add(finish,result,None)
        Thread(target=execute,daemon=True,name="grabber-ai").start()

    def cancel(self):
        self.live.set_active(False)
        if self.job:
            self.job.stop()
            self.status.set_text("Cancelling…")

    def choose(self):
        def selected(dialog,result):
            path = self.win.selection(dialog.open_finish,result)
            if path:
                self.path = path
                self.file_label.set_text(str(path))
                if path.suffix.lower() in (".txt",".lrc",".srt"):
                    try:
                        self.source.set_text(path.read_text(encoding="utf-8-sig"))
                    except (OSError,ValueError) as exc:
                        self.status.set_text(str(exc))
        Gtk.FileDialog(title="Choose audio, video or transcript").open(self.win,None,selected)

    def last(self):
        self.path = self.win.last_saved
        self.file_label.set_text(str(self.path or "No saved recording yet."))

    def file_model(self):
        return self.win.models[self.win.file_model.get_selected()] if self.win.models else None

    def listen(self, from_file=False):
        source = self.path if from_file else None
        if from_file and (not source or not source.is_file() or source.suffix.lower() in (".lrc",".txt",".srt")):
            self.status.set_text("Choose an audio or video file under Audio tools first.")
            return

        def recorded(data):
            clip, spans = data
            self.clip = clip
            name = source.name if source else "System audio"
            info = f"{name} · {direct_audio.duration(clip):.1f} s · {datetime.now():%H:%M:%S}"
            if spans:
                info += "\nSteady tone · " + ", ".join(f"{a:.2f}–{b:.2f} s" for a,b in spans)
                info += " · Check replay for masked speech."
            self.clip_info.set_text(info)
            self.clip_tools.set_sensitive(True)
            self.audio_question.set_text("")
            self.compare_audio()

        def capture(job, report):
            clip = direct_audio.capture(job, source, None if source else self.detector())
            return clip, direct_audio.tone_ranges(clip)
        self.start("Reading file…" if source else "Listening to 20 seconds of system audio…",
                   capture, recorded)

    def compare_audio(self):
        clip, model = self.clip, self.file_model()
        if not clip:
            return

        def show(data):
            if self.clip is not clip:
                return
            transcript, answer, error = data
            self.source.set_text(transcript)
            self.result.set_text(answer)
            self.status.set_text(error or ("Whisper · left   /   Gemma audio · right" if transcript
                                           else "Gemma audio · right. No Whisper transcript."))
        self.start("Comparing the same clip…",
                   lambda job, report: direct_audio.compare_clip(job, report, clip, model), show)

    def ask_audio(self):
        clip = self.clip
        question = self.audio_question.get_text().strip()
        if not clip or not question:
            self.status.set_text("Capture a clip and enter a question about the audio.")
            return

        def show(answer):
            if self.clip is clip:
                self.result.set_text(answer)
                self.status.set_text("Gemma answered from local audio.")
        self.start("Listening locally…", lambda job, _: direct_audio.ask_clip(job, clip, question), show)

    def play_clip(self):
        clip = self.clip
        if clip:
            self.start("Playing the clip…",
                       lambda job, _: direct_audio.replay(job, clip),
                       lambda _: self.status.set_text("Playback finished."))

    def clear_clip(self):
        self.clip = None
        self.clip_tools.set_sensitive(False)
        self.audio_question.set_text("")
        self.clip_info.set_text("Clip cleared · text remains in the editors.")

    def process(self):
        path, action = self.path,current(self.action)
        if not path or not path.is_file() or path.suffix.lower() in (".lrc",".txt",".srt"):
            self.status.set_text("Choose audio or video first.")
            return
        model,output = self.file_model(),self.win.directory()
        if action=="Identify song":
            key = self.acoustid.get_text().strip()
            def lookup(job,_):
                if not key or not shutil.which("fpcalc"):
                    raise ValueError("Requires fpcalc and an AcoustID application key.")
                fp = json.loads(job.run(["fpcalc","-json",path]))
                job.check()
                return identify(fp,key)
            self.confirm("Identify this song?", "Send a fingerprint and track duration to AcoustID. No recording is uploaded.",
                         "Identify", lambda:self.start("Looking up fingerprint…",lookup))
            return
        def done(data):
            if action in ("Transcript","Timed lyrics","Vocal lyrics","Recover gaps","Speakers"):
                self.source.set_text(data)
            self.result.set_text(data or "No speech detected.")
        self.start("Reading audio…",lambda job,report:analyze(job,action,path,model,output,report),done)

    def use_captions(self):
        self.live.set_active(False)
        buf = self.win.transcript.get_buffer()
        self.source.set_text(buf.get_text(*buf.get_bounds(), False))

    def reset(self):
        self.clear_clip()
        self.live.set_active(False)
        self.forget()
        self.result.set_text("")
        self.question.set_text("")

    def extract(self):
        if not self.stream:
            self.result.set_text(highlights(read(self.source)))

    def settings(self):
        provider = current(self.provider)
        model = self.model.get_text().strip()
        if provider in ("On device",*LOCAL):
            self.prefs.update(provider=provider,language=current(self.language))
            if provider in LOCAL:
                self.prefs[provider] = model
            try:
                write_json(PREFS,self.prefs)
            except OSError:
                pass
        return provider,model,self.key.get_text(),self.endpoint.get_text().strip()

    def ask(self, action):
        revision = self.revision
        cfg = self.settings()
        context = read(self.source)
        prompt = {"Translate":f"Translate into {current(self.language)}. Preserve line breaks and time tags.",
                  "Summarize":"Summarize the main points. Include key decisions if present.",
                  "Review lyrics":"Review this transcription. Flag uncertain words, missing passages, repeated sections and timing inconsistencies. Preserve intentional choruses. Never invent absent lines.",
                  "Ask":self.question.get_text().strip()}[action]
        past = list(self.history[-8:]) if action=="Ask" else []
        def done(answer):
            if revision != self.revision:
                self.status.set_text("Source or settings changed. Previous response discarded.")
                return
            if action=="Ask":
                self.history[:] = [*past,{"role":"user","content":prompt},{"role":"assistant","content":answer}]
                self.result.set_text("\n\n".join(("You · " if m["role"]=="user" else "Snippy · ")+m["content"]
                                                 for m in self.history))
                self.question.set_text("")
            else:
                self.result.set_text(answer)
        def launch():
            self.start("Processing text…",lambda job,_:respond(job,*cfg,context,prompt,past),done)
        if cfg[0] in ("On device",*LOCAL):
            launch()
        else:
            host = ENDPOINTS[PROVIDERS.index(cfg[0])] or cfg[3]
            self.confirm("Send text online?",f"{host}\n\nSend the source ({len(context)} characters), request "
                         f"and {len(past)} previous messages. No audio is sent. API fees may apply.","Send once",launch)

    def translation_error(self, message):
        self.live.set_active(False)
        self.win.translation_row.set_subtitle(GLib.markup_escape_text(message))
        self.status.set_text(message)

    def toggle_stream(self, *_):
        self.session += 1
        self.pending.clear()
        if self.stream and self.job:
            self.job.stop()
            self.job = None
            self.stop.set_sensitive(False)
        if self.translator:
            self.translator.close()
            self.translator = None
        self.stream = None
        if not self.live.get_active():
            self.win.translation_row.set_subtitle("Translate new phrases locally")
            self.status.set_text("Live translation off.")
            return
        if self.job:
            self.translation_error("Wait for the current AI job to finish.")
            return
        if not self.win.live.get_active():
            self.translation_error("Turn on live captions first.")
            return
        provider = current(self.provider)
        if provider not in ("On device", *LOCAL):
            self.translation_error("Choose On device, Ollama or llama.cpp in AI.")
            return
        if provider == "On device":
            try:
                self.translator = Translator()
            except (OSError, ValueError) as exc:
                self.translation_error(str(exc))
                return
        self.stream = self.settings()
        self.stream_name = self.translator.name if self.translator else provider
        # Switching caption modes must not erase a separate AI draft.
        self.mirror = self.win.caption_mode.get_selected() == 0
        if self.mirror:
            self.source.set_text("")
            self.result.set_text("")
        self.status.set_text("Listening for new completed captions…")
        self.win.translation_row.set_subtitle(self.stream_name + " · Listening")

    def change_language(self, *_):
        if self.stream:
            self.settings()
            self.win.translation_row.set_subtitle(self.stream_name + " · New phrases only")

    def clear_live(self):
        if self.stream:
            self.session += 1
            self.pending.clear()
            if self.mirror:
                self.source.set_text("")
                self.result.set_text("")

    def caption(self, text, index=None, musical=False):
        if self.stream and text.strip() and not text.startswith("[Audio skipped"):
            if len(self.pending) >= 40:
                self.translation_error("Translation fell behind. Original captions are still available.")
                return
            self.pending.append((text, index, musical, current(self.language)))
            self.drain()

    def drain(self):
        if self.job or not self.stream or not self.pending:
            return
        session, cfg = self.session, self.stream
        text, index, musical, language = self.pending.popleft()
        translator = self.translator
        if index is not None:
            self.win.translation_row.set_subtitle(self.stream_name + " · Translating…")

        def translate(job, _):
            if translator:
                answer = translator.translate(text, language)
            else:
                prompt = f"Translate into {language}. Return only the translation."
                answer = respond(job, *cfg, text, prompt)
            return " ".join(answer.split())

        def done(translated):
            if session != self.session:
                return
            if self.mirror:
                for buf, value in [(self.source, text), (self.result, translated)]:
                    buf.insert(buf.get_end_iter(), value + "\n")
            if index is not None:
                self.win.translated_caption(index, translated, musical)
                self.win.translation_row.set_subtitle(self.stream_name + " · Listening")
        self.start("Translating…", translate, done, True)

    def archive(self,action):
        term = self.term.get_text().strip()
        if action=="Delete":
            if term.lstrip("#").isdigit():
                self.confirm("Delete local entry?", "Remove entry "+term+" from the index. Audio files stay intact.",
                             "Delete",lambda:self.start("Deleting…",lambda *_:library("Delete",term.lstrip("#"))))
            else:
                self.status.set_text("Enter the entry number to delete.")
            return
        if action.startswith("Save"):
            data = read(self.source if action=="Save source" else self.result)
            self.start("Saving locally…",lambda *_:library("Save",term,data),self.status.set_text)
        elif action=="Open":
            self.start("Opening…",lambda *_:library("Open",term.lstrip("#")),self.source.set_text)
        else:
            self.start("Searching…",lambda *_:library("Search",term))

    def add_track(self):
        title, track = self.term.get_text().strip(), self.path
        if not track or track.suffix.lower() in (".txt", ".srt", ".lrc"):
            self.status.set_text("Open an audio or video file first.")
            return
        self.start("Adding track…", lambda *_: playlist(title, track), self.status.set_text)

    def export_playlist(self):
        title = self.term.get_text().strip()
        self.start("Loading playlist…", lambda *_: playlist(title),
                   lambda data: self.save_as(data, ".m3u8"))

    def save(self):
        data = read(self.result)
        if not data:
            self.status.set_text("No result to save.")
            return
        self.save_as(data, ".lrc" if data.startswith("[00:") else ".txt")

    def save_as(self, data, extension):
        name = f"Grabber-AI-{datetime.now():%Y-%m-%d_%H-%M-%S}{extension}"
        def chosen(dlg,res):
            path = self.win.selection(dlg.save_finish,res)
            if path:
                try:
                    suffix = path.suffix.lower()
                    if extension != ".m3u8" and suffix in (".txt", ".lrc"):
                        suffix_to_save = suffix
                    else:
                        suffix_to_save = extension
                    path = save_snapshot(path, suffix_to_save, data)
                    self.status.set_text(f"Saved {path.name}")
                except (ValueError,OSError) as exc:
                    self.status.set_text(str(exc))
        Gtk.FileDialog(title="Export playlist" if extension==".m3u8" else "Save result as TXT or LRC", initial_name=name).save(self.win,None,chosen)

    def manage(self, action):
        name = current(self.modules)
        model = self.ollama_name.get_text().strip()
        token = self.token.get_text() if name=="Speakers" else ""
        if action=="List" and name!="Ollama":
            self.inventory()
            return
        def launch():
            def work(job,_):
                if name=="Ollama":
                    return ollama("Download" if action=="Install" else action,model)
                return module(job,name,action,token=token)
            self.start(action+" · "+name,work,self.status.set_text)
        if action=="Remove":
            self.confirm("Remove "+(model if name=="Ollama" else name)+"?",
                         "This deletes the installed module or Ollama model from this computer.","Remove",launch)
        else:
            launch()
