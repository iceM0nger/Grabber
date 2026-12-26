# Grabber changelog

Each release lists user-visible changes, newest first. Versions follow
[Semantic Versioning](https://semver.org/). Dates use YYYY-MM-DD.

## [0.62.0] - 2026-12-26

### Added

- Choose Original, Translation or Both for live captions in eight target languages. Save the visible lines to TXT or export both languages with matching LRC timestamps.

## [0.61.0] - 2026-12-24

### Added

- Animated icons in FrostLion Task Manager 0.2.0, with a settings page for the switch, mode, speed and each application.

## [0.60.3] - 2026-12-23

### Changed

- Enlarge FrostLion window previews and scroll long single-line titles beneath them on hover or keyboard focus.

## [0.60.2] - 2026-12-23

### Fixed

- Keep live window previews visible while connecting to KDE PipeWire and enlarge the thumbnails in FrostLion Task Manager.

## [0.60.1] - 2026-12-23

### Fixed

- Show individual FrostLion window previews and keep activation and close requests tied to the selected window when groups change.

## [0.60.0] - 2026-12-23

### Added

- Keep multiple selectable audio tracks in one video, with the primary track first and optional language labels.

## [0.59.4] - 2026-12-23

### Changed

- Search the installed yt-dlp options, edit arguments and run them inside Grabber or in a terminal.

## [0.59.3] - 2026-12-23

### Changed

- Show download progress, remember the destination and send completed files to playback or transcription.

## [0.59.2] - 2026-12-23

### Changed

- Choose playlist ranges, clip times, subtitles, thumbnails and chapter metadata.

## [0.59.1] - 2026-12-23

### Changed

- Export a selected audio track in its original format or as MP3, M4A, Opus, FLAC or WAV with an MP3 encoder fallback.

## [0.59.0] - 2026-12-23

### Added

- Inspect video links, select individual video and audio tracks, and merge compatible tracks with FFmpeg.

## [0.58.1] - 2026-12-23

### Changed

- Use Pala for system package checks and offer a confirmed full system upgrade in Konsole or Ghostty.

## [0.58.0] - 2026-12-23

### Added

- Make the animated header taller and anchor the Audio Grabber and Video Grabber tabs to its bottom edge.

## [0.57.0] - 2026-12-22

### Added

- Restore previous private tools, models and AI environments from Updates.

## [0.56.0] - 2026-12-22

### Added

- Build official Whisper releases from Updates using the selected compilation settings.

## [0.55.0] - 2026-12-22

### Added

- Update private AI engine dependencies in isolated environments and test them with local models.

## [0.54.0] - 2026-12-22

### Added

- Check local model fingerprints and reuse matching files from mounted storage before downloading changes.

## [0.53.0] - 2026-12-22

### Added

- Update FFmpeg, FFplay and FFprobe together from CachyOS or build a Development snapshot.

## [0.52.0] - 2026-12-22

### Added

- Switch yt-dlp between Stable, Nightly and Master with verified GitHub downloads.

## [0.51.0] - 2026-12-22

### Added

- Compare installed and available versions in Settings → Updates and open the system package manager for CachyOS updates.

## [0.50.0] - 2026-12-22

### Added

- Show file details with ffprobe and preview downloaded or opened files with ffplay.

## [0.49.0] - 2026-12-22

### Added

- Download one video URL at a time from Video Grabber with folder selection and cancellation.

## [0.48.0] - 2026-12-22

### Added

- Use private yt-dlp and FFmpeg tools from Grabber’s tools folder, including system audio capture and conversion.

## [0.47.0] - 2026-12-22

### Added

- Add Video Grabber beside Audio Grabber in the header with screen, window and region recording through KDE Spectacle.

## [0.46.1] - 2026-12-21

### Fixed

- Follow the latest live caption after text wraps or resizes, with a ↓ Latest button when reading earlier lines.

## [0.46.0] - 2026-12-21

### Added

- Highlight sustained tones with timestamps for checking potentially masked speech.

## [0.45.0] - 2026-12-21

### Added

- Ask Gemma questions about a clip directly, replay it and clear it from memory.

## [0.44.0] - 2026-12-21

### Added

- Compare Whisper and Gemma independently on 20 seconds of local system audio or a selected file.

## [0.43.0] - 2026-12-21

### Added

- Add maximize, full screen and keep-above controls to the FrostLion task menu.

## [0.42.2] - 2026-12-21

### Fixed

- Open the FrostLion task menu outside the panel and size it to the visible actions.

## [0.42.1] - 2026-12-21

### Fixed

- Return AI to the workspace beside Captions and Files.

## [0.42.0] - 2026-12-21

### Added

- Add a Lyrics toggle for musical notes on live captions and TXT and LRC exports.

## [0.41.1] - 2026-12-21

### Fixed

- Retry runaway caption repetitions and retain short refrains and truncated live previews.

## [0.41.0] - 2026-12-21

### Added

- Lock live captions to the chosen spoken language or keep a stable automatic detection, with mixed-language mode available.

## [0.40.0] - 2026-12-21

### Added

- Put AI Studio in the main header and keep page controls above scrolling settings.

## [0.39.1] - 2026-12-21

### Fixed

- Load local Mistral chat with the installed llama-cpp-python runtime and close it after each request.

## [0.39.0] - 2026-12-21

### Added

- Use the local .grabber folder for private settings, logs and AI environments when present, with Whisper builds in runtimes.

## [0.38.0] - 2026-12-21

### Added

- Prefer project-local AI models before checking shared drives or downloading weights.

## [0.37.0] - 2026-12-21

### Added

- Include Speakers in automatic setup when a complete local Pyannote snapshot is available, without requiring another login.

## [0.36.0] - 2026-12-21

### Added

- Run queued AI module setup once at startup and continue installing other modules if one fails.

## [0.35.0] - 2026-12-21

### Added

- Check the ai and Ai-DATA mounts before module downloads and reuse shared Mistral, HTDemucs and compatible Hugging Face weights in place.

## [0.34.0] - 2026-12-21

### Added

- Group local tracks by playlist name and export M3U8 playlists.

## [0.33.0] - 2026-12-21

### Added

- Save and search a local transcript library.

## [0.32.0] - 2026-12-21

### Added

- Look up artist, track and album using an opt-in AcoustID fingerprint.

## [0.31.0] - 2026-12-21

### Added

- Estimate tempo and classify instruments and sounds in the first two minutes.

## [0.30.0] - 2026-12-21

### Added

- Label speaker turns with the optional Speakers module.

## [0.29.0] - 2026-12-21

### Added

- Translate text side by side and stream completed captions to local Ollama or llama.cpp.

## [0.28.0] - 2026-12-21

### Added

- Generate summaries, offline highlights and lyric reviews.

## [0.27.0] - 2026-12-21

### Added

- Ask Snippy about transcripts locally or confirm individual requests to online providers.

## [0.26.0] - 2026-12-21

### Added

- Compare original and vocal lyrics and recover lines in empty time ranges.

## [0.25.0] - 2026-12-21

### Added

- Separate vocals into a WAV file and transcribe isolated singing.

## [0.24.0] - 2026-12-21

### Added

- Install and remove isolated AI modules, with GPU memory checks and CPU fallback.

## [0.23.0] - 2026-12-21

### Added

- Export timed Whisper lines as LRC and editable results as UTF-8 text.

## [0.22.0] - 2026-12-21

### Added

- Add an AI workspace for local file transcription, caption import and 20-second system audio samples.

## [0.21.0] - 2026-12-21

### Added

- Show the audio and AI processing diagram in scrollable Help.

## [0.20.2] - 2026-12-21

### Fixed

- Allow Whisper to include musical notes such as ♪ and ♫ in live captions and exports. Refresh older caption helpers without rebuilding CUDA libraries.

## [0.20.1] - 2026-12-21

### Fixed

- Keep live passages when a later Whisper result is blank or drops a run of words. Commit continuous audio more frequently and preserve queued audio across input gaps.

## [0.20.0] - 2026-12-21

### Added

- Save live captions, including the current line, as UTF-8 plain text or timestamped LRC lyrics. Clear resets the lyrics timer.

## [0.19.1] - 2026-12-21

### Fixed

- Use native Plasma task tooltips outside the panel so labels no longer cover application icons. Update unmodified FrostLion Task Manager 0.1.0 installations to 0.1.1 without changing pins.

## [0.19.0] - 2026-12-21

### Added

- Register FrostLion Task Manager as an optional Plasma 6 alternative with imported pins, draggable icons, grouped windows and an integrated Grabber level meter.

## [0.18.0] - 2026-12-21

### Added

- Add Grabber Live, a clickable Plasma 6 panel widget that animates six bars from the system audio level even when Grabber is minimized.

## [0.17.0] - 2026-12-21

### Added

- Clear the live caption box beside Pause without losing saved transcripts, reloading Whisper or restoring old speech.

## [0.16.0] - 2026-12-21

### Added

- Send audio-reactive window icons to the taskbar at eight frames per second, including while minimized, on desktops that display live window icons.

## [0.15.0] - 2026-12-21

### Added

- Pause and resume transcription from the active tab. Captions keep visible text and skip paused speech. File jobs and their queue resume in place. Recording continues independently.

## [0.14.0] - 2026-12-21

### Added

- Increase the main waveform height from 116 to 148 pixels and widen the bars while keeping all 120 segments distinct.

## [0.13.0] - 2026-12-21

### Added

- Animate the six glass header icon bars in response to system audio, respecting reduced motion.

## [0.12.0] - 2026-12-21

### Added

- Increase the main system audio visualizer height from 96 to 116 pixels.

## [0.11.0] - 2026-12-21

### Added

- Animate a layered cyan-to-violet waveform behind the header, with audio-driven motion, matching app icon and refreshed typography.

## [0.10.0] - 2026-12-21

### Added

- Add a KDE launcher with a glass waveform icon. Register it on first launch so Grabber can be pinned and opened without a terminal.

## [0.9.0] - 2026-12-21

### Added

- Store settings, rotating logs, cache and new Whisper builds in ~/.config/grabber-and-more. Import previous preferences and retain access to existing builds.

## [0.8.0] - 2026-12-21

### Added

- Group recording, format, output folder and silence splitting under the Audio Grabber header tab. The waveform, captions and file transcription stay available independently.

## [0.7.0] - 2026-12-21

### Added

- Build and test Whisper from Settings with GPU detection, automatic CUDA target selection, Vulkan and CPU options, build logs and rollback. Live captions show the active backend.

## [0.6.1] - 2026-12-21

### Fixed

- Prevent debugger output from appearing as captions, skip the incompatible bundled CUDA build on RTX 50-series GPUs and retry failed captions on CPU.

## [0.6.0] - 2026-12-21

### Added

- Redesigned Grabber with a dark studio interface, a cyan-to-violet waveform, always-visible recording controls and separate Captions, Capture and Files tabs.

## [0.5.1] - 2026-12-21

This is the first documented Grabber release. It covers the features already
present when version tracking began.

### Added

- Record system audio in FLAC or WAV with a live waveform and level meter.
- Save individual tracks automatically using adjustable silence and duration thresholds.
- Display live captions even when recording is off.
- Select separate Whisper models for live captions and files. Large V3 Turbo
  and Large V3 are the respective defaults when installed.
- Transcribe audio and video files locally and save transcripts beside recordings.
- Adjust window opacity in Settings and find the application ID in Help.
- Restore window size, maximized state and opacity on launch.

### Changed

- Renamed Audio Grabber to Grabber and the launcher to `grabber.py`.
- Moved the interface to GTK4 and Libadwaita.
- Replaced repeated transcription of the entire recording with a continuous
  audio stream and a persistent Whisper worker.
- Prefer the bundled Whisper runtime and models when available.

### Fixed

- Live captions continue updating after the first successful transcription.
- Existing Audio Grabber window settings carry over to Grabber.
