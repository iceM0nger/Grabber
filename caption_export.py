"""UTF-8 snapshots of the live caption box, independent of file transcription."""
import time


class CaptionTiming:
    def __init__(self):
        self.reset()

    def reset(self):
        self.translated = set()
        self.origin = time.monotonic()
        self.starts = []
        self.pending = None

    def update(self, text, started, final):
        if not text:
            self.pending = None
            return
        if self.pending is None:
            self.pending = max(0, round((started - self.origin) * 100))
        if final:
            self.commit()

    def commit(self):
        if self.pending is not None:
            self.starts.append(self.pending)
            self.pending = None

    def lyrics(self, text, mode="Original"):
        stamps = self.starts.copy()
        if self.pending is not None:
            stamps.append(self.pending)
        # Both rows of a translated pair use the original audio timestamp.
        stamps = [stamp for i, stamp in enumerate(stamps)
                  for _ in range(int(mode != "Translation") +
                                 int(mode != "Original" and i in self.translated))]
        lines = text.split("\n")
        if lines and not lines[-1]:
            lines.pop()
        output = []
        for stamp, line in zip(stamps, lines, strict=True):
            minutes, rest = divmod(stamp, 6000)
            seconds, fraction = divmod(rest, 100)
            output.append(f"[{minutes:02d}:{seconds:02d}.{fraction:02d}]{line}\n")
        return "".join(output)


def save_snapshot(path, extension, content):
    # A name edited after the chooser's overwrite check must never clobber a file.
    if not path.suffix:
        path = path.with_suffix(extension)
        mode = "x"
    elif path.suffix.lower() == extension:
        mode = "w"
    else:
        raise ValueError(f"Choose a filename ending in {extension}.")
    with path.open(mode, encoding="utf-8") as out:
        out.write(content)
    return path
