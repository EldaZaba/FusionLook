# -*- coding: utf-8 -*-
"""Builds the FusionLook showcase model: a 3-inch FPV quad (sub-250 g class).

Every part is a parametric PartDesign body (sketches, pads, pockets, patterns, fillets,
chamfers), so the timeline and the browser look like a real project.
Run inside FreeCAD:  exec(open(".../showcase_model.py").read()); build()
License: MIT (same as FusionLook).
"""
import math
import FreeCAD as App
import Part

V = App.Vector
ARM = 63.5                    # centre -> motor (127 mm wheelbase diagonal / 2)
MX = ARM * math.cos(math.radians(45))


def _plane(body, role):
    return [o for o in body.Origin.OriginFeatures if o.Role == role][0]


def _sketch(body, name, z=0.0, role="XY_Plane", rot=None):
    sk = body.newObject("Sketcher::SketchObject", name)
    sk.AttachmentSupport = (_plane(body, role), [""])
    sk.MapMode = "FlatFace"
    sk.AttachmentOffset = App.Placement(V(0, 0, z), rot or App.Rotation())
    return sk


def _rect(sk, x0, y0, x1, y1):
    p = [V(x0, y0, 0), V(x1, y0, 0), V(x1, y1, 0), V(x0, y1, 0)]
    for i in range(4):
        sk.addGeometry(Part.LineSegment(p[i], p[(i + 1) % 4]))


def _poly(sk, pts):
    for i in range(len(pts)):
        sk.addGeometry(Part.LineSegment(pts[i], pts[(i + 1) % len(pts)]))


def _circle(sk, x, y, r):
    sk.addGeometry(Part.Circle(V(x, y, 0), V(0, 0, 1), r))


def _slot(sk, a, b, r):
    """Rounded slot between centres a and b (radius r)."""
    d = b - a
    n = V(-d.y, d.x, 0)
    n.normalize()
    n = n * r
    ang = math.atan2(d.y, d.x)
    sk.addGeometry(Part.LineSegment(a + n, b + n))
    sk.addGeometry(Part.LineSegment(b - n, a - n))
    sk.addGeometry(Part.ArcOfCircle(Part.Circle(b, V(0, 0, 1), r), ang - math.pi / 2, ang + math.pi / 2))
    sk.addGeometry(Part.ArcOfCircle(Part.Circle(a, V(0, 0, 1), r), ang + math.pi / 2, ang + 3 * math.pi / 2))


def _pad(body, name, sk, length, reverse=False):
    f = body.newObject("PartDesign::Pad", name)
    f.Profile = sk
    f.Length = length
    f.Reversed = reverse
    return f


def _pocket_through(body, name, sk):
    f = body.newObject("PartDesign::Pocket", name)
    f.Profile = sk
    f.Type = 1                  # through all
    try:
        f.SideType = "Symmetric"
    except Exception:
        f.Midplane = True
    return f


def _polar(body, name, originals, n=4):
    f = body.newObject("PartDesign::PolarPattern", name)
    f.Originals = originals
    f.Axis = ([o for o in body.Origin.OriginFeatures if o.Role == "Z_Axis"][0], [""])
    f.Angle = 360
    f.Occurrences = n
    body.Document.recompute()
    if body.Tip != f:              # FreeCAD 26 leaves the tip on the last original
        body.Tip = f
        for o in originals:
            try:
                o.ViewObject.Visibility = False
            except Exception:
                pass
    return f


def _edges(shape, test):
    return ["Edge%d" % (i + 1) for i, e in enumerate(shape.Edges) if test(e)]


def _vertical_corner_edges(shape, xs, ys, tol=0.2):
    out = []
    for i, e in enumerate(shape.Edges):
        a, b = e.Vertexes[0].Point, e.Vertexes[-1].Point
        if abs(a.x - b.x) < 1e-6 and abs(a.y - b.y) < 1e-6 and \
                any(abs(a.x - x) < tol for x in xs) and any(abs(a.y - y) < tol for y in ys):
            out.append("Edge%d" % (i + 1))
    return out


def _color(obj, rgb, transparency=0):
    vo = getattr(obj, "ViewObject", None)
    if vo is None:
        return
    try:
        vo.ShapeColor = rgb
    except Exception:
        pass
    try:
        vo.Transparency = transparency
    except Exception:
        pass


def build(doc=None):
    doc = doc or App.newDocument("FPV_Frame")
    doc.Label = "FPV Frame 3in"
    rc = doc.recompute

    # --- bottom plate: centre, 4 arms, motor mounts, holes, lightening slots ----------------
    fr = doc.addObject("PartDesign::Body", "Frame")
    fr.Label = "Frame"
    sk = _sketch(fr, "CentreSketch")
    _rect(sk, -16, -22, 16, 22)
    rc()
    centre = _pad(fr, "Centre", sk, 3)
    rc()
    sk = _sketch(fr, "ArmSketch")
    w = 4.75
    d = V(1, 1, 0); d.normalize()
    n = V(-d.y, d.x, 0) * w
    a, b = d * 8, d * ARM
    _poly(sk, [a + n, b + n, b - n, a - n])
    _circle(sk, MX, MX, 9.5)
    rc()
    arm = _pad(fr, "Arm", sk, 3)
    rc()
    sk = _sketch(fr, "MotorHoleSketch")
    _circle(sk, MX, MX, 2.6)
    for k in range(4):
        ang = math.radians(45 + 90 * k)
        _circle(sk, MX + 6 * math.cos(ang), MX + 6 * math.sin(ang), 1.1)
    rc()
    mh = _pocket_through(fr, "MotorHoles", sk)
    rc()
    sk = _sketch(fr, "ArmSlotSketch")
    _slot(sk, d * 22, d * 47, 1.9)
    rc()
    slot = _pocket_through(fr, "ArmSlot", sk)
    rc()
    pat = _polar(fr, "ArmPattern", [arm, mh, slot])
    rc()
    sk = _sketch(fr, "StackSketch")
    for x in (-10, 10):
        for y in (-10, 10):
            _circle(sk, x, y, 1.1)
    for x in (-13, 13):
        for y in (-19, 19):
            _circle(sk, x, y, 1.6)
    _slot(sk, V(-6, -16.5, 0), V(6, -16.5, 0), 1.6)       # battery strap slot
    rc()
    _pocket_through(fr, "StackHoles", sk)
    rc()

    # --- standoffs, top plate ---------------------------------------------------------------
    so = doc.addObject("PartDesign::Body", "Standoffs")
    sk = _sketch(so, "StandoffSketch", z=3)
    for x in (-13, 13):
        for y in (-19, 19):
            _circle(sk, x, y, 2.5)
    rc()
    _pad(so, "Standoff", sk, 20)
    rc()
    tip = so.Tip
    ch = so.newObject("PartDesign::Chamfer", "StandoffChamfer")
    ch.Base = (tip, _edges(tip.Shape, lambda e: "Circle" in e.Curve.TypeId and abs(e.BoundBox.ZMax - 23) < 1e-6))
    ch.Size = 0.4
    rc()

    tp = doc.addObject("PartDesign::Body", "TopPlate")
    sk = _sketch(tp, "TopSketch", z=23)
    _rect(sk, -16, -22, 16, 22)
    rc()
    _pad(tp, "Top", sk, 2)
    rc()
    sk = _sketch(tp, "TopCutSketch", z=23)
    _slot(sk, V(0, -10, 0), V(0, 8, 0), 5)
    for x in (-13, 13):
        for y in (-19, 19):
            _circle(sk, x, y, 1.6)
    rc()
    _pocket_through(tp, "TopCut", sk)
    rc()
    tip = tp.Tip
    fil = tp.newObject("PartDesign::Fillet", "TopFillet")
    fil.Base = (tip, _vertical_corner_edges(tip.Shape, (-16, 16), (-22, 22)))
    fil.Radius = 3
    rc()

    # --- flight controller stack ------------------------------------------------------------
    fc = doc.addObject("PartDesign::Body", "FlightController")
    sk = _sketch(fc, "BoardSketch", z=9)
    _rect(sk, -13.5, -13.5, 13.5, 13.5)
    rc()
    _pad(fc, "Board", sk, 1.6)
    rc()
    sk = _sketch(fc, "BoardHoles", z=9)
    for x in (-10, 10):
        for y in (-10, 10):
            _circle(sk, x, y, 1.1)
    rc()
    _pocket_through(fc, "MountHoles", sk)
    rc()
    chip = doc.addObject("PartDesign::Body", "MCU")
    sk = _sketch(chip, "ChipSketch", z=10.6)
    _rect(sk, -4.5, -4.5, 4.5, 4.5)
    rc()
    _pad(chip, "Chip", sk, 1.2)
    rc()

    # --- camera with TPU mount --------------------------------------------------------------
    cm = doc.addObject("PartDesign::Body", "CameraMount")
    sk = _sketch(cm, "MountSketch", z=3)
    _rect(sk, -12.5, 9, -10.5, 23)
    _rect(sk, 10.5, 9, 12.5, 23)
    rc()
    _pad(cm, "SidePlates", sk, 20)
    rc()
    cam = doc.addObject("PartDesign::Body", "Camera")
    sk = _sketch(cam, "CameraSketch", z=5)
    _rect(sk, -9.5, 8, 9.5, 22)
    rc()
    _pad(cam, "CameraBody", sk, 19)
    rc()
    tip = cam.Tip
    fil = cam.newObject("PartDesign::Fillet", "CameraFillet")
    fil.Base = (tip, _edges(tip.Shape, lambda e: abs(e.BoundBox.YMax - 22) < 1e-6 and abs(e.BoundBox.YMin - 22) < 1e-6))
    fil.Radius = 1.5
    rc()
    # lens on the front face (y = 22)
    face = [i for i, f in enumerate(cam.Tip.Shape.Faces) if abs(f.CenterOfMass.y - 22) < 1e-6]
    sk = cam.newObject("Sketcher::SketchObject", "LensSketch")
    sk.AttachmentSupport = (cam.Tip, ["Face%d" % (face[0] + 1)])
    sk.MapMode = "FlatFace"
    rc()
    c = cam.Tip.Shape.Faces[face[0]].CenterOfMass
    loc = sk.getGlobalPlacement().inverse().multVec(c)
    _circle(sk, loc.x, loc.y, 6.5)
    rc()
    _pad(cam, "Lens", sk, 6)
    rc()

    # --- motors (bell + shaft, chamfered), props ---------------------------------------------
    mo = doc.addObject("PartDesign::Body", "Motors")
    sk = _sketch(mo, "BellSketch", z=3)
    _circle(sk, MX, MX, 9)
    rc()
    bell = _pad(mo, "Bell", sk, 13)
    rc()
    sk = _sketch(mo, "ShaftSketch", z=16)
    _circle(sk, MX, MX, 1.5)
    rc()
    shaft = _pad(mo, "Shaft", sk, 5)
    rc()
    _polar(mo, "MotorPattern", [bell, shaft])
    rc()
    tip = mo.Tip
    ch = mo.newObject("PartDesign::Chamfer", "BellChamfer")
    ch.Base = (tip, _edges(tip.Shape, lambda e: "Circle" in e.Curve.TypeId and abs(e.Curve.Radius - 9) < 1e-6
                              and abs(e.BoundBox.ZMax - 16) < 1e-6))
    ch.Size = 1.2
    rc()

    pr = doc.addObject("PartDesign::Body", "Props")
    sk = _sketch(pr, "PropSketch", z=19)
    _circle(sk, MX, MX, 38)
    rc()
    disc = _pad(pr, "PropDisc", sk, 0.8)
    rc()
    _polar(pr, "PropPattern", [disc])
    rc()

    rc()
    if App.GuiUp:
        carbon = (0.24, 0.24, 0.27)
        _color(fr, carbon)
        _color(tp, carbon)
        _color(so, (0.55, 0.22, 0.85))
        _color(fc, (0.08, 0.45, 0.22))
        _color(chip, (0.06, 0.06, 0.06))
        _color(cm, (0.05, 0.62, 0.68))
        _color(cam, (0.08, 0.08, 0.09))
        _color(mo, (0.80, 0.13, 0.16))
        _color(pr, (0.95, 0.62, 0.25), 82)
        for b in (fr, so, tp, fc, chip, cm, cam, mo, pr):
            for f in b.Group:
                try:
                    if f.isDerivedFrom("Sketcher::SketchObject"):
                        f.ViewObject.Visibility = False
                except Exception:
                    pass
    return doc
