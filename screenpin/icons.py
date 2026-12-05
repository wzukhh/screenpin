"""Outline toolbar icons, drawn in logical coordinates at the display scale."""
import math

import cairo
from gi.repository import Gtk

# Paths share a 24-unit grid, rounded ends and the button's foreground color.
PATHS = {
    'move': [[(12, 3), (12, 21)], [(3, 12), (21, 12)],
             [(9, 6), (12, 3), (15, 6)], [(9, 18), (12, 21), (15, 18)],
             [(6, 9), (3, 12), (6, 15)], [(18, 9), (21, 12), (18, 15)]],
    'rect': [[(4, 5), (20, 5), (20, 19), (4, 19), (4, 5)]],
    'arrow': [[(4, 19), (19, 4)], [(10, 4), (19, 4), (19, 13)]],
    'pen': [[(4, 20), (5, 15), (16, 4), (20, 8), (9, 19), (4, 20)],
            [(13, 7), (17, 11)]],
    'mosaic': [[(4, 4), (20, 4), (20, 20), (4, 20), (4, 4)],
               [(12, 4), (12, 20)], [(4, 12), (20, 12)]],
    'text': [[(4, 8), (4, 5), (20, 5), (20, 8)], [(12, 5), (12, 20)], [(8, 20), (16, 20)]],
    'undo': [[(9, 5), (4, 10), (9, 15)]],
    'save': [[(12, 3), (12, 15)], [(7, 10), (12, 15), (17, 10)],
             [(4, 15), (4, 20), (20, 20), (20, 15)]],
    'pin': [[(10, 4), (20, 14), (17, 14), (13, 16), (7, 10), (10, 6), (10, 4)],
            [(10, 13), (4, 19)]],
    'cancel': [[(6, 6), (18, 18)], [(18, 6), (6, 18)]],
    'done': [[(3, 12), (9, 18), (21, 6)]],
}


def toolbar_icon(name):
    icon = Gtk.DrawingArea()
    icon.set_size_request(20, 20)
    icon.set_halign(Gtk.Align.CENTER)
    icon.set_valign(Gtk.Align.CENTER)

    def draw(widget, cr):
        color = widget.get_style_context().get_color(widget.get_state_flags())
        cr.set_source_rgba(color.red, color.green, color.blue, color.alpha)
        cr.scale(20 / 24, 20 / 24)
        cr.set_line_width(1.8)
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        cr.set_line_join(cairo.LINE_JOIN_ROUND)
        for path in PATHS.get(name, ()):
            cr.move_to(*path[0])
            for point in path[1:]:
                cr.line_to(*point)
        if name == 'ellipse':
            cr.save()
            cr.translate(12, 12)
            cr.scale(8.5, 7)
            cr.arc(0, 0, 1, 0, 2 * math.pi)
            cr.restore()
        elif name == 'undo':
            cr.move_to(4, 10)
            cr.line_to(14, 10)
            cr.curve_to(22, 10, 22, 19, 18, 20)
        cr.stroke()
        if name == 'mosaic':
            cr.rectangle(4, 4, 8, 8)
            cr.rectangle(12, 12, 8, 8)
            cr.fill()

    icon.connect('draw', draw)
    return icon
