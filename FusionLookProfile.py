# -*- coding: utf-8 -*-
"""Sketch profiles like Fusion: closed regions formed by sketch curves AND projected geometry.

FreeCAD extrudes the closed wires of a sketch. Fusion instead offers every closed region that the
curves enclose together, projected model edges included: a line drawn across a projected face
splits it into two profiles that can be extruded separately. This module finds those regions and
provides `RegionProfile`, a parametric 2D feature (it lives in the Body like a sketch) whose shape
is the chosen regions of a sketch. PartDesign Pad/Pocket accept it as their profile.

App-only module (no GUI imports at load time), so documents also open in FreeCADCmd.
License: MIT (same as FusionLook).
"""

import FreeCAD as App

TOL = 1e-6
_cache = {}


def _local_edges(sk):
    """Curves of the sketch (own non-construction geometry and projected geometry) in the
    sketch's own XY plane."""
    import Part
    out = []
    try:
        inv = sk.Placement.inverse()
        for e in sk.Shape.Edges:              # sketch shape: placed with the sketch's Placement
            e2 = e.copy()
            e2.Placement = inv.multiply(e2.Placement)
            out.append(e2)
    except Exception:
        pass
    try:
        for g in list(sk.ExternalGeo)[2:]:     # projected geometry, already in sketch coordinates
            try:
                out.append(g.toShape())
            except Exception:
                pass
    except Exception:
        pass
    return [e for e in out if e.isValid() and e.Length > TOL]


def _glen(g):
    try:
        return g.toShape().Length
    except Exception:
        return 0.0


def _signature(sk):
    try:
        shp = sk.Shape
        bb = shp.BoundBox
        ext = list(sk.ExternalGeo)[2:]
        return (len(shp.Edges), round(sum(e.Length for e in shp.Edges), 6),
                tuple(round(v, 6) for v in (bb.XMin, bb.YMin, bb.ZMin, bb.XMax, bb.YMax, bb.ZMax)),
                len(ext), round(sum(_glen(g) for g in ext), 6),
                tuple(round(v, 9) for v in sk.Placement.Base) + tuple(round(v, 9) for v in sk.Placement.Rotation.Q))
    except Exception:
        return None


def regions(sk):
    """Closed regions of the sketch as planar faces in sketch coordinates (cached)."""
    import Part
    key = (sk.Document.Name, sk.Name)
    sig = _signature(sk)
    c = _cache.get(key)
    if c is not None and c[0] == sig and sig is not None:
        return c[1]
    edges = _local_edges(sk)
    out = []
    if edges:
        try:
            bb = Part.makeCompound(edges).BoundBox
            m = max(bb.XLength, bb.YLength, 1.0) * 0.5
            big = Part.makePlane(bb.XLength + 2 * m, bb.YLength + 2 * m, App.Vector(bb.XMin - m, bb.YMin - m, 0))
            flat = []
            for e in edges:                    # keep only curves that lie in the sketch plane
                eb = e.BoundBox
                if abs(eb.ZMin) < 1e-5 and abs(eb.ZMax) < 1e-5:
                    flat.append(e)
            if flat:
                res = big.generalFuse(flat, TOL)[0]
                bx = big.BoundBox
                for f in res.Faces:
                    fb = f.BoundBox
                    if fb.XMin <= bx.XMin + 1e-7 or fb.YMin <= bx.YMin + 1e-7 or \
                            fb.XMax >= bx.XMax - 1e-7 or fb.YMax >= bx.YMax - 1e-7:
                        continue               # touches the helper sheet's border: not enclosed
                    out.append(f)
        except Exception:
            out = []
    _cache[key] = (sig, out)
    return out


def region_at(sk, local_pt):
    """Index of the region containing the point (sketch coordinates), or -1."""
    p = App.Vector(local_pt.x, local_pt.y, 0)
    for i, f in enumerate(regions(sk)):
        try:
            if f.isInside(p, 1e-6, True):
                return i
        except Exception:
            pass
    return -1


def seed_of(face):
    """A point safely inside a region (used to remember which region was picked)."""
    try:
        c = face.CenterOfMass
        if face.isInside(c, 1e-7, False):
            return App.Vector(c.x, c.y, 0)
        # concave region: probe a grid inside its bounding box
        bb = face.BoundBox
        for i in range(1, 12):
            for j in range(1, 12):
                p = App.Vector(bb.XMin + bb.XLength * i / 12.0, bb.YMin + bb.YLength * j / 12.0, 0)
                if face.isInside(p, 1e-7, False):
                    return p
    except Exception:
        pass
    return None


def region_shape(sk, seeds):
    """Fused faces of the regions that contain the seed points (sketch coordinates)."""
    regs = regions(sk)
    pick = []
    for s in seeds:
        i = region_at(sk, s)
        if i >= 0 and i not in pick:
            pick.append(i)
    if not pick:
        return None
    faces = [regs[i] for i in pick]
    if len(faces) == 1:
        return faces[0].copy()
    try:
        return faces[0].fuse(faces[1:]).removeSplitter()
    except Exception:
        import Part
        return Part.makeCompound(faces)


class RegionProfile(object):
    """Profile made of chosen regions of a sketch (Fusion "profiles")."""

    def __init__(self, obj):
        obj.addProperty("App::PropertyLink", "Sketch", "Profile", "Sketch whose closed regions are used")
        obj.addProperty("App::PropertyVectorList", "Seeds", "Profile",
                        "One point inside each chosen region, in sketch coordinates")
        obj.Proxy = self

    def execute(self, obj):
        sk = obj.Sketch
        if sk is None:
            return
        shp = region_shape(sk, obj.Seeds)
        if shp is None:
            raise RuntimeError("Profile: the chosen regions no longer exist in %s" % sk.Label)
        shp.Placement = sk.Placement
        obj.Shape = shp
        obj.Placement = sk.Placement

    def onChanged(self, obj, prop):
        pass

    def dumps(self):
        return None

    def loads(self, state):
        return None

    # FreeCAD < 1.0 names
    __getstate__ = dumps
    __setstate__ = loads


class ViewProviderRegionProfile(object):
    def __init__(self, vobj):
        vobj.Proxy = self

    def attach(self, vobj):
        self.Object = vobj.Object

    def getIcon(self):
        try:
            import os
            p = os.path.join(os.path.dirname(__file__), "Resources", "profile.svg")
            if os.path.isfile(p):
                return p
        except Exception:
            pass
        return ":/icons/Sketcher_Sketch.svg"

    def claimChildren(self):
        return []

    def dumps(self):
        return None

    def loads(self, state):
        return None

    __getstate__ = dumps
    __setstate__ = loads


def make_region_profile(body, sketch, seeds):
    """New RegionProfile in `body` for the regions of `sketch` that contain `seeds`."""
    obj = body.newObject("Part::Part2DObjectPython", "Profile")
    RegionProfile(obj)
    obj.Sketch = sketch
    obj.Seeds = [App.Vector(s.x, s.y, 0) for s in seeds]
    if App.GuiUp:
        ViewProviderRegionProfile(obj.ViewObject)
        obj.ViewObject.Visibility = False
    obj.Label = "Profile (%s)" % sketch.Label
    return obj
