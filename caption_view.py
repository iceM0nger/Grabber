"""Keep one tagged buffer so switching modes preserves both languages."""
MODES = ("Original", "Translation", "Both")


class CaptionView:
    def __init__(self, buffer, timing):
        self.buffer = buffer
        self.timing = timing
        self.original = buffer.create_tag("spoken")
        self.translation = buffer.create_tag("translated", foreground="#59dfda")
        self.show("Original")

    def show(self, mode):
        self.mode = mode
        self.original.props.invisible = mode == "Translation"
        self.translation.props.invisible = mode == "Original"

    def insert(self, index, text):
        # Completed translations arrive serially. Insert before any later
        # originals or changing Whisper preview, even if several arrived first.
        done = self.timing.translated
        if index in done or index >= len(self.timing.starts):
            return 0
        row = index + 1 + len(done)
        ok, pos = self.buffer.get_iter_at_line(row)
        if not ok:
            return 0
        done.add(index)
        self.buffer.insert_with_tags(pos, text + "\n", self.translation)
        return len(text) + 1
