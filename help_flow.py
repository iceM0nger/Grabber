"""Accessible native GTK audio flow. Positions are eighths of the grid."""
from gi.repository import Gtk

ROWS = (
    ((2, 4, "System audio"),),
    ((2, 4, "Grabber audio engine"),),
    ((0, 4, "Original recording"), (4, 4, "Vocal isolation")),
    ((4, 4, "Whisper transcription"),),
    ((2, 4, "AI processing"),),
    ((0, 2, "Translation"), (2, 2, "Lyrics and timing"),
     (4, 2, "Ask Snippy"), (6, 2, "Summaries")),
)
LINKS = ((4, (4,)), (4, (2, 6)), (6, (6,)), (6, (4,)), (4, (1, 3, 5, 7)))


def connect_rows(area, cr, width, height, links):
    start, ends = links
    unit, mid = width / 8, height / 2
    cr.set_line_width(1.6)
    cr.set_source_rgba(.36, .8, .91, .9)
    cr.move_to(start * unit, 0)
    cr.line_to(start * unit, mid)
    cr.move_to(min(start, *ends) * unit, mid)
    cr.line_to(max(start, *ends) * unit, mid)
    for end in ends:
        x = end * unit
        cr.move_to(x, mid)
        cr.line_to(x, height-2)
        cr.move_to(x-4, height-6)
        cr.line_to(x, height-2)
        cr.line_to(x+4, height-6)
    cr.stroke()


def diagram():
    grid = Gtk.Grid(column_homogeneous=True, hexpand=True, css_classes=["audio-flow"])
    for i, nodes in enumerate(ROWS):
        for col, span, name in nodes:
            label = Gtk.Label(label=name, wrap=True, justify=Gtk.Justification.CENTER,
                              margin_start=3, margin_end=3)
            label.add_css_class("hub" if i in (1, 4) else "node")
            grid.attach(label, col, i*2, span, 1)
        if i < len(LINKS):
            lines = Gtk.DrawingArea(content_height=26, can_target=False)
            lines.set_draw_func(connect_rows, LINKS[i])
            grid.attach(lines, 0, i*2+1, 8, 1)
    return grid
