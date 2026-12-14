# -*- coding: utf-8 -*-
"""FusionLook icon set - original flat icons drawn with QPainter (no external files).

Style: light grey solids with a dark outline, blue for the active/new geometry,
orange for material that is removed, green for things that are added.
All icons are drawn on a 24 x 24 grid and scaled.  License: MIT (same as FusionLook).
"""

import math

try:
    from PySide6 import QtCore, QtGui
except ImportError:
    from PySide2 import QtCore, QtGui

Qt = QtCore.Qt
P = QtCore.QPointF

OUT = QtGui.QColor(62, 74, 86)
TOP = QtGui.QColor(214, 220, 227)
SIDE = QtGui.QColor(168, 178, 189)
DARK = QtGui.QColor(130, 141, 153)
BLUE = QtGui.QColor(30, 136, 229)
BLUE_F = QtGui.QColor(30, 136, 229, 70)
ORANGE = QtGui.QColor(239, 108, 0)
GREEN = QtGui.QColor(56, 158, 72)
WHITE = QtGui.QColor(255, 255, 255)

C30, S30 = math.cos(math.radians(30)), math.sin(math.radians(30))


def iso(x, y, z, ox=12.0, oy=13.0, k=1.0):
    """3D -> 2D isometric (screen y down)."""
    return P(ox + (x - y) * C30 * k, oy + (x + y) * S30 * k - z * k)


class Pen(object):
    def __init__(self, p):
        self.p = p

    def poly(self, pts, fill=None, color=OUT, width=1.0, closed=True, dash=False):
        pen = QtGui.QPen(color, width, Qt.PenStyle.DashLine if dash else Qt.PenStyle.SolidLine,
                         Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
        self.p.setPen(pen)
        self.p.setBrush(fill if fill is not None else Qt.BrushStyle.NoBrush)
        if closed:
            self.p.drawPolygon(QtGui.QPolygonF(pts))
        else:
            self.p.drawPolyline(QtGui.QPolygonF(pts))

    def line(self, a, b, color=OUT, width=1.0, dash=False):
        self.poly([a, b], None, color, width, closed=False, dash=dash)

    def dot(self, c, r=1.4, color=BLUE, fill=WHITE):
        self.p.setPen(QtGui.QPen(color, 1.0))
        self.p.setBrush(fill)
        self.p.drawRect(QtCore.QRectF(c.x() - r, c.y() - r, 2 * r, 2 * r))

    def circle(self, c, r, color=OUT, width=1.0, fill=None, dash=False):
        self.p.setPen(QtGui.QPen(color, width, Qt.PenStyle.DashLine if dash else Qt.PenStyle.SolidLine))
        self.p.setBrush(fill if fill is not None else Qt.BrushStyle.NoBrush)
        self.p.drawEllipse(c, r, r)

    def arrow(self, a, b, color=BLUE, width=1.4, head=2.6):
        self.line(a, b, color, width)
        ang = math.atan2(b.y() - a.y(), b.x() - a.x())
        l = P(b.x() - head * math.cos(ang - 0.5), b.y() - head * math.sin(ang - 0.5))
        r = P(b.x() - head * math.cos(ang + 0.5), b.y() - head * math.sin(ang + 0.5))
        self.poly([b, l, r], fill=color, color=color, width=0.8)

    def box(self, x, y, z, dx, dy, dz, top=TOP, side=SIDE, dark=DARK, k=1.0, ox=12.0, oy=13.0):
        def q(a, b, c):
            return iso(a, b, c, ox, oy, k)
        X, Y, Z = x + dx, y + dy, z + dz
        # visible faces: top (Z), +X face, +Y face
        self.poly([q(x, y, Z), q(X, y, Z), q(X, Y, Z), q(x, Y, Z)], top)
        self.poly([q(X, y, z), q(X, Y, z), q(X, Y, Z), q(X, y, Z)], side)
        self.poly([q(x, Y, z), q(X, Y, z), q(X, Y, Z), q(x, Y, Z)], dark)

    def rhombus(self, x, y, z, dx, dy, fill, color=OUT, width=1.0, k=1.0, ox=12.0, oy=13.0, dash=False):
        q = lambda a, b: iso(a, b, z, ox, oy, k)
        self.poly([q(x, y), q(x + dx, y), q(x + dx, y + dy), q(x, y + dy)], fill, color, width, dash=dash)


def _plane_map(BL, BR, TR, TL):
    """(u, v) on a work plane drawn as a quadrilateral -> screen point (u right, v up)."""
    def m(u, v):
        bx, by = BL.x() + (BR.x() - BL.x()) * u, BL.y() + (BR.y() - BL.y()) * u
        tx, ty = TL.x() + (TR.x() - TL.x()) * u, TL.y() + (TR.y() - TL.y()) * u
        return P(bx + (tx - bx) * v, by + (ty - by) * v)
    return m


def _pencil(pn, tip, ang_deg, length=10.5, w=3.4):
    """Pencil whose graphite tip touches `tip`; the body points along `ang_deg`."""
    p = pn.p
    p.save()
    p.translate(tip)
    p.rotate(ang_deg)
    cone = 3.4
    pn.poly([P(0, 0), P(cone, -w / 2), P(cone, w / 2)], QtGui.QColor(246, 222, 186), OUT, 0.8)
    lead = QtGui.QColor(50, 58, 66)
    pn.poly([P(0, 0), P(1.2, -w * 0.18), P(1.2, w * 0.18)], lead, lead, 0.6)
    pn.poly([P(cone, -w / 2), P(length, -w / 2), P(length, w / 2), P(cone, w / 2)], QtGui.QColor(255, 179, 0), OUT, 0.8)
    pn.line(P(cone, 0), P(length, 0), QtGui.QColor(200, 120, 0), 0.7)
    pn.poly([P(length, -w / 2), P(length + 2.0, -w / 2), P(length + 2.0, w / 2), P(length, w / 2)],
            QtGui.QColor(176, 190, 204), OUT, 0.8)
    p.restore()


def _sketch_sheet(pn):
    """Work plane with a blue sketch rectangle on it; returns the rectangle corners."""
    BL, BR, TR, TL = P(1.5, 21), P(17.5, 21), P(22, 11), P(6, 11)
    pn.poly([BL, BR, TR, TL], QtGui.QColor(238, 243, 248), OUT, 1.1)
    m = _plane_map(BL, BR, TR, TL)
    r = [m(0.12, 0.2), m(0.58, 0.2), m(0.58, 0.8), m(0.12, 0.8)]
    pn.poly(r, BLUE_F, BLUE, 1.6)
    for c in r:
        pn.dot(c, 1.2, BLUE)
    return r


def _draw(name, pn):
    p = pn.p
    if name == "create_sketch":
        r = _sketch_sheet(pn)
        _pencil(pn, r[2], -50)
    elif name == "sketch":
        _sketch_sheet(pn)
    elif name == "interference":
        pn.box(-8, -2, -4, 9, 9, 8, ox=11, oy=13)
        pn.box(-2, -8, -1, 9, 9, 8, top=QtGui.QColor(230, 234, 239), ox=13, oy=11)
        q = lambda a, b, c: iso(a, b, c, 12, 12)
        red = QtGui.QColor(229, 57, 53)
        pn.poly([q(-1, -1, 4), q(3, -1, 4), q(3, 3, 4), q(-1, 3, 4)], QtGui.QColor(239, 83, 80, 220), red, 1.1)
    elif name == "extrude":
        pn.rhombus(-5, -5, -3, 10, 10, BLUE_F, BLUE, 1.4)
        q = lambda a, b, c: iso(a, b, c)
        pn.poly([q(-5, -5, 5), q(5, -5, 5), q(5, 5, 5), q(-5, 5, 5)], QtGui.QColor(214, 220, 227, 150), OUT, 0.9)
        for a, b in ((-5, 5), (5, -5), (5, 5)):
            pn.line(q(a, b, -3), q(a, b, 5), OUT, 0.9)
        pn.arrow(q(0, 0, -1), q(0, 0, 10), BLUE, 1.6)
    elif name == "extrude_cut":
        pn.box(-6, -6, -4, 12, 12, 8)
        q = lambda a, b, c: iso(a, b, c)
        pn.poly([q(-3, -3, 4), q(3, -3, 4), q(3, 3, 4), q(-3, 3, 4)], QtGui.QColor(255, 183, 77), ORANGE, 1.2)
        pn.arrow(q(0, 0, 11), q(0, 0, 5), ORANGE, 1.6)
    elif name == "revolve":
        pn.line(P(12, 2), P(12, 22), OUT, 0.9, dash=True)
        pn.poly([P(13, 6), P(17, 6), P(17, 16), P(13, 16)], BLUE_F, BLUE, 1.4)
        p.setPen(QtGui.QPen(BLUE, 1.6))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawArc(QtCore.QRectF(3, 15, 18, 6), 200 * 16, 220 * 16)
        pn.arrow(P(19.8, 17.2), P(20.8, 18.6), BLUE, 1.6)
    elif name == "revolve_cut":
        pn.line(P(12, 2), P(12, 22), OUT, 0.9, dash=True)
        pn.poly([P(13, 6), P(17, 6), P(17, 16), P(13, 16)], QtGui.QColor(255, 183, 77), ORANGE, 1.4)
        p.setPen(QtGui.QPen(ORANGE, 1.6))
        p.drawArc(QtCore.QRectF(3, 15, 18, 6), 200 * 16, 220 * 16)
    elif name == "sweep":
        path = QtGui.QPainterPath(P(5, 19))
        path.cubicTo(P(6, 8), P(16, 15), P(19, 5))
        p.setPen(QtGui.QPen(SIDE.darker(105), 5.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)
        p.setPen(QtGui.QPen(OUT, 0.8, Qt.PenStyle.DashLine))
        p.drawPath(path)
        pn.circle(P(5, 19.5), 3.0, BLUE, 1.4, WHITE)
    elif name == "loft":
        pn.poly([P(4, 18), P(11, 21), P(20, 18), P(12, 15)], BLUE_F, BLUE, 1.3)
        pn.poly([P(8, 7), P(12, 9), P(17, 7), P(12, 5)], BLUE_F, BLUE, 1.3)
        pn.poly([P(4, 18), P(8, 7), P(12, 9), P(11, 21)], QtGui.QColor(168, 178, 189, 160), OUT, 0.8)
        pn.poly([P(11, 21), P(12, 9), P(17, 7), P(20, 18)], QtGui.QColor(214, 220, 227, 160), OUT, 0.8)
    elif name == "hole":
        pn.box(-7, -7, -3, 14, 14, 6)
        c = iso(0, 0, 3)
        p.setPen(QtGui.QPen(OUT, 1.0))
        p.setBrush(QtGui.QColor(70, 80, 92))
        p.drawEllipse(c, 4.2, 2.4)
        pn.line(P(c.x(), c.y() - 9), P(c.x(), c.y() - 3), BLUE, 1.3, dash=True)
    elif name == "pattern":
        for i in range(3):
            pn.box(-9 + i * 6, -3, -2, 4, 4, 4, k=1.0)
        pn.arrow(iso(-9, 4, -2), iso(9, 4, -2), BLUE, 1.2)
    elif name == "pattern_polar":
        for a in range(0, 360, 60):
            r = math.radians(a)
            pn.circle(P(12 + 7 * math.cos(r), 12 + 7 * math.sin(r)), 2.0, OUT, 0.9, SIDE)
        pn.circle(P(12, 12), 1.2, BLUE, 1.0, BLUE)
    elif name == "mirror":
        pn.box(-9, -2, -3, 5, 5, 6)
        pn.box(4, -2, -3, 5, 5, 6, top=QtGui.QColor(214, 220, 227, 110), side=QtGui.QColor(168, 178, 189, 110),
               dark=QtGui.QColor(130, 141, 153, 110))
        pn.line(P(12, 2), P(12, 22), BLUE, 1.4, dash=True)
    elif name == "fillet":
        pn.box(-6, -6, -4, 12, 12, 8)
        q = lambda a, b, c: iso(a, b, c)
        pn.poly([q(6, -6, 2.5), q(6, 6, 2.5), q(3.5, 6, 4), q(3.5, -6, 4)], QtGui.QColor(144, 202, 249), BLUE, 1.3)
    elif name == "chamfer":
        pn.box(-6, -6, -4, 12, 12, 8)
        q = lambda a, b, c: iso(a, b, c)
        pn.poly([q(6, -6, 1), q(6, 6, 1), q(3, 6, 4), q(3, -6, 4)], QtGui.QColor(144, 202, 249), BLUE, 1.3)
    elif name == "shell":
        pn.box(-6, -6, -4, 12, 12, 8)
        q = lambda a, b, c: iso(a, b, c)
        pn.poly([q(-4, -4, 4), q(4, -4, 4), q(4, 4, 4), q(-4, 4, 4)], QtGui.QColor(110, 122, 134), BLUE, 1.2)
    elif name == "draft":
        q = lambda a, b, c: iso(a, b, c)
        pn.poly([q(-6, -6, -4), q(6, -6, -4), q(4, -4, 4), q(-4, -4, 4)], SIDE)
        pn.box(-4, -4, 4, 8, 8, 0.01)
        pn.poly([q(6, -6, -4), q(6, 6, -4), q(4, 4, 4), q(4, -4, 4)], QtGui.QColor(144, 202, 249), BLUE, 1.2)
        pn.poly([q(-6, 6, -4), q(6, 6, -4), q(4, 4, 4), q(-4, 4, 4)], DARK)
    elif name == "combine":
        pn.box(-8, -4, -3, 9, 9, 7)
        pn.box(-2, -2, -1, 9, 9, 7, top=QtGui.QColor(144, 202, 249), side=QtGui.QColor(66, 165, 245),
               dark=QtGui.QColor(30, 136, 229))
    elif name == "plane":
        pn.rhombus(-8, -8, 0, 16, 16, QtGui.QColor(30, 136, 229, 60), BLUE, 1.4)
        pn.line(iso(0, 0, 0), iso(0, 0, 8), OUT, 1.0)
        pn.dot(iso(0, 0, 8), 1.2, OUT, OUT)
    elif name == "axis":
        pn.line(P(4, 20), P(20, 4), BLUE, 1.8)
        pn.dot(P(4, 20), 1.6)
        pn.dot(P(20, 4), 1.6)
    elif name == "point":
        pn.line(P(6, 12), P(18, 12), OUT, 0.9, dash=True)
        pn.line(P(12, 6), P(12, 18), OUT, 0.9, dash=True)
        pn.circle(P(12, 12), 2.4, BLUE, 1.5, WHITE)
    elif name == "measure":
        pn.poly([P(3, 14), P(21, 14), P(21, 19), P(3, 19)], QtGui.QColor(255, 213, 79), OUT, 0.9)
        for i in range(4, 21, 3):
            pn.line(P(i, 14), P(i, 16 if i % 2 else 17), OUT, 0.8)
        pn.arrow(P(10, 8), P(3.5, 8), BLUE, 1.2, 2.2)
        pn.arrow(P(14, 8), P(20.5, 8), BLUE, 1.2, 2.2)
        pn.line(P(3, 5), P(3, 11), BLUE, 1.0)
        pn.line(P(21, 5), P(21, 11), BLUE, 1.0)
    elif name == "insert":
        pn.poly([P(4, 15), P(4, 21), P(20, 21), P(20, 15)], None, OUT, 1.4, closed=False)
        pn.arrow(P(12, 2), P(12, 17), GREEN, 2.0, 4.0)
    elif name == "home":
        for i in range(3):
            for j in range(3):
                pn.poly([P(4 + 6 * i, 4 + 6 * j), P(8.6 + 6 * i, 4 + 6 * j), P(8.6 + 6 * i, 8.6 + 6 * j),
                         P(4 + 6 * i, 8.6 + 6 * j)], QtGui.QColor(6, 150, 215) if (i, j) == (0, 0) else WHITE, OUT, 1.0)
    elif name == "export":
        pn.box(-7, -5, -6, 10, 10, 8)
        pn.arrow(P(13, 13), P(22, 4), GREEN, 2.0, 4.0)
    elif name == "select":
        pn.poly([P(7, 3), P(7, 19), P(11, 15), P(14, 21), P(16.5, 20), P(13.5, 14), P(19, 14)], WHITE, OUT, 1.2)
    elif name == "new_body":
        pn.box(-6, -6, -5, 11, 11, 8)
        pn.circle(P(18, 6), 4.5, GREEN, 1.0, GREEN)
        pn.line(P(18, 3.6), P(18, 8.4), WHITE, 1.6)
        pn.line(P(15.6, 6), P(20.4, 6), WHITE, 1.6)
    elif name == "part":
        pn.box(-8, -2, -5, 6, 6, 6)
        pn.box(1, -6, -5, 6, 6, 6)
        pn.box(-3, -4, 1, 6, 6, 6, top=QtGui.QColor(144, 202, 249), side=QtGui.QColor(66, 165, 245),
               dark=QtGui.QColor(30, 136, 229))
    elif name == "press_pull":
        pn.box(-6, -6, -5, 12, 12, 6)
        q = lambda a, b, c: iso(a, b, c)
        pn.poly([q(-6, -6, 1), q(6, -6, 1), q(6, 6, 1), q(-6, 6, 1)], QtGui.QColor(144, 202, 249), BLUE, 1.3)
        pn.arrow(q(0, 0, 1), q(0, 0, 9), BLUE, 1.6)
    elif name == "move":
        # a body with a move handle: arrows along the two ground axes and up (original artwork)
        pn.box(-4.5, -4.5, -5, 9, 9, 7, ox=12, oy=15)
        q = lambda a, b, c: iso(a, b, c, 12, 15)
        c = q(0, 0, 2)
        pn.arrow(c, q(11, 0, 2), BLUE, 1.7, 3.0)
        pn.arrow(c, q(0, 11, 2), BLUE, 1.7, 3.0)
        pn.arrow(c, q(-11, 0, 2), BLUE, 1.7, 3.0)
        pn.arrow(c, q(0, -11, 2), BLUE, 1.7, 3.0)
        pn.circle(c, 1.8, BLUE, 1.0, WHITE)
    elif name == "scale":
        k, oy = 0.72, 14.5
        q = lambda a, b, c: iso(a, b, c, 12, oy, k)
        x0, y0, z0, X, Y, Z = -8, -8, -6, 8, 8, 8          # the scaled-up outline
        for face in ([(x0, y0, Z), (X, y0, Z), (X, Y, Z), (x0, Y, Z)],
                     [(X, y0, z0), (X, Y, z0), (X, Y, Z), (X, y0, Z)],
                     [(x0, Y, z0), (X, Y, z0), (X, Y, Z), (x0, Y, Z)]):
            pn.poly([q(*v) for v in face], None, BLUE, 1.0, dash=True)
        pn.box(-8, -8, -6, 8, 8, 7, k=k, oy=oy)
        pn.arrow(q(0, 0, 1), q(6, 6, 7), BLUE, 1.6, 2.6)
    elif name == "split":
        pn.box(-6, -6, -5, 12, 12, 4)
        pn.box(-6, -6, 1, 12, 12, 4)
        q = lambda a, b, c: iso(a, b, c)
        pn.poly([q(-9, -9, 0), q(9, -9, 0), q(9, 9, 0), q(-9, 9, 0)], QtGui.QColor(255, 183, 77, 120), ORANGE, 1.1)
    elif name == "align":
        pn.box(-7, -2, -5, 5, 5, 6)
        pn.box(2, -2, -5, 5, 5, 9)
        q = lambda a, b, c: iso(a, b, c)
        pn.line(q(-9, 0, 1), q(9, 0, 1), BLUE, 1.2, dash=True)
        pn.arrow(q(-4.5, 0.5, 6), q(-4.5, 0.5, 2.2), BLUE, 1.4, 2.4)
    elif name == "joint":
        pn.box(-7, -6, -6, 7, 12, 5)
        pn.box(1, -6, -1, 7, 12, 5, top=QtGui.QColor(236, 240, 245))
        q = lambda a, b, c: iso(a, b, c)
        c = q(0.5, 0, -1)
        pn.circle(c, 3.4, BLUE, 1.6, WHITE)
        pn.circle(c, 1.2, BLUE, 1.0, BLUE)
    elif name == "patch":
        path = QtGui.QPainterPath(P(3, 15))
        path.cubicTo(P(7, 7), P(14, 6), P(21, 9))
        path.lineTo(P(21, 16))
        path.cubicTo(P(15, 13), P(8, 15), P(3, 21))
        path.closeSubpath()
        p.setPen(QtGui.QPen(BLUE, 1.4)); p.setBrush(BLUE_F); p.drawPath(path)
        pn.line(P(3, 15), P(3, 21), OUT, 1.4)
        pn.line(P(21, 9), P(21, 16), OUT, 1.4)
    elif name == "extend":
        pn.poly([P(3, 17), P(12, 12), P(12, 19), P(3, 22)], QtGui.QColor(214, 220, 227), OUT, 1.0)
        pn.poly([P(12, 12), P(20, 8), P(20, 15), P(12, 19)], BLUE_F, BLUE, 1.1, dash=True)
        pn.arrow(P(13, 15.5), P(21, 11.5), BLUE, 1.5, 2.6)
    elif name == "thicken":
        q = lambda a, b, c: iso(a, b, c)
        pn.poly([q(-8, -8, -3), q(8, -8, -3), q(8, 8, -3), q(-8, 8, -3)], BLUE_F, BLUE, 1.2)
        pn.box(-8, -8, -3, 16, 16, 4, top=QtGui.QColor(214, 220, 227, 200))
        pn.arrow(q(0, 0, 1), q(0, 0, 8), BLUE, 1.5, 2.6)
    elif name == "offset":
        q = lambda a, b, c: iso(a, b, c)
        pn.poly([q(-8, -8, -4), q(8, -8, -4), q(8, 8, -4), q(-8, 8, -4)], QtGui.QColor(214, 220, 227), OUT, 1.0)
        pn.poly([q(-8, -8, 3), q(8, -8, 3), q(8, 8, 3), q(-8, 8, 3)], BLUE_F, BLUE, 1.2, dash=True)
        pn.arrow(q(0, 0, -3), q(0, 0, 2.5), BLUE, 1.4, 2.4)
    elif name in ("mesh", "mesh_insert", "mesh_repair", "mesh_fill", "remesh", "reduce", "plane_cut",
                  "mesh_convert", "mesh_inspect"):
        # faceted dome = mesh body
        pts = [P(3, 19), P(6, 11), P(12, 7), P(18, 11), P(21, 19)]
        pn.poly(pts + [P(12, 21)], QtGui.QColor(214, 220, 227), OUT, 1.0)
        dense = name in ("remesh",)
        for a, b in ((P(6, 11), P(12, 14)), (P(12, 7), P(12, 14)), (P(18, 11), P(12, 14)), (P(3, 19), P(12, 14)),
                     (P(21, 19), P(12, 14)), (P(12, 14), P(12, 21))):
            pn.line(a, b, OUT, 0.7)
        if dense:
            for a, b in ((P(9, 9), P(9, 17)), (P(15, 9), P(15, 17)), (P(4.5, 15), P(19.5, 15))):
                pn.line(a, b, OUT, 0.5)
        if name == "mesh_insert":
            pn.arrow(P(20, 1), P(20, 8), GREEN, 1.6, 2.6)
        elif name == "mesh_repair":
            pn.circle(P(18, 6), 4, GREEN, 1.0, GREEN)
            pn.line(P(16.2, 6), P(17.6, 7.6), WHITE, 1.3); pn.line(P(17.6, 7.6), P(20, 4.6), WHITE, 1.3)
        elif name == "mesh_fill":
            pn.poly([P(9, 12), P(15, 12), P(13, 16), P(11, 16)], QtGui.QColor(56, 158, 72, 200), GREEN, 1.0)
        elif name == "reduce":
            pn.arrow(P(20, 2), P(20, 9), ORANGE, 1.6, 2.6)
        elif name == "plane_cut":
            pn.poly([P(1, 13), P(23, 9), P(23, 12), P(1, 16)], QtGui.QColor(255, 183, 77, 150), ORANGE, 1.0)
        elif name == "mesh_convert":
            pn.arrow(P(13, 4), P(21, 4), BLUE, 1.5, 2.6)
        elif name == "mesh_inspect":
            pn.circle(P(17, 7), 3.6, OUT, 1.6, WHITE)
            pn.line(P(19.5, 9.5), P(22.5, 12.5), OUT, 2.0)
    elif name == "scripts":
        pn.poly([P(4, 4), P(20, 4), P(20, 20), P(4, 20)], WHITE, OUT, 1.0)
        pn.line(P(7, 9), P(10, 12), BLUE, 1.6); pn.line(P(10, 12), P(7, 15), BLUE, 1.6)
        pn.line(P(12, 15.5), P(17, 15.5), OUT, 1.4)
    elif name == "addins":
        for (x, y), col in (((4, 4), BLUE), ((13, 4), GREEN), ((4, 13), ORANGE)):
            pn.poly([P(x, y), P(x + 7, y), P(x + 7, y + 7), P(x, y + 7)], col, col, 1.0)
        pn.line(P(16.5, 13), P(16.5, 21), OUT, 2.0)
        pn.line(P(12.5, 17), P(20.5, 17), OUT, 2.0)
    elif name == "preferences":
        c = P(12, 12)
        for k in range(8):
            a = math.radians(k * 45)
            pn.line(P(12 + 6.5 * math.cos(a), 12 + 6.5 * math.sin(a)), P(12 + 9.5 * math.cos(a), 12 + 9.5 * math.sin(a)),
                    OUT, 2.6)
        pn.circle(c, 7.0, OUT, 1.4, QtGui.QColor(214, 220, 227))
        pn.circle(c, 2.6, OUT, 1.2, WHITE)
    elif name == "rib":
        k, oy = 0.68, 14.0
        q = lambda a, b, c: iso(a, b, c, 12, oy, k)
        pn.box(-8, -8, -4, 16, 16, 3, k=k, oy=oy)
        pn.box(-8, -8, -1, 3, 16, 11, k=k, oy=oy)
        pn.poly([q(-5, 0, -1), q(-5, 0, 8), q(6, 0, -1)], BLUE_F, BLUE, 1.3)
    elif name == "web":
        k, oy = 0.72, 12.5
        q = lambda a, b, c: iso(a, b, c, 12, oy, k)
        pn.box(-8, -8, -4, 16, 16, 3, k=k, oy=oy)
        for a, b in (((-7, -1), (7, -1)), ((-1, -7), (-1, 7))):
            pn.poly([q(a[0], a[1], -1), q(b[0], b[1], -1), q(b[0], b[1], 6), q(a[0], a[1], 6)], BLUE_F, BLUE, 1.2)
    elif name == "thread":
        pn.poly([P(8, 3), P(16, 3), P(16, 21), P(8, 21)], QtGui.QColor(214, 220, 227), OUT, 1.0)
        for y in range(5, 21, 3):
            pn.line(P(8, y + 1.5), P(16, y), BLUE, 1.3)
    elif name == "zebra":
        pn.circle(P(12, 12), 9, OUT, 1.0, WHITE)
        p.save()
        clip = QtGui.QPainterPath(); clip.addEllipse(P(12, 12), 8.5, 8.5); p.setClipPath(clip)
        for k in range(-3, 4):
            path = QtGui.QPainterPath(P(0, 12 + k * 4.2))
            path.cubicTo(P(8, 9 + k * 4.2), P(16, 15 + k * 4.2), P(24, 12 + k * 4.2))
            p.setPen(QtGui.QPen(QtGui.QColor(30, 30, 30), 1.8)); p.setBrush(Qt.BrushStyle.NoBrush); p.drawPath(path)
        p.restore()
    elif name in ("curvature", "isocurve"):
        path = QtGui.QPainterPath(P(3, 15))
        path.cubicTo(P(8, 4), P(14, 3.5), P(21, 8))
        path.lineTo(P(21, 15))
        path.cubicTo(P(14, 10.5), P(8, 11), P(3, 21))
        path.closeSubpath()
        if name == "curvature":
            g = QtGui.QLinearGradient(P(3, 12), P(21, 12))
            for t, c in ((0.0, QtGui.QColor(33, 99, 230)), (0.35, QtGui.QColor(38, 198, 218)),
                         (0.6, QtGui.QColor(124, 205, 72)), (0.8, QtGui.QColor(253, 216, 53)),
                         (1.0, QtGui.QColor(229, 57, 53))):
                g.setColorAt(t, c)
            p.setBrush(QtGui.QBrush(g))
        else:
            p.setBrush(QtGui.QColor(214, 220, 227))
        p.setPen(QtGui.QPen(OUT, 1.0))
        p.drawPath(path)
        if name == "isocurve":
            p.save()
            p.setClipPath(path)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QtGui.QPen(BLUE, 1.1))
            def bz(q0, q1, q2, q3, t):
                m = 1 - t
                return P(m ** 3 * q0[0] + 3 * m * m * t * q1[0] + 3 * m * t * t * q2[0] + t ** 3 * q3[0],
                         m ** 3 * q0[1] + 3 * m * m * t * q1[1] + 3 * m * t * t * q2[1] + t ** 3 * q3[1])
            for k in range(1, 4):
                t = k / 4.0
                p.drawLine(bz((3, 15), (8, 4), (14, 3.5), (21, 8), t), bz((3, 21), (8, 11), (14, 10.5), (21, 15), t))
            for k in range(1, 3):
                t = k / 3.0
                iso_l = QtGui.QPainterPath(P(3, 15 + 6 * t))
                iso_l.cubicTo(P(8, 4 + 7 * t), P(14, 3.5 + 7 * t), P(21, 8 + 7 * t))
                p.drawPath(iso_l)
            p.restore()
    elif name == "min_radius":
        pn.circle(P(12, 11), 7, BLUE, 1.0, None, dash=True)
        pn.line(P(5, 2), P(5, 11), OUT, 1.8)
        path = QtGui.QPainterPath(P(5, 11))
        path.arcTo(QtCore.QRectF(5, 4, 14, 14), 180, 90)
        p.setPen(QtGui.QPen(QtGui.QColor(229, 57, 53), 2.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)
        pn.line(P(12, 18), P(22, 18), OUT, 1.8)
        pn.arrow(P(12, 11), P(7.4, 15.6), BLUE, 1.2, 2.2)
    elif name == "accessibility":
        pn.box(-7, -7, -7, 14, 14, 9, top=QtGui.QColor(102, 187, 106), side=QtGui.QColor(239, 83, 80),
               dark=QtGui.QColor(229, 57, 53), k=0.75, oy=13.5)
        pn.arrow(P(12, 0.5), P(12, 6.5), BLUE, 1.6, 2.4)
    elif name == "sk_rect3":
        a, b, c, d = P(3.5, 14.5), P(13.5, 4.5), P(20.5, 11.5), P(10.5, 21.5)
        pn.poly([a, b, c, d], None, OUT, 1.6)
        for q in (a, b, c):
            pn.dot(q)
    elif name == "draft_analysis":
        q = lambda a, b, c: iso(a, b, c)
        pn.box(-7, -7, -6, 14, 14, 11, top=QtGui.QColor(102, 187, 106), side=QtGui.QColor(239, 83, 80),
               dark=QtGui.QColor(253, 216, 53))
        pn.arrow(q(0, 0, 5), q(0, 0, 11), OUT, 1.4, 2.4)
    elif name == "appearance":
        pn.circle(P(12, 12), 8.5, OUT, 1.0, QtGui.QColor(240, 240, 240))
        for (x, y), col in (((8, 9), QtGui.QColor(229, 57, 53)), ((12, 6.5), QtGui.QColor(253, 216, 53)),
                            ((16, 9), GREEN), ((15, 14), BLUE)):
            pn.circle(P(x, y), 2.0, col, 1.0, col)
    elif name == "toolbox":
        pn.circle(P(10, 10), 5.5, OUT, 1.8)
        pn.line(P(14, 14), P(20, 20), OUT, 2.4)
    # --- sketch tools ---------------------------------------------------------------------
    elif name == "sk_line":
        pn.line(P(5, 18), P(19, 6), OUT, 1.6)
        pn.dot(P(5, 18))
        pn.dot(P(19, 6))
    elif name == "sk_rectangle":
        pn.poly([P(4, 6), P(20, 6), P(20, 18), P(4, 18)], None, OUT, 1.6)
        pn.dot(P(4, 18))
        pn.dot(P(20, 6))
    elif name == "sk_circle":
        pn.circle(P(12, 12), 8, OUT, 1.6)
        pn.dot(P(12, 12), 1.2)
        pn.line(P(12, 12), P(17.7, 6.3), BLUE, 0.9, dash=True)
    elif name == "sk_arc":
        p.setPen(QtGui.QPen(OUT, 1.6))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawArc(QtCore.QRectF(4, 6, 16, 16), 20 * 16, 140 * 16)
        pn.dot(P(19.5, 11.3))
        pn.dot(P(4.5, 11.3))
        pn.dot(P(12, 6), 1.2)
    elif name == "sk_polyline":
        pts = [P(4, 18), P(9, 7), P(15, 15), P(20, 5)]
        pn.poly(pts, None, OUT, 1.6, closed=False)
        for q in pts:
            pn.dot(q, 1.2)
    elif name == "sk_slot":
        path = QtGui.QPainterPath()
        path.addRoundedRect(QtCore.QRectF(3, 8, 18, 8), 4, 4)
        p.setPen(QtGui.QPen(OUT, 1.6))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)
        pn.dot(P(7, 12), 1.1)
        pn.dot(P(17, 12), 1.1)
    elif name == "sk_polygon":
        pts = [P(12 + 8 * math.cos(math.radians(a)), 12 + 8 * math.sin(math.radians(a))) for a in range(-90, 270, 60)]
        pn.poly(pts, None, OUT, 1.6)
        pn.dot(P(12, 12), 1.1)
    elif name == "sk_spline":
        path = QtGui.QPainterPath(P(3, 17))
        path.cubicTo(P(8, 2), P(14, 22), P(21, 7))
        p.setPen(QtGui.QPen(OUT, 1.6))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)
        pn.dot(P(3, 17), 1.2)
        pn.dot(P(21, 7), 1.2)
    elif name == "sk_point":
        pn.dot(P(12, 12), 2.4, BLUE, WHITE)
    elif name == "sk_fillet":
        pn.line(P(5, 4), P(5, 12), OUT, 1.6)
        pn.line(P(12, 19), P(20, 19), OUT, 1.6)
        p.setPen(QtGui.QPen(BLUE, 1.8))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawArc(QtCore.QRectF(5, 5, 14, 14), 180 * 16, 90 * 16)
        pn.line(P(5, 12), P(5, 19), OUT, 0.8, dash=True)
        pn.line(P(5, 19), P(12, 19), OUT, 0.8, dash=True)
    elif name == "sk_trim":
        pn.line(P(3, 12), P(9, 12), OUT, 1.6)
        pn.line(P(9, 12), P(21, 12), ORANGE, 1.4, dash=True)
        pn.line(P(9, 4), P(9, 20), OUT, 1.6)
        pn.line(P(13, 8), P(19, 16), ORANGE, 1.4)
        pn.line(P(19, 8), P(13, 16), ORANGE, 1.4)
    elif name == "sk_extend":
        pn.line(P(3, 12), P(12, 12), OUT, 1.6)
        pn.line(P(12, 12), P(19, 12), BLUE, 1.4, dash=True)
        pn.line(P(20, 4), P(20, 20), OUT, 1.6)
    elif name == "sk_offset":
        path = QtGui.QPainterPath(P(4, 18))
        path.cubicTo(P(8, 8), P(14, 8), P(20, 12))
        p.setPen(QtGui.QPen(OUT, 1.6))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)
        path2 = QtGui.QPainterPath(P(4, 12))
        path2.cubicTo(P(8, 2), P(14, 2), P(20, 6))
        p.setPen(QtGui.QPen(BLUE, 1.5, Qt.PenStyle.DashLine))
        p.drawPath(path2)
    elif name == "sk_mirror":
        pn.poly([P(4, 6), P(10, 9), P(6, 18)], None, OUT, 1.5)
        pn.poly([P(20, 6), P(14, 9), P(18, 18)], None, BLUE, 1.5)
        pn.line(P(12, 3), P(12, 21), OUT, 0.9, dash=True)
    elif name == "sk_move":
        pn.poly([P(4, 14), P(10, 14), P(10, 20), P(4, 20)], None, OUT, 1.3, dash=True)
        pn.poly([P(12, 4), P(19, 4), P(19, 11), P(12, 11)], None, BLUE, 1.5)
        pn.arrow(P(9, 15), P(13, 11), BLUE, 1.3, 2.4)
    elif name == "sk_construction":
        pn.line(P(4, 19), P(20, 5), QtGui.QColor(230, 120, 0), 1.6, dash=True)
        pn.dot(P(4, 19), 1.2, QtGui.QColor(230, 120, 0))
        pn.dot(P(20, 5), 1.2, QtGui.QColor(230, 120, 0))
    elif name == "sk_project":
        pn.box(-5, -5, -1, 10, 10, 5, k=0.9, oy=10)
        pn.rhombus(-7, -7, -9, 14, 14, BLUE_F, BLUE, 1.3, k=0.9, oy=10)
        pn.arrow(iso(0, 0, -1, oy=10, k=0.9), iso(0, 0, -8, oy=10, k=0.9), BLUE, 1.2, 2.2)
    elif name == "sk_dimension":
        pn.line(P(4, 6), P(4, 18), OUT, 1.0)
        pn.line(P(20, 6), P(20, 18), OUT, 1.0)
        pn.arrow(P(12, 12), P(4.5, 12), BLUE, 1.3, 2.6)
        pn.arrow(P(12, 12), P(19.5, 12), BLUE, 1.3, 2.6)
        f = p.font()
        f.setPixelSize(6)
        f.setBold(True)
        p.setFont(f)
        p.setPen(OUT)
        p.drawText(QtCore.QRectF(6, 3, 12, 7), int(Qt.AlignmentFlag.AlignCenter), "10")
    elif name == "finish_sketch":
        pn.circle(P(12, 12), 9.5, GREEN, 1.0, GREEN)
        pn.poly([P(7.5, 12.5), P(10.5, 15.5), P(16.5, 8.5)], None, WHITE, 2.4, closed=False)
    # --- constraints (small) -----------------------------------------------------------
    elif name == "c_coincident":
        pn.line(P(4, 18), P(12, 12), OUT, 1.4)
        pn.line(P(12, 12), P(20, 16), OUT, 1.4)
        pn.circle(P(12, 12), 2.6, BLUE, 1.4, WHITE)
    elif name == "c_horizontal":
        pn.line(P(4, 12), P(20, 12), OUT, 1.6)
        pn.line(P(9, 6), P(9, 10), BLUE, 1.5)
        pn.line(P(15, 6), P(15, 10), BLUE, 1.5)
        pn.line(P(9, 8), P(15, 8), BLUE, 1.5)
    elif name == "c_vertical":
        pn.line(P(12, 4), P(12, 20), OUT, 1.6)
        pn.poly([P(15, 8), P(18, 15), P(21, 8)], None, BLUE, 1.5, closed=False)
    elif name == "c_parallel":
        pn.line(P(4, 16), P(14, 6), OUT, 1.6)
        pn.line(P(10, 18), P(20, 8), OUT, 1.6)
        pn.line(P(7, 21), P(10, 16), BLUE, 1.3)
        pn.line(P(10, 21), P(13, 16), BLUE, 1.3)
    elif name == "c_perpendicular":
        pn.line(P(4, 20), P(20, 20), OUT, 1.6)
        pn.line(P(12, 20), P(12, 4), OUT, 1.6)
        pn.poly([P(12, 15), P(17, 15), P(17, 20)], None, BLUE, 1.3, closed=False)
    elif name == "c_tangent":
        pn.circle(P(12, 14), 6, OUT, 1.5)
        pn.line(P(3, 8), P(21, 8), BLUE, 1.6)
    elif name == "c_equal":
        pn.line(P(5, 9), P(19, 9), BLUE, 1.8)
        pn.line(P(5, 15), P(19, 15), BLUE, 1.8)
    elif name == "c_symmetric":
        pn.line(P(12, 3), P(12, 21), OUT, 0.9, dash=True)
        pn.dot(P(5, 12), 1.8)
        pn.dot(P(19, 12), 1.8)
        pn.poly([P(8, 9), P(10, 12), P(8, 15)], None, BLUE, 1.2, closed=False)
        pn.poly([P(16, 9), P(14, 12), P(16, 15)], None, BLUE, 1.2, closed=False)
    elif name == "c_lock":
        p.setPen(QtGui.QPen(OUT, 1.6))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawArc(QtCore.QRectF(8, 4, 8, 10), 0, 180 * 16)
        pn.line(P(8, 9), P(8, 11), OUT, 1.6)
        pn.line(P(16, 9), P(16, 11), OUT, 1.6)
        pn.poly([P(6, 11), P(18, 11), P(18, 20), P(6, 20)], QtGui.QColor(255, 193, 7), OUT, 1.0)
    elif name == "c_block":
        pn.poly([P(5, 7), P(19, 7), P(19, 18), P(5, 18)], QtGui.QColor(229, 57, 53, 60), QtGui.QColor(229, 57, 53), 1.4)
        pn.line(P(5, 7), P(19, 18), QtGui.QColor(229, 57, 53), 1.2)
    else:
        return False
    return True


_cache = {}


def icon(name, size=64):
    """QIcon for `name`, or None if the set has no such icon."""
    key = (name, size)
    if key in _cache:
        return _cache[key]
    pm = QtGui.QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    p = QtGui.QPainter(pm)
    p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
    p.scale(size / 24.0, size / 24.0)
    ok = _draw(name, Pen(p))
    p.end()
    ic = QtGui.QIcon(pm) if ok else None
    _cache[key] = ic
    return ic


# FreeCAD command -> icon name
COMMAND_ICONS = {
    "fl:CreateSketch": "create_sketch", "fl:Extrude": "extrude", "fl:PressPull": "press_pull",
    "fl:Toolbox": "toolbox", "fl:Export": "export", "fl:Home": "home", "fl:Loft": "loft", "fl:Interference": "interference",
    "fl:Curvature": "curvature", "fl:Isocurve": "isocurve", "fl:MinRadius": "min_radius",
    "fl:Accessibility": "accessibility", "fl:Rect3Point": "sk_rect3", "fl:MoveCopy": "move",
    "PartDesign_NewSketch": "create_sketch", "PartDesign_Pad": "extrude", "PartDesign_Pocket": "extrude_cut",
    "PartDesign_Revolution": "revolve", "PartDesign_Groove": "revolve_cut", "PartDesign_AdditivePipe": "sweep",
    "PartDesign_AdditiveLoft": "loft", "PartDesign_Hole": "hole", "PartDesign_LinearPattern": "pattern",
    "PartDesign_PolarPattern": "pattern_polar", "PartDesign_Mirrored": "mirror", "PartDesign_Fillet": "fillet",
    "PartDesign_Chamfer": "chamfer", "PartDesign_Thickness": "shell", "PartDesign_Draft": "draft",
    "PartDesign_Boolean": "combine", "PartDesign_Plane": "plane", "PartDesign_Line": "axis",
    "PartDesign_Point": "point", "PartDesign_Body": "new_body", "Std_Part": "part", "Std_Measure": "measure",
    "Std_Import": "insert", "Std_BoxSelection": "select", "Std_TransformManip": "move",
    "Std_SetAppearance": "appearance", "Std_Placement": "move", "Part_Scale": "scale", "Std_Alignment": "align",
    "Part_Slice": "split", "Part_SliceApart": "split", "Assembly_CreateJointFixed": "joint",
    "Assembly_CreateJointRevolute": "joint",
    "Part_Extrude": "extrude", "Part_Revolve": "revolve", "Part_Loft": "loft", "Part_Sweep": "sweep",
    "Surface_Filling": "patch", "Surface_ExtendFace": "extend", "Part_Thickness": "thicken", "Part_Offset": "offset",
    "Part_DatumPlane": "plane", "Part_DatumLine": "axis", "Part_DatumPoint": "point",
    "Mesh_FromPartShape": "mesh", "Mesh_Import": "mesh_insert", "Mesh_HarmonizeNormals": "mesh_repair",
    "Mesh_FillupHoles": "mesh_fill", "Mesh_RemeshGmsh": "remesh", "Mesh_Decimating": "reduce",
    "Mesh_TrimByPlane": "plane_cut", "Part_ShapeFromMesh": "mesh_convert", "Mesh_EvaluateSolid": "mesh_inspect",
    "Std_DlgMacroExecute": "scripts", "Std_AddonMgr": "addins", "Std_DlgPreferences": "preferences",
    "fl:Rib": "rib", "fl:Web": "web", "fl:Thread": "thread", "fl:Zebra": "zebra", "fl:DraftAnalysis": "draft_analysis",
    "Sketcher_CreateLine": "sk_line", "Sketcher_CreateRectangle": "sk_rectangle",
    "Sketcher_CreateCircle": "sk_circle", "Sketcher_CreateArc": "sk_arc", "Sketcher_CreatePolyline": "sk_polyline",
    "Sketcher_CreateSlot": "sk_slot", "Sketcher_CreateRegularPolygon": "sk_polygon",
    "Sketcher_CreateHexagon": "sk_polygon", "Sketcher_CreateBSpline": "sk_spline", "Sketcher_CreatePoint": "sk_point",
    "Sketcher_CreateFillet": "sk_fillet", "Sketcher_Trimming": "sk_trim", "Sketcher_Extend": "sk_extend",
    "Sketcher_Offset": "sk_offset", "Sketcher_Symmetry": "sk_mirror", "Sketcher_Translate": "sk_move",
    "Sketcher_ToggleConstruction": "sk_construction", "Sketcher_Projection": "sk_project",
    "Sketcher_Dimension": "sk_dimension", "Sketcher_LeaveSketch": "finish_sketch",
    "Sketcher_ConstrainCoincidentUnified": "c_coincident", "Sketcher_ConstrainHorizontal": "c_horizontal",
    "Sketcher_ConstrainVertical": "c_vertical", "Sketcher_ConstrainParallel": "c_parallel",
    "Sketcher_ConstrainPerpendicular": "c_perpendicular", "Sketcher_ConstrainTangent": "c_tangent",
    "Sketcher_ConstrainEqual": "c_equal", "Sketcher_ConstrainSymmetric": "c_symmetric",
    "Sketcher_ConstrainLock": "c_lock", "Sketcher_ConstrainBlock": "c_block",
}

# document object type -> icon name (timeline)
TYPE_ICONS = {
    "Sketcher::SketchObject": "sketch", "PartDesign::Pad": "extrude", "PartDesign::Pocket": "extrude_cut",
    "PartDesign::Revolution": "revolve", "PartDesign::Groove": "revolve_cut", "PartDesign::AdditivePipe": "sweep",
    "PartDesign::AdditiveLoft": "loft", "PartDesign::Hole": "hole", "PartDesign::LinearPattern": "pattern",
    "PartDesign::PolarPattern": "pattern_polar", "PartDesign::Mirrored": "mirror", "PartDesign::Fillet": "fillet",
    "PartDesign::Chamfer": "chamfer", "PartDesign::Thickness": "shell", "PartDesign::Draft": "draft",
    "PartDesign::Boolean": "combine", "PartDesign::Plane": "plane", "PartDesign::Line": "axis",
    "PartDesign::Point": "point", "PartDesign::SubtractiveHelix": "thread",
}


def command_icon(name):
    n = COMMAND_ICONS.get(name)
    return icon(n) if n else None


def type_icon(type_id):
    n = TYPE_ICONS.get(type_id)
    return icon(n) if n else None
