<div align="center">
  <img src="io.github.snippy.Grabber.png" width="100" alt="Grabber and MORE ... app icon">
  <h1>Grabber and MORE ...</h1>
  <p>Record Linux desktop audio, translate live captions and combine the video and audio tracks you choose.</p>
  <p><a href="#video-grabber-update">Video Grabber update</a> · <a href="#features">Features</a> · <a href="#live-translation">Live translation</a> · <a href="#get-started">Get started</a> · <a href="#gallery">Gallery</a> · <a href="CHANGELOG.md">Changelog</a> · <a href="#contributors">Contributors</a> · <a href="THANKS.md">Credits</a> · <a href="frostlion-taskmanager/">FrostLion Task Manager</a></p>
  <a href="docs/screenshots/audio.png"><img src="docs/screenshots/audio.png" width="620" alt="Grabber showing the live system output meter and scrolling captions"></a>
</div>

## Video Grabber update

**December 30, 2026 · Development preview v0.67.1**  
The code on `main` is still v0.62.0 and uses KDE Spectacle for screen recording. These changes are in the local development build.

- **Keep the preview moving.** Pressing **Record video** now starts a separate recorder on the existing PipeWire feed. This fixes the freeze that could leave you with a single frame.
- **Save without a prompt.** Choose a screen, window or region, then click **Record video**. **Stop & Save** finishes a timestamped MKV in your Videos folder. Existing files are preserved. Preview recordings are video-only H.264 at 30 fps.
- **Spot a stalled capture.** The timer counts recorded frames. If frames stop arriving, the preview shows **STALLED**. A one-frame clip stays marked as partial.
- **Inspect YouTube tracks while watching.** Compare format IDs, codecs, bitrates and HDR information in the preview. Switch video streams and select audio tracks before downloading.

The development build also adds **Argent Pulse 2**. Click its mirrored bass visualizer to go fullscreen and press **Esc** to return.

## Contributors

<table align="center">
<tr>
<td align="center" width="210"><a href="https://github.com/iceM0nger"><img src="https://avatars.githubusercontent.com/u/11286566?v=4" width="88" alt="iceM0nger"><br><strong>iceM0nger</strong></a><br>Founder &amp; project lead<br><sub>Creator of Grabber and MORE ...</sub></td>
<td align="center" width="210"><a href="docs/avatars/snippy.webp"><img src="docs/avatars/snippy.webp" width="88" alt="Snippy, the arctic fox"><br><strong>Snippy</strong></a><br>AI code &amp; design<br><sub>ChatGPT · OpenAI</sub></td>
<td align="center" width="210"><a href="docs/avatars/claude.webp"><img src="docs/avatars/claude.webp" width="88" alt="Claude, the amber star"><br><strong>Claude</strong></a><br>AI development<br><sub>Anthropic</sub></td>
</tr>
</table>

## Live translation

Follow speech in its original language, read a translation, or compare the two as you listen. In **Captions → Show**, pick a view and a target language.

| Original | Translation | Both |
| --- | --- | --- |
| Hello, how are you today? | Здравейте, как сте днес? | Hello, how are you today?<br>Здравейте, как сте днес? |

Grabber translates each phrase after Whisper finishes it. In **Both**, the translation appears in teal beneath the original, even if the speaker has already moved on. Switching to **Original** stops translation and keeps the transcript.

**Target languages** · Bulgarian, English, Russian, German, French, Spanish, Italian and Japanese. Changing the target affects new phrases.

## Features

Available in [v0.62.0](CHANGELOG.md) on `main`.

| Workspace | What you can do |
| --- | --- |
| **Audio Grabber** | Watch the level meter, record system output, split on silence or save a segment while recording continues. |
| **Captions** | Follow speech without saving a recording. Lock the detected language, choose one yourself or allow switching. Pause, clear, scroll back and jump to the latest line. |
| **Live translation** | Translate locally with the on-device Chat module, Ollama or llama.cpp. Choose Original, Translation or Both. |
| **Caption exports** | Save the visible languages as plain TXT or timed LRC. In Both, each pair shares the same audio timestamp. |
| **Lyrics and files** | Add ♪ markers and transcribe a recording or imported media file with a separate Whisper model. LRC times are approximate. |
| **Video Grabber** | Inspect a URL, compare codecs and bitrates, pick a video stream and one or more audio streams, then merge with FFmpeg. Export just the audio, trim a clip or include subtitles and chapters. |
| **Screen recording** | Hand a screen, window or rectangular region to KDE Spectacle for recording and saving. |
| **AI** | Compare a Whisper transcript with Gemma listening to the same 20 seconds. Translate, summarize, isolate vocals, identify sounds or label speaker turns with optional modules. |
| **Settings** | Check tool and model versions, switch yt-dlp between Stable, Nightly and Master, and choose CachyOS or development FFmpeg builds. Restore a previous copy where available. |
| **KDE Plasma 6** | Use the optional animated panel icon or [FrostLion Task Manager](frostlion-taskmanager/). Hover over grouped windows to see large previews where permitted. Activate or request closure of one window even when its preview is unavailable. |

## Get started

Grabber is developed on CachyOS with KDE Plasma and Wayland. For the recorder, install Python 3, GTK 4, Libadwaita, PyGObject, Pycairo, FFmpeg and the PulseAudio client tools. Use a running PulseAudio server or PipeWire with PulseAudio compatibility.

On a CachyOS installation with Pala, run the following in a terminal.

```sh
pala -S git python gtk4 libadwaita python-gobject python-cairo ffmpeg libpulse
git clone https://github.com/iceM0nger/Grabber-and-MORE.git
cd Grabber-and-MORE
python3 grabber.py
```

Launch as your regular desktop user. The first run registers a launcher pointing to this checkout. Keep the folder in its long-term location.

- **Record audio** — Play something, check that the meter moves, choose a format and folder, then press **Record**. Grabber monitors system output while open. Captions can run independently of recording.
- **Enable captions** — Open **Settings → Updates** and check for updates. Install a Whisper model before building the Whisper engine so it can test the build. Start with Base EN for English or choose Large V3 Turbo for multilingual captions. Install Git, GCC, CMake and Ninja for local builds. Restart to refresh the model list.
- **Translate live** — Install **Chat** under **AI → Modules and downloads**, select **On device**, then choose **Both** or **Translation** in Captions. With the Mistral runtime, Grabber uses Gemma E4B when installed. Otherwise it uses the Chat model. You can also select a local Ollama or llama.cpp server in AI. Live translation excludes cloud providers. Check important wording against the original.
- **Choose video tracks** — Install yt-dlp and Deno. Paste a URL you have permission to download and click **Inspect**. For multiple languages try MKV, select a video and the audio tracks you want, then choose **Merge & save**. Only use advanced command options you trust.
- **Try local AI** — Install uv, then open **AI → Modules and downloads**. Install only the modules you need. [Speaker diarization](https://huggingface.co/pyannote/speaker-diarization-community-1) requires accepting the model terms. Model weights and third-party executables are separate downloads.

Settings, logs and cache normally live in `~/.config/grabber-and-more/`. A checkout with a `.grabber/` directory uses portable storage. Local processing is available offline after setup. Remote providers receive the input you submit, and online fingerprint lookups send a fingerprint to AcoustID.

## Gallery

These are captures of the GTK application with a simulated meter, sample captions and example media. Select any image to see it at full size.

| Split recordings on silence | Transcribe an existing file |
| --- | --- |
| [![Threshold, silence duration and minimum segment controls](docs/screenshots/silence.png)](docs/screenshots/silence.png) | [![Files tab with model and transcript location](docs/screenshots/files.png)](docs/screenshots/files.png) |
| **Pick video and multiple audio tracks** | **Extract audio from a time range** |
| [![MP4 video and two audio streams selected for MKV](docs/screenshots/tracks.png)](docs/screenshots/tracks.png) | [![Clip boundaries and subtitle settings](docs/screenshots/clips.png)](docs/screenshots/clips.png) |
| **Compare speech and audio models** | **Check tools and models** |
| [![Listen with Snippy and audio processing tools](docs/screenshots/studio.png)](docs/screenshots/studio.png) | [![Update channels and per-tool actions](docs/screenshots/updates.png)](docs/screenshots/updates.png) |

<details>
<summary>Inside Help · How audio moves through Grabber</summary>

![Built-in processing diagram from system audio through Whisper and optional AI tools](docs/screenshots/help.png)

</details>

## Development

Run `python3 release.py check` to verify version metadata, `python3 -m unittest` for Python tests and `qmltestrunner -input tests/qml` for the Plasma component. To refresh the gallery with Xvfb installed, run the following from the checkout.

```sh
GDK_BACKEND=x11 xvfb-run -a -s '-screen 0 1600x1400x24' python3 docs/capture.py
```

[Report a bug](https://github.com/iceM0nger/Grabber-and-MORE/issues/new) with the Grabber version, desktop session and steps to reproduce. Remove private media, tokens and personal paths before sharing diagnostics.

[Meet the contributors and projects behind Grabber →](THANKS.md)
