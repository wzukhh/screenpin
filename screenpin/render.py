"""Render an edit list using source-image pixel coordinates."""
from dataclasses import dataclass
import math

import cairo
from gi.repository import Gdk, GdkPixbuf, Pango, PangoCairo


@dataclass
class Mark:
    tool: str
    points: list
    color: tuple
    width: float
    text: str = ''


def draw(cr, picture, marks, *, paint_background=True):
    cr.save()
    cr.rectangle(0, 0, picture.get_width(), picture.get_height())
    cr.clip()
    if paint_background:
        Gdk.cairo_set_source_pixbuf(cr, picture, 0, 0)
        cr.paint()
    for mark in marks:
        paint_mark(cr, picture, mark)
    cr.restore()


def text_layout(layout, mark):
    font = Pango.FontDescription('Sans Bold')
    font.set_absolute_size(mark.width * Pango.SCALE)
    layout.set_font_description(font)
    layout.set_text(mark.text, -1)
    return layout


def paint_mark(cr, picture, mark):
    (x, y), (end_x, end_y) = mark.points[0], mark.points[-1]
    cr.save()
    cr.new_path()
    cr.set_source_rgba(*mark.color)
    cr.set_line_width(mark.width)
    cr.set_line_join(cairo.LINE_JOIN_ROUND)
    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    if mark.tool == 'text':
        layout = text_layout(PangoCairo.create_layout(cr), mark)
        cr.move_to(x, y)
        PangoCairo.show_layout(cr, layout)
    elif mark.tool == 'mosaic':
        # Keep the pixel grid anchored to the image across independent strokes.
        sample = getattr(picture, '_mosaic_sample', None)
        if sample is None:
            sample = picture.scale_simple(max(1, math.ceil(picture.get_width() / 12)),
                                          max(1, math.ceil(picture.get_height() / 12)),
                                          GdkPixbuf.InterpType.BILINEAR)
            picture._mosaic_sample = sample
        Gdk.cairo_set_source_pixbuf(cr, sample, 0, 0)
        pattern = cr.get_source()
        pattern.set_filter(cairo.FILTER_NEAREST)
        pattern.set_extend(cairo.EXTEND_PAD)
        pattern.set_matrix(cairo.Matrix(xx=sample.get_width() / picture.get_width(),
                                        yy=sample.get_height() / picture.get_height()))
        if len(mark.points) == 1:
            cr.arc(x, y, mark.width / 2, 0, 2 * math.pi)
            cr.fill()
        else:
            cr.move_to(x, y)
            for point in mark.points[1:]:
                cr.line_to(*point)
            cr.stroke()
    elif mark.tool == 'ellipse':
        rx, ry = abs(end_x-x)/2, abs(end_y-y)/2
        if rx and ry:
            cr.save()
            cr.translate((x+end_x)/2, (y+end_y)/2)
            cr.scale(rx, ry)
            cr.arc(0, 0, 1, 0, 2*math.pi)
            cr.restore()
            cr.stroke()
    elif mark.tool == 'rect':
        cr.rectangle(x, y, end_x - x, end_y - y)
        cr.stroke()
    else:
        cr.move_to(x, y)
        for point in mark.points[1:]:
            cr.line_to(*point)
        if len(mark.points) == 1:
            cr.line_to(x + 0.01, y)
        if mark.tool == 'arrow' and math.hypot(end_x - x, end_y - y) > 1:
            angle = math.atan2(end_y - y, end_x - x)
            length = max(10, mark.width * 4)
            cr.move_to(end_x - length * math.cos(angle - 0.5),
                       end_y - length * math.sin(angle - 0.5))
            cr.line_to(end_x, end_y)
            cr.line_to(end_x - length * math.cos(angle + 0.5),
                       end_y - length * math.sin(angle + 0.5))
        cr.stroke()
    cr.new_path()
    cr.restore()


def flatten(picture, marks):
    width, height = picture.get_width(), picture.get_height()
    if not marks:
        return picture.copy()
    image = cairo.ImageSurface(cairo.FORMAT_ARGB32, width, height)
    draw(cairo.Context(image), picture, marks)
    return Gdk.pixbuf_get_from_surface(image, 0, 0, width, height)
