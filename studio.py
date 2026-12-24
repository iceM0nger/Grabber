"""Cairo artwork for Grabber's audio monitor."""
import cairo
import math


def spectrum(width):
    ink = cairo.LinearGradient(0, 0, width, 0)
    ink.add_color_stop_rgb(0, .23, .95, .88)
    ink.add_color_stop_rgb(.42, .25, .79, 1)
    ink.add_color_stop_rgb(.76, .52, .55, 1)
    ink.add_color_stop_rgb(1, .84, .54, 1)
    return ink


def draw_mark(area, cr, width, height):
    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    cr.set_line_width(width * .108)
    cr.set_source(spectrum(width))
    for i, size in enumerate((.21, .53, .88, .43, .67, .25)):
        x = width * (.08 + .168 * i)
        cr.move_to(x, height * (.5 - size / 2))
        cr.line_to(x, height * (.5 + size / 2))
    cr.stroke()


def draw_monitor(cr, width, height, history):
    mid = height / 2
    step = width / len(history)
    # The grid stays still as the recent audio levels scroll past.
    cr.set_line_width(1)
    cr.set_source_rgba(.46, .74, 1, .105)
    for i in range(1, 16):
        x = int(width * i / 16) + .5
        cr.move_to(x, 0)
        cr.line_to(x, height)
    for i in range(1, 6):
        y = int(height * i / 6) + .5
        cr.move_to(0, y)
        cr.line_to(width, y)
    cr.stroke()
    ink = spectrum(width)
    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    for i, level in enumerate(history):
        x = (i + .5) * step
        amplitude = max(.3, math.sqrt(level) * max(0, mid - 5))
        cr.move_to(x, mid - amplitude)
        cr.line_to(x, mid + amplitude)
    bars = cr.copy_path()
    cr.new_path()
    # Draw a soft halo and a sharp core from exactly the same samples.
    for scale, alpha in ((1.85, .045), (1.1, .11), (.70, 1)):
        cr.push_group()
        cr.set_source(ink)
        cr.set_line_width(max(1, min(10, step * scale)))
        cr.append_path(bars)
        cr.stroke()
        cr.pop_group_to_source()
        cr.paint_with_alpha(alpha)


def draw_ribbon(cr, width, height, seconds, energy):
    """Project a flowing wire surface, drawing the far edge first."""
    if width <= 0 or height <= 0:
        return
    backdrop = cairo.LinearGradient(0, 0, width, height)
    backdrop.add_color_stop_rgba(0, .02, .10, .17, .85)
    backdrop.add_color_stop_rgba(.55, .045, .09, .22, .82)
    backdrop.add_color_stop_rgba(1, .14, .06, .23, .86)
    cr.set_source(backdrop)
    cr.paint()
    samples = max(60, min(200, width // 6))
    # Each row has a different scale, phase and velocity. Nearer rows
    # cover more screen space and catch more light along their edge.
    for layer in range(16):
        z = layer / 15
        scale = .65 + .35 * z
        phase = seconds * (.75 + .28 * z) + z * 2.45
        amplitude = scale * (.19 + .15 * energy)
        for i in range(samples + 1):
            u = i / samples
            x = (u - .5) / scale
            swell = math.sin(10 * x - phase) + .36 * math.sin(21 * x + phase * .68)
            y = .37 + .31 * z + amplitude * swell
            cr.line_to(u * width, y * height)
        ink = cairo.LinearGradient(0, 0, width, 0)
        alpha = .12 + .23 * z
        if layer in (0, 15):
            alpha += .29
        for offset, rgb, strength in (
            (0, (.2, 1, .87), .24), (.22, (.18, .98, .93), .66),
            (.4, (.16, .69, 1), 1), (.68, (.47, .47, 1), 1),
            (.83, (.81, .48, 1), .92), (1, (.76, .42, 1), .18)):
            ink.add_color_stop_rgba(offset, *rgb, alpha * strength)
        cr.set_source(ink)
        cr.set_line_width(.65 + z * .68)
        cr.stroke()


# Resting heights and highlight/base colours match the six bars of the launcher.
BARS = (
    (.25, (.16, 1, .84), (0, .90, .74)),
    (.45, (.11, 1, .94), (0, .83, .80)),
    (.69, (.12, .98, 1), (0, .67, .99)),
    (.43, (.33, .85, 1), (.12, .45, 1)),
    (.24, (.54, .69, 1), (.28, .36, 1)),
    (.39, (.89, .58, 1), (.56, .23, .99)),
)


def draw_emblem(cr, width, height, seconds, energy):
    """Draw the glass tile and move each rounded bar about its centre."""
    if min(width, height) <= 0:
        return
    cr.save()
    cr.scale(width, height)
    for i, (x, y) in enumerate(((.797, .203), (.797, .797), (.203, .797), (.203, .203))):
        cr.arc(x, y, .185, (i - 1) * math.pi / 2, i * math.pi / 2)
    cr.close_path()
    glass = cairo.LinearGradient(.24, 0, .78, 1)
    for pos, rgb in ((0, (.24, .50, .98)), (.06, (.04, .20, .58)),
                     (.34, (.005, .045, .28)), (.85, (0, .015, .18)),
                     (1, (.11, .33, .85))):
        glass.add_color_stop_rgb(pos, *rgb)
    cr.set_source(glass)
    cr.fill_preserve()
    cr.set_line_width(.028)
    cr.set_source_rgb(.04, .23, .69)
    cr.stroke()
    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    for i, (rest, top, bottom) in enumerate(BARS):
        x = .155 + i * .138
        phase = seconds * (3.4 + .31 * i) - 1.32 * i
        pulse = .7 * math.sin(phase) + .3 * math.sin(phase * 1.76)
        size = rest + .045 * pulse + energy * (.45 - rest + .30 * pulse)
        radius = max(.01, (size - .116) / 2)
        ink = cairo.LinearGradient(x, .44 - radius, x, .56 + radius)
        ink.add_color_stop_rgb(0, *(v + .42 * (1 - v) for v in top))
        ink.add_color_stop_rgb(.13, *top)
        ink.add_color_stop_rgb(1, *bottom)
        cr.move_to(x, .5 - radius)
        cr.line_to(x, .5 + radius)
        cr.set_source_rgba(*top, .14)
        cr.set_line_width(.15)
        cr.stroke_preserve()
        cr.set_source(ink)
        cr.set_line_width(.116)
        cr.stroke()
    cr.restore()
