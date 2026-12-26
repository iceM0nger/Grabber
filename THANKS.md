# Thank you

Grabber started with a simple wish to capture what was playing on a Linux desktop. The meter, the first line of captions and the finished file each depend on work by other people. Thank you to the maintainers, researchers, translators, packagers and testers behind these projects.

## Grabber contributors

- **[iceM0nger](https://github.com/iceM0nger)** created Grabber and leads its development.
- **Snippy (ChatGPT)** helped shape Grabber’s identity, design the interface and develop features such as live captions and translation.
- **Claude** also contributed to Grabber’s development alongside iceM0nger and Snippy.

## From the desktop to a file

- [PipeWire](https://pipewire.org/) and [PulseAudio](https://www.freedesktop.org/wiki/Software/PulseAudio/) provide the audio plumbing, monitor sources, Pulse compatibility and tools such as pactl.
- [FFmpeg](https://ffmpeg.org/) makes recording, conversion, clipping and merging possible. Special thanks to the teams behind **ffmpeg**, **ffprobe** for inspecting streams and **ffplay** for playback, and to [SDL](https://libsdl.org/) for playback support.
- [yt-dlp](https://github.com/yt-dlp/yt-dlp) gives the track picker its format information and handles downloads. Thank you also to [EJS](https://github.com/yt-dlp/ejs), [Deno](https://deno.com/) and the maintainers of the nightly and master builds.
- [KDE Spectacle](https://apps.kde.org/spectacle/) handles screen, window and region recording.
- [Chromaprint and fpcalc](https://github.com/acoustid/chromaprint), [AcoustID](https://acoustid.org/) and [MusicBrainz](https://musicbrainz.org/) connect audio fingerprints with recording information.

Optional FFmpeg builds draw on [x264](https://www.videolan.org/developers/x264.html), [x265](https://www.videolan.org/developers/x265.html), [Opus](https://opus-codec.org/), [LAME](https://lame.sourceforge.io/), [Vorbis](https://xiph.org/vorbis/), [libass](https://github.com/libass/libass), [GnuTLS](https://www.gnutls.org/), [dav1d](https://code.videolan.org/videolan/dav1d), [nv-codec-headers](https://github.com/FFmpeg/nv-codec-headers) and NVIDIA NVENC and NVDEC. Availability depends on the build.

## Captions, listening and local models

| Project | What it contributes |
| --- | --- |
| [OpenAI Whisper](https://github.com/openai/whisper), [whisper.cpp](https://github.com/ggml-org/whisper.cpp), [GGML](https://github.com/ggml-org/ggml) and [Georgi Gerganov’s model collection](https://huggingface.co/ggerganov/whisper.cpp) | Speech recognition for live captions and files, including Base English, Large V3 and Turbo |
| [Google Gemma](https://ai.google.dev/gemma) and [LM Studio Community](https://huggingface.co/lmstudio-community/gemma-4-E4B-it-GGUF) | The audio model and projector for Listen with Snippy |
| [Mistral AI](https://mistral.ai/), [Maziyar Panahi](https://huggingface.co/MaziyarPanahi/Mistral-7B-Instruct-v0.3-GGUF) and [Qwen](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct) | Local instruction models and quantized weights for text tasks |
| [Demucs](https://github.com/facebookresearch/demucs) and [set-soft](https://huggingface.co/set-soft/audio_separation) | HTDemucs vocal separation and converted weights |
| [MIT Audio Spectrogram Transformer](https://huggingface.co/MIT/ast-finetuned-audioset-10-10-0.4593) and [Google AudioSet](https://research.google.com/audioset/) | Sound and instrument classification |
| [pyannote.audio](https://github.com/pyannote/pyannote-audio) and [Community-1](https://huggingface.co/pyannote/speaker-diarization-community-1) | Estimating when different speakers take turns |

Thanks to [Hugging Face](https://huggingface.co/) for the Hub, Transformers and Safetensors, and to [PyTorch and TorchAudio](https://pytorch.org/), [NumPy](https://numpy.org/), [SciPy](https://scipy.org/), [SoundFile](https://github.com/bastibe/python-soundfile) and [libsndfile](https://libsndfile.github.io/libsndfile/) for the computation and audio I/O.

[llama.cpp](https://github.com/ggml-org/llama.cpp), [llama-cpp-python](https://github.com/abetlen/llama-cpp-python) and [Ollama](https://ollama.com/) make on-device inference accessible. Thanks also to [OpenAI](https://platform.openai.com/), [Anthropic](https://www.anthropic.com/) and [Google Gemini](https://ai.google.dev/) for the optional remote APIs.

## The interface and desktop

- [Python](https://www.python.org/), [PyGObject](https://pygobject.gnome.org/), [GTK 4](https://www.gtk.org/), [Libadwaita](https://gnome.pages.gitlab.gnome.org/libadwaita/), GLib, GIO, GDK, GSK and Pango power the interface. [Cairo and Pycairo](https://www.cairographics.org/) draw the animated meter and header.
- [KDE Plasma](https://kde.org/plasma-desktop/), KWin, TasksModel, Kirigami, KPackage, KPipeWire, [Qt Quick and QML](https://doc.qt.io/qt-6/qtquick-index.html), [Wayland](https://wayland.freedesktop.org/) and [D-Bus](https://www.freedesktop.org/wiki/Software/dbus/) make FrostLion's panel controls, live levels and permitted previews possible.
- Thanks to [Qt Test](https://doc.qt.io/qt-6/qttest-index.html) and Qt Quick Test for the window tests, and to [X.Org](https://www.x.org/) for Xvfb, which lets us photograph the real interface in an isolated display.

## Building and maintaining Grabber

Thanks to [Arch Linux](https://archlinux.org/), [CachyOS](https://cachyos.org/), Pala, [Konsole](https://konsole.kde.org/), [Ghostty](https://ghostty.org/) and [Distrobox](https://distrobox.it/) for the development and update environment.

[Git](https://git-scm.com/), [GitHub](https://github.com/), [uv](https://github.com/astral-sh/uv), [GCC](https://gcc.gnu.org/), [GNU Make](https://www.gnu.org/software/make/), [CMake](https://cmake.org/), [Ninja](https://ninja-build.org/), pkg-config, [NASM](https://www.nasm.us/), [Vulkan](https://www.vulkan.org/), [Shaderc](https://github.com/google/shaderc) and [NVIDIA CUDA](https://developer.nvidia.com/cuda-toolkit) support source builds, hardware detection and updates.

Finally, thank you to everyone who tests accents, missing captions, unusual track combinations and grouped windows. A report that includes the exact steps makes the next fix possible.

Each project, service and model retains its own terms. Acknowledgment does not imply endorsement. Please review the applicable terms before downloading or redistributing weights or binaries.

[Back to Grabber](README.md)
