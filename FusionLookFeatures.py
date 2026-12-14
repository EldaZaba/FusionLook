# -*- coding: utf-8 -*-
"""Fusion tools that FreeCAD's PartDesign does not have, as parametric PartDesign features:

* Web - thin walls along sketch curves (open or closed), extruded from the sketch plane.
* Rib - a thin wall that fills the gap between an open sketch curve and the body, in the
        sketch plane (gussets, stiffeners).

Both live in the Body like any PartDesign feature (timeline, rollback, edit).
App-only module (no GUI imports at load time).  License: MIT (same as FusionLook).
"""

import FreeCAD as App

TOL = 1e-7


def _wires_local(sk):
    """Sketch curves grouped into wires, in sketch coordinates."""
    import Part
    edges = []
    inv = sk.Placement.inverse()
    for e in sk.Shape.Edges:
        e2 = e.copy()
        e2.Placement = inv.multiply(e2.Placement)     # relocate into sketch coordinates
        edges.append(e2)
    if not edges:
        return []
    return [Part.Wire(group) for group in Part.sortEdges(edges)]


def _band(wire, t):
    """2D face: the wire thickened by t (centred on the wire, round ends)."""
    import Part
    try:
        if wire.isClosed():
            outer = wire.makeOffset2D(t / 2.0, 0, True, False)
            inner = wire.makeOffset2D(-t / 2.0, 0, True, False)
            return outer.fuse(inner).removeSplitter()
        return wire.makeOffset2D(t / 2.0, 0, True, True)
    except Exception:
        pass
    # straight wires: OpenCASCADE cannot tell their plane -> build the band by hand
    pieces = []
    z = App.Vector(0, 0, 1)
    for e in wire.Edges:
        a, b = e.Vertexes[0].Point, e.Vertexes[-1].Point
        d = b - a
        if d.Length < 1e-9:
            continue
        n = z.cross(d)
        n.normalize()
        n = n * (t / 2.0)
        pieces.append(Part.Face(Part.makePolygon([a + n, b + n, b - n, a - n, a + n])))
        for c in (a, b):
            pieces.append(Part.Face(Part.Wire(Part.makeCircle(t / 2.0, c, z))))
    if not pieces:
        return Part.Shape()
    return pieces[0].fuse(pieces[1:]).removeSplitter() if len(pieces) > 1 else pieces[0]


class ThinProfile(object):
    """2D profile for Fusion's Web and Rib, extruded by a standard PartDesign Pad:

    * Web: the sketch curves thickened by `Thickness` (the Pad gives the wall height).
    * Rib: the gap between an open curve and the body, in the sketch plane (the Pad,
      symmetric, gives the rib thickness).
    (A Python solid feature would be simpler, but FreeCAD 26.3 crashes creating one in the GUI.)
    """

    def __init__(self, obj, mode):
        obj.addProperty("App::PropertyLink", "Sketch", "Thin", "Sketch with the curves")
        obj.addProperty("App::PropertyString", "Mode", "Thin", "Web or Rib").Mode = mode
        obj.addProperty("App::PropertyLength", "Thickness", "Thin", "Web wall thickness").Thickness = 2.0
        obj.addProperty("App::PropertyLink", "Base", "Thin", "Rib: the body shape the rib meets")
        obj.addProperty("App::PropertyBool", "Flip", "Thin", "Rib: fill towards the other side").Flip = False
        obj.Proxy = self

    def execute(self, obj):
        sk = obj.Sketch
        if sk is None:
            return
        if obj.Mode == "Rib":
            face = self._rib(obj, sk)
        else:
            face = self._web(obj, sk)
        if face is None or face.isNull() or not face.Faces:
            raise RuntimeError("%s: nothing to build from %s" % (obj.Mode, sk.Label))
        face.Placement = sk.Placement
        obj.Shape = face
        obj.Placement = sk.Placement

    @staticmethod
    def _web(obj, sk):
        t = float(obj.Thickness)
        faces = []
        for w in _wires_local(sk):
            faces += _band(w, t).Faces
        if not faces:
            return None
        return faces[0] if len(faces) == 1 else faces[0].fuse(faces[1:]).removeSplitter()

    @staticmethod
    def _rib(obj, sk):
        import Part
        base = obj.Base
        if base is None or base.Shape.isNull():
            raise RuntimeError("Rib: needs a body to attach to")
        bs = base.Shape.copy()
        bs.Placement = sk.Placement.inverse().multiply(bs.Placement)
        bb = bs.BoundBox
        L = bb.DiagonalLength
        plane = Part.makePlane(bb.XLength + 2 * L, bb.YLength + 2 * L, App.Vector(bb.XMin - L, bb.YMin - L, 0))
        sec = bs.common(plane)
        if sec.isNull() or not sec.Faces:
            raise RuntimeError("Rib: the sketch plane does not cut the body")
        pieces = []
        for w in _wires_local(sk):
            if w.isClosed():
                continue
            a, b = w.Vertexes[0].Point, w.Vertexes[-1].Point
            chord = b - a
            if chord.Length < 1e-9:
                continue
            across = App.Vector(0, 0, 1).cross(chord)
            across.normalize()
            for side in ((-1.0, 1.0) if obj.Flip else (1.0, -1.0)):
                try:
                    sweep = w.extrude(across * (side * L))      # the curve swept across the plane
                    gap = sweep.cut(sec)
                except Exception:
                    continue
                near = [f for f in gap.Faces if f.distToShape(w)[0] < 1e-5]
                # bounded by the body: the piece must not reach the far side of the sweep
                if near and all(max(w.distToShape(Part.Vertex(v.Point))[0] for v in f.Vertexes) < 0.9 * L
                                for f in near):
                    pieces += near
                    break
        if not pieces:
            raise RuntimeError("Rib: the curve does not close a gap with the body (try the other side)")
        return pieces[0] if len(pieces) == 1 else pieces[0].fuse(pieces[1:]).removeSplitter()

    def onChanged(self, obj, prop):
        pass

    def dumps(self):
        return None

    def loads(self, state):
        return None

    __getstate__ = dumps
    __setstate__ = loads


class ViewProviderThinProfile(object):
    def __init__(self, vobj):
        vobj.Proxy = self

    def attach(self, vobj):
        self.Object = vobj.Object

    def getIcon(self):
        return ":/icons/Sketcher_Sketch.svg"

    def dumps(self):
        return None

    def loads(self, state):
        return None

    __getstate__ = dumps
    __setstate__ = loads


def _symmetric(pad, on):
    try:
        pad.SideType = "Symmetric" if on else "One side"
    except Exception:
        pad.Midplane = bool(on)


def _thin(body, sketch, mode):
    prof = body.newObject("Part::Part2DObjectPython", mode + "Profile")
    ThinProfile(prof, mode)
    prof.Sketch = sketch
    if mode == "Rib":
        prof.Base = body.Tip
    if App.GuiUp:
        ViewProviderThinProfile(prof.ViewObject)
        prof.ViewObject.Visibility = False
        sketch.ViewObject.Visibility = False
    pad = body.newObject("PartDesign::Pad", mode)
    pad.Profile = prof
    return prof, pad


def make_web(body, sketch, thickness=2.0, depth=10.0):
    """Web: thin walls along the sketch curves -> (profile, pad)."""
    prof, pad = _thin(body, sketch, "Web")
    prof.Thickness = thickness
    pad.Length = depth
    return prof, pad


def make_rib(body, sketch, thickness=2.0):
    """Rib: fills the gap between an open curve and the body -> (profile, pad)."""
    prof, pad = _thin(body, sketch, "Rib")
    pad.Length = thickness
    _symmetric(pad, True)
    return prof, pad


# ----------------------------------------------------------------------------------------
# Thread (Fusion Create > Thread): a modelled ISO metric thread on a cylindrical face, built
# from FreeCAD's own SubtractiveHelix and a profile sketch (robust, editable afterwards).
# ----------------------------------------------------------------------------------------

ISO_COARSE = [(1.0, 0.25), (1.2, 0.25), (1.6, 0.35), (2.0, 0.4), (2.5, 0.45), (3.0, 0.5), (3.5, 0.6),
              (4.0, 0.7), (5.0, 0.8), (6.0, 1.0), (8.0, 1.25), (10.0, 1.5), (12.0, 1.75), (14.0, 2.0),
              (16.0, 2.0), (18.0, 2.5), (20.0, 2.5), (22.0, 2.5), (24.0, 3.0), (27.0, 3.0), (30.0, 3.5),
              (36.0, 4.0), (42.0, 4.5), (48.0, 5.0)]


def iso_size(diameter, internal=False):
    """(nominal size, pitch) of the ISO coarse thread that fits a diameter.
    For a hole the diameter is the minor diameter (tap drill size)."""
    best = None
    for nom, p in ISO_COARSE:
        d = nom - 1.0825 * p if internal else nom
        err = abs(d - diameter)
        if best is None or err < best[0]:
            best = (err, nom, p)
    return best[1], best[2]


def cylinder_info(obj, sub):
    """Axis point, axis direction, radius, length and whether the face is a hole (body coordinates)."""
    face = obj.Shape.getElement(sub)
    srf = face.Surface
    if "Cylinder" not in srf.TypeId:
        raise ValueError("Thread needs a cylindrical face")
    axis = App.Vector(srf.Axis)
    axis.normalize()
    c = App.Vector(srf.Center)
    ts = [(v.Point - c).dot(axis) for v in face.Vertexes] or [0.0]
    t0, t1 = min(ts), max(ts)
    u0, u1, v0, v1 = face.ParameterRange
    pt = face.valueAt((u0 + u1) / 2.0, (v0 + v1) / 2.0)
    n = face.normalAt((u0 + u1) / 2.0, (v0 + v1) / 2.0)
    radial = pt - (c + axis * (pt - c).dot(axis))
    hole = n.dot(radial) < 0
    return c + axis * t0, axis, float(srf.Radius), t1 - t0, hole


def make_thread(body, obj, sub, pitch=None, length=None):
    """Cut an ISO thread into the cylindrical face `sub` of `obj` (a feature of `body`)."""
    import Part
    import Sketcher
    start, axis, r, flen, hole = cylinder_info(obj, sub)
    nom, p = iso_size(2 * r, internal=hole)
    if pitch:
        p = float(pitch)
    length = float(length) if length else flen
    # sketch plane: X radial, Y along the thread axis, origin on the axis at the start of the face
    ref = App.Vector(1, 0, 0) if abs(axis.x) < 0.9 else App.Vector(0, 1, 0)
    u = ref - axis * ref.dot(axis)
    u.normalize()
    w = u.cross(axis)
    rot = App.Rotation(u, axis, w, "ZXY")
    sk = body.newObject("Sketcher::SketchObject", "ThreadProfile")
    sk.MapMode = "Deactivated"
    # start half a pitch before the face: profile end caps never lie on the model's faces
    # (coincident caps make the boolean fail)
    sk.Placement = App.Placement(start - axis * (0.5 * p), rot)
    import math
    depth = (0.5413 if hole else 0.6134) * p
    e = 0.1 * p
    half = (depth + e) * math.tan(math.radians(30))
    if hole:   # groove cut outwards into the wall
        pts = [App.Vector(r - e, -half, 0), App.Vector(r + depth, 0, 0), App.Vector(r - e, half, 0)]
    else:      # groove cut inwards into the shaft
        pts = [App.Vector(r + e, -half, 0), App.Vector(r - depth, 0, 0), App.Vector(r + e, half, 0)]
    for i in range(3):
        sk.addGeometry(Part.LineSegment(pts[i], pts[(i + 1) % 3]))
    for i in range(3):
        sk.addConstraint(Sketcher.Constraint("Coincident", i, 2, (i + 1) % 3, 1))
    helix = body.newObject("PartDesign::SubtractiveHelix", "Thread")
    helix.Profile = sk
    helix.ReferenceAxis = (sk, ["V_Axis"])
    try:
        helix.Mode = "pitch-height-angle"
    except Exception:
        pass
    helix.Pitch = p
    helix.Height = length
    helix.Label = "Thread M%g x %g" % (nom, p)
    if App.GuiUp:
        sk.ViewObject.Visibility = False
    return helix, nom, p
