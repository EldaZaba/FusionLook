# -*- coding: utf-8 -*-
"""FusionLook - makes FreeCAD's interface look and work like Autodesk Fusion.

Parts:
  * FusionBar       - top toolbar: File/Save/Undo/Redo, workspace switcher (DESIGN v),
                      tabs (SOLID, SURFACE, MESH, UTILITIES, contextual SKETCH) with grouped
                      tools (CREATE v, MODIFY v, ...). Classic toolbars are tucked away.
  * Create Sketch   - click a plane or a planar face to start a sketch.
  * Extrude         - one tool with Join / Cut / Intersect / New Body; going into the
                      model switches to Cut automatically.
  * Timeline        - feature history of the active Body with a draggable marker (= tip),
                      live roll-back while dragging, playback buttons.
  * Navigation      - Fusion mouse: MMB pan, Shift+MMB orbit around the point under the
                      cursor (green dot), wheel zoom to cursor, double-click MMB = fit.
  * NavBar          - small bar at the bottom centre of every 3D view.
  * GroundGrid      - finite, dense layout grid on the XY plane with soft edges.
  * Fusion preset   - colours (blue hover/selection), ViewCube, sketch snapping; reversible.

Only FreeCAD's own commands and icons are used. License: MIT.
"""

import math
import os
import traceback

import FreeCAD as App
import FreeCADGui as Gui

try:
    from PySide6 import QtCore, QtGui, QtWidgets
    QAction = QtGui.QAction
except ImportError:  # older FreeCAD builds on Qt5
    from PySide2 import QtCore, QtGui, QtWidgets
    QAction = QtWidgets.QAction

__version__ = "2.3.0"

try:
    import FusionLookIcons as _icons
except Exception:  # icon module is optional
    _icons = None

try:
    import FusionLookProfile as _prof
except Exception:  # profiles (regions) are optional
    _prof = None

try:
    import FusionLookFeatures as _feat
except Exception:  # Rib / Web / Thread are optional
    _feat = None


def nice_icon(name, fallback=None):
    """Our flat icon for a command (if the icon set is on), else the fallback."""
    if _icons is not None and P().GetBool("FusionIcons", True):
        ic = _icons.command_icon(name)
        if ic is not None:
            return ic
    return fallback

PARAM_PATH = "User parameter:BaseApp/Preferences/Mod/FusionLook"
Qt = QtCore.Qt

ACCENT = QtGui.QColor(6, 150, 215)          # Fusion-like blue
DESIGN_WBS = ("PartDesignWorkbench", "SketcherWorkbench")


def P():
    return App.ParamGet(PARAM_PATH)


def log(msg):
    App.Console.PrintLog("FusionLook: %s\n" % msg)


def warn_exc(where):
    msg = "FusionLook (%s): %s\n" % (where, traceback.format_exc().splitlines()[-1])
    App.Console.PrintWarning(msg)
    if _DEBUG:
        import sys
        sys.stderr.write("FLDEBUG " + where + "\n" + traceback.format_exc() + "\n")


import os as _os
_DEBUG = bool(_os.environ.get("FUSIONLOOK_DEBUG"))


# ----------------------------------------------------------------------------------------
# Command helpers
# ----------------------------------------------------------------------------------------

_cmd_cache = {"names": None, "stamp": 0}


def all_commands():
    # Command list grows when workbenches load; refresh it cheaply now and then.
    import time
    now = time.time()
    if _cmd_cache["names"] is None or now - _cmd_cache["stamp"] > 2.0:
        _cmd_cache["names"] = set(Gui.listCommands())
        _cmd_cache["stamp"] = now
    return _cmd_cache["names"]


_synth = {}   # command name -> QAction we created ourselves


def cmd_actions(name):
    """QActions of a FreeCAD command (a group command returns several).

    FreeCAD creates a command's QAction only when the command is put on a toolbar or menu.
    Commands that only live inside a drop-down group (e.g. the datum tools) have none yet,
    so we create an equivalent action that runs the command."""
    if name.startswith("fl:"):
        a = fl_action(name)
        return [a] if a is not None else []
    if name not in all_commands():
        return []
    try:
        cmd = Gui.Command.get(name)
        acts = [a for a in (cmd.getAction() or []) if a is not None] if cmd else []
    except Exception:
        return []
    if acts:
        return acts
    a = _synth.get(name)
    if a is None:
        try:
            info = cmd.getInfo()
            icon = safe_icon(info.get("pixmap"))
            a = QAction(icon, info.get("menuText", name).replace("&", ""), Gui.getMainWindow())
            a.setToolTip("<b>%s</b><br>%s" % (info.get("menuText", name).replace("&", ""),
                                              info.get("toolTip", "")))
            a.setStatusTip(info.get("statusTip", ""))
            a.triggered.connect(lambda checked=False, n=name: run_cmd(n))
            _synth[name] = a
        except Exception:
            return []
    return [a]


_proxy_cache = {}


def ribbon_actions(name, proxy):
    acts = cmd_actions(name)
    if not proxy or len(acts) != 1 or name.startswith("fl:") or acts[0].isCheckable():
        return acts
    pa = _proxy_cache.get(name)
    if pa is None:
        try:
            pa = ProxyAction(acts[0], name, Gui.getMainWindow())
            ic = nice_icon(name)
            if ic is not None:
                pa.setIcon(ic)
        except Exception:
            return acts
        _proxy_cache[name] = pa
    return [pa]


def update_synth_actions():
    for name, a in _synth.items():
        try:
            a.setEnabled(bool(Gui.Command.get(name).isActive()))
        except Exception:
            pass


def run_cmd(name):
    try:
        Gui.runCommand(name, 0)
    except Exception:
        warn_exc("run " + name)


def ensure_modules():
    """Load the GUI modules whose commands the toolbar uses (no workbench switch)."""
    for mod in ("PartGui", "PartDesignGui", "SketcherGui", "MeshGui", "MeshPartGui",
                "SurfaceGui", "MeasureGui", "SpreadsheetGui", "MatGui", "InspectionGui", "ImageGui"):
        try:
            __import__(mod)
        except Exception:
            pass
    # Python commands that a workbench normally registers when it is first opened
    # (Part split/join/compound tools, Assembly joints): load them the same way, so the ribbon
    # can offer them inside DESIGN without switching workbenches.
    for stmt in ("import BasicShapes.CommandShapes",
                 "import CompoundTools._CommandCompoundFilter",
                 "import CompoundTools._CommandExplodeCompound",
                 "import BOPTools as _b; _b.importAll(); _b.addCommands()",
                 "import AssemblyGui", "import CommandCreateAssembly", "import CommandInsertLink",
                 "import CommandInsertNewPart", "import CommandCreateJoint", "import CommandSolveAssembly",
                 "import CommandCreateView", "import CommandCreateSimulation", "import CommandCreateBom"):
        try:
            exec(stmt, {})
        except Exception:
            pass
    _cmd_cache["names"] = None


def make_icon(kind, size=64):
    """Small vector icons for things FreeCAD has no command icon for."""
    pm = QtGui.QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    p = QtGui.QPainter(pm)
    p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
    s = size / 64.0
    if kind == "finish":
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QtGui.QColor(46, 160, 67))
        p.drawEllipse(QtCore.QRectF(4 * s, 4 * s, 56 * s, 56 * s))
        pen = QtGui.QPen(QtGui.QColor("white"), 7 * s, Qt.PenStyle.SolidLine,
                         Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        path = QtGui.QPainterPath(QtCore.QPointF(19 * s, 33 * s))
        path.lineTo(28 * s, 42 * s)
        path.lineTo(46 * s, 23 * s)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)
    elif kind == "grid":
        pen = QtGui.QPen(QtGui.QColor(90, 90, 90), 3 * s)
        p.setPen(pen)
        for i in range(4):
            v = (10 + i * 14.66) * s
            p.drawLine(QtCore.QPointF(v, 8 * s), QtCore.QPointF(v, 56 * s))
            p.drawLine(QtCore.QPointF(8 * s, v), QtCore.QPointF(56 * s, v))
    elif kind == "gear":
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QtGui.QColor(100, 100, 100))
        c = QtCore.QPointF(32 * s, 32 * s)
        for i in range(8):
            p.save()
            p.translate(c)
            p.rotate(i * 45)
            p.drawRoundedRect(QtCore.QRectF(-6 * s, -28 * s, 12 * s, 14 * s), 2 * s, 2 * s)
            p.restore()
        p.drawEllipse(c, 20 * s, 20 * s)
        p.setBrush(QtGui.QColor(255, 255, 255))
        p.drawEllipse(c, 8 * s, 8 * s)
    elif kind in ("first", "prev", "play", "next", "last"):
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QtGui.QColor(80, 80, 80))

        def tri(x0, flip=False):
            if flip:
                pts = [QtCore.QPointF(x0 + 18 * s, 16 * s), QtCore.QPointF(x0 + 18 * s, 48 * s),
                       QtCore.QPointF(x0, 32 * s)]
            else:
                pts = [QtCore.QPointF(x0, 16 * s), QtCore.QPointF(x0, 48 * s),
                       QtCore.QPointF(x0 + 18 * s, 32 * s)]
            p.drawPolygon(QtGui.QPolygonF(pts))

        if kind == "first":
            p.drawRect(QtCore.QRectF(14 * s, 16 * s, 5 * s, 32 * s))
            tri(21 * s, True)
            tri(37 * s, True)
        elif kind == "prev":
            tri(16 * s, True)
            tri(32 * s, True)
        elif kind == "play":
            tri(22 * s)
            p.drawPolygon(QtGui.QPolygonF([QtCore.QPointF(22 * s, 14 * s), QtCore.QPointF(22 * s, 50 * s),
                                           QtCore.QPointF(46 * s, 32 * s)]))
        elif kind == "next":
            tri(14 * s)
            tri(30 * s)
        elif kind == "last":
            tri(9 * s)
            tri(25 * s)
            p.drawRect(QtCore.QRectF(45 * s, 16 * s, 5 * s, 32 * s))
    elif kind == "file":
        p.setPen(QtGui.QPen(QtGui.QColor(80, 80, 80), 3 * s))
        p.setBrush(QtGui.QColor(250, 250, 250))
        path = QtGui.QPainterPath(QtCore.QPointF(14 * s, 6 * s))
        path.lineTo(38 * s, 6 * s)
        path.lineTo(50 * s, 18 * s)
        path.lineTo(50 * s, 58 * s)
        path.lineTo(14 * s, 58 * s)
        path.closeSubpath()
        p.drawPath(path)
        p.drawLine(QtCore.QPointF(38 * s, 6 * s), QtCore.QPointF(38 * s, 18 * s))
        p.drawLine(QtCore.QPointF(38 * s, 18 * s), QtCore.QPointF(50 * s, 18 * s))
    elif kind == "display":
        p.setPen(QtGui.QPen(QtGui.QColor(80, 80, 80), 3 * s))
        p.setBrush(QtGui.QColor(200, 205, 210))
        p.drawRect(QtCore.QRectF(8 * s, 12 * s, 48 * s, 34 * s))
        p.drawLine(QtCore.QPointF(24 * s, 54 * s), QtCore.QPointF(40 * s, 54 * s))
        p.drawLine(QtCore.QPointF(32 * s, 46 * s), QtCore.QPointF(32 * s, 54 * s))
    elif kind == "viewports":
        p.setPen(QtGui.QPen(QtGui.QColor(80, 80, 80), 3 * s))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRect(QtCore.QRectF(8 * s, 10 * s, 48 * s, 44 * s))
        p.drawLine(QtCore.QPointF(32 * s, 10 * s), QtCore.QPointF(32 * s, 54 * s))
        p.drawLine(QtCore.QPointF(8 * s, 32 * s), QtCore.QPointF(56 * s, 32 * s))
    p.end()
    return QtGui.QIcon(pm)


# ----------------------------------------------------------------------------------------
# Context (what the user is doing right now)
# ----------------------------------------------------------------------------------------

class Context(object):
    __slots__ = ("wb", "design", "sketch_doc", "editing_sketch")

    def __init__(self):
        self.wb = ""
        self.design = False
        self.sketch_doc = None
        self.editing_sketch = False

    def key(self):
        return (self.wb, self.design, self.editing_sketch)


def current_context():
    c = Context()
    try:
        wb = Gui.activeWorkbench()
        c.wb = wb.name() if wb else ""
    except Exception:
        c.wb = ""
    c.design = c.wb in DESIGN_WBS
    try:
        gd = Gui.ActiveDocument
        vp = gd.getInEdit() if gd else None
        if vp is not None and vp.Object.isDerivedFrom("Sketcher::SketchObject"):
            c.editing_sketch = True
            c.sketch_doc = gd.Document.Name
    except Exception:
        pass
    return c


# ----------------------------------------------------------------------------------------
# Toolbar layout (tabs -> groups). Items: command names, "|" = separator in the menu.
# "big" = large buttons shown in the ribbon, "menu" = everything in the "GROUP v" menu,
# "small" = 2-row grid of small buttons (constraints).
# ----------------------------------------------------------------------------------------

SOLID_TAB = [
    ("CREATE", dict(
        big=["fl:CreateSketch", "fl:Extrude", "PartDesign_Revolution", "PartDesign_AdditivePipe", "fl:Loft",
             "PartDesign_Hole", "PartDesign_LinearPattern", "PartDesign_Mirrored"],
        menu=["PartDesign_Body", "fl:CreateSketch",
              ("Sketch Tools", ["PartDesign_NewSketch", "Sketcher_MapSketch", "Sketcher_EditSketch",
                                "Sketcher_ReorientSketch", "Sketcher_MergeSketches", "Sketcher_MirrorSketch",
                                "Sketcher_ValidateSketch"]), "|",
              "fl:Extrude", "PartDesign_Revolution", "PartDesign_AdditivePipe", "fl:Loft",
              "PartDesign_AdditiveLoft", "|",
              "fl:Rib", "fl:Web", "|",
              "PartDesign_Hole", "fl:Thread", "PartDesign_AdditiveHelix", "PartDesign_InvoluteGear",
              "PartDesign_Sprocket", "PartDesign_WizardShaft", "|",
              "PartDesign_CompPrimitiveAdditive:Primitives",
              "PartDesign_CompPrimitiveSubtractive:Primitives (cut)", "Part_Primitives", "|",
              ("Pattern", ["PartDesign_LinearPattern", "PartDesign_PolarPattern", "PartDesign_MultiTransform"]),
              "PartDesign_Mirrored", "|",
              ("Cut Features", ["PartDesign_Pocket", "PartDesign_Groove", "PartDesign_SubtractiveLoft",
                                "PartDesign_SubtractivePipe", "PartDesign_SubtractiveHelix"]),
              ("Classic Features", ["PartDesign_Pad", "PartDesign_Pocket", "PartDesign_AdditiveLoft"])])),
    ("MODIFY", dict(
        big=["fl:PressPull", "PartDesign_Fillet", "PartDesign_Chamfer", "PartDesign_Thickness", "PartDesign_Boolean",
             "fl:MoveCopy"],
        menu=["fl:PressPull", "PartDesign_Fillet", "PartDesign_Chamfer", "PartDesign_Thickness", "PartDesign_Draft",
              "Part_Scale", "|",
              "PartDesign_Boolean", ("Split Body", ["Part_Slice", "Part_SliceApart", "Part_BooleanFragments",
                                                    "Part_XOR"]), "PartDesign_Defeaturing", "|",
              "fl:MoveCopy", "Std_TransformManip", "Std_Placement", "Std_Alignment", "|",
              ("Timeline", ["PartDesign_MoveFeature", "PartDesign_MoveFeatureInTree", "PartDesign_MoveTip",
                            "Std_ToggleSuppress"]), "|",
              "Std_SetMaterial", "Std_SetAppearance", "Part_ColorPerFace", "|",
              ("Change Parameters", ["Std_VarSet", "Spreadsheet_CreateSheet"]),
              "Std_Refresh", "Std_Delete"])),
    ("ASSEMBLE", dict(
        big=["PartDesign_Body", "Assembly_CreateJointFixed"],
        menu=["PartDesign_Body", "Std_Part", "Std_Group", "|",
              "Assembly_CreateAssembly", "Assembly_InsertLink", "Assembly_InsertNewPart", "|",
              ("Joint", ["Assembly_CreateJointFixed", "Assembly_CreateJointRevolute",
                         "Assembly_CreateJointCylindrical", "Assembly_CreateJointSlider",
                         "Assembly_CreateJointBall", "Assembly_CreateJointDistance",
                         "Assembly_CreateJointParallel", "Assembly_CreateJointPerpendicular",
                         "Assembly_CreateJointAngle"]),
              ("Motion Link", ["Assembly_CreateJointRackPinion", "Assembly_CreateJointScrew",
                               "Assembly_CreateJointGears", "Assembly_CreateJointBelt"]),
              "Assembly_CreateJointRigidGroup", "Assembly_ToggleGrounded", "|",
              "Assembly_SolveAssembly", "Assembly_CreateSimulation", "Assembly_CreateView",
              "Assembly_CreateBom", "|",
              "Std_LinkActions:Links", "PartDesign_Clone", "PartDesign_DuplicateSelection"])),
    ("CONSTRUCT", dict(
        big=["PartDesign_Plane"],
        menu=["PartDesign_Plane", "PartDesign_Line", "PartDesign_Point", "PartDesign_CoordinateSystem",
              "|", "PartDesign_ShapeBinder", "PartDesign_SubShapeBinder"])),
    ("INSPECT", dict(
        big=["Std_Measure"],
        menu=["Std_Measure", "Std_MassProperties", "fl:Interference", "Part_CheckGeometry", "|",
              "Part_SectionCut", "Std_ToggleClipPlane", "|", "fl:Zebra", "fl:DraftAnalysis", "fl:Curvature",
              "fl:Isocurve", "fl:MinRadius", "fl:Accessibility", "|",
              "Inspection_VisualInspection", "Materials_InspectMaterial", "Std_RandomColor", "|",
              "Std_SceneInspector", "Std_DependencyGraph"])),
    ("INSERT", dict(
        big=["Std_Import"],
        menu=["Std_Import", "PartDesign_SubShapeBinder", "Std_LinkMake", "|", "Mesh_Import",
              "Image_CreateImagePlane", "|", "Std_Open", "Std_MergeProjects"])),
    ("SELECT", dict(
        big=["Std_BoxSelection"],
        menu=["Std_BoxSelection", "Std_BoxElementSelection", "Std_SelectAll", "Std_SelectVisibleObjects",
              "Std_TreeSelectAllInstances", "|", "Part_SelectFilter:Selection Filters",
              "Std_SelBack", "Std_SelForward", "Std_ToggleSelectability", "|",
              "Std_TreeViewActions:Browser Options"])),
]

SURFACE_TAB = [
    ("CREATE", dict(
        big=["Part_Extrude", "Part_Revolve", "Part_Loft", "Part_Sweep", "Surface_Filling"],
        menu=["Part_Extrude", "Part_Revolve", "Part_Loft", "Part_Sweep", "|",
              "Surface_Filling", "Surface_GeomFillSurface", "Surface_Sections", "Surface_CurveOnMesh",
              "|", "Part_Offset2D", "Part_RuledSurface", "Part_MakeFace", "|", "Part_Primitives", "Part_Builder"])),
    ("MODIFY", dict(
        big=["Surface_ExtendFace", "Part_Thickness", "Part_Offset"],
        menu=["Surface_ExtendFace", "Surface_BlendCurve", "|", "Part_Offset", "Part_Thickness",
              "Part_Fillet", "Part_Chamfer", "Part_Mirror", "Part_Scale", "|",
              "Part_Fuse", "Part_Cut", "Part_Common", "Part_Boolean", "|",
              ("Split", ["Part_Slice", "Part_SliceApart", "Part_BooleanFragments", "Part_XOR"]),
              ("Join", ["Part_JoinConnect", "Part_JoinEmbed", "Part_JoinCutout"]),
              ("Compound", ["Part_Compound", "Part_ExplodeCompound", "Part_CompoundFilter"]), "|",
              "Part_Section", "Part_CrossSections", "Part_ProjectionOnSurface", "|",
              "Part_ReverseShape", "Part_RefineShape", "Part_Defeaturing", "Part_MakeSolid"])),
    ("CONSTRUCT", dict(big=["Part_DatumPlane"],
                       menu=["Part_DatumPlane", "Part_DatumLine", "Part_DatumPoint",
                             "Part_CoordinateSystem"])),
    ("INSPECT", dict(big=["Std_Measure"], menu=["Std_Measure", "Std_MassProperties", "Part_CheckGeometry",
                                                "Part_ShapeInfo"])),
]

MESH_TAB = [
    ("CREATE", dict(big=["Mesh_FromPartShape", "Mesh_Import"],
                    menu=["Mesh_FromPartShape", "MeshPart_Mesher", "Mesh_Import", "Mesh_BuildRegularSolid",
                          "Mesh_AddFacet"])),
    ("PREPARE", dict(big=["Mesh_HarmonizeNormals", "Mesh_FillupHoles"],
                     menu=["Mesh_Evaluation", "Mesh_HarmonizeNormals", "Mesh_FlipNormals",
                           "Mesh_FillupHoles", "Mesh_FillInteractiveHole", "Mesh_RemoveComponents",
                           "Mesh_RemoveCompByHand"])),
    ("MODIFY", dict(big=["Mesh_RemeshGmsh", "Mesh_Decimating", "Mesh_TrimByPlane"],
                    menu=["Mesh_RemeshGmsh", "Mesh_Decimating", "Mesh_Smoothing", "Mesh_Scale", "|",
                          "Mesh_TrimByPlane", "Mesh_PolyCut", "Mesh_PolyTrim", "Mesh_SectionByPlane",
                          "Mesh_CrossSections", "|",
                          ("Combine", ["Mesh_Union", "Mesh_Difference", "Mesh_Intersection", "Mesh_Merge"]),
                          ("Separate", ["Mesh_SplitComponents", "Mesh_Segmentation",
                                        "Mesh_SegmentationBestFit", "Mesh_PolySegm", "Mesh_PolySplit"])])),
    ("CONVERT", dict(big=["Part_ShapeFromMesh"],
                     menu=["Part_ShapeFromMesh", "Part_MakeSolid", "Part_RefineShape"])),
    ("INSPECT", dict(big=["Mesh_EvaluateSolid"],
                     menu=["Mesh_EvaluateSolid", "Mesh_EvaluateFacet", "Mesh_CurvatureInfo",
                           "Mesh_VertexCurvature", "Mesh_BoundingBox", "Std_Measure"])),
    ("EXPORT", dict(big=["fl:Export"], menu=["fl:Export", "Mesh_Export", "Std_Export"])),
]

UTILITIES_TAB = [
    ("MAKE", dict(big=["fl:Export"], menu=["fl:Export", "Mesh_Export", "Std_Export", "Std_Print", "Std_PrintPdf"])),
    ("ADD-INS", dict(big=["Std_DlgMacroExecute", "Std_AddonMgr"],
                     menu=["Std_DlgMacroExecute", "Std_DlgMacroRecord", "Std_DlgMacroExecuteDirect", "|",
                           "Std_AddonMgr"])),
    ("PREFERENCES", dict(big=["Std_DlgPreferences"],
                         menu=["Std_DlgPreferences", "Std_DlgCustomize", "Std_DlgParameter", "Std_UnitsCalculator"])),
]

SKETCH_TAB = [
    ("CREATE", dict(
        big=["Sketcher_CreateLine", "Sketcher_CreateRectangle", "Sketcher_CreateCircle",
             "Sketcher_CreateArc", "Sketcher_CreatePolyline", "Sketcher_CreateSlot"],
        menu=["Sketcher_CreateLine", "Sketcher_CreatePolyline",
              ("Rectangle", ["Sketcher_CreateRectangle", "fl:Rect3Point", "Sketcher_CreateRectangle_Center",
                             "Sketcher_CreateOblong"]),
              ("Circle", ["Sketcher_CreateCircle", "Sketcher_Create3PointCircle"]),
              ("Arc", ["Sketcher_CreateArc", "Sketcher_Create3PointArc"]),
              ("Polygon", ["Sketcher_CreateTriangle", "Sketcher_CreateSquare", "Sketcher_CreatePentagon",
                           "Sketcher_CreateHexagon", "Sketcher_CreateHeptagon", "Sketcher_CreateOctagon",
                           "Sketcher_CreateRegularPolygon"]),
              ("Ellipse", ["Sketcher_CreateEllipseByCenter", "Sketcher_CreateEllipseBy3Points",
                           "Sketcher_CreateArcOfEllipse"]),
              ("Slot", ["Sketcher_CreateSlot", "Sketcher_CreateArcSlot"]),
              ("Spline", ["Sketcher_CreateBSplineByInterpolation", "Sketcher_CreateBSpline",
                          "Sketcher_CreatePeriodicBSplineByInterpolation", "Sketcher_CreatePeriodicBSpline"]),
              ("Conic Curve", ["Sketcher_CreateArcOfHyperbola", "Sketcher_CreateArcOfParabola"]),
              "Sketcher_CreatePoint", "Sketcher_CreateText", "|",
              "Sketcher_Symmetry", "Sketcher_Rotate", "Sketcher_RectangularArray", "Sketcher_Translate", "|",
              ("Project / Include", ["Sketcher_Projection", "Sketcher_External", "Sketcher_Intersection",
                                     "Sketcher_CarbonCopy"]),
              "Sketcher_Dimension", "|", "Sketcher_ToggleConstruction"])),
    ("MODIFY", dict(
        big=["Sketcher_CreateFillet", "Sketcher_Trimming", "Sketcher_Offset"],
        menu=["Sketcher_CreateFillet", "Sketcher_CreateChamfer", "|",
              "Sketcher_Trimming", "Sketcher_Extend", "Sketcher_Split", "Sketcher_JoinCurves", "Sketcher_Offset",
              "|", "fl:MoveCopy", "Sketcher_Move", "Sketcher_Translate", "Sketcher_Rotate", "Sketcher_Scale", "Sketcher_Symmetry",
              ("Copy", ["Sketcher_Copy", "Sketcher_Clone", "Sketcher_CopyClipboard", "Sketcher_Cut",
                        "Sketcher_Paste"]), "|",
              ("B-Spline", ["Sketcher_BSplineConvertToNURBS", "Sketcher_BSplineIncreaseDegree",
                            "Sketcher_BSplineDecreaseDegree", "Sketcher_BSplineIncreaseKnotMultiplicity",
                            "Sketcher_BSplineDecreaseKnotMultiplicity", "Sketcher_BSplineInsertKnot"]),
              "Sketcher_ToggleConstruction", "Sketcher_RemoveAxesAlignment", "Sketcher_DeleteAllGeometry"])),
    ("CONSTRAINTS", dict(
        big=["Sketcher_Dimension"],
        small=["Sketcher_ConstrainCoincidentUnified", "Sketcher_ConstrainHorizontal",
               "Sketcher_ConstrainVertical", "Sketcher_ConstrainParallel",
               "Sketcher_ConstrainPerpendicular", "Sketcher_ConstrainTangent",
               "Sketcher_ConstrainEqual", "Sketcher_ConstrainSymmetric",
               "Sketcher_ConstrainLock", "Sketcher_ConstrainBlock"],
        menu=[("Dimension", ["Sketcher_Dimension", "Sketcher_ConstrainDistanceX", "Sketcher_ConstrainDistanceY",
                             "Sketcher_ConstrainDistance", "Sketcher_ConstrainRadiam", "Sketcher_ConstrainRadius",
                             "Sketcher_ConstrainDiameter", "Sketcher_ConstrainAngle", "Sketcher_ConstrainLock"]),
              "|",
              "Sketcher_ConstrainCoincidentUnified", "Sketcher_ConstrainPointOnObject",
              "Sketcher_ConstrainHorizontal", "Sketcher_ConstrainVertical", "Sketcher_ConstrainParallel",
              "Sketcher_ConstrainPerpendicular", "Sketcher_ConstrainTangent",
              "Sketcher_ConstrainEqual", "Sketcher_ConstrainSymmetric", "|",
              "Sketcher_ConstrainLock", "Sketcher_ConstrainBlock", "Sketcher_ConstrainSnellsLaw",
              "Sketcher_ConstrainInternalAlignment", "|",
              "Sketcher_ToggleDrivingConstraint", "Sketcher_ToggleActiveConstraint",
              "Sketcher_DeleteAllConstraints"])),
    ("INSPECT", dict(big=["Std_Measure"],
                     menu=["Std_Measure", "Sketcher_ValidateSketch", "Sketcher_ArcOverlay",
                           ("B-Spline Info", ["Sketcher_BSplineDegree", "Sketcher_BSplinePolygon",
                                              "Sketcher_BSplineComb", "Sketcher_BSplineKnotMultiplicity",
                                              "Sketcher_BSplinePoleWeight"]),
                           "Sketcher_RestoreInternalAlignmentGeometry", "Sketcher_SwitchVirtualSpace"])),
    ("SELECT", dict(big=["Std_BoxSelection"],
                    menu=["Std_BoxSelection", "|", "Sketcher_SelectConstraints",
                          "Sketcher_SelectElementsAssociatedWithConstraints", "Sketcher_SelectElementsWithDoFs",
                          "|", "Sketcher_SelectConflictingConstraints", "Sketcher_SelectRedundantConstraints",
                          "Sketcher_SelectPartiallyRedundantConstraints", "Sketcher_SelectMalformedConstraints",
                          "|", "Sketcher_SelectOrigin", "Sketcher_SelectHorizontalAxis",
                          "Sketcher_SelectVerticalAxis"])),
    ("SNAP", dict(snap=True)),
    ("FINISH SKETCH", dict(finish=True)),
]

WORKSPACES = [
    ("DESIGN", "PartDesignWorkbench"),
    ("ASSEMBLY", "AssemblyWorkbench"),
    ("RENDER", "RenderWorkbench"),
    ("SIMULATION", "FemWorkbench"),
    ("MANUFACTURE", "CAMWorkbench"),
    ("DRAWING", "TechDrawWorkbench"),
]
WB_TITLES = {
    "PartDesignWorkbench": "DESIGN", "SketcherWorkbench": "DESIGN", "AssemblyWorkbench": "ASSEMBLY",
    "RenderWorkbench": "RENDER", "FemWorkbench": "SIMULATION", "CAMWorkbench": "MANUFACTURE",
    "PathWorkbench": "MANUFACTURE", "TechDrawWorkbench": "DRAWING", "MeshWorkbench": "MESH",
    "PartWorkbench": "PART", "DraftWorkbench": "2D DRAFT", "BIMWorkbench": "BIM",
}


# ----------------------------------------------------------------------------------------
# Top toolbar
# ----------------------------------------------------------------------------------------

BAR_QSS = """
#FusionLookBar { border: none; padding: 0px; spacing: 0px; }
#FusionLookBar QToolButton { border: 1px solid transparent; border-radius: 3px; padding: 2px; }
#FusionLookBar QToolButton:hover { background: rgba(6,150,215,40); border-color: rgba(6,150,215,90); }
#FusionLookBar QToolButton:pressed, #FusionLookBar QToolButton:checked { background: rgba(6,150,215,70); }
#FusionLookBar QToolButton::menu-indicator { image: none; width: 0px; }
#FusionLookBar QToolButton[flRole="grouplabel"] { font-size: 8pt; font-weight: 600; padding: 0px 4px;
    color: palette(window-text); }
#FusionLookBar QToolButton[flRole="tab"] { font-size: 8pt; font-weight: 600; padding: 2px 10px;
    border: none; border-bottom: 2px solid transparent; border-radius: 0px; color: @TABDIM@; }
#FusionLookBar QToolButton[flRole="tab"]:checked { color: #0696D7; border-bottom: 2px solid #0696D7;
    background: transparent; }
#FusionLookBar QToolButton[flRole="tab"]:hover { color: palette(window-text); background: transparent; }
#FusionLookBar QToolButton[flRole="workspace"] { font-size: 9pt; font-weight: 700; padding: 4px 8px;
    border: 1px solid palette(mid); border-radius: 3px; }
#FusionLookBar QToolButton[flRole="finish"] { font-size: 8pt; font-weight: 600; }
#FusionLookBar QFrame[flRole="vsep"] { color: @SEP@; }
"""


def theme_colors(ref=None):
    """(background, text) for a box that should look like FreeCAD's own task boxes. Read from a
    reference widget inside a real task box (the theme has polished its palette); the application
    palette is useless here - it stays light under dark style sheets."""
    cands = []
    if ref is not None:
        cands.append(ref)
    mw = Gui.getMainWindow()
    for w in mw.findChildren(QtWidgets.QWidget):
        if _class(w) == "SketcherGui::TaskSketcherMessages" and w.isVisible():
            cands.append(w)
            break
    for w in cands:
        pal = w.palette()
        bg = QtGui.QColor(pal.color(QtGui.QPalette.ColorRole.Window))
        fg = QtGui.QColor(pal.color(QtGui.QPalette.ColorRole.WindowText))
        lab = w.findChild(QtWidgets.QLabel)
        if lab is not None:
            fg = QtGui.QColor(lab.palette().color(QtGui.QPalette.ColorRole.WindowText))
        if bg.alpha() < 200 or abs(bg.lightness() - fg.lightness()) < 90:
            bg = QtGui.QColor(43, 45, 48) if fg.lightness() >= 128 else QtGui.QColor(246, 247, 248)
        if abs(bg.lightness() - fg.lightness()) >= 90:
            return bg, fg
    return QtGui.QColor(246, 247, 248), QtGui.QColor(27, 27, 27)


def text_color(widget):
    """Text colour that reads on the theme: some dark style sheets keep a light-theme palette
    (dark text), which made labels nearly invisible on the dark toolbar."""
    c = widget.palette().color(QtGui.QPalette.ColorRole.WindowText)
    try:
        dark = _theme_is_dark()
    except Exception:
        dark = False
    if dark and c.lightness() < 140:
        c = QtGui.QColor(228, 230, 233)
    elif not dark and c.lightness() > 160:
        c = QtGui.QColor(30, 30, 30)
    return c


def dim_color(widget, alpha=0.6):
    """Window text colour at reduced strength - readable on light and dark themes."""
    c = text_color(widget)
    return "rgba(%d,%d,%d,%d)" % (c.red(), c.green(), c.blue(), int(255 * alpha))


def bar_qss(widget):
    c = text_color(widget)
    return BAR_QSS.replace("@TABDIM@", dim_color(widget, 0.62)).replace("@SEP@", dim_color(widget, 0.25)) \
        .replace("palette(window-text)", "rgb(%d,%d,%d)" % (c.red(), c.green(), c.blue()))


class GroupWidget(QtWidgets.QWidget):
    """One Fusion-style group: big buttons on top, 'TITLE v' menu button below."""

    def __init__(self, title, spec, owner, proxy=False):
        super(GroupWidget, self).__init__()
        self.proxy = proxy
        self.title = title
        self.spec = spec
        self.owner = owner
        self.has_content = False
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(2, 0, 2, 0)
        lay.setSpacing(0)
        row = QtWidgets.QHBoxLayout()
        row.setSpacing(0)
        row.setContentsMargins(0, 0, 0, 0)
        lay.addLayout(row)

        if spec.get("finish"):
            b = QtWidgets.QToolButton()
            b.setIcon(nice_icon("Sketcher_LeaveSketch", make_icon("finish")))
            b.setIconSize(QtCore.QSize(28, 28))
            b.setToolTip("Finish Sketch")
            b.setAutoRaise(True)
            b.clicked.connect(lambda: run_cmd("Sketcher_LeaveSketch"))
            row.addWidget(b, 0, Qt.AlignmentFlag.AlignHCenter)
            lab = QtWidgets.QToolButton()
            lab.setText("FINISH SKETCH")
            lab.setProperty("flRole", "grouplabel")
            lab.setAutoRaise(True)
            lab.clicked.connect(lambda: run_cmd("Sketcher_LeaveSketch"))
            lay.addWidget(lab, 0, Qt.AlignmentFlag.AlignHCenter)
            self.has_content = "Sketcher_LeaveSketch" in all_commands()
            return

        if spec.get("snap"):
            grid = QtWidgets.QGridLayout()
            grid.setSpacing(1)
            self._snap_btns = []
            for i, (key, text, tip) in enumerate((("SnapToObjects", "Points", "Snap to points and edges"),
                                                   ("SnapToGrid", "Grid", "Snap to the sketch grid"))):
                b = QtWidgets.QToolButton()
                b.setText(text)
                b.setToolTip(tip)
                b.setCheckable(True)
                b.setChecked(sketch_snap_get(key))
                b.setAutoRaise(True)
                b.setMinimumWidth(54)
                b.toggled.connect(lambda on, k=key: sketch_snap_set(k, on))
                grid.addWidget(b, i, 0)
                self._snap_btns.append((key, b))
            row.addLayout(grid)
            lab = QtWidgets.QToolButton()
            lab.setText("SNAP")
            lab.setProperty("flRole", "grouplabel")
            lab.setAutoRaise(True)
            lay.addWidget(lab, 0, Qt.AlignmentFlag.AlignHCenter)
            self.has_content = True
            return

        for name in spec.get("big", []):
            acts = ribbon_actions(name, self.proxy)
            if not acts:
                continue
            b = QtWidgets.QToolButton()
            b.setDefaultAction(acts[0])
            b.setIconSize(QtCore.QSize(28, 28))
            b.setAutoRaise(True)
            b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
            row.addWidget(b)
            self.has_content = True

        small = [n for n in spec.get("small", []) if ribbon_actions(n, self.proxy)]
        if small:
            grid = QtWidgets.QGridLayout()
            grid.setSpacing(0)
            grid.setContentsMargins(4, 0, 0, 0)
            cols = (len(small) + 1) // 2
            for i, name in enumerate(small):
                b = QtWidgets.QToolButton()
                b.setDefaultAction(ribbon_actions(name, self.proxy)[0])
                b.setIconSize(QtCore.QSize(16, 16))
                b.setAutoRaise(True)
                grid.addWidget(b, i // cols, i % cols)
            row.addLayout(grid)
            self.has_content = True

        menu = QtWidgets.QMenu(self)
        last_sep = True
        for item in spec.get("menu", []):
            if item == "|":
                if not last_sep:
                    menu.addSeparator()
                    last_sep = True
                continue
            if isinstance(item, tuple):          # ("Title", [commands]) -> Fusion-style submenu
                sub_acts = [a for n in item[1] for a in ribbon_actions(n, self.proxy)[:1]]
                if not sub_acts:
                    continue
                sub = menu.addMenu(sub_acts[0].icon(), item[0])
                for a in sub_acts:
                    sub.addAction(a)
                last_sep = False
                self.has_content = True
                continue
            if item.startswith("fl:"):
                name, sub_title = item, ""
            else:
                name, _, sub_title = item.partition(":")
            acts = ribbon_actions(name, self.proxy)
            if not acts:
                continue
            if len(acts) > 1:
                sub = menu.addMenu(acts[0].icon(), sub_title or name)
                for a in acts:
                    sub.addAction(a)
            else:
                menu.addAction(acts[0])
            last_sep = False
            self.has_content = True
        if menu.actions() and menu.actions()[-1].isSeparator():
            menu.removeAction(menu.actions()[-1])

        lab = QtWidgets.QToolButton()
        lab.setText(title + " ▾")
        lab.setProperty("flRole", "grouplabel")
        lab.setAutoRaise(True)
        if menu.actions():
            lab.setMenu(menu)
            lab.setPopupMode(QtWidgets.QToolButton.ToolButtonPopupMode.InstantPopup)
        lay.addWidget(lab, 0, Qt.AlignmentFlag.AlignHCenter)
        self.menu = menu


def vsep():
    f = QtWidgets.QFrame()
    f.setFrameShape(QtWidgets.QFrame.Shape.VLine)
    f.setFrameShadow(QtWidgets.QFrame.Shadow.Plain)
    f.setProperty("flRole", "vsep")
    f.setFixedWidth(7)
    f.setStyleSheet("margin: 6px 3px;")
    return f


def _refresh_mdi_tabs(area):
    """Make QMdiArea re-measure its tab row (its margins follow the tab bar's size hint)."""
    try:
        shape = area.tabShape()
        other = (QtWidgets.QTabWidget.TabShape.Triangular if shape == QtWidgets.QTabWidget.TabShape.Rounded
                 else QtWidgets.QTabWidget.TabShape.Rounded)
        area.setTabShape(other)
        area.setTabShape(shape)
    except Exception:
        pass


class DocTabs(QtWidgets.QWidget):
    """Document tabs in the top bar, like Fusion ("Bracket*" while unsaved, x to close, + for a
    new design). They drive FreeCAD's MDI windows; the MDI area's own tab row is collapsed so the
    canvas (and the floating Browser) start right under the toolbar."""

    def __init__(self):
        super(DocTabs, self).__init__()
        h = QtWidgets.QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(2)
        self.bar = QtWidgets.QTabBar()
        self.bar.setDocumentMode(True)
        self.bar.setTabsClosable(True)
        self.bar.setExpanding(False)
        self.bar.setDrawBase(False)
        self.bar.setElideMode(Qt.TextElideMode.ElideRight)
        self.bar.setUsesScrollButtons(True)
        self.bar.setStyleSheet("QTabBar::tab { padding: 3px 10px; min-width: 60px; max-width: 220px;"
                               " font-size: 9pt; border: none; border-bottom: 2px solid transparent; }"
                               " QTabBar::tab:selected { border-bottom: 2px solid #0696D7; font-weight: 600; }")
        self.bar.currentChanged.connect(self._activate)
        self.bar.tabCloseRequested.connect(self._close)
        h.addWidget(self.bar, 0)
        self.plus = QtWidgets.QToolButton()
        self.plus.setText("+")
        self.plus.setToolTip("New Design")
        self.plus.setAutoRaise(True)
        self.plus.clicked.connect(lambda: run_cmd("Std_New"))
        h.addWidget(self.plus, 0)
        h.addStretch(1)
        self.subs = []
        self._sig = None

    @staticmethod
    def _area():
        areas = Gui.getMainWindow().findChildren(QtWidgets.QMdiArea)
        return areas[0] if areas else None

    @staticmethod
    def labels(subs):
        import re
        parsed = []
        for sub in subs:
            t = sub.windowTitle().replace("[*]", "")
            m = re.match(r"^(.*) : (\d+)$", t)
            parsed.append((m.group(1), m.group(2)) if m else (t, None))
        bases = [b for b, _ in parsed]
        out = []
        for sub, (base, num) in zip(subs, parsed):
            label = base if (num is None or bases.count(base) == 1) else "%s : %s" % (base, num)
            w = sub.widget()
            if sub.isWindowModified() or (w is not None and w.isWindowModified()):
                label += "*"
            out.append(label)
        return out

    def sync(self):
        area = self._area()
        if area is None:
            return
        subs = area.subWindowList(QtWidgets.QMdiArea.WindowOrder.CreationOrder)
        labels = self.labels(subs)
        active = area.activeSubWindow()
        cur = subs.index(active) if active in subs else -1
        sig = (tuple(id(x) for x in subs), tuple(labels), cur)
        if sig == self._sig:
            return
        self._sig = sig
        self.subs = subs
        self.bar.blockSignals(True)
        while self.bar.count() > len(subs):
            self.bar.removeTab(self.bar.count() - 1)
        for i, lab in enumerate(labels):
            if i < self.bar.count():
                if self.bar.tabText(i) != lab:
                    self.bar.setTabText(i, lab)
            else:
                self.bar.addTab(lab)
            self.bar.setTabToolTip(i, subs[i].windowTitle().replace("[*]", ""))
        if cur >= 0:
            self.bar.setCurrentIndex(cur)
        self.bar.blockSignals(False)
        self.setVisible(bool(subs))

    def _activate(self, i):
        area = self._area()
        if area is not None and 0 <= i < len(self.subs):
            area.setActiveSubWindow(self.subs[i])

    def _close(self, i):
        if 0 <= i < len(self.subs):
            self.subs[i].close()
            self._sig = None


class FusionBar(QtWidgets.QToolBar):
    def __init__(self, ctl):
        super(FusionBar, self).__init__("FusionLook")
        self.ctl = ctl
        self.setObjectName("FusionLookBar")
        self.setMovable(False)
        self.setFloatable(False)
        self.setAllowedAreas(Qt.ToolBarArea.TopToolBarArea)
        self.setStyleSheet(bar_qss(self))
        self.toggleViewAction().setVisible(False)

        root = QtWidgets.QWidget()
        root.setObjectName("FusionLookBarRoot")
        v = QtWidgets.QVBoxLayout(root)
        v.setContentsMargins(4, 1, 4, 2)
        v.setSpacing(1)

        # Row 1 - application bar: File, New/Open/Save, Undo/Redo ... settings
        r1 = QtWidgets.QHBoxLayout()
        r1.setSpacing(1)
        self.file_btn = QtWidgets.QToolButton()
        self.file_btn.setIcon(make_icon("file"))
        self.file_btn.setText("File \u25BE")
        self.file_btn.setToolTip("File")
        self.file_btn.setIconSize(QtCore.QSize(18, 18))
        self.file_btn.setAutoRaise(True)
        self.file_btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.file_menu = QtWidgets.QMenu(self.file_btn)
        self.file_menu.aboutToShow.connect(self._fill_file_menu)
        self.file_btn.setMenu(self.file_menu)
        self.file_btn.setPopupMode(QtWidgets.QToolButton.ToolButtonPopupMode.InstantPopup)
        r1.addWidget(self.file_btn)
        self.qat_layout = QtWidgets.QHBoxLayout()
        self.qat_layout.setSpacing(0)
        r1.addLayout(self.qat_layout)
        r1.addSpacing(10)
        self.doc_tabs = DocTabs()
        r1.addWidget(self.doc_tabs, 1)
        r1.addStretch(0)
        self.gear = QtWidgets.QToolButton()
        self.gear.setIcon(make_icon("gear"))
        self.gear.setToolTip("FusionLook settings")
        self.gear.setAutoRaise(True)
        self.gear.setMenu(ctl.settings_menu(self.gear))
        self.gear.setPopupMode(QtWidgets.QToolButton.ToolButtonPopupMode.InstantPopup)
        r1.addWidget(self.gear)
        v.addLayout(r1)

        line = QtWidgets.QFrame()
        line.setFrameShape(QtWidgets.QFrame.Shape.HLine)
        line.setFrameShadow(QtWidgets.QFrame.Shadow.Plain)
        line.setStyleSheet("color: palette(midlight);")
        v.addWidget(line)

        # Row 2 - workspace switcher on the left, tabs above the tool groups
        r2 = QtWidgets.QHBoxLayout()
        r2.setSpacing(6)
        self.ws_btn = QtWidgets.QToolButton()
        self.ws_btn.setProperty("flRole", "workspace")
        self.ws_btn.setSizePolicy(QtWidgets.QSizePolicy.Policy.Preferred,
                                  QtWidgets.QSizePolicy.Policy.Expanding)
        self.ws_btn.setMinimumWidth(110)
        self.ws_menu = QtWidgets.QMenu(self.ws_btn)
        self.ws_menu.aboutToShow.connect(self._fill_ws_menu)
        self.ws_btn.setMenu(self.ws_menu)
        self.ws_btn.setPopupMode(QtWidgets.QToolButton.ToolButtonPopupMode.InstantPopup)
        r2.addWidget(self.ws_btn)
        right = QtWidgets.QVBoxLayout()
        right.setSpacing(0)
        self.tabs_layout = QtWidgets.QHBoxLayout()
        self.tabs_layout.setSpacing(0)
        tabs_row = QtWidgets.QHBoxLayout()
        tabs_row.addLayout(self.tabs_layout)
        tabs_row.addStretch(1)
        right.addLayout(tabs_row)
        self.stack = QtWidgets.QStackedWidget()
        right.addWidget(self.stack)
        r2.addLayout(right, 1)
        v.addLayout(r2)
        self.addWidget(root)

        self._ctx_key = None
        self._tab_buttons = []
        self._tab_pages = {}
        self._active_tab = None
        self._user_tab = None
        self._qat_built = False

    # -- quick access toolbar -----------------------------------------------------------
    def _build_qat(self):
        if self._qat_built:
            return
        home = fl_action("fl:Home")
        if home is not None:
            hb = QtWidgets.QToolButton()
            hb.setDefaultAction(home)
            hb.setIconSize(QtCore.QSize(18, 18))
            hb.setAutoRaise(True)
            self.qat_layout.addWidget(hb)
        for name in ("Std_New", "Std_Open", "Std_Save", "Std_Undo", "Std_Redo"):
            acts = cmd_actions(name)
            if not acts:
                continue
            b = QtWidgets.QToolButton()
            b.setDefaultAction(acts[0])
            b.setIconSize(QtCore.QSize(18, 18))
            b.setAutoRaise(True)
            self.qat_layout.addWidget(b)
        self._qat_built = True

    def _fill_file_menu(self):
        m = self.file_menu
        m.clear()
        for name in ("fl:Home", "|", "Std_New", "Std_Open", "Std_RecentFiles", "Std_RecentMacros", "|", "Std_Save", "Std_SaveAs",
                     "Std_SaveCopy", "Std_SaveAll", "|", "Std_Import", "fl:Export", "Std_Export", "|",
                     "Std_Print", "Std_PrintPdf", "|", "Std_CloseActiveWindow", "Std_Quit"):
            if name == "|":
                m.addSeparator()
                continue
            if name.startswith("fl:"):
                a = fl_action(name)
                if a is not None:
                    m.addAction(a)
                continue
            if name in ("Std_RecentFiles", "Std_RecentMacros"):
                acts = [a for a in cmd_actions(name) if a.isVisible() and a.text()]
                if acts:
                    sub = m.addMenu("Open Recent" if name == "Std_RecentFiles" else "Recent Macros")
                    for a in acts:
                        sub.addAction(a)
                continue
            for a in cmd_actions(name)[:1]:
                if a.menu() is not None:
                    m.addMenu(a.menu())
                else:
                    m.addAction(a)
        # The complete classic menu bar lives here too, so nothing gets lost.
        m.addSeparator()
        classic = m.addMenu("Classic menus")
        try:
            for a in Gui.getMainWindow().menuBar().actions():
                if a.menu() is not None and a.isVisible():
                    classic.addMenu(a.menu())
        except Exception:
            pass

    # -- workspace switcher -------------------------------------------------------------
    def _fill_ws_menu(self):
        m = self.ws_menu
        m.clear()
        wbs = Gui.listWorkbenches()
        cur = self.ctl.ctx.wb
        for title, wb in WORKSPACES:
            if wb not in wbs and not (wb == "CAMWorkbench" and "PathWorkbench" in wbs):
                continue
            real = wb if wb in wbs else "PathWorkbench"
            a = m.addAction(title)
            a.setCheckable(True)
            a.setChecked(WB_TITLES.get(cur) == title)
            a.triggered.connect(lambda checked=False, w=real: self._activate_wb(w))
        m.addSeparator()
        sub = m.addMenu("All workbenches")
        items = []
        for name, wb in wbs.items():
            items.append((str(getattr(wb, "MenuText", name)), name))
        for text, name in sorted(items, key=lambda t: t[0].lower()):
            a = sub.addAction(text)
            a.setCheckable(True)
            a.setChecked(name == cur)
            a.triggered.connect(lambda checked=False, w=name: self._activate_wb(w))

    def _activate_wb(self, name):
        try:
            Gui.activateWorkbench(name)
        except Exception:
            warn_exc("workbench " + name)

    # -- tabs ---------------------------------------------------------------------------
    def _tabs_for(self, ctx):
        tabs = []
        if ctx.design:
            tabs += [("SOLID", SOLID_TAB), ("SURFACE", SURFACE_TAB), ("MESH", MESH_TAB)]
        tabs.append(("UTILITIES", UTILITIES_TAB))
        if ctx.editing_sketch:
            tabs.append(("SKETCH", SKETCH_TAB))
        return tabs

    def _page(self, title, groups):
        if title in self._tab_pages:
            return self._tab_pages[title]
        page = QtWidgets.QWidget()
        h = QtWidgets.QHBoxLayout(page)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)
        first = True
        for gtitle, spec in groups:
            g = GroupWidget(gtitle, spec, self, proxy=True)
            if not g.has_content:
                g.deleteLater()
                continue
            if not first:
                h.addWidget(vsep())
            h.addWidget(g)
            first = False
        h.addStretch(1)
        self.stack.addWidget(page)
        self._tab_pages[title] = page
        return page

    def update_context(self, ctx):
        self._build_qat()
        self.ws_btn.setText(WB_TITLES.get(ctx.wb, ctx.wb.replace("Workbench", "").upper() or "DESIGN")
                            + "  ▾")
        key = ctx.key()
        if key == self._ctx_key:
            return
        prev = self._ctx_key
        self._ctx_key = key
        if ctx.design:
            ensure_modules()
        tabs = self._tabs_for(ctx)
        for b in self._tab_buttons:
            self.tabs_layout.removeWidget(b)
            b.deleteLater()
        self._tab_buttons = []
        group = QtWidgets.QButtonGroup(self)
        group.setExclusive(True)
        for title, groups in tabs:
            b = QtWidgets.QToolButton()
            b.setText(title)
            b.setCheckable(True)
            b.setProperty("flRole", "tab")
            b.clicked.connect(lambda checked=False, t=title, g=groups: self.show_tab(t, g, user=True))
            group.addButton(b)
            self.tabs_layout.addWidget(b)
            self._tab_buttons.append(b)
        self._tab_group = group
        titles = [t for t, _ in tabs]
        entering_sketch = ctx.editing_sketch and not (prev and prev[2])
        if entering_sketch:
            want = "SKETCH"
        elif self._user_tab in titles and self._user_tab != "SKETCH":
            want = self._user_tab
        else:
            want = titles[0]
        self.show_tab(want, dict(tabs)[want])

    def show_tab(self, title, groups, user=False):
        page = self._page(title, groups)
        self.stack.setCurrentWidget(page)
        self._active_tab = title
        if user:
            self._user_tab = title
        for b in self._tab_buttons:
            b.setChecked(b.text() == title)

    def rebuild(self):
        """Drop cached pages (e.g. after new workbenches registered more commands)."""
        for page in list(self._tab_pages.values()):
            self.stack.removeWidget(page)
            page.deleteLater()
        self._tab_pages = {}
        self._ctx_key = None


# ----------------------------------------------------------------------------------------
# Timeline
# ----------------------------------------------------------------------------------------

def body_of(obj):
    try:
        for p in obj.InList:
            if p.TypeId == "PartDesign::Body":
                return p
    except Exception:
        pass
    return None


def mark_aux(o):
    """Helper objects FusionLook creates (profile binders) - kept out of the timeline."""
    try:
        if "FusionLookAux" not in o.PropertiesList:
            o.addProperty("App::PropertyBool", "FusionLookAux", "FusionLook", "Helper object created by FusionLook")
        o.FusionLookAux = True
        o.setEditorMode("FusionLookAux", 2)
    except Exception:
        pass


def is_aux(o):
    try:
        return bool(getattr(o, "FusionLookAux", False))
    except Exception:
        return False


def is_solid_feature(o):
    try:
        return o.isDerivedFrom("PartDesign::Feature")
    except Exception:
        return False


def is_error(o):
    try:
        st = o.State
        return ("Invalid" in st) or ("Error" in st)
    except Exception:
        return False


class TimelineStrip(QtWidgets.QWidget):
    CELL = 30
    PAD = 10
    H = 36

    def __init__(self, panel):
        super(TimelineStrip, self).__init__()
        self.panel = panel
        self.items = []
        self.marker = 0          # number of active (not rolled back) items
        self.selected = set()
        self.hover = -1
        self.drag_pos = None
        self._press = None
        self._live = QtCore.QTimer(self)
        self._live.setSingleShot(True)
        self._live.setInterval(220)
        self._live.timeout.connect(self._live_roll)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)    # Del deletes the selected features
        self.setFixedHeight(self.H)
        self.setSizePolicy(QtWidgets.QSizePolicy.Policy.Fixed, QtWidgets.QSizePolicy.Policy.Fixed)

    # geometry helpers
    def marker_pos(self):
        return self.drag_pos if self.drag_pos is not None else self.marker

    def bx(self, pos):
        return self.PAD + pos * self.CELL

    def item_at(self, x):
        i = int(math.floor((x - self.PAD) / float(self.CELL)))
        return i if 0 <= i < len(self.items) else -1

    def set_items(self, items, marker, selected):
        self.items = items
        self.marker = marker
        self.selected = selected
        self.setFixedWidth(self.PAD * 2 + max(1, len(items)) * self.CELL + 6)
        self.update()

    def sizeHint(self):
        return QtCore.QSize(self.width(), self.H)

    def paintEvent(self, ev):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        pal = self.palette()
        base = pal.color(QtGui.QPalette.ColorRole.Window)
        dark = base.lightness() < 128
        track = base.lighter(125) if dark else base.darker(110)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(track)
        n = len(self.items)
        p.drawRoundedRect(QtCore.QRectF(self.PAD - 4, 4, max(1, n) * self.CELL + 8, self.H - 8), 4, 4)
        mpos = self.marker_pos()
        icon_sz = 20
        for i, it in enumerate(self.items):
            x = self.bx(i)
            cell = QtCore.QRectF(x + 2, 6, self.CELL - 4, self.H - 12)
            if it["name"] in self.selected:
                p.setBrush(QtGui.QColor(ACCENT.red(), ACCENT.green(), ACCENT.blue(), 110))
                p.setPen(QtGui.QPen(ACCENT, 1.5))
                p.drawRoundedRect(cell, 3, 3)
            elif i == self.hover:
                p.setBrush(QtGui.QColor(ACCENT.red(), ACCENT.green(), ACCENT.blue(), 45))
                p.setPen(Qt.PenStyle.NoPen)
                p.drawRoundedRect(cell, 3, 3)
            if it["error"]:
                p.setBrush(QtGui.QColor(220, 60, 50, 70))
                p.setPen(QtGui.QPen(QtGui.QColor(220, 60, 50), 1.2))
                p.drawRoundedRect(cell, 3, 3)
            p.setOpacity(0.28 if i >= mpos else 1.0)
            pm = it["icon"].pixmap(icon_sz, icon_sz)
            p.drawPixmap(int(x + (self.CELL - icon_sz) / 2), int((self.H - icon_sz) / 2), pm)
            p.setOpacity(1.0)
            if it["suppressed"]:
                p.setPen(QtGui.QPen(QtGui.QColor(200, 70, 60), 2))
                p.drawLine(QtCore.QPointF(x + 5, self.H - 9), QtCore.QPointF(x + self.CELL - 5, 9))
        drop = getattr(self, "_drop", None)
        if drop is not None:
            dx = self.bx(drop)
            p.setPen(QtGui.QPen(ACCENT, 3))
            p.drawLine(QtCore.QPointF(dx, 3), QtCore.QPointF(dx, self.H - 3))
        # marker (Fusion: vertical bar with a grip on top)
        mx = self.bx(mpos)
        col = pal.color(QtGui.QPalette.ColorRole.WindowText)
        p.setPen(QtGui.QPen(col, 2))
        p.drawLine(QtCore.QPointF(mx, 5), QtCore.QPointF(mx, self.H - 3))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(col)
        p.drawRoundedRect(QtCore.QRectF(mx - 4, 1, 8, 9), 2, 2)
        p.end()

    def event(self, ev):
        if ev.type() == QtCore.QEvent.Type.ToolTip:
            i = self.item_at(ev.pos().x())
            if i >= 0:
                it = self.items[i]
                extra = []
                if it["suppressed"]:
                    extra.append("suppressed")
                if it["error"]:
                    extra.append("error")
                if i >= self.marker_pos():
                    extra.append("rolled back")
                QtWidgets.QToolTip.showText(ev.globalPos(), "<b>%s</b><br>%s%s" % (
                    it["label"], it["type"], (" &middot; " + ", ".join(extra)) if extra else ""), self)
            elif abs(ev.pos().x() - self.bx(self.marker_pos())) <= 6:
                QtWidgets.QToolTip.showText(ev.globalPos(), "Drag the marker to roll back the history", self)
            else:
                QtWidgets.QToolTip.hideText()
            return True
        return super(TimelineStrip, self).event(ev)

    def mousePressEvent(self, ev):
        x = ev.pos().x()
        if ev.button() == Qt.MouseButton.LeftButton:
            if abs(x - self.bx(self.marker_pos())) <= 7:
                self.drag_pos = self.marker_pos()
                self.setCursor(Qt.CursorShape.SizeHorCursor)
                return
            i = self.item_at(x)
            if i >= 0:
                add = bool(ev.modifiers() & Qt.KeyboardModifier.ControlModifier)
                self.panel.select(self.items[i]["obj"], add)
                self._press = (i, x)           # a drag reorders the feature (Fusion)
        super(TimelineStrip, self).mousePressEvent(ev)

    def drop_index(self, x):
        return max(0, min(len(self.items), int(round((x - self.PAD) / float(self.CELL)))))

    def mouseMoveEvent(self, ev):
        x = ev.pos().x()
        if self.drag_pos is not None:
            pos = int(round((x - self.PAD) / float(self.CELL)))
            pos = max(0, min(len(self.items), pos))
            if pos != self.drag_pos:
                self.drag_pos = pos
                self.update()
                self._live.start()      # roll the model live while dragging, like Fusion
            return
        if self._press is not None and (ev.buttons() & Qt.MouseButton.LeftButton):
            if abs(x - self._press[1]) > 8:
                self._drop = self.drop_index(x)
                self.setCursor(Qt.CursorShape.DragMoveCursor)
                self.update()
            return
        h = self.item_at(x)
        near_marker = abs(x - self.bx(self.marker_pos())) <= 7
        self.setCursor(Qt.CursorShape.SizeHorCursor if near_marker else Qt.CursorShape.ArrowCursor)
        if h != self.hover:
            self.hover = h
            self.update()

    def _live_roll(self):
        if self.drag_pos is not None and self.drag_pos != self.marker:
            self.panel.roll_to(self.drag_pos)

    def mouseReleaseEvent(self, ev):
        if self.drag_pos is not None:
            self._live.stop()
            pos = self.drag_pos
            self.drag_pos = None
            self.setCursor(Qt.CursorShape.ArrowCursor)
            self.update()
            if pos != self.marker:
                self.panel.roll_to(pos)
            return
        press, self._press = self._press, None
        drop = getattr(self, "_drop", None)
        self._drop = None
        if press is not None and drop is not None:
            self.setCursor(Qt.CursorShape.ArrowCursor)
            self.update()
            i = press[0]
            if drop not in (i, i + 1):
                self.panel.move_feature(i, drop)
            return
        super(TimelineStrip, self).mouseReleaseEvent(ev)

    def leaveEvent(self, ev):
        self.hover = -1
        self.update()

    def mouseDoubleClickEvent(self, ev):
        i = self.item_at(ev.pos().x())
        if i >= 0:
            self.panel.edit(self.items[i]["obj"])

    def contextMenuEvent(self, ev):
        i = self.item_at(ev.pos().x())
        if i < 0:
            return
        it = self.items[i]
        o = it["obj"]
        if it["name"] not in self.selected:
            self.panel.select(o, False)
            self.selected = {it["name"]}
        m = QtWidgets.QMenu(self)
        is_sk = o.isDerivedFrom("Sketcher::SketchObject")
        m.addAction("Edit Sketch" if is_sk else "Edit Feature", lambda: self.panel.edit(o))
        prof = getattr(o, "Profile", None)
        prof = prof[0] if isinstance(prof, (tuple, list)) and prof else prof
        if prof is not None and hasattr(prof, "isDerivedFrom") and prof.isDerivedFrom("Sketcher::SketchObject"):
            m.addAction("Edit Profile Sketch", lambda: self.panel.edit(prof))
        m.addAction("Rename", lambda: self.panel.rename(o))
        m.addSeparator()
        m.addAction("Roll History Marker Here", lambda: self.panel.roll_to(i + 1))
        m.addAction("Roll History Marker to End", lambda: self.panel.roll_to(len(self.items)))
        m.addSeparator()
        if hasattr(o, "Suppressed"):
            m.addAction("Unsuppress Features" if it["suppressed"] else "Suppress Features",
                        lambda: self.panel.toggle_suppress(o))
        m.addAction("Show / Hide", lambda: self.panel.toggle_visibility(o))
        m.addAction("Find in Browser", lambda: self.panel.select(o, False))
        m.addSeparator()
        a = m.addAction("Delete", lambda: self.panel.delete_selected())
        a.setShortcut(QtGui.QKeySequence(QtGui.QKeySequence.StandardKey.Delete))
        m.exec(ev.globalPos()) if hasattr(m, "exec") else m.exec_(ev.globalPos())

    def keyPressEvent(self, ev):
        if ev.key() in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace) and self.selected:
            self.panel.delete_selected()
            return
        super(TimelineStrip, self).keyPressEvent(ev)


class TimelinePanel(QtWidgets.QWidget):
    def __init__(self, ctl):
        super(TimelinePanel, self).__init__()
        self.ctl = ctl
        self.setObjectName("FusionLookTimelinePanel")
        h = QtWidgets.QHBoxLayout(self)
        h.setContentsMargins(6, 0, 6, 0)
        h.setSpacing(1)
        self.btns = {}
        for kind, tip in (("first", "Move to Beginning"), ("prev", "Step Back"), ("play", "Play"),
                          ("next", "Step Forward"), ("last", "Move to End")):
            b = QtWidgets.QToolButton()
            b.setIcon(make_icon(kind))
            b.setIconSize(QtCore.QSize(16, 16))
            b.setToolTip(tip)
            b.setAutoRaise(True)
            b.clicked.connect(lambda checked=False, k=kind: self.transport(k))
            h.addWidget(b)
            self.btns[kind] = b
        h.addSpacing(6)
        self.scroll = QtWidgets.QScrollArea()
        self.scroll.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
        self.scroll.setWidgetResizable(False)
        self.scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.strip = TimelineStrip(self)
        self.scroll.setWidget(self.strip)
        self.scroll.setFixedHeight(TimelineStrip.H + 12)
        self.scroll.setStyleSheet("QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; }")
        h.addWidget(self.scroll, 1)
        self.hint = QtWidgets.QLabel("")
        self.hint.setStyleSheet("color: %s; padding-left: 8px;" % dim_color(self.hint, 0.6))
        h.addWidget(self.hint)
        self.body_btn = QtWidgets.QToolButton()
        self.body_btn.setAutoRaise(True)
        self.body_btn.setToolTip("Timeline of this body")
        self.body_menu = QtWidgets.QMenu(self.body_btn)
        self.body_menu.aboutToShow.connect(self._fill_body_menu)
        self.body_btn.setMenu(self.body_menu)
        self.body_btn.setPopupMode(QtWidgets.QToolButton.ToolButtonPopupMode.InstantPopup)
        h.addWidget(self.body_btn)
        self.gear = QtWidgets.QToolButton()
        self.gear.setIcon(make_icon("gear"))
        self.gear.setIconSize(QtCore.QSize(16, 16))
        self.gear.setAutoRaise(True)
        self.gear.setToolTip("Timeline settings")
        self.gear.setMenu(ctl.settings_menu(self.gear))
        self.gear.setPopupMode(QtWidgets.QToolButton.ToolButtonPopupMode.InstantPopup)
        h.addWidget(self.gear)

        self.body = None
        self._sig = None
        self._last_body = None
        self._icon_cache = {}
        self._override = None    # (tip name, marker position) chosen by the user
        self._play = QtCore.QTimer(self)
        self._play.setInterval(450)
        self._play.timeout.connect(self._play_step)

    # -- data ---------------------------------------------------------------------------
    def resolve_body(self):
        gd = Gui.ActiveDocument
        if gd is None:
            return None
        doc = gd.Document
        try:
            b = gd.ActiveView.getActiveObject("pdbody")
            if b is not None:
                return b
        except Exception:
            pass
        bodies = [o for o in doc.Objects if o.TypeId == "PartDesign::Body"]
        if not bodies:
            return None
        try:
            for s in Gui.Selection.getSelection(doc.Name):
                if s in bodies:
                    return s
                b = body_of(s)
                if b is not None:
                    return b
        except Exception:
            pass
        try:
            if self._last_body is not None and self._last_body in bodies:
                return self._last_body
        except Exception:
            self._last_body = None
        return bodies[0]

    def icon_for(self, o):
        key = (o.Document.Name, o.Name, o.TypeId, getattr(o, "Suppressed", False))
        ic = self._icon_cache.get(key)
        if ic is None:
            ic = None
            if _icons is not None and P().GetBool("FusionIcons", True):
                ic = _icons.type_icon(o.TypeId)
            if ic is None:
                try:
                    ic = o.ViewObject.Icon
                except Exception:
                    ic = None
            if ic is None or (hasattr(ic, "isNull") and ic.isNull()):
                ic = QtGui.QIcon.fromTheme("document-new")
            self._icon_cache[key] = ic
        return ic

    def refresh(self):
        try:
            body = self.resolve_body()
        except Exception:
            body = None
        if body is None:
            sig = ("none", Gui.ActiveDocument is not None)
            if sig != self._sig:
                self._sig = sig
                self.body = None
                self.strip.set_items([], 0, set())
                self.body_btn.setText("")
                self.body_btn.setVisible(False)
                self.hint.setText("No body - create one with SOLID › CREATE › New Sketch"
                                  if Gui.ActiveDocument else "")
            return
        try:
            group = [o for o in body.Group if not is_aux(o)]
            tip = body.Tip
            names = [o.Name for o in group]
            sel = set()
            try:
                for s in Gui.Selection.getSelection(body.Document.Name):
                    sel.add(s.Name)
            except Exception:
                pass
            sig = (body.Document.Name, body.Name, body.Label,
                   tuple((o.Name, o.Label, bool(getattr(o, "Suppressed", False)), is_error(o)) for o in group),
                   tip.Name if tip is not None else None, tuple(sorted(sel.intersection(names))),
                   self._override)
        except Exception:
            return  # objects being deleted; try again on the next tick
        if sig == self._sig:
            return
        moved = self._sig is None or len(self._sig) < 5 or self._sig[4] != sig[4]
        self._sig = sig
        self.body = body
        self._last_body = body
        items = []
        for o in group:
            try:
                items.append(dict(obj=o, name=o.Name, label=o.Label, icon=self.icon_for(o),
                                  type=o.TypeId.split("::")[-1],
                                  suppressed=bool(getattr(o, "Suppressed", False)), error=is_error(o)))
            except Exception:
                pass
        tip_index = names.index(tip.Name) if tip is not None and tip.Name in names else -1
        base = tip_index + 1
        # FreeCAD's tip is always the last SOLID feature. Sketches and planes made after it are
        # not rolled back - in Fusion the marker sits at the very end after every new step.
        marker = base if any(is_solid_feature(o) for o in group[base:]) else len(group)
        ov = self._override
        if ov is not None and ov[0] == (tip.Name if tip is not None else None) and ov[2] == tuple(names) \
                and base <= ov[1] <= len(group) and not any(is_solid_feature(o) for o in group[base:ov[1]]):
            marker = ov[1]      # the user rolled the marker in front of sketches/datums
        self.strip.set_items(items, marker, sel)
        self.hint.setText("" if items else "Empty body - start with a sketch")
        self.body_btn.setVisible(True)
        self.body_btn.setText(body.Label + " ▾")
        if moved:
            self.scroll.ensureVisible(self.strip.bx(marker), TimelineStrip.H // 2, 60, 0)

    def _fill_body_menu(self):
        m = self.body_menu
        m.clear()
        gd = Gui.ActiveDocument
        if gd is None:
            return
        for o in gd.Document.Objects:
            if o.TypeId != "PartDesign::Body":
                continue
            a = m.addAction(self.icon_for(o), o.Label)
            a.setCheckable(True)
            a.setChecked(o == self.body)
            a.triggered.connect(lambda checked=False, b=o: self.activate_body(b))

    def activate_body(self, b):
        try:
            Gui.ActiveDocument.ActiveView.setActiveObject("pdbody", b)
        except Exception:
            pass
        self._last_body = b
        self._sig = None
        self.refresh()

    # -- actions ------------------------------------------------------------------------
    def select(self, o, add):
        try:
            if not add:
                Gui.Selection.clearSelection()
            Gui.Selection.addSelection(o.Document.Name, o.Name)
        except Exception:
            warn_exc("select")

    def edit(self, o):
        try:
            Gui.getDocument(o.Document.Name).setEdit(o.Name)
        except Exception:
            warn_exc("edit")

    def rename(self, o):
        text, ok = QtWidgets.QInputDialog.getText(Gui.getMainWindow(), "Rename", "Name:",
                                                  QtWidgets.QLineEdit.EchoMode.Normal, o.Label)
        if ok and text:
            doc = o.Document
            doc.openTransaction("Rename")
            o.Label = text
            doc.commitTransaction()

    def move_feature(self, i, drop):
        """Drag a feature to another place in the timeline (dependencies permitting)."""
        b = self.body
        items = [it["obj"] for it in self.strip.items]
        if b is None or not (0 <= i < len(items)):
            return False
        x = items[i]
        def deps(o):
            """Real dependencies (the BaseFeature chain is re-linked by the move itself)."""
            out, todo = set(), [o]
            while todo:
                c = todo.pop()
                base = getattr(c, "BaseFeature", None)
                for d in c.OutList:
                    if d is base or d.Name in out:
                        continue
                    out.add(d.Name)
                    todo.append(d)
            return out
        if drop < i:
            dx = deps(x)
            blocked = [o for o in items[drop:i] if o.Name in dx]
        else:
            blocked = [o for o in items[i + 1:drop] if x.Name in deps(o)]
        if blocked:
            Gui.getMainWindow().statusBar().showMessage(
                "%s cannot move past %s (it depends on it)" % (x.Label, blocked[0].Label), 6000)
            return False
        doc = b.Document
        was_last = b.Tip is not None and all(not is_solid_feature(o) for o in items[items.index(b.Tip) + 1:]) \
            if b.Tip in items else True
        doc.openTransaction("Move feature")
        try:
            if drop > i:
                target, after = items[drop - 1], True
            else:
                target, after = items[drop], False
            b.removeObject(x)
            b.insertObject(x, target, after)
            if was_last:
                solids = [o for o in b.Group if is_solid_feature(o)]
                if solids and b.Tip != solids[-1]:
                    b.Tip = solids[-1]
            doc.recompute()
            doc.commitTransaction()
            log_event("timeline: moved %s" % x.Name)
        except Exception:
            doc.abortTransaction()
            warn_exc("move feature")
            return False
        self._sig = None
        self.refresh()
        return True

    def delete_selected(self):
        """Delete the selected timeline features (FreeCAD asks about dependent features)."""
        names = [it["name"] for it in self.strip.items if it["name"] in self.strip.selected]
        b = self.body
        if not names or b is None:
            return
        doc = b.Document
        try:
            Gui.Selection.clearSelection()
            for n in names:
                Gui.Selection.addSelection(doc.Name, n)
            Gui.runCommand("Std_Delete", 0)
        except Exception:
            warn_exc("timeline delete")
        self._sig = None
        QtCore.QTimer.singleShot(50, self.refresh)

    def toggle_suppress(self, o):
        doc = o.Document
        doc.openTransaction("Suppress")
        o.Suppressed = not o.Suppressed
        doc.recompute()
        doc.commitTransaction()

    def toggle_visibility(self, o):
        try:
            o.Visibility = not o.Visibility
        except Exception:
            warn_exc("visibility")

    def roll_to(self, pos):
        """Move the history marker so that the first `pos` items stay active (0 = none).

        FreeCAD only accepts a solid feature as the tip, so the tip goes to the last solid
        feature before the marker; sketches/datums after it simply stay in front of the marker."""
        b = self.body
        if b is None:
            return
        items = self.strip.items
        pos = max(0, min(len(items), pos))
        target = None
        for it in items[:pos]:
            if is_solid_feature(it["obj"]):
                target = it["obj"]
        cur = b.Tip
        same = (target is None and cur is None) or (target is not None and cur is not None
                                                    and target.Name == cur.Name)
        if not same:
            doc = b.Document

            def tip_ok():
                t = b.Tip
                return (t is None) if target is None else (t is not None and t.Name == target.Name)

            try:
                if "PartDesign_MoveTip" in all_commands():
                    Gui.Selection.clearSelection()
                    Gui.Selection.addSelection(doc.Name, (target or b).Name)
                    Gui.runCommand("PartDesign_MoveTip", 0)
                if not tip_ok():
                    raise RuntimeError("MoveTip did not move the tip")
            except Exception:
                doc.openTransaction("Move history marker")
                if cur is not None:
                    cur.Visibility = False
                b.Tip = target
                if target is not None:
                    target.Visibility = True
                doc.recompute()
                doc.commitTransaction()
        self._override = (target.Name if target is not None else None, pos,
                          tuple(it["obj"].Name for it in items))
        self._sig = None
        self.refresh()

    def transport(self, kind):
        n = len(self.strip.items)
        cur = self.strip.marker
        if kind == "first":
            self._play.stop()
            self.roll_to(0)
        elif kind == "prev":
            self._play.stop()
            self.roll_to(cur - 1)
        elif kind == "next":
            self._play.stop()
            self.roll_to(cur + 1)
        elif kind == "last":
            self._play.stop()
            self.roll_to(n)
        elif kind == "play":
            if self._play.isActive():
                self._play.stop()
            else:
                if cur >= n:
                    self.roll_to(0)
                self._play.start()

    def _play_step(self):
        n = len(self.strip.items)
        cur = self.strip.marker
        if cur >= n:
            self._play.stop()
            return
        self.roll_to(cur + 1)


class TimelineDock(QtWidgets.QDockWidget):
    def __init__(self, ctl):
        super(TimelineDock, self).__init__("Timeline")
        self.setObjectName("FusionLookTimeline")
        self.panel = TimelinePanel(ctl)
        self.setWidget(self.panel)
        self.setTitleBarWidget(QtWidgets.QWidget())
        self.setFeatures(QtWidgets.QDockWidget.DockWidgetFeature.NoDockWidgetFeatures)
        self.setAllowedAreas(Qt.DockWidgetArea.BottomDockWidgetArea)
        self.toggleViewAction().setVisible(False)


# ----------------------------------------------------------------------------------------
# Navigation bar at the bottom centre of each 3D view
# ----------------------------------------------------------------------------------------

class NavBar(QtWidgets.QFrame):
    def __init__(self, parent):
        super(NavBar, self).__init__(parent)
        self.setObjectName("FusionLookNavBar")
        self.setStyleSheet(
            "#FusionLookNavBar { background: rgba(250,250,250,235); border: 1px solid rgba(0,0,0,60);"
            " border-radius: 4px; }"
            "#FusionLookNavBar QToolButton { border: 1px solid transparent; border-radius: 3px; padding: 1px; }"
            "#FusionLookNavBar QToolButton:hover { background: rgba(6,150,215,45); }"
            "#FusionLookNavBar QToolButton::menu-indicator { image: none; width: 0px; }")
        h = QtWidgets.QHBoxLayout(self)
        h.setContentsMargins(4, 2, 4, 2)
        h.setSpacing(1)

        def add_cmd(name):
            acts = cmd_actions(name)
            if acts:
                b = QtWidgets.QToolButton()
                b.setDefaultAction(acts[0])
                b.setIconSize(QtCore.QSize(18, 18))
                b.setAutoRaise(True)
                h.addWidget(b)

        def add_menu(icon, tip, entries):
            b = QtWidgets.QToolButton()
            b.setIcon(icon)
            b.setIconSize(QtCore.QSize(18, 18))
            b.setToolTip(tip)
            b.setAutoRaise(True)
            m = QtWidgets.QMenu(b)
            for e in entries:
                if e == "|":
                    m.addSeparator()
                elif isinstance(e, tuple):
                    title, fn, checked = e
                    a = m.addAction(title)
                    if checked is not None:
                        a.setCheckable(True)
                        a.setChecked(checked())
                        m.aboutToShow.connect(lambda a=a, c=checked: a.setChecked(c()))
                    a.triggered.connect(fn)
                else:
                    for a in cmd_actions(e)[:1]:
                        if a.menu() is not None:
                            m.addMenu(a.menu())
                        else:
                            m.addAction(a)
            b.setMenu(m)
            b.setPopupMode(QtWidgets.QToolButton.ToolButtonPopupMode.InstantPopup)
            h.addWidget(b)

        for name in ("Std_ViewHome", "Std_AlignToSelection", "Std_ViewBoxZoom", "Std_ViewFitAll",
                     "Std_ViewFitSelection"):
            add_cmd(name)
        line = QtWidgets.QFrame()
        line.setFrameShape(QtWidgets.QFrame.Shape.VLine)
        h.addWidget(line)
        add_menu(make_icon("display"), "Display Settings",
                 ["Std_DrawStyle", "|", "Std_OrthographicCamera", "Std_PerspectiveCamera", "|",
                  "Std_ToggleClipPlane", "Std_ShowSelection", "Std_HideSelection", "Std_ToggleVisibility"])
        gb = QtWidgets.QToolButton()
        gb.setIcon(make_icon("grid"))
        gb.setIconSize(QtCore.QSize(18, 18))
        gb.setToolTip("Grid and Snaps")
        gb.setAutoRaise(True)
        gm = QtWidgets.QMenu(gb)
        gm.aboutToShow.connect(lambda m=gm: fill_grid_menu(m))
        gb.setMenu(gm)
        gb.setPopupMode(QtWidgets.QToolButton.ToolButtonPopupMode.InstantPopup)
        h.addWidget(gb)
        add_menu(make_icon("viewports"), "Viewports",
                 ["Std_ViewCreate", "Std_ViewDockUndockFullscreen", "|", "Std_ViewIsometric",
                  "Std_ViewFront", "Std_ViewTop", "Std_ViewRight"])
        self.adjustSize()

    def place(self):
        p = self.parentWidget()
        if p is None:
            return
        x = int((p.width() - self.width()) / 2)
        y = p.height() - self.height() - 10
        if self.x() != x or self.y() != y:
            self.move(x, y)
        if not self.isVisible():
            self.show()
        self.raise_()


# ----------------------------------------------------------------------------------------
# Layout grid on the ground (XY) plane
# ----------------------------------------------------------------------------------------

class GroundGrid(object):
    """Finite layout grid on the XY plane.

    Size: 'auto' (fits the visible model, centred on the origin) or a fixed size in mm.
    Spacing follows the zoom level (1-2-5 steps); the outer part fades out like in Fusion."""
    NAME = "FusionLookGrid"
    _counter = [0]
    _states = {}
    PIECES = 12          # each line is split so its ends can fade out
    _bbox_cache = {}

    @staticmethod
    def toggle():
        P().SetBool("ShowGroundGrid", not P().GetBool("ShowGroundGrid", True))

    @staticmethod
    def size_mode():
        return P().GetString("GridSize", "auto") or "auto"

    def __init__(self):
        from pivy import coin
        self.coin = coin

    def _views(self):
        for dname in App.listDocuments():
            gd = Gui.getDocument(dname)
            if gd is None:
                continue
            try:
                views = gd.mdiViewsOfType("Gui::View3DInventor")
            except Exception:
                views = []
            for v in views:
                yield gd, v

    def _find(self, sg):
        n = sg.getNumChildren()
        for i in range(n - 1, -1, -1):
            c = sg.getChild(i)
            nm = c.getName().getString()
            if nm.startswith(self.NAME):
                return self._states.get(nm)
        return None

    def _create(self, sg):
        coin = self.coin
        self._counter[0] += 1
        name = "%s_%d" % (self.NAME, self._counter[0])
        sw = coin.SoSwitch()
        sw.setName(name)
        sep = coin.SoSeparator()
        sw.addChild(sep)
        t = coin.SoType.fromName("SoSkipBoundingGroup")
        grp = t.createInstance() if not t.isBad() else coin.SoSeparator()
        sep.addChild(grp)
        ps = coin.SoPickStyle()
        ps.style = coin.SoPickStyle.UNPICKABLE
        grp.addChild(ps)
        lm = coin.SoLightModel()
        lm.model = coin.SoLightModel.BASE_COLOR
        grp.addChild(lm)
        xf = coin.SoTransform()        # identity = ground plane, else the sketch plane
        grp.addChild(xf)
        tr = coin.SoTranslation()
        grp.addChild(tr)
        dyn = coin.SoSeparator()        # rebuilt whenever spacing/size changes
        grp.addChild(dyn)
        sg.addChild(sw)
        st = dict(name=name, switch=sw, xf=xf, trans=tr, dyn=dyn, key=None, minor=None, place=None)
        self._states[name] = st
        return st

    # -- geometry helpers -------------------------------------------------------------------
    @staticmethod
    def _nice_down(x):
        """Largest 1/2/5 x 10^n <= x."""
        e = math.floor(math.log10(x))
        b = 10.0 ** e
        for m in (5.0, 2.0, 1.0):
            if m * b <= x * 1.0000001:
                return m * b, m
        return b, 1.0

    @staticmethod
    def _nice_up(x):
        e = math.floor(math.log10(x))
        b = 10.0 ** e
        for m in (1.0, 2.0, 5.0, 10.0):
            if m * b >= x * 0.9999999:
                return m * b
        return 10.0 * b

    def _model_radius(self, doc):
        """Half-size of the visible model around the origin (cached ~1.5 s per document)."""
        import time
        now = time.time()
        key = doc.Name
        c = self._bbox_cache.get(key)
        if c is not None and now - c[0] < 1.5:
            return c[1]
        r = 0.0
        try:
            for o in doc.Objects:
                if not o.isDerivedFrom("Part::Feature") or o.isDerivedFrom("Part::Datum"):
                    continue
                vo = getattr(o, "ViewObject", None)
                if vo is None or not vo.Visibility:
                    continue
                bb = o.Shape.BoundBox
                if not bb.isValid() or bb.DiagonalLength > 1e7:
                    continue
                r = max(r, abs(bb.XMin), abs(bb.XMax), abs(bb.YMin), abs(bb.YMax))
        except Exception:
            pass
        self._bbox_cache[key] = (now, r)
        return r

    FADE_START = 0.62
    BANDS = 7

    def _bands(self, fade):
        """[(t0, t1, opacity)] - opacity bands from the centre (t=0) to the edge (t=1)."""
        if not fade:
            return [(0.0, 1.0, 1.0)]
        out = [(0.0, self.FADE_START, 1.0)]
        step = (1.0 - self.FADE_START) / self.BANDS
        for i in range(self.BANDS):
            t0 = self.FADE_START + i * step
            tm = t0 + step / 2.0
            f = max(0.0, 1.0 - (tm - self.FADE_START) / (1.0 - self.FADE_START)) ** 1.2
            out.append((t0, t0 + step, f))
        return out

    def _band_of(self, t, bands):
        for i, (t0, t1, _) in enumerate(bands):
            if t < t1 or i == len(bands) - 1:
                return i
        return len(bands) - 1

    def _add_lines(self, parent, segs, color, alpha, width, H, bands):
        """Lines split into pieces; every opacity band becomes one line set (one transparency)."""
        coin = self.coin
        n = 16 if len(bands) > 1 else 1
        per_band = [[] for _ in bands]
        for (x0, y0), (x1, y1) in segs:
            for k in range(n):
                a0, a1 = k / float(n), (k + 1) / float(n)
                p0 = (x0 + (x1 - x0) * a0, y0 + (y1 - y0) * a0, 0.0)
                p1 = (x0 + (x1 - x0) * a1, y0 + (y1 - y0) * a1, 0.0)
                t = max(abs(p0[0] + p1[0]), abs(p0[1] + p1[1])) / (2.0 * H)
                per_band[self._band_of(t, bands)].append((p0, p1))
        for (t0, t1, f), pieces in zip(bands, per_band):
            if not pieces or f * alpha < 0.03:
                continue
            sep = coin.SoSeparator()
            m = coin.SoMaterial()
            m.diffuseColor = color
            m.transparency = 1.0 - alpha * f
            d = coin.SoDrawStyle()
            d.lineWidth = width
            co = coin.SoCoordinate3()
            pts = [p for seg in pieces for p in seg]
            co.point.setValues(0, len(pts), pts)
            ls = coin.SoLineSet()
            ls.numVertices.setValues(0, len(pieces), [2] * len(pieces))
            for node in (m, d, co, ls):
                sep.addChild(node)
            parent.addChild(sep)

    def _add_fill(self, parent, H, bands, color, alpha):
        """Soft ground plate under the grid (square rings, each with its own opacity)."""
        coin = self.coin
        for (t0, t1, f) in bands:
            if f * alpha < 0.01:
                continue
            a, b = t0 * H, t1 * H
            if a <= 0:
                quads = [((-b, -b), (b, -b), (b, b), (-b, b))]
            else:
                quads = [((-b, -b), (b, -b), (b, -a), (-b, -a)), ((-b, a), (b, a), (b, b), (-b, b)),
                         ((-b, -a), (-a, -a), (-a, a), (-b, a)), ((a, -a), (b, -a), (b, a), (a, a))]
            sep = coin.SoSeparator()
            m = coin.SoMaterial()
            m.diffuseColor = color
            m.transparency = 1.0 - alpha * f
            co = coin.SoCoordinate3()
            pts = [(x, y, -0.001 * H) for q in quads for (x, y) in q]
            co.point.setValues(0, len(pts), pts)
            fs = coin.SoFaceSet()
            fs.numVertices.setValues(0, len(quads), [4] * len(quads))
            for node in (m, co, fs):
                sep.addChild(node)
            parent.addChild(sep)

    @staticmethod
    def _sketch_radius(sk):
        r = 0.0
        try:
            for g in sk.Geometry:
                for attr in ("StartPoint", "EndPoint", "Center", "Location"):
                    p = getattr(g, attr, None)
                    if p is not None:
                        r = max(r, abs(p.x), abs(p.y))
                rad = getattr(g, "Radius", None) or getattr(g, "MajorRadius", None)
                c = getattr(g, "Center", None)
                if rad and c is not None:
                    r = max(r, abs(c.x) + rad, abs(c.y) + rad)
        except Exception:
            pass
        return r

    def _adapt(self, gd, view, st, sketch=None):
        coin = self.coin
        cam = view.getCameraNode()
        if cam is None:
            return
        try:
            if cam.isOfType(coin.SoOrthographicCamera.getClassTypeId()):
                S = cam.height.getValue()
            else:
                S = 2.0 * cam.focalDistance.getValue() * math.tan(cam.heightAngle.getValue() / 2.0)
            w, h = view.getSize()
            if h > 0:
                S *= max(1.0, float(w) / h)
        except Exception:
            return
        S = max(S, 1e-6)
        mode = self.size_mode()
        if mode == "auto":
            R = self._model_radius(gd.Document)
            if sketch is not None:
                R = max(R, self._sketch_radius(sketch))
            H = self._nice_up(max(25.0, R * 1.5))
        else:
            try:
                H = max(1.0, float(mode) / 2.0)
            except ValueError:
                H = 100.0
        # zoom-dependent spacing (dense, like Fusion), limited to ~500 lines per direction
        minor, mant = self._nice_down(S / 45.0)
        while 2.0 * H / minor > 500:
            minor = self._nice_up(minor * 1.01)
            mant = round(minor / 10.0 ** math.floor(math.log10(minor)))
        major = minor * (5.0 if mant in (1, 2) else 10.0)
        fade = P().GetBool("GridFade", False)
        fill = P().GetBool("GridFill", True) and sketch is None
        place = None
        if sketch is not None:
            try:
                pl = sketch.getGlobalPlacement()
                place = (tuple(round(v, 6) for v in pl.Base), tuple(round(v, 9) for v in pl.Rotation.Q))
            except Exception:
                place = None
        dark = canvas_is_dark()
        key = (round(minor, 9), round(H, 6), fade, fill, place, dark)
        st["minor"] = minor
        st["H"] = H
        if key == st["key"]:
            return
        st["key"] = key
        if place != st["place"]:
            st["place"] = place
            if place is None:
                st["xf"].translation = (0, 0, 0)
                st["xf"].rotation.setValue(0, 0, 0, 1)
            else:
                st["xf"].translation = place[0]
                st["xf"].rotation.setValue(*place[1])
        if place is None:
            # ground grid: a hair below z=0 so faces lying on the ground win
            st["trans"].translation = (0, 0, -min(minor, H / 200.0) * 0.02)
        else:
            # sketch grid: a hair above the sketch plane so it also shows ON the face being sketched on
            st["trans"].translation = (0, 0, max(min(minor, H / 200.0) * 0.02, H * 0.0015))
        n = int(math.floor(H / minor + 1e-9))
        ratio = int(round(major / minor))
        minor_s, major_s = [], []
        for k in range(-n, n + 1):
            if k == 0:
                continue
            v = k * minor
            target = major_s if k % ratio == 0 else minor_s
            target.append(((v, -H), (v, H)))
            target.append(((-H, v), (H, v)))
        bands = self._bands(fade)
        dyn = st["dyn"]
        dyn.removeAllChildren()
        if dark:   # dark canvas: light lines on a slightly lighter plate
            c_fill, a_fill = (0.33, 0.36, 0.40), 0.30
            c_min, a_min = (0.46, 0.49, 0.53), 0.40
            c_maj, a_maj = (0.60, 0.63, 0.67), 0.65
            c_x, c_y = (0.93, 0.36, 0.32), (0.40, 0.78, 0.42)
        else:
            c_fill, a_fill = (0.78, 0.82, 0.87), 0.35
            c_min, a_min = (0.50, 0.53, 0.57), 0.55
            c_maj, a_maj = (0.34, 0.37, 0.41), 0.85
            c_x, c_y = (0.86, 0.28, 0.25), (0.28, 0.66, 0.30)
        if fill:
            self._add_fill(dyn, H, bands, c_fill, a_fill)
        self._add_lines(dyn, minor_s, c_min, a_min, 1.0, H, bands)
        self._add_lines(dyn, major_s, c_maj, a_maj, 1.0, H, bands)
        self._add_lines(dyn, [((-H, 0), (H, 0))], c_x, 1.0, 2.0, H, bands)
        self._add_lines(dyn, [((0, -H), (0, H))], c_y, 1.0, 2.0, H, bands)
        if not fade:
            border = [((-H, -H), (H, -H)), ((H, -H), (H, H)), ((H, H), (-H, H)), ((-H, H), (-H, -H))]
            self._add_lines(dyn, border, c_maj, 0.9, 1.5, H, bands)

    def update(self, ctx):
        enabled = P().GetBool("ShowGroundGrid", True)
        for gd, view in self._views():
            try:
                sg = view.getSceneGraph()
                st = self._find(sg)
                if st is None:
                    if not enabled:
                        continue
                    st = self._create(sg)
                show = enabled
                sketch = None
                vp = gd.getInEdit()
                if vp is not None and vp.Object.isDerivedFrom("Sketcher::SketchObject"):
                    # Fusion: the grid moves onto the sketch plane and stays finite there
                    sketch = vp.Object
                    show = P().GetBool("SketchGrid", True)
                    try:
                        if vp.ShowGrid:
                            vp.ShowGrid = False      # FreeCAD's own grid is endless
                    except Exception:
                        pass
                want = 0 if show else -1
                if st["switch"].whichChild.getValue() != want:
                    st["switch"].whichChild = want
                st["sketch"] = sketch.Name if sketch is not None else None
                if show:
                    self._adapt(gd, view, st, sketch)
            except Exception:
                if _DEBUG:
                    warn_exc("grid view")

    @staticmethod
    def invalidate():
        for st in GroundGrid._states.values():
            st["key"] = None


def grid_menu_entries():
    """Entries for the 'Grid and Snaps' menus."""
    def set_size(v):
        P().SetString("GridSize", v)
        GroundGrid.invalidate()

    def custom():
        cur = GroundGrid.size_mode()
        val, ok = QtWidgets.QInputDialog.getDouble(
            Gui.getMainWindow(), "Grid size", "Grid size (mm):",
            float(cur) if cur != "auto" else 200.0, 1.0, 1000000.0, 0)
        if ok:
            set_size(str(val))

    def fade_toggle():
        P().SetBool("GridFade", not P().GetBool("GridFade", False))
        GroundGrid.invalidate()

    sizes = [("Auto (fit model)", "auto"), ("100 mm", "100"), ("200 mm", "200"), ("300 mm", "300"),
             ("500 mm", "500"), ("1 m", "1000"), ("2 m", "2000")]
    return sizes, set_size, custom, fade_toggle


def fill_grid_menu(m):
    m.clear()
    a = m.addAction("Layout Grid")
    a.setCheckable(True)
    a.setChecked(P().GetBool("ShowGroundGrid", True))
    a.triggered.connect(lambda: GroundGrid.toggle())
    sizes, set_size, custom, fade_toggle = grid_menu_entries()
    sub = m.addMenu("Grid Size")
    cur = GroundGrid.size_mode()
    for title, val in sizes:
        b = sub.addAction(title)
        b.setCheckable(True)
        try:
            b.setChecked(cur == val or (val != "auto" and cur != "auto" and float(cur) == float(val)))
        except ValueError:
            b.setChecked(False)
        b.triggered.connect(lambda checked=False, v=val: set_size(v))
    sub.addSeparator()
    sub.addAction("Custom...", custom)
    f = m.addAction("Fade Edges")
    f.setCheckable(True)
    f.setChecked(P().GetBool("GridFade", False))
    f.triggered.connect(fade_toggle)
    g = m.addAction("Ground Plate")
    g.setCheckable(True)
    g.setChecked(P().GetBool("GridFill", True))
    g.triggered.connect(lambda: (P().SetBool("GridFill", not P().GetBool("GridFill", True)), GroundGrid.invalidate()))
    m.addSeparator()
    for key, title in (("SnapToObjects", "Sketch: Snap to Points and Edges"),
                       ("SnapToGrid", "Sketch: Snap to Grid")):
        s = m.addAction(title)
        s.setCheckable(True)
        s.setChecked(sketch_snap_get(key))
        s.triggered.connect(lambda on, k=key: sketch_snap_set(k, on))


SNAP_PARAMS = "User parameter:BaseApp/Preferences/Mod/Sketcher/Snap"


def sketch_snap_get(key):
    if key == "SnapToGrid":
        # FusionLook snaps to its own (finite) sketch grid; on by default like Fusion
        return P().GetBool("SketchGridSnap", True)
    return App.ParamGet(SNAP_PARAMS).GetBool(key, key == "SnapToObjects")


def sketch_snap_set(key, on):
    if key == "SnapToGrid":
        P().SetBool("SketchGridSnap", bool(on))
        # FreeCAD's own grid snapping would snap a second time to its (hidden) grid
        App.ParamGet(SNAP_PARAMS).SetBool("SnapToGrid", False)
        if on:
            P().SetBool("SketchGrid", True)
            try:
                GroundGrid.invalidate()
            except Exception:
                pass
        return
    App.ParamGet(SNAP_PARAMS).SetBool(key, bool(on))


# ----------------------------------------------------------------------------------------
# Fusion preset (mouse + colours), reversible
# ----------------------------------------------------------------------------------------

def rgba(r, g, b, a=255):
    return (r << 24) | (g << 16) | (b << 8) | a


PRESET_VERSION = 4
PRESET = [
    # (group under BaseApp/Preferences, key, type, value)
    ("View", "NavigationStyle", "str", "Gui::RevitNavigationStyle"),  # fallback when FusionLook nav is off
    ("View", "ZoomAtCursor", "bool", True),
    ("View", "UseAutoRotation", "bool", False),                      # no spinning after an orbit
    ("View", "Simple", "bool", False),
    ("View", "Gradient", "bool", True),
    ("View", "RadialGradient", "bool", False),
    ("View", "UseBackgroundColorMid", "bool", False),
    ("View", "BackgroundColor2", "uint", rgba(214, 221, 229)),      # top
    ("View", "BackgroundColor3", "uint", rgba(250, 251, 252)),      # bottom
    ("View", "EnablePreselection", "bool", True),
    ("View", "HighlightColor", "uint", rgba(140, 190, 240)),        # hover: light blue
    ("View", "EnableSelection", "bool", True),
    ("View", "SelectionColor", "uint", rgba(30, 120, 220)),         # selected: blue
    ("View", "DefaultShapeColor", "uint", rgba(190, 193, 197)),     # satin steel grey
    ("View", "DefaultShapeLineColor", "uint", rgba(40, 40, 40)),
    ("View", "RandomColor", "bool", False),
    ("View", "PickRadius", "float", 10.0),                          # bigger magnet for points/edges
    ("Mod/Sketcher/Snap", "SnapToObjects", "bool", True),
    ("Mod/Sketcher/Snap", "SnapToGrid", "bool", False),
    ("Mod/Sketcher/General", "AutoConstraints", "bool", True),
    ("NaviCube", "BaseColor", "uint", rgba(246, 247, 249, 235)),    # ViewCube look
    ("NaviCube", "EmphaseColor", "uint", rgba(60, 64, 70)),
    ("NaviCube", "HiliteColor", "uint", rgba(140, 190, 240)),
    ("NaviCube", "InactiveOpacity", "float", 0.75),
    # v3: sketch colours for the light canvas (dark themes ship white sketch lines that vanish on it)
    ("View", "EditedEdgeColor", "uint", rgba(32, 98, 196)),          # under-constrained: blue
    ("View", "EditedVertexColor", "uint", rgba(32, 98, 196)),
    ("View", "CreateLineColor", "uint", rgba(32, 98, 196)),          # rubber band while drawing
    ("View", "FullyConstrainedColor", "uint", rgba(20, 20, 20)),     # fully constrained: black
    ("View", "FullyConstraintElementColor", "uint", rgba(20, 20, 20)),
    ("View", "FullyConstraintConstructionElementColor", "uint", rgba(196, 104, 24)),
    ("View", "FullyConstraintConstructionPointColor", "uint", rgba(196, 104, 24)),
    ("View", "FullyConstraintInternalAlignmentColor", "uint", rgba(96, 120, 160)),
    ("View", "InternalAlignedGeoColor", "uint", rgba(96, 140, 210)),
    ("View", "ConstructionColor", "uint", rgba(232, 128, 30)),       # construction: orange
    ("View", "ExternalColor", "uint", rgba(150, 64, 196)),           # projected: purple
    ("View", "CursorTextColor", "uint", rgba(30, 30, 30)),
    ("View", "CursorCrosshairColor", "uint", rgba(70, 70, 70)),
    ("View", "ConstrainedDimColor", "uint", rgba(25, 25, 25)),       # dimensions: black
    ("View", "ConstrainedIcoColor", "uint", rgba(200, 50, 40)),
    ("View", "NonDrivingConstrDimColor", "uint", rgba(40, 90, 220)),
    ("View", "ExprBasedConstrDimColor", "uint", rgba(232, 128, 30)),
    ("View", "DeactivatedConstrDimColor", "uint", rgba(150, 150, 150)),
    ("View", "SketchEdgeColor", "uint", rgba(30, 30, 30)),           # sketches outside edit mode
    ("View", "SketchVertexColor", "uint", rgba(30, 30, 30)),
    # v3: no "task watcher" boxes in an otherwise empty task panel
    ("General", "ShowTaskWatcher", "bool", False),
    ("DockWindows/TaskWatcher", "Enabled", "bool", False),
]


# v4: dark UI theme -> dark canvas (like Fusion's dark theme) with sketch colours that read on it
PRESET_DARK = {
    ("View", "BackgroundColor2"): rgba(64, 68, 74),                  # top
    ("View", "BackgroundColor3"): rgba(34, 36, 40),                  # bottom
    ("View", "EditedEdgeColor"): rgba(96, 168, 255),
    ("View", "EditedVertexColor"): rgba(96, 168, 255),
    ("View", "CreateLineColor"): rgba(96, 168, 255),
    ("View", "FullyConstrainedColor"): rgba(238, 238, 238),
    ("View", "FullyConstraintElementColor"): rgba(238, 238, 238),
    ("View", "FullyConstraintConstructionElementColor"): rgba(240, 150, 60),
    ("View", "FullyConstraintConstructionPointColor"): rgba(240, 150, 60),
    ("View", "FullyConstraintInternalAlignmentColor"): rgba(150, 170, 200),
    ("View", "InternalAlignedGeoColor"): rgba(120, 170, 230),
    ("View", "ConstructionColor"): rgba(245, 150, 50),
    ("View", "ExternalColor"): rgba(200, 128, 244),
    ("View", "CursorTextColor"): rgba(236, 236, 236),
    ("View", "CursorCrosshairColor"): rgba(200, 200, 200),
    ("View", "ConstrainedDimColor"): rgba(236, 236, 236),
    ("View", "ConstrainedIcoColor"): rgba(244, 96, 84),
    ("View", "NonDrivingConstrDimColor"): rgba(110, 164, 255),
    ("View", "ExprBasedConstrDimColor"): rgba(245, 150, 50),
    ("View", "DeactivatedConstrDimColor"): rgba(130, 130, 130),
    ("View", "SketchEdgeColor"): rgba(226, 226, 226),
    ("View", "SketchVertexColor"): rgba(226, 226, 226),
}


def preset_entries(dark=None):
    """PRESET with the dark-canvas values when the UI theme is dark."""
    if dark is None:
        dark = _theme_is_dark()
    if not dark:
        return list(PRESET)
    return [(g, k, t, PRESET_DARK.get((g, k), v)) for g, k, t, v in PRESET]


def apply_canvas_colors(dark):
    """Switch only the canvas/sketch colours (UI theme changed after the preset was applied)."""
    for grp, key, typ, val in preset_entries(dark):
        if (grp, key) in PRESET_DARK:
            _pset(grp, key, typ, val)
    P().SetBool("PresetDark", bool(dark))
    _apply_to_open_views()


def canvas_is_dark():
    """True when the 3D view background is dark (grid colours follow it)."""
    g = _grp("View")
    try:
        if g.GetBool("Gradient", True) or g.GetBool("RadialGradient", False):
            cols = [g.GetUnsigned("BackgroundColor2", 0), g.GetUnsigned("BackgroundColor3", 0)]
        else:
            cols = [g.GetUnsigned("BackgroundColor", 0)]
        lum = [0.299 * ((c >> 24) & 255) + 0.587 * ((c >> 16) & 255) + 0.114 * ((c >> 8) & 255) for c in cols]
        return sum(lum) / len(lum) < 110
    except Exception:
        return False


def _grp(grp):
    return App.ParamGet("User parameter:BaseApp/Preferences/" + grp)


def _pget(grp, key, typ):
    g = _grp(grp)
    if typ == "str":
        return g.GetString(key, "")
    if typ == "bool":
        return g.GetBool(key, False)
    if typ == "float":
        return g.GetFloat(key, 0.0)
    return g.GetUnsigned(key, 0)


def _pset(grp, key, typ, val):
    g = _grp(grp)
    if typ == "str":
        g.SetString(key, val)
    elif typ == "bool":
        g.SetBool(key, bool(val))
    elif typ == "float":
        g.SetFloat(key, float(val))
    else:
        g.SetUnsigned(key, int(val))


def _exists(grp, key):
    try:
        return key in [c[1] for c in (_grp(grp).GetContents() or [])]
    except Exception:
        return True


def apply_preset(silent=False):
    """Apply the Fusion look. The previous value of every setting is backed up once."""
    backup = App.ParamGet(PARAM_PATH + "/Backup")
    for grp, key, typ, _ in PRESET:
        bkey = "%s/%s" % (grp, key)
        if not backup.GetString(bkey, ""):
            backup.SetString(bkey, "%s|%d|%s" % (typ, int(_exists(grp, key)), _pget(grp, key, typ)))
    dark = _theme_is_dark()
    for grp, key, typ, val in preset_entries(dark):
        _pset(grp, key, typ, val)
    P().SetBool("PresetApplied", True)
    P().SetBool("PresetDark", dark)
    P().SetInt("PresetVersion", PRESET_VERSION)
    _apply_to_open_views()
    if not silent:
        App.Console.PrintMessage("FusionLook: Fusion look applied (mouse, colours, snapping).\n")


def revert_preset():
    try:
        revert_keymap()
        P().SetBool("FusionKeys", False)
    except Exception:
        pass
    backup = App.ParamGet(PARAM_PATH + "/Backup")
    for grp, key, typ, _ in PRESET:
        bkey = "%s/%s" % (grp, key)
        raw = backup.GetString(bkey, "")
        if not raw:
            continue
        t, existed, val = raw.split("|", 2)
        g = _grp(grp)
        if existed == "0":
            for rm in (g.RemString, g.RemBool, g.RemUnsigned, g.RemFloat):
                try:
                    rm(key)
                except Exception:
                    pass
        elif t == "str":
            g.SetString(key, val)
        elif t == "bool":
            g.SetBool(key, val == "True")
        elif t == "float":
            g.SetFloat(key, float(val))
        else:
            g.SetUnsigned(key, int(val))
        backup.RemString(bkey)
    P().SetBool("PresetApplied", False)
    P().SetBool("FusionNavigation", False)
    _apply_to_open_views()
    App.Console.PrintMessage("FusionLook: previous mouse and colour settings restored.\n")


def _apply_to_open_views():
    nav = App.ParamGet("User parameter:BaseApp/Preferences/View").GetString("NavigationStyle", "")
    for dname in App.listDocuments():
        gd = Gui.getDocument(dname)
        if gd is None:
            continue
        for v in gd.mdiViewsOfType("Gui::View3DInventor"):
            try:
                if nav:
                    v.setNavigationType(nav)
            except Exception:
                pass


# ----------------------------------------------------------------------------------------
# Fusion mouse navigation (exact): MMB pan, Shift+MMB orbit around the point under the
# cursor (green dot), wheel zoom to cursor (backward = zoom in), Ctrl+Shift+MMB drag zoom,
# double-click MMB = fit. Left/right buttons stay with FreeCAD (selection, menus).
# ----------------------------------------------------------------------------------------

# ----------------------------------------------------------------------------------------
# Sketch magnet: while sketching, the cursor visibly jumps to nearby points (end points,
# mid points, centres, origin, projected geometry, grid) - before you click, like Fusion's
# auto snap markers. Hold Ctrl to sketch freely.
# ----------------------------------------------------------------------------------------

class SnapMarker(QtWidgets.QWidget):
    SIZE = 18

    def __init__(self, parent):
        super(SnapMarker, self).__init__(parent)
        self.setObjectName("FusionLookSnapMarker")
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setFixedSize(self.SIZE, self.SIZE)
        self.kind = "end"
        self.hide()

    def show_at(self, pt, kind):
        self.kind = kind
        self.move(int(pt.x() - self.SIZE / 2), int(pt.y() - self.SIZE / 2))
        self.show()
        self.raise_()
        self.update()

    def paintEvent(self, ev):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        c = self.SIZE / 2.0
        blue = QtGui.QColor(20, 120, 230)
        for col, w in ((QtGui.QColor(255, 255, 255, 230), 4.0), (blue, 2.0)):
            p.setPen(QtGui.QPen(col, w))
            p.setBrush(Qt.BrushStyle.NoBrush)
            if self.kind == "mid":
                p.drawPolygon(QtGui.QPolygonF([QtCore.QPointF(c, 3), QtCore.QPointF(self.SIZE - 3, self.SIZE - 4),
                                               QtCore.QPointF(3, self.SIZE - 4)]))
            elif self.kind == "center":
                p.drawEllipse(QtCore.QPointF(c, c), 6, 6)
                p.drawLine(QtCore.QPointF(c - 3, c), QtCore.QPointF(c + 3, c))
                p.drawLine(QtCore.QPointF(c, c - 3), QtCore.QPointF(c, c + 3))
            elif self.kind == "grid":
                p.drawLine(QtCore.QPointF(c - 6, c), QtCore.QPointF(c - 3, c))
                p.drawLine(QtCore.QPointF(c + 3, c), QtCore.QPointF(c + 6, c))
                p.drawLine(QtCore.QPointF(c, c - 6), QtCore.QPointF(c, c - 3))
                p.drawLine(QtCore.QPointF(c, c + 3), QtCore.QPointF(c, c + 6))
                p.setBrush(blue)
                p.drawEllipse(QtCore.QPointF(c, c), 2.2, 2.2)
            elif self.kind == "edge":
                p.drawLine(QtCore.QPointF(c - 4.5, c - 4.5), QtCore.QPointF(c + 4.5, c + 4.5))
                p.drawLine(QtCore.QPointF(c - 4.5, c + 4.5), QtCore.QPointF(c + 4.5, c - 4.5))
            elif self.kind == "origin":
                p.drawEllipse(QtCore.QPointF(c, c), 6, 6)
                p.setBrush(blue)
                p.drawEllipse(QtCore.QPointF(c, c), 2, 2)
            else:
                p.drawRect(QtCore.QRectF(c - 5.5, c - 5.5, 11, 11))
        p.end()


class SketchSnapper(object):
    RADIUS = 16.0         # px

    def __init__(self):
        self._pts_key = None
        self._pts = []        # [(App.Vector global, kind)]
        self._stamp = 0.0

    @staticmethod
    def sketch_in_edit():
        gd = Gui.ActiveDocument
        vp = gd.getInEdit() if gd else None
        if vp is not None and vp.Object.isDerivedFrom("Sketcher::SketchObject"):
            return vp.Object
        return None

    def _points(self, sk):
        import time
        now = time.time()
        try:
            key = (sk.Document.Name, sk.Name, sk.GeometryCount if hasattr(sk, "GeometryCount") else len(sk.Geometry),
                   len(sk.ExternalGeo))
        except Exception:
            key = None
        if key == self._pts_key and now - self._stamp < 0.25:
            return self._pts
        pl = sk.getGlobalPlacement()
        pts = [(pl.multVec(App.Vector(0, 0, 0)), "origin")]

        def add_geo(g, construction=False):
            t = g.TypeId
            try:
                if t == "Part::GeomLineSegment":
                    a, b = g.StartPoint, g.EndPoint
                    pts.append((pl.multVec(a), "end"))
                    pts.append((pl.multVec(b), "end"))
                    pts.append((pl.multVec((a + b) * 0.5), "mid"))
                elif t in ("Part::GeomCircle", "Part::GeomEllipse"):
                    pts.append((pl.multVec(g.Center), "center"))
                elif t in ("Part::GeomArcOfCircle", "Part::GeomArcOfEllipse", "Part::GeomArcOfParabola",
                           "Part::GeomArcOfHyperbola"):
                    pts.append((pl.multVec(g.StartPoint), "end"))
                    pts.append((pl.multVec(g.EndPoint), "end"))
                    c = getattr(g, "Center", None)
                    if c is not None:
                        pts.append((pl.multVec(c), "center"))
                    if t == "Part::GeomArcOfCircle":
                        mid = g.value((g.FirstParameter + g.LastParameter) / 2.0)
                        pts.append((pl.multVec(mid), "mid"))
                elif t == "Part::GeomPoint":
                    pts.append((pl.multVec(App.Vector(g.X, g.Y, g.Z)), "end"))
                elif t == "Part::GeomBSplineCurve":
                    pts.append((pl.multVec(g.StartPoint), "end"))
                    pts.append((pl.multVec(g.EndPoint), "end"))
            except Exception:
                pass

        try:
            for g in sk.Geometry:
                add_geo(g)
            for g in list(sk.ExternalGeo)[2:]:      # 0 and 1 are the sketch axes
                add_geo(g)
        except Exception:
            pass
        # model geometry in the sketch plane (Fusion snaps to the model too)
        self._model_refs = {}
        if P().GetBool("SnapToModel", True):
            for gp, kind, ref in self._model_points(sk):
                pts.append((gp, kind))
                self._model_refs[(round(gp.x, 5), round(gp.y, 5), round(gp.z, 5))] = ref
        self._pts, self._pts_key, self._stamp = pts, key, now
        return pts

    def _model_points(self, sk):
        """Vertices, edge mid points and circle centres of visible solids lying in the sketch
        plane -> [(global point, kind, (object, subelement, kind) or None)]."""
        import time
        doc = sk.Document
        mkey = (doc.Name, sk.Name)
        c = getattr(self, "_mcache", None)
        if c is not None and c[0] == mkey and time.time() - c[1] < 1.5:
            self._medges = c[3]
            return c[2]
        out = []
        self._medges = []
        try:
            gpl = sk.getGlobalPlacement()
            inv = gpl.inverse()
            my_body = body_of(sk)
            srcs = []
            for o in doc.Objects:
                try:
                    if o.isDerivedFrom("PartDesign::Body"):
                        if o.ViewObject is not None and o.ViewObject.Visibility and o.Tip is not None:
                            srcs.append((o.Tip, o.Shape, o == my_body or my_body is None))
                    elif o.isDerivedFrom("Part::Feature") and body_of(o) is None and not o.isDerivedFrom("Part::Datum") \
                            and not o.isDerivedFrom("Sketcher::SketchObject") and o.ViewObject is not None \
                            and o.ViewObject.Visibility and o.Shape.Solids:
                        srcs.append((o, o.Shape, my_body is None))
                except Exception:
                    continue
            span = 1.0
            for obj, shp, linkable in srcs:
                span = max(span, shp.BoundBox.DiagonalLength)
            tol = 1e-6 * span
            for obj, shp, linkable in srcs:
                verts = shp.Vertexes
                if len(verts) > 4000:
                    continue
                for i, vx in enumerate(verts):
                    lp = inv.multVec(vx.Point)
                    if abs(lp.z) < tol:
                        out.append((vx.Point, "end", (obj.Name, "Vertex%d" % (i + 1), "end") if linkable else None))
                for i, e in enumerate(shp.Edges):
                    try:
                        cv = e.Curve
                        tn = cv.TypeId
                        if tn == "Part::GeomLine":
                            a, b = e.Vertexes[0].Point, e.Vertexes[-1].Point
                            m = (a + b) * 0.5
                            if abs(inv.multVec(a).z) < tol and abs(inv.multVec(b).z) < tol:
                                out.append((m, "mid", (obj.Name, "Edge%d" % (i + 1), "mid") if linkable else None))
                                self._medges.append((e, (obj.Name, "Edge%d" % (i + 1), "edge") if linkable else None))
                        elif tn == "Part::GeomCircle":
                            cc = cv.Center
                            if abs(inv.multVec(cc).z) < tol and abs(abs(gpl.Rotation.multVec(App.Vector(0, 0, 1)).dot(cv.Axis)) - 1) < 1e-6:
                                out.append((cc, "center", (obj.Name, "Edge%d" % (i + 1), "center") if linkable else None))
                                self._medges.append((e, (obj.Name, "Edge%d" % (i + 1), "edge") if linkable else None))
                    except Exception:
                        continue
        except Exception:
            out = []
        self._mcache = (mkey, time.time(), out, list(self._medges))
        return out

    def remember_model_click(self, sk, q_ref):
        lst = self.__dict__.setdefault("_mtargets", [])
        lst.append(q_ref)
        del lst[:-30]

    def fix_model_refs(self):
        """Fusion "auto project edges on reference": a point placed on a model vertex, edge mid point
        or circle centre gets that model geometry projected and is tied to it."""
        sk = self.sketch_in_edit()
        targets = getattr(self, "_mtargets", None)
        if sk is None or not targets:
            return 0
        import Sketcher
        done = 0
        for tg in list(targets):
            skname, lp, ref, tol = tg
            if skname != sk.Name:
                continue
            hit = None
            for gi, g in enumerate(sk.Geometry):
                for pos, pt in self._vertices(g):
                    if math.hypot(pt.x - lp.x, pt.y - lp.y) <= tol:
                        hit = (gi, pos)
                        break
                if hit:
                    break
            if hit is None:
                continue
            targets.remove(tg)
            obj, sub, kind = ref
            try:
                ext = self._external_for(sk, obj, sub, kind, lp)
                if ext is None:
                    continue
                gi, pos = hit
                if kind == "mid":
                    c = Sketcher.Constraint("Symmetric", ext, 1, ext, 2, gi, pos)
                elif kind == "edge":
                    c = Sketcher.Constraint("PointOnObject", gi, pos, ext)
                else:
                    c = Sketcher.Constraint("Coincident", gi, pos, ext, 1 if kind == "end" else 3)
                sk.addConstraint(c)
                done += 1
            except Exception:
                warn_exc("project reference")
        if done:
            try:
                sk.Document.recompute()
            except Exception:
                pass
            log_event("tied %d point(s) to the model" % done)
        return done

    @staticmethod
    def _vertices(g):
        t = g.TypeId
        if t == "Part::GeomLineSegment":
            return [(1, g.StartPoint), (2, g.EndPoint)]
        if t in ("Part::GeomCircle", "Part::GeomEllipse"):
            return [(3, g.Center)]
        if t == "Part::GeomArcOfCircle":
            return [(1, g.StartPoint), (2, g.EndPoint), (3, g.Center)]
        if t == "Part::GeomPoint":
            return [(1, App.Vector(g.X, g.Y, 0))]
        return []

    @staticmethod
    def _external_for(sk, obj, sub, kind, lp):
        """GeoId of the projected model element (projects it if needed)."""
        def find():
            ext = list(sk.ExternalGeo)
            for k in range(2, len(ext)):
                g = ext[k]
                t = g.TypeId
                try:
                    if kind == "end" and t == "Part::GeomPoint" and math.hypot(g.X - lp.x, g.Y - lp.y) < 1e-6:
                        return -k - 1
                    if kind == "mid" and t == "Part::GeomLineSegment":
                        m = (g.StartPoint + g.EndPoint) * 0.5
                        if math.hypot(m.x - lp.x, m.y - lp.y) < 1e-6:
                            return -k - 1
                    if kind == "center" and t in ("Part::GeomCircle", "Part::GeomArcOfCircle") and \
                            math.hypot(g.Center.x - lp.x, g.Center.y - lp.y) < 1e-6:
                        return -k - 1
                    if kind == "edge" and t != "Part::GeomPoint":
                        import Part
                        if g.toShape().distToShape(Part.Vertex(App.Vector(lp.x, lp.y, 0)))[0] < 1e-4:
                            return -k - 1
                except Exception:
                    continue
            return None
        e = find()
        if e is not None:
            return e
        try:
            sk.addExternal(obj, sub)
            sk.Document.recompute()
        except Exception:
            return None
        return find()

    def snapshot(self):
        """Remember the current points (used while dragging: only points that stay put)."""
        sk = self.sketch_in_edit()
        self._static = None
        if sk is not None:
            self._stamp = 0.0
            self._static = set((round(p.x, 6), round(p.y, 6), round(p.z, 6)) for p, _ in self._points(sk))

    def clear_snapshot(self):
        self._static = None

    def find(self, nav, v, pos, dragging=False):
        """Nearest snap target to the Qt position `pos` -> (QPointF, kind) or None."""
        sk = self.sketch_in_edit()
        if sk is None:
            return None
        best, bestd = None, self.RADIUS
        h = nav.vp.height()
        r = nav.dpr()
        static = getattr(self, "_static", None) if dragging else None
        bestpt = None
        # cheap pre-filter: only points near the cursor's spot on the sketch plane get projected
        near = None
        try:
            ray = RegionPicker._ray(nav, v, pos)
            if ray is not None:
                O, D, xy = ray
                gpl = sk.getGlobalPlacement()
                N = gpl.Rotation.multVec(App.Vector(0, 0, 1))
                den = D.dot(N)
                if abs(den) > 1e-6:
                    X = O + D * ((gpl.Base - O).dot(N) / den)
                    a = v.getPoint(0, 0)
                    b = v.getPoint(int(self.RADIUS * 3 * r), 0)
                    near = (X, (App.Vector(*b) - App.Vector(*a)).Length)
        except Exception:
            near = None
        for pt, kind in self._points(sk):
            if static is not None and (round(pt.x, 6), round(pt.y, 6), round(pt.z, 6)) not in static:
                continue
            if near is not None and (pt - near[0]).Length > near[1]:
                continue
            try:
                x, y = v.getPointOnViewport(pt)
            except Exception:
                continue
            q = QtCore.QPointF(x / r, h - y / r)
            d = math.hypot(q.x() - pos.x(), q.y() - pos.y())
            # end points win over mid/centre points at equal distance
            if kind != "end":
                d += 1.5
            if d < bestd:
                best, bestd, bestpt = (q, kind), d, pt
        self.last_model = None
        if best is None and near is not None and P().GetBool("SnapToModel", True):
            # Fusion also snaps anywhere along model edges in the sketch plane
            import Part
            X, reach = near
            vx = Part.Vertex(X)
            cand = None
            for e, ref in getattr(self, "_medges", []):
                try:
                    d, pairs, _info = e.distToShape(vx)
                except Exception:
                    continue
                if d < reach / 3.0 and (cand is None or d < cand[0]):
                    cand = (d, pairs[0][0], ref)
            if cand is not None:
                pt = cand[1]
                try:
                    x, y = v.getPointOnViewport(pt)
                    q = QtCore.QPointF(x / r, h - y / r)
                    if math.hypot(q.x() - pos.x(), q.y() - pos.y()) <= self.RADIUS:
                        best, bestpt = (q, "edge"), pt
                        if cand[2] is not None:
                            self._model_refs[(round(pt.x, 5), round(pt.y, 5), round(pt.z, 5))] = cand[2]
                except Exception:
                    pass
        if bestpt is not None:
            ref = getattr(self, "_model_refs", {}).get((round(bestpt.x, 5), round(bestpt.y, 5), round(bestpt.z, 5)))
            if ref is not None:
                try:
                    lp = sk.getGlobalPlacement().inverse().multVec(bestpt)
                    a = v.getPoint(0, 0)
                    b = v.getPoint(4, 0)
                    tol = max(1e-6, (App.Vector(*b) - App.Vector(*a)).Length)     # ~4 px
                    self.last_model = (sk.Name, lp, ref, tol)
                except Exception:
                    self.last_model = None
        tool = self.tool_active(nav)
        # FreeCAD's own grid snap would pull a click on a model point back onto the grid
        self.sync_native(sk, tool and best is None)
        if best is None and tool and sketch_snap_get("SnapToGrid"):
            best = self._grid_snap(nav, v, sk, pos, unlimited=True)
        return best

    # FreeCAD gets the snapped position only to the nearest pixel, so a point placed on the grid can
    # land 0.02 mm beside it. Remember the grid points that were clicked and put new vertices that
    # landed next to one exactly on it (the solver keeps rectangles etc. consistent).
    def remember_grid_click(self):
        lg = getattr(self, "last_grid", None)
        if lg is not None:
            self._targets = [t for t in getattr(self, "_targets", []) if t[0] == lg[0]][-40:]
            self._targets.append(lg)

    def forget_targets(self):
        self._targets = []
        self._mtargets = []

    def fix_vertices(self):
        targets = getattr(self, "_targets", None)
        sk = self.sketch_in_edit()
        if not targets or sk is None:
            return 0
        moved = 0
        try:
            geos = sk.Geometry
        except Exception:
            return 0
        for i, g in enumerate(geos):
            t = g.TypeId
            cands = []
            if t == "Part::GeomLineSegment":
                cands = [(1, g.StartPoint), (2, g.EndPoint)]
            elif t in ("Part::GeomCircle", "Part::GeomEllipse"):
                cands = [(3, g.Center)]
            elif t == "Part::GeomArcOfCircle":
                cands = [(1, g.StartPoint), (2, g.EndPoint), (3, g.Center)]
            elif t == "Part::GeomPoint":
                cands = [(1, App.Vector(g.X, g.Y, 0))]
            for pos, pt in cands:
                for name, gx, gy, step in targets:
                    if name != sk.Name:
                        continue
                    d = math.hypot(pt.x - gx, pt.y - gy)
                    if 1e-9 < d < 0.08 * step:
                        mover = getattr(sk, "moveGeometry", None) or getattr(sk, "movePoint", None)
                        try:
                            mover(i, pos, App.Vector(gx, gy, 0))
                            moved += 1
                        except Exception:
                            pass
                        break
        if moved:
            try:
                sk.Document.recompute()
            except Exception:
                pass
        return moved

    @staticmethod
    def sync_native(sk, active):
        """FreeCAD receives our snapped position only to the nearest pixel; its own grid snapping,
        tuned to FusionLook's grid spacing, makes the coordinates exact (10.0 mm, not 10.03 mm)."""
        pg = App.ParamGet(SNAP_PARAMS)
        minor = None
        if active and sk is not None and sketch_snap_get("SnapToGrid"):
            for s in GroundGrid._states.values():
                if s.get("sketch") == sk.Name and s.get("minor"):
                    minor = s["minor"]
        if minor:
            try:
                vo = sk.ViewObject
                if vo.GridAuto or abs(vo.GridSize.Value - minor) > 1e-9:
                    gd = Gui.ActiveDocument
                    was = gd.Modified if gd is not None else True
                    vo.GridAuto = False
                    vo.GridSize = minor
                    if gd is not None and not was:
                        gd.Modified = False         # view-only change: keep a saved document clean
            except Exception:
                pass
            if not pg.GetBool("SnapToGrid", False):
                pg.SetBool("SnapToGrid", True)
        elif pg.GetBool("SnapToGrid", False):
            pg.SetBool("SnapToGrid", False)

    @staticmethod
    def tool_active(nav):
        """A sketcher drawing tool is running (FreeCAD gives the viewport its tool cursor then)."""
        try:
            return nav.vp.cursor().shape() == Qt.CursorShape.BitmapCursor
        except Exception:
            return False

    def _grid_snap(self, nav, v, sk, pos, unlimited=False):
        st = None
        for s in GroundGrid._states.values():
            if s.get("sketch") == sk.Name and s.get("minor"):
                st = s
        if st is None:
            return None
        try:
            pl = sk.getGlobalPlacement()
            inv = pl.inverse()
            xy = nav.to_inv(pos)
            pf = v.getPointOnFocalPlane(xy)
            cam = v.getCameraNode()
            if nav._is_ortho(cam):
                d = v.getViewDirection()
                p0 = pf
            else:
                c = cam.position.getValue()
                p0 = App.Vector(c[0], c[1], c[2])
                d = pf - p0
            n = pl.Rotation.multVec(App.Vector(0, 0, 1))
            denom = d.dot(n)
            if abs(denom) < 1e-9:
                return None
            t = (pl.Base - p0).dot(n) / denom
            hit = p0 + d * t
            loc = inv.multVec(hit)
            g = st["minor"]
            H = st.get("H", 1e9)
            gx = max(-H, min(H, round(loc.x / g) * g))
            gy = max(-H, min(H, round(loc.y / g) * g))
            wpt = pl.multVec(App.Vector(gx, gy, 0))
            x, y = v.getPointOnViewport(wpt)
            r = nav.dpr()
            q = QtCore.QPointF(x / r, nav.vp.height() - y / r)
            if unlimited or math.hypot(q.x() - pos.x(), q.y() - pos.y()) <= self.RADIUS:
                self.last_grid = (sk.Name, gx, gy, g)
                return (q, "grid")
        except Exception:
            return None
        return None


_snapper = SketchSnapper()


# ----------------------------------------------------------------------------------------
# Profiles like Fusion: closed regions of a sketch (with projected model edges) are shaded
# while sketching; after the sketch they can be picked in the canvas and extruded one by one.
# ----------------------------------------------------------------------------------------

_region_sel = {"doc": None, "sketch": None, "seeds": []}


def region_selection(sk):
    """Seeds of the regions picked on sketch `sk` (sketch coordinates)."""
    if sk is not None and _region_sel["doc"] == sk.Document.Name and _region_sel["sketch"] == sk.Name:
        return list(_region_sel["seeds"])
    return []


def clear_region_selection():
    _region_sel.update(doc=None, sketch=None, seeds=[])


class RegionOverlay(object):
    """Shaded regions drawn on top of the model (unpickable)."""
    NAME = "FusionLookRegions"

    def __init__(self):
        from pivy import coin
        self.coin = coin
        self._keys = {}

    def _node(self, v, create=True):
        coin = self.coin
        sg = v.getSceneGraph()
        for i in range(sg.getNumChildren() - 1, -1, -1):
            c = sg.getChild(i)
            if c.getName().getString() == self.NAME:
                return c
        if not create:
            return None
        sep = coin.SoSeparator()
        sep.setName(self.NAME)
        t = coin.SoType.fromName("SoSkipBoundingGroup")
        grp = t.createInstance() if not t.isBad() else coin.SoSeparator()
        ps = coin.SoPickStyle()
        ps.style = coin.SoPickStyle.UNPICKABLE
        lm = coin.SoLightModel()
        lm.model = coin.SoLightModel.BASE_COLOR
        po = coin.SoPolygonOffset()
        po.factor = -2.0
        po.units = -2.0
        dyn = coin.SoSeparator()
        for n in (ps, lm, po, dyn):
            grp.addChild(n)
        sep.addChild(grp)
        sg.addChild(sep)
        return sep

    def _dyn(self, node):
        return node.getChild(0).getChild(3)

    def show(self, v, key, items):
        """items: [(faces in global coordinates, (r, g, b), transparency)]"""
        vid = id(v)
        if self._keys.get(vid) == key:
            return
        self._keys[vid] = key
        coin = self.coin
        try:
            dyn = self._dyn(self._node(v))
        except Exception:
            return
        dyn.removeAllChildren()
        for faces, rgb, tr in items:
            pts, idx = [], []
            for f in faces:
                try:
                    vs, tris = f.tessellate(max(0.01, f.BoundBox.DiagonalLength / 400.0))
                except Exception:
                    continue
                base = len(pts)
                pts += [(p.x, p.y, p.z) for p in vs]
                for a, b, c in tris:
                    idx += [base + a, base + b, base + c, -1]
            if not pts:
                continue
            sep = coin.SoSeparator()
            m = coin.SoMaterial()
            m.diffuseColor = rgb
            m.transparency = tr
            co = coin.SoCoordinate3()
            co.point.setValues(0, len(pts), pts)
            fs = coin.SoIndexedFaceSet()
            fs.coordIndex.setValues(0, len(idx), idx)
            for n in (m, co, fs):
                sep.addChild(n)
            dyn.addChild(sep)

    def clear(self, v=None):
        views = [v] if v is not None else [w for _, w in GroundGrid._views(GroundGrid.__new__(GroundGrid))]
        for w in views:
            try:
                if self._keys.get(id(w)) is None:
                    continue
                self._keys[id(w)] = None
                node = self._node(w, create=False)
                if node is not None:
                    self._dyn(node).removeAllChildren()
            except Exception:
                pass


def _global_faces(sk, faces):
    out = []
    try:
        m = sk.getGlobalPlacement().toMatrix()
        for f in faces:
            g = f.copy()
            g.transformShape(m)
            out.append(g)
    except Exception:
        pass
    return out


PROFILE_RGB = (1.0, 0.72, 0.38)      # Fusion: light orange profiles
PICK_RGB = (0.25, 0.62, 1.0)         # hovered / chosen profile: blue


class RegionPicker(object):
    """Hover and click profiles (regions) of visible sketches; also used by Extrude."""

    def __init__(self):
        self.overlay = None
        self.hover = None           # (doc, sketch name, region index)
        self._press = None
        self._last = 0.0

    def _ov(self):
        if self.overlay is None:
            self.overlay = RegionOverlay()
        return self.overlay

    @staticmethod
    def enabled():
        return _prof is not None and P().GetBool("ProfilePicking", True)

    def candidates(self, doc):
        ext = _active_extrude()
        if ext is not None:
            sk = getattr(ext, "src_sketch", None)
            return [sk] if sk is not None else []
        if Gui.Control.activeDialog():
            return []
        out = []
        for o in doc.Objects:
            try:
                if o.isDerivedFrom("Sketcher::SketchObject") and o.ViewObject is not None and o.ViewObject.Visibility:
                    out.append(o)
            except Exception:
                pass
        return out[-30:]

    @staticmethod
    def _ray(nav, v, pos):
        x, y = nav.to_inv(pos)
        p = v.getPoint(x, y)
        P0 = App.Vector(p[0], p[1], p[2])
        try:
            persp = "Perspective" in v.getCameraType()
        except Exception:
            persp = False
        if persp:
            cp = v.getCameraNode().position.getValue()
            O = App.Vector(cp[0], cp[1], cp[2])
            D = P0 - O
            if D.Length < 1e-12:
                return None
            D.normalize()
            return O, D, (x, y)
        d = v.getViewDirection()
        D = App.Vector(d[0], d[1], d[2])
        D.normalize()
        return P0, D, (x, y)

    def hit(self, nav, v, pos):
        """(sketch, region index, sketch-local point) under the cursor, or None."""
        doc = App.ActiveDocument
        if doc is None or not self.enabled():
            return None
        ray = self._ray(nav, v, pos)
        if ray is None:
            return None
        O, D, xy = ray
        best = None
        for sk in self.candidates(doc):
            try:
                gpl = sk.getGlobalPlacement()
                N = gpl.Rotation.multVec(App.Vector(0, 0, 1))
                den = D.dot(N)
                if abs(den) < 1e-9:
                    continue
                t = (gpl.Base - O).dot(N) / den
                X = O + D * t
                loc = gpl.inverse().multVec(X)
                i = _prof.region_at(sk, loc)
                if i >= 0 and (best is None or t < best[0]):
                    best = (t, sk, i, loc)
            except Exception:
                continue
        if best is None:
            return None
        t, sk, i, loc = best
        try:                                   # a solid in front of the sketch wins
            info = v.getObjectInfo(xy)
            if info and info.get("Object") and info.get("Object") != sk.Name:
                q = App.Vector(info["x"], info["y"], info["z"])
                if (q - O).dot(D) < t - 0.05:
                    return None
        except Exception:
            pass
        return sk, i, loc

    def redraw(self, v):
        """Overlay: chosen regions blue, hovered region light blue, Extrude's regions orange."""
        items, key = [], []
        ext = _active_extrude()
        doc = App.ActiveDocument
        if doc is None:
            self._ov().clear(v)
            return
        if ext is not None and getattr(ext, "src_sketch", None) is not None:
            sk = ext.src_sketch
            regs = _prof.regions(sk)
            chosen = set(ext.region_indices())
            rest = [f for i, f in enumerate(regs) if i not in chosen]
            pick = [f for i, f in enumerate(regs) if i in chosen]
            items.append((_global_faces(sk, rest), PROFILE_RGB, 0.55))
            items.append((_global_faces(sk, pick), PICK_RGB, 0.35))
            key.append(("ext", sk.Name, tuple(sorted(chosen)), len(regs), id(regs)))
        else:
            sk = doc.getObject(_region_sel["sketch"]) if _region_sel["doc"] == doc.Name and _region_sel["sketch"] else None
            if sk is not None:
                idx = sorted(set(_prof.region_at(sk, s) for s in _region_sel["seeds"]) - {-1})
                regs = _prof.regions(sk)
                items.append((_global_faces(sk, [regs[i] for i in idx]), PICK_RGB, 0.35))
                key.append(("sel", sk.Name, tuple(idx), id(regs)))
        if self.hover is not None:
            hs = doc.getObject(self.hover[1]) if self.hover[0] == doc.Name else None
            if hs is not None:
                regs = _prof.regions(hs)
                if 0 <= self.hover[2] < len(regs):
                    items.append((_global_faces(hs, [regs[self.hover[2]]]), PICK_RGB, 0.6))
                    key.append(("hov", hs.Name, self.hover[2], id(regs)))
        if not items:
            self._ov().clear(v)
        else:
            self._ov().show(v, tuple(key), items)

    def handle(self, nav, ev):
        if not self.enabled() or SketchSnapper.sketch_in_edit() is not None:
            return False
        ET = QtCore.QEvent.Type
        t = ev.type()
        if ev.buttons() & (Qt.MouseButton.MiddleButton | Qt.MouseButton.RightButton):
            return False
        v = nav.view()
        if v is None:
            return False
        pos = nav._pos(ev) if hasattr(nav, "_pos") else ev.position()
        if t == ET.MouseMove and not (ev.buttons() & Qt.MouseButton.LeftButton):
            import time
            now = time.time()
            if now - self._last < 0.03:
                return False
            self._last = now
            h = self.hit(nav, v, pos)
            hv = (h[0].Document.Name, h[0].Name, h[1]) if h else None
            if hv != self.hover:
                self.hover = hv
                self.redraw(v)
            return False
        if t == ET.MouseButtonPress and ev.button() == Qt.MouseButton.LeftButton:
            h = self.hit(nav, v, pos)
            self._press = (h, pos) if h else None
            if h is None:
                if _active_extrude() is None and _region_sel["seeds"] and \
                        not (ev.modifiers() & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier)):
                    clear_region_selection()
                    self.redraw(v)
                return False
            return True
        if t == ET.MouseButtonRelease and ev.button() == Qt.MouseButton.LeftButton and self._press is not None:
            (sk, i, loc), p0 = self._press
            self._press = None
            add = bool(ev.modifiers() & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier))
            ext = _active_extrude()
            if ext is not None:
                ext.toggle_region(loc)
            else:
                self.pick(sk, i, loc, add)
            self.redraw(v)
            return True
        return False

    def pick(self, sk, i, loc, add):
        same = _region_sel["doc"] == sk.Document.Name and _region_sel["sketch"] == sk.Name
        seeds = list(_region_sel["seeds"]) if (same and add) else []
        have = [s for s in seeds if _prof.region_at(sk, s) == i]
        if have:
            seeds = [s for s in seeds if _prof.region_at(sk, s) != i]
        elif same and not add and len(_region_sel["seeds"]) == 1 and _prof.region_at(sk, _region_sel["seeds"][0]) == i:
            seeds = []                                  # click the chosen profile again: deselect
        else:
            seeds.append(App.Vector(loc.x, loc.y, 0))
        if seeds:
            _region_sel.update(doc=sk.Document.Name, sketch=sk.Name, seeds=seeds)
            if not add:
                Gui.Selection.clearSelection()
            Gui.Selection.addSelection(sk.Document.Name, sk.Name)
        else:
            clear_region_selection()
            Gui.Selection.clearSelection()
        log_event("profiles %s: %d" % (sk.Name, len(seeds)))

    def tick(self):
        """Forget the picked profiles when their sketch is no longer selected; shade the
        regions of the sketch being edited."""
        doc = App.ActiveDocument
        if _region_sel["sketch"] and _active_extrude() is None:
            try:
                names = [o.Name for o in Gui.Selection.getSelection(_region_sel["doc"])]
            except Exception:
                names = []
            if _region_sel["sketch"] not in names:
                clear_region_selection()
                self._redraw_active()
        sk = SketchSnapper.sketch_in_edit()
        if sk is not None and self.enabled() and P().GetBool("ShadeProfiles", True):
            try:
                v = Gui.ActiveDocument.ActiveView
                regs = _prof.regions(sk)
                self._ov().show(v, ("edit", sk.Name, id(regs)), [(_global_faces(sk, regs), PROFILE_RGB, 0.6)])
                self._edit_view = v
            except Exception:
                pass
        elif getattr(self, "_edit_view", None) is not None:
            v, self._edit_view = self._edit_view, None
            try:
                self._ov().clear(v)
                self._redraw_active()
            except Exception:
                pass

    def _redraw_active(self):
        try:
            self.redraw(Gui.ActiveDocument.ActiveView)
        except Exception:
            pass


_region_picker = RegionPicker()


def _active_extrude():
    try:
        dlg = Gui.Control.activeDialog() and _extrude_panel[0]
        return dlg if dlg is not None and not dlg._done else None
    except Exception:
        return None


_extrude_panel = [None]


def auto_project_face(sk):
    """Fusion: a sketch on a planar face gets the face's edges projected (as references)."""
    if sk is None or not P().GetBool("AutoProjectFace", True):
        return 0
    try:
        if len(sk.Geometry) or len(sk.ExternalGeo) > 2:
            return 0
        sup = getattr(sk, "AttachmentSupport", None)
        if sup is None:
            sup = getattr(sk, "Support", None)
        if not sup or len(sup) != 1:
            return 0
        obj, subs = sup[0]
        subs = [x for x in (subs or []) if x]
        if len(subs) != 1 or not subs[0].startswith("Face") or not hasattr(obj, "Shape"):
            return 0
        if obj.isDerivedFrom("App::Plane") or obj.isDerivedFrom("Part::Datum"):
            return 0
        shp = obj.Shape
        face = shp.getElement(subs[0])
        names = []
        for e in face.Edges:
            for j, pe in enumerate(shp.Edges):
                if pe.isSame(e):
                    names.append("Edge%d" % (j + 1))
                    break
        n = 0
        for en in names:
            try:
                sk.addExternal(obj.Name, en)
                n += 1
            except Exception:
                pass
        if n:
            sk.Document.recompute()
            log_event("projected %d face edges into %s" % (n, sk.Name))
        return n
    except Exception:
        warn_exc("auto project")
        return 0


def cpp_ptr(obj):
    try:
        import shiboken6 as shiboken
    except ImportError:
        import shiboken2 as shiboken
    return shiboken.getCppPointer(obj)[0]


class PivotDot(QtWidgets.QWidget):
    def __init__(self, parent):
        super(PivotDot, self).__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setFixedSize(14, 14)
        self.hide()

    def paintEvent(self, ev):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        p.setPen(QtGui.QPen(QtGui.QColor("white"), 2))
        p.setBrush(QtGui.QColor(40, 190, 70))
        p.drawEllipse(QtCore.QRectF(2, 2, 10, 10))
        p.end()


def _orbit_cursor():
    pm = QtGui.QPixmap(32, 32)
    pm.fill(Qt.GlobalColor.transparent)
    p = QtGui.QPainter(pm)
    p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
    for col, w in ((QtGui.QColor("white"), 5), (QtGui.QColor(30, 30, 30), 2)):
        p.setPen(QtGui.QPen(col, w))
        p.drawArc(QtCore.QRectF(5, 5, 22, 22), 30 * 16, 300 * 16)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QtGui.QColor(30, 30, 30))
    p.drawPolygon(QtGui.QPolygonF([QtCore.QPointF(22, 3), QtCore.QPointF(29, 9), QtCore.QPointF(21, 12)]))
    p.end()
    return QtGui.QCursor(pm, 16, 16)


class FusionNavigator(QtCore.QObject):
    ZOOM_STEP = 1.12

    def __init__(self, view_widget, viewport):
        super(FusionNavigator, self).__init__(viewport)
        self.vw = view_widget          # Gui::View3DInventor (MDI widget)
        self.vp = viewport             # the OpenGL viewport that receives the mouse
        self.mode = None
        self.last = None
        self.pivot = None
        self.depth = None
        PivotDot(viewport).setObjectName("FusionLookPivotDot")
        self._sending = False
        self._rmb = None
        self._orbit_cur = None
        self._press_pos = None
        self._moved = False

    # -- helpers ------------------------------------------------------------------------
    def view(self):
        """The FreeCAD 3D view (Python proxy) that owns our viewport."""
        v = getattr(self, "_view", None)
        if v is not None:
            try:
                v.getSize()
                return v
            except Exception:
                self._view = None
        me = cpp_ptr(self.vp)
        for dname in App.listDocuments():
            gd = Gui.getDocument(dname)
            if gd is None:
                continue
            for v in gd.mdiViewsOfType("Gui::View3DInventor"):
                try:
                    gv = v.graphicsView()
                    if gv is not None and cpp_ptr(gv.viewport()) == me:
                        self._view = v
                        return v
                except Exception:
                    pass
        return None

    def dpr(self):
        try:
            return float(self.vp.devicePixelRatioF())
        except Exception:
            return 1.0

    def to_inv(self, pos):
        """Qt widget position -> Inventor viewport pixel (origin bottom-left)."""
        r = self.dpr()
        return (int(round(pos.x() * r)), int(round((self.vp.height() - pos.y()) * r)))

    def from_inv(self, xy):
        r = self.dpr()
        return QtCore.QPoint(int(round(xy[0] / r)), int(round(self.vp.height() - xy[1] / r)))

    @staticmethod
    def _vec(v):
        from pivy import coin
        return coin.SbVec3f(float(v[0]), float(v[1]), float(v[2]))

    def _frame(self, cam):
        from pivy import coin
        rot = cam.orientation.getValue()
        d = rot.multVec(coin.SbVec3f(0, 0, -1))
        up = rot.multVec(coin.SbVec3f(0, 1, 0))
        right = rot.multVec(coin.SbVec3f(1, 0, 0))
        return d, up, right

    def _is_ortho(self, cam):
        from pivy import coin
        return cam.isOfType(coin.SoOrthographicCamera.getClassTypeId())

    def _units_per_px(self, cam, depth):
        w, h = self.vp.width(), self.vp.height()
        side = float(max(1, min(w, h)))
        if self._is_ortho(cam):
            return cam.height.getValue() / side
        return 2.0 * depth * math.tan(cam.heightAngle.getValue() / 2.0) / side

    def _pick(self, v, pos):
        try:
            info = v.getObjectInfo(self.to_inv(pos))
        except Exception:
            info = None
        if info and "x" in info:
            return App.Vector(info["x"], info["y"], info["z"])
        return None

    def _model_center(self, v):
        gd = Gui.ActiveDocument
        bb = None
        try:
            for o in gd.Document.Objects:
                if not o.isDerivedFrom("Part::Feature") or o.isDerivedFrom("Part::Datum"):
                    continue
                if not o.ViewObject.Visibility:
                    continue
                b = o.Shape.BoundBox
                if not b.isValid():
                    continue
                if bb is None:
                    bb = App.BoundBox(b)
                else:
                    bb.add(b)
        except Exception:
            pass
        if bb is None:
            return None
        return bb.Center

    def _depth_of(self, cam, point):
        pos = cam.position.getValue()
        d, _, _ = self._frame(cam)
        return max(1e-6, (point[0] - pos[0]) * d[0] + (point[1] - pos[1]) * d[1] + (point[2] - pos[2]) * d[2])

    # -- event filter -------------------------------------------------------------------
    def eventFilter(self, obj, ev):
        if getattr(self, "_sending", False):
            return False
        try:
            # always use the live wrapper handed to us (stored wrappers can go stale)
            self.vp = obj
            t = ev.type()
            ET = QtCore.QEvent.Type
            if t in (ET.MouseMove, ET.MouseButtonPress, ET.MouseButtonRelease, ET.MouseButtonDblClick,
                     ET.Leave) and self.mode is None:
                if self._magnet(ev):
                    return True
            if _manip is not None and t in (ET.MouseMove, ET.MouseButtonPress, ET.MouseButtonRelease):
                if _manip.handle(self, ev):
                    return True
            if t in (ET.MouseMove, ET.MouseButtonPress, ET.MouseButtonRelease) and self.mode is None:
                if _region_picker.handle(self, ev):
                    return True
            if t in (ET.MouseButtonPress, ET.MouseButtonRelease) and self.mode is None:
                if self._marking(ev):
                    return True
            if t in (ET.MouseButtonPress, ET.MouseMove, ET.MouseButtonRelease) and self.mode is None:
                if self._window_select(ev):
                    return True
            if not P().GetBool("FusionNavigation", True):
                return False
            if t == ET.Wheel:
                return self.on_wheel(ev)
            if t == ET.MouseButtonDblClick and ev.button() == Qt.MouseButton.MiddleButton:
                run_cmd("Std_ViewFitAll")
                return True
            if t == ET.MouseButtonPress and ev.button() == Qt.MouseButton.MiddleButton:
                return self.on_press(ev)
            if t == ET.MouseMove and self.mode is not None:
                return self.on_move(ev)
            if t == ET.MouseButtonRelease and ev.button() == Qt.MouseButton.MiddleButton:
                if self.mode:
                    self.end()
                return True
        except Exception:
            if _DEBUG:
                warn_exc("navigation")
        return False

    @staticmethod
    def _pos(ev):
        return ev.position() if hasattr(ev, "position") else ev.localPos()

    @staticmethod
    def _gpos(ev):
        return ev.globalPosition() if hasattr(ev, "globalPosition") else ev.screenPos()

    def resend(self, ev, pos):
        """Deliver a copy of the mouse event at another position (bypassing this filter)."""
        gp = self._gpos(ev) + (pos - self._pos(ev))
        ne = QtGui.QMouseEvent(ev.type(), pos, gp, ev.button(), ev.buttons(), ev.modifiers())
        self._sending = True
        try:
            QtWidgets.QApplication.sendEvent(self.vp, ne)
        finally:
            self._sending = False

    def _window_select(self, ev):
        """Fusion: drag in empty canvas = window selection (left to right: objects fully inside;
        right to left: crossing, objects touched by the box)."""
        ET = QtCore.QEvent.Type
        t = ev.type()
        rb = getattr(self, "_rb", None)
        if t == ET.MouseButtonPress:
            if ev.button() != Qt.MouseButton.LeftButton or not P().GetBool("WindowSelection", True):
                return False
            if ev.modifiers() & Qt.KeyboardModifier.AltModifier:
                return False
            if SketchSnapper.sketch_in_edit() is not None or Gui.Control.activeDialog():
                return False
            try:
                if _controller is not None and _controller.picker.active:
                    return False
            except Exception:
                pass
            v = self.view()
            if v is None:
                return False
            pos = self._pos(ev)
            try:
                if v.getObjectInfo(self.to_inv(pos)):
                    return False              # on an object: FreeCAD selects it as usual
            except Exception:
                return False
            band = QtWidgets.QRubberBand(QtWidgets.QRubberBand.Shape.Rectangle, self.vp)
            band.setGeometry(QtCore.QRect(pos.toPoint(), QtCore.QSize(1, 1)))
            self._rb = (pos, band, ev.modifiers())
            return True
        if rb is None:
            return False
        p0, band, mods = rb
        pos = self._pos(ev)
        if t == ET.MouseMove:
            r = QtCore.QRectF(p0, pos).normalized().toRect()
            band.setGeometry(r)
            if r.width() > 3 or r.height() > 3:
                band.show()
            return True
        if t == ET.MouseButtonRelease and ev.button() == Qt.MouseButton.LeftButton:
            self._rb = None
            band.hide()
            band.deleteLater()
            add = bool(mods & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier))
            r = QtCore.QRectF(p0, pos).normalized()
            if r.width() < 4 and r.height() < 4:
                if not add:
                    Gui.Selection.clearSelection()     # click on empty space
                clear_region_selection()
                return True
            self._select_in(r, crossing=pos.x() < p0.x(), add=add)
            return True
        return False

    def _select_in(self, rect, crossing, add):
        v = self.view()
        doc = App.ActiveDocument
        if v is None or doc is None:
            return
        h = self.vp.height()
        r = self.dpr()
        hits = []
        for o in doc.Objects:
            try:
                vo = o.ViewObject
                if vo is None or not vo.Visibility or not hasattr(o, "Shape"):
                    continue
                if o.isDerivedFrom("PartDesign::Body"):
                    pass
                elif o.isDerivedFrom("Sketcher::SketchObject"):
                    pass
                elif o.isDerivedFrom("Part::Feature") and body_of(o) is None and not o.isDerivedFrom("Part::Datum"):
                    pass
                else:
                    continue
                bb = o.Shape.BoundBox
                if not bb.isValid():
                    continue
                xs, ys = [], []
                for x in (bb.XMin, bb.XMax):
                    for y in (bb.YMin, bb.YMax):
                        for z in (bb.ZMin, bb.ZMax):
                            px, py = v.getPointOnViewport(App.Vector(x, y, z))
                            xs.append(px / r)
                            ys.append(h - py / r)
                box = QtCore.QRectF(QtCore.QPointF(min(xs), min(ys)), QtCore.QPointF(max(xs), max(ys)))
                if (crossing and rect.intersects(box)) or (not crossing and rect.contains(box)):
                    hits.append(o)
            except Exception:
                continue
        if not add:
            Gui.Selection.clearSelection()
        for o in hits:
            Gui.Selection.addSelection(doc.Name, o.Name)
        log_event("window select %d (%s)" % (len(hits), "crossing" if crossing else "window"))

    def _marking(self, ev):
        """Right click (without dragging) in the canvas opens the marking menu."""
        if ev.button() != Qt.MouseButton.RightButton or not P().GetBool("MarkingMenu", True):
            return False
        if SketchSnapper.sketch_in_edit() is not None or Gui.Control.activeDialog():
            return False        # FreeCAD uses right click to end sketch tools / inside commands
        ET = QtCore.QEvent.Type
        pos = self._pos(ev)
        if ev.type() == ET.MouseButtonPress:
            if ev.modifiers() != Qt.KeyboardModifier.NoModifier or (ev.buttons() & ~Qt.MouseButton.RightButton):
                return False
            self._rmb = pos
            return True
        if ev.type() == ET.MouseButtonRelease and self._rmb is not None:
            moved = math.hypot(pos.x() - self._rmb.x(), pos.y() - self._rmb.y())
            self._rmb = None
            if moved < 8:
                show_marking_menu(self, ev)
            return True
        return False

    def _magnet(self, ev):
        marker = self.vp.findChild(QtWidgets.QWidget, "FusionLookSnapMarker")
        ET = QtCore.QEvent.Type
        if ev.type() == ET.Leave:
            if marker is not None:
                marker.hide()
            return False
        sk = SketchSnapper.sketch_in_edit()
        off = (sk is None or not P().GetBool("SketchMagnet", True)
               or bool(ev.modifiers() & Qt.KeyboardModifier.ControlModifier)
               or bool(ev.buttons() & (Qt.MouseButton.MiddleButton | Qt.MouseButton.RightButton))
               or (ev.type() != ET.MouseMove and ev.button() != Qt.MouseButton.LeftButton))
        if off:
            if marker is not None and (sk is None or ev.type() == ET.MouseMove):
                marker.hide()
            return False
        v = self.view()
        if v is None:
            return False
        pos = self._pos(ev)
        if ev.type() in (ET.MouseButtonPress, ET.MouseButtonRelease):
            # the tool may have finished on this click: put fresh vertices exactly on the grid
            QtCore.QTimer.singleShot(80, _snapper.fix_vertices)
            QtCore.QTimer.singleShot(400, _snapper.fix_vertices)
            QtCore.QTimer.singleShot(120, _snapper.fix_model_refs)
            QtCore.QTimer.singleShot(450, _snapper.fix_model_refs)
        dragging = bool(ev.buttons() & Qt.MouseButton.LeftButton) and ev.type() == ET.MouseMove
        hit = _snapper.find(self, v, pos, dragging=dragging)
        if ev.type() == ET.MouseButtonPress:
            _snapper.snapshot()
        elif ev.type() == ET.MouseButtonRelease:
            _snapper.clear_snapshot()
        if marker is None:
            marker = SnapMarker(self.vp)
        if hit is None:
            marker.hide()
            return False
        q, kind = hit
        marker.show_at(q, kind)
        if kind == "grid" and ev.type() == ET.MouseButtonPress:
            _snapper.remember_grid_click()
        if ev.type() == ET.MouseButtonPress and getattr(_snapper, "last_model", None) is not None:
            _snapper.remember_model_click(None, _snapper.last_model)
        if abs(q.x() - pos.x()) < 0.5 and abs(q.y() - pos.y()) < 0.5:
            return False
        self.resend(ev, q)
        return True

    def on_press(self, ev):
        v = self.view()
        if v is None:
            return False
        cam = v.getCameraNode()
        pos = ev.position().toPoint() if hasattr(ev, "position") else ev.pos()
        mods = ev.modifiers()
        shift = bool(mods & Qt.KeyboardModifier.ShiftModifier)
        ctrl = bool(mods & Qt.KeyboardModifier.ControlModifier)
        self.last = pos
        self._press_pos = pos
        if shift and ctrl:
            self.mode = "zoom"
            self.zoom_anchor = pos
            self.vp.setCursor(Qt.CursorShape.SizeVerCursor)
        elif shift:
            self.mode = "orbit"
            p = self._pick(v, pos)
            if p is None:
                p = self._model_center(v)
            if p is None:
                c = cam.position.getValue()
                d, _, _ = self._frame(cam)
                fd = cam.focalDistance.getValue()
                p = App.Vector(c[0] + d[0] * fd, c[1] + d[1] * fd, c[2] + d[2] * fd)
            self.pivot = p
            if self._orbit_cur is None:
                self._orbit_cur = _orbit_cursor()
            self.vp.setCursor(self._orbit_cur)
            self._show_dot(v)
        else:
            self.mode = "pan"
            p = self._pick(v, pos)
            self.depth = self._depth_of(cam, p) if p is not None else cam.focalDistance.getValue()
            self.vp.setCursor(Qt.CursorShape.ClosedHandCursor)
        return True

    def _show_dot(self, v):
        try:
            xy = v.getPointOnViewport(self.pivot)
            pt = self.from_inv(xy)
            dot = self.vp.findChild(QtWidgets.QWidget, "FusionLookPivotDot")
            dot.move(pt.x() - 7, pt.y() - 7)
            dot.show()
            dot.raise_()
        except Exception:
            pass

    def on_move(self, ev):
        v = self.view()
        if v is None:
            return False
        cam = v.getCameraNode()
        pos = ev.position().toPoint() if hasattr(ev, "position") else ev.pos()
        dx, dy = pos.x() - self.last.x(), pos.y() - self.last.y()
        self.last = pos
        if dx == 0 and dy == 0:
            return True
        d, up, right = self._frame(cam)
        if self.mode == "pan":
            k = self._units_per_px(cam, self.depth)
            c = cam.position.getValue()
            cam.position.setValue(c - right * (dx * k) + up * (dy * k))
        elif self.mode == "orbit":
            from pivy import coin
            side = float(max(1, min(self.vp.width(), self.vp.height())))
            rate = math.pi / side * 1.2
            if P().GetString("OrbitType", "constrained") == "free":
                angle = rate * math.hypot(dx, dy)
                axis = up * (-dx) + right * (-dy)
                if axis.length() < 1e-9:
                    return True
                axis.normalize()
                r = coin.SbRotation(axis, angle)
            else:
                # Fusion's default "Constrained Orbit": left/right turns about the world Z axis,
                # up/down tilts about the screen's horizontal axis; the model never rolls
                r = coin.SbRotation(coin.SbVec3f(0, 0, 1), -dx * rate)
                tilt = coin.SbRotation(right, -dy * rate)
                new_up = tilt.multVec(up)
                if new_up[2] > 1e-3 or new_up[2] >= up[2]:      # do not tip over the poles
                    r = tilt * r
            pv = self._vec(self.pivot)
            c = cam.position.getValue()
            cam.position.setValue(pv + r.multVec(c - pv))
            cam.orientation.setValue(cam.orientation.getValue() * r)
        elif self.mode == "zoom":
            self._zoom_at(v, cam, self.zoom_anchor, math.exp(dy * 0.006))
        return True

    def end(self):
        self.mode = None
        dot = self.vp.findChild(QtWidgets.QWidget, "FusionLookPivotDot")
        if dot is not None:
            dot.hide()
        self.vp.unsetCursor()

    def _zoom_at(self, v, cam, pos, f):
        """Scale the view by f (<1 = zoom in) keeping the point under `pos` fixed."""
        d, up, right = self._frame(cam)
        w, h = self.vp.width(), self.vp.height()
        ox, oy = pos.x() - w / 2.0, pos.y() - h / 2.0
        c = cam.position.getValue()
        if self._is_ortho(cam):
            k = self._units_per_px(cam, 1.0)
            cam.height.setValue(cam.height.getValue() * f)
            k2 = k * f
            cam.position.setValue(c + (right * ox - up * oy) * (k - k2))
        else:
            p = self._pick(v, pos)
            if p is None:
                depth = cam.focalDistance.getValue()
                k = self._units_per_px(cam, depth)
                p = c + d * depth + right * (ox * k) - up * (oy * k)
                pv = p
            else:
                pv = self._vec(p)
            newc = pv + (c - pv) * f
            cam.position.setValue(newc)
            cam.focalDistance.setValue(max(1e-6, cam.focalDistance.getValue() * f))

    def on_wheel(self, ev):
        v = self.view()
        if v is None:
            return False
        delta = ev.angleDelta().y()
        if delta == 0:
            return True
        steps = delta / 120.0
        # Fusion default: wheel backward (towards you) zooms in
        if P().GetBool("ReverseZoom", False):
            steps = -steps
        f = self.ZOOM_STEP ** steps
        pos = ev.position().toPoint() if hasattr(ev, "position") else ev.pos()
        self._zoom_at(v, v.getCameraNode(), pos, f)
        return True


def attach_navigators(mw):
    for area in mw.findChildren(QtWidgets.QMdiArea):
        for sub in area.subWindowList():
            w = sub.widget()
            if w is None:
                continue
            try:
                if "View3DInventor" not in w.metaObject().className():
                    continue
            except Exception:
                continue
            for gv in w.findChildren(QtWidgets.QGraphicsView):
                vp = gv.viewport()
                if vp is None or vp.property("flNav"):
                    continue
                nav = FusionNavigator(w, vp)
                vp.installEventFilter(nav)
                vp.setProperty("flNav", True)


# ----------------------------------------------------------------------------------------
# Create Sketch (Fusion style): click a plane or a planar face to start sketching
# ----------------------------------------------------------------------------------------

def active_body(create=True):
    gd = Gui.ActiveDocument
    if gd is None:
        if not create:
            return None
        App.newDocument()
        gd = Gui.ActiveDocument
    b = None
    try:
        b = gd.ActiveView.getActiveObject("pdbody")
    except Exception:
        pass
    if b is not None:
        return b
    bodies = [o for o in gd.Document.Objects if o.TypeId == "PartDesign::Body"]
    if len(bodies) == 1:
        b = bodies[0]
    elif bodies:
        for s in Gui.Selection.getSelection(gd.Document.Name):
            b = s if s in bodies else body_of(s)
            if b is not None:
                break
        b = b or bodies[-1]
    elif create:
        doc = gd.Document
        doc.openTransaction("Create body")
        b = doc.addObject("PartDesign::Body", "Body")
        doc.commitTransaction()
    if b is not None:
        try:
            gd.ActiveView.setActiveObject("pdbody", b)
        except Exception:
            pass
    return b


def _planar(shape):
    try:
        if shape is None or shape.ShapeType != "Face":
            return False
        import Part
        if isinstance(shape.Surface, Part.Plane):
            return True
        return shape.findPlane() is not None
    except Exception:
        return False


def selection_is_sketch_target():
    """True if the current selection is something a sketch can be attached to."""
    try:
        for sx in Gui.Selection.getSelectionEx("", 0):
            o = sx.Object
            subs = sx.SubElementNames or [""]
            for sub in subs:
                target = o.getSubObject(sub, 1) if sub else o
                if target is not None and (target.isDerivedFrom("App::Plane") or target.isDerivedFrom("Part::Datum")):
                    if not sub or not sub.split(".")[-1].startswith(("Edge", "Vertex")):
                        return True
                if sub and _planar(o.getSubObject(sub)):
                    return True
    except Exception:
        pass
    return False


class HintBar(QtWidgets.QFrame):
    def __init__(self, parent, text, on_cancel):
        super(HintBar, self).__init__(parent)
        self.setObjectName("FusionLookHint")
        self.setStyleSheet("#FusionLookHint { background: rgba(255,255,255,245); border: 1px solid rgba(0,0,0,70);"
                           " border-radius: 4px; }"
                           " #FusionLookHint QLabel { color: #1b1b1b; background: transparent; padding: 2px 6px; }"
                           " #FusionLookHint QPushButton { color: #1b1b1b; background: #eef0f2;"
                           " border: 1px solid #b9bec4; border-radius: 3px; padding: 2px 10px; }"
                           " #FusionLookHint QPushButton:hover { background: #dfe6ee; }")
        h = QtWidgets.QHBoxLayout(self)
        h.setContentsMargins(6, 3, 6, 3)
        self.label = QtWidgets.QLabel(text)
        self.label.setSizePolicy(QtWidgets.QSizePolicy.Policy.Minimum, QtWidgets.QSizePolicy.Policy.Preferred)
        h.addWidget(self.label)
        b = QtWidgets.QPushButton("Cancel")
        b.clicked.connect(on_cancel)
        h.addWidget(b)
        self.adjustSize()

    def place(self):
        p = self.parentWidget()
        fm = self.label.fontMetrics()
        self.label.setMinimumWidth(fm.horizontalAdvance(self.label.text()) + 16)
        self.adjustSize()
        self.move(int((p.width() - self.width()) / 2), 14)
        self.show()
        self.raise_()


class SketchPicker(QtCore.QObject):
    """Fusion 'Create Sketch': origin planes appear, click a plane or a planar face."""

    def __init__(self, ctl):
        super(SketchPicker, self).__init__()
        self.ctl = ctl
        self.active = False
        self.hint = None
        self.saved_vis = []

    def start(self):
        if self.active:
            return
        gd = Gui.ActiveDocument
        if gd is not None and gd.getInEdit() is not None:
            # leave the current sketch / dialog first
            try:
                gd.resetEdit()
            except Exception:
                pass
        if selection_is_sketch_target():
            active_body(create=True)
            run_cmd("PartDesign_NewSketch")
            return
        body = active_body(create=True)
        if body is None:
            return
        Gui.Selection.clearSelection()
        self.saved_vis = []
        try:
            org = body.Origin
            self.saved_vis.append((org, org.Visibility))
            org.Visibility = True
            for f in org.OriginFeatures:
                if f.isDerivedFrom("App::Plane"):
                    self.saved_vis.append((f, f.Visibility))
                    f.Visibility = True
        except Exception:
            pass
        self._enlarge_origin(body)
        self.active = True
        Gui.Selection.addObserver(self)
        QtWidgets.QApplication.instance().installEventFilter(self)
        view = self._view_widget()
        if view is not None:
            self.hint = HintBar(view, "Select a plane or a planar face to sketch on", self.cancel)
            self.hint.place()
        Gui.getMainWindow().statusBar().showMessage("Create Sketch: select a plane or a planar face", 8000)

    def _view_widget(self):
        mw = Gui.getMainWindow()
        for area in mw.findChildren(QtWidgets.QMdiArea):
            sub = area.activeSubWindow()
            if sub is not None and sub.widget() is not None:
                for gv in sub.widget().findChildren(QtWidgets.QGraphicsView):
                    return gv.viewport()
        return None

    def _enlarge_origin(self, body):
        """FreeCAD draws the origin planes at a fixed ~45 px on screen; Fusion shows them big enough to
        aim at. A scale node right after each plane's/axis's own transform enlarges them in their own
        frame (picking follows); the origin point keeps its size."""
        self._scaled = []
        try:
            from pivy import coin
            vp = self._view_widget()
            h = vp.height() if vp is not None else 700
            k = max(2.5, min(8.0, 0.28 * h / 45.0))
            for f in body.Origin.OriginFeatures:
                if not (f.isDerivedFrom("App::Plane") or f.isDerivedFrom("App::Line")):
                    continue
                root = f.ViewObject.RootNode
                idx = 0
                for i in range(root.getNumChildren()):
                    nm = root.getChild(i).getTypeId().getName()
                    nm = nm.getString() if hasattr(nm, "getString") else str(nm)
                    if "Transform" in nm:
                        idx = i + 1
                        break
                sc = coin.SoScale()
                sc.scaleFactor.setValue(k, k, k)
                root.insertChild(sc, idx)
                self._scaled.append((root, sc))
        except Exception:
            warn_exc("origin size")

    def _shrink_origin(self):
        for root, sc in getattr(self, "_scaled", None) or []:
            try:
                root.removeChild(sc)
            except Exception:
                pass
        self._scaled = []

    def _restore(self):
        self._shrink_origin()
        for o, vis in self.saved_vis:
            try:
                o.Visibility = vis
            except Exception:
                pass
        self.saved_vis = []

    def _stop(self):
        if not self.active:
            return
        self.active = False
        try:
            Gui.Selection.removeObserver(self)
        except Exception:
            pass
        QtWidgets.QApplication.instance().removeEventFilter(self)
        if self.hint is not None:
            self.hint.deleteLater()
            self.hint = None

    def cancel(self):
        self._stop()
        self._restore()
        Gui.Selection.clearSelection()

    def eventFilter(self, obj, ev):
        if self.active and ev.type() == QtCore.QEvent.Type.KeyPress and ev.key() == Qt.Key.Key_Escape:
            self.cancel()
            return True
        return False

    # selection observer callback
    def addSelection(self, doc, obj, sub, pnt):
        if self.active:
            QtCore.QTimer.singleShot(0, self._check)

    def _check(self):
        if not self.active:
            return
        if selection_is_sketch_target():
            self._stop()
            self._restore()
            run_cmd("PartDesign_NewSketch")
        else:
            Gui.Selection.clearSelection()
            if self.hint is not None:
                self.hint.label.setText("That is not flat - pick a plane or a planar face")
                self.hint.place()


# ----------------------------------------------------------------------------------------
# Extrude (Fusion style): one tool, operation Join / Cut / Intersect / New Body,
# negative distance goes into the model and switches to Cut automatically.
# ----------------------------------------------------------------------------------------

OPS = ["Join", "Cut", "Intersect", "New Body"]


def _op_icon(op):
    pm = QtGui.QPixmap(32, 32)
    pm.fill(Qt.GlobalColor.transparent)
    p = QtGui.QPainter(pm)
    p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
    blue, red, grey = QtGui.QColor(50, 130, 220), QtGui.QColor(215, 70, 60), QtGui.QColor(150, 155, 160)
    p.setPen(QtGui.QPen(QtGui.QColor(60, 60, 60), 1.5))
    if op == "Join":
        p.setBrush(blue)
        p.drawRect(5, 12, 14, 14)
        p.drawRect(13, 6, 14, 14)
    elif op == "Cut":
        p.setBrush(grey)
        p.drawRect(5, 8, 22, 18)
        p.setBrush(red)
        p.drawEllipse(11, 11, 10, 10)
    elif op == "Intersect":
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(4, 8, 16, 16)
        p.drawEllipse(12, 8, 16, 16)
        path = QtGui.QPainterPath()
        path.addEllipse(4, 8, 16, 16)
        path2 = QtGui.QPainterPath()
        path2.addEllipse(12, 8, 16, 16)
        p.fillPath(path.intersected(path2), blue)
    else:
        p.setBrush(QtGui.QColor(90, 180, 110))
        p.drawRect(7, 7, 18, 18)
        p.setPen(QtGui.QPen(QtGui.QColor("white"), 3))
        p.drawLine(16, 11, 16, 21)
        p.drawLine(11, 16, 21, 16)
    p.end()
    return QtGui.QIcon(pm)


def find_profile():
    """(profile, body) for Extrude: selected sketch/face, the sketch being edited or the last free sketch."""
    gd = Gui.ActiveDocument
    if gd is None:
        return None, None
    vp = gd.getInEdit()
    if vp is not None and vp.Object.isDerivedFrom("Sketcher::SketchObject"):
        sk = vp.Object
        gd.resetEdit()
        return sk, body_of(sk)
    for sx in Gui.Selection.getSelectionEx("", 0):
        o = sx.Object
        subs = [s for s in (sx.SubElementNames or []) if s]
        if o.isDerivedFrom("Sketcher::SketchObject") and not subs:
            return o, body_of(o)
        for sub in subs:
            target = o.getSubObject(sub, 1)
            leaf = sub.split(".")[-1]
            if target is not None and target.isDerivedFrom("Sketcher::SketchObject"):
                return target, body_of(target)
            if leaf.startswith("Face") and _planar(o.getSubObject(sub)):
                owner = target if target is not None else o
                if owner.TypeId == "PartDesign::Body":
                    owner = owner.Tip
                return (owner, [leaf]), body_of(owner) or (o if o.TypeId == "PartDesign::Body" else None)
    body = active_body(create=False)
    if body is None:
        return None, None
    used = set()
    for f in body.Group:
        prof = getattr(f, "Profile", None)
        if prof:
            used.add(prof[0].Name if isinstance(prof, tuple) else getattr(prof, "Name", ""))
    sketches = [f for f in body.Group if f.isDerivedFrom("Sketcher::SketchObject") and f.Name not in used]
    if sketches:
        return sketches[-1], body
    return None, body


class ExtrudePanel(object):
    def __init__(self, profile, body, seeds=None):
        self.profile = profile
        self.body = body
        self.doc = body.Document
        self.features = []
        self.main = None
        self._built_op = None
        self.new_body = None
        self.auto_op = True
        self.doc.openTransaction("Extrude")
        self.prev_tip = body.Tip
        # Fusion profiles: regions picked in the canvas, or every region of a sketch whose
        # own curves are not closed (e.g. a line across a projected face)
        self.src_sketch = None
        self.own_profile = None
        if _prof is not None and not isinstance(profile, tuple) and profile.isDerivedFrom("Sketcher::SketchObject"):
            self.src_sketch = profile
            if not seeds and not self._has_closed(profile):
                seeds = [x for x in (_prof.seed_of(f) for f in _prof.regions(profile)) if x is not None]
            if seeds:
                self.own_profile = _prof.make_region_profile(body, profile, seeds)
                mark_aux(self.own_profile)
                self.doc.recompute()
                self.profile = self.own_profile
        _extrude_panel[0] = self

        self.form = QtWidgets.QWidget()
        self.form.setWindowTitle("Extrude")
        lay = QtWidgets.QFormLayout(self.form)
        pname = profile[0].Label + " / " + ", ".join(profile[1]) if isinstance(profile, tuple) else profile.Label
        lay.addRow("Profile", QtWidgets.QLabel(pname))
        self.direction = QtWidgets.QComboBox()
        self.direction.addItems(["One Side", "Symmetric"])
        lay.addRow("Direction", self.direction)
        self.distance = QtWidgets.QDoubleSpinBox()
        self.distance.setRange(-100000.0, 100000.0)
        self.distance.setDecimals(2)
        self.distance.setSuffix(" mm")
        self.distance.setValue(10.0)
        self.distance.setKeyboardTracking(False)
        lay.addRow("Distance", self.distance)
        self.taper = QtWidgets.QDoubleSpinBox()
        self.taper.setRange(-89.0, 89.0)
        self.taper.setSuffix(" deg")
        lay.addRow("Taper Angle", self.taper)
        self.op = QtWidgets.QComboBox()
        for o in OPS:
            self.op.addItem(_op_icon(o), o)
        lay.addRow("Operation", self.op)
        self.msg = QtWidgets.QLabel("")
        self.msg.setStyleSheet("color: #c0392b;")
        self.msg.setWordWrap(True)
        lay.addRow(self.msg)
        tip = QtWidgets.QLabel("Going into the model switches to Cut automatically.")
        tip.setStyleSheet("color: %s;" % dim_color(tip, 0.6))
        lay.addRow(tip)

        # live preview: rebuild at most every 40 ms while a value keeps changing (dragging the arrow).
        # The timer is NOT restarted by every change - a restarting timer only fired once the mouse
        # stopped, so the model updated after the drag instead of during it.
        self.timer = QtCore.QTimer()
        self.timer.setSingleShot(True)
        self.timer.setInterval(40)
        self.timer.timeout.connect(self.build)
        self._done = False
        self.distance.valueChanged.connect(self._dist_changed)
        self.taper.valueChanged.connect(lambda v: self._schedule())
        self.direction.currentIndexChanged.connect(lambda i: self._schedule())
        self.op.activated.connect(self._op_user)
        self._probe_cache = None
        if self.body.Tip is None:
            self.op.setCurrentText("Join")
        else:
            self._auto_op()
        self.build()
        global _manip
        try:
            if _manip is not None:
                _manip.remove()
            _manip = ExtrudeManipulator(self)
        except Exception:
            warn_exc("extrude manipulator")
            _manip = None

    # -- ui logic -------------------------------------------------------------------------
    def _probe(self):
        """(centre, normal) of the profile, used to see whether the extrusion goes into the model."""
        if getattr(self, "_probe_cache", None) is not None:
            return self._probe_cache
        res = None
        try:
            import Part
            if isinstance(self.profile, tuple):
                face = self.profile[0].getSubObject(self.profile[1][0])
            else:
                sk = self.profile
                wires = [w for w in sk.Shape.Wires if w.isClosed()]
                face = Part.makeFace(wires, "Part::FaceMakerBullseye") if wires else None
                if face is not None and face.Faces:
                    face = max(face.Faces, key=lambda f: f.Area)
            if face is not None:
                c = face.CenterOfMass
                if not face.isInside(c, 1e-6, True):
                    u0, u1, v0, v1 = face.ParameterRange
                    c = face.valueAt((u0 + u1) / 2.0, (v0 + v1) / 2.0)
                uv = face.Surface.parameter(c)
                n = face.normalAt(uv[0], uv[1])
                if not isinstance(self.profile, tuple):
                    n = self.profile.getGlobalPlacement().Rotation.multVec(App.Vector(0, 0, 1))
                res = (c, n)
        except Exception:
            res = None
        self._probe_cache = res
        return res

    def _into_model(self, d):
        base = self.prev_tip
        pr = self._probe()
        if base is None or pr is None or abs(d) < 1e-9:
            return False
        c, n = pr
        eps = min(0.5, max(0.01, abs(d) * 0.05))
        pt = c + n * (eps if d > 0 else -eps)
        try:
            return bool(base.Shape.isInside(pt, 1e-6, False))
        except Exception:
            return False

    def _auto_op(self):
        if not self.auto_op or self.prev_tip is None:
            return
        want = "Cut" if self._into_model(self.distance.value()) else "Join"
        if self.op.currentText() in ("Join", "Cut") and self.op.currentText() != want:
            self.op.setCurrentText(want)

    @staticmethod
    def _has_closed(sk):
        try:
            return any(w.isClosed() for w in sk.Shape.Wires)
        except Exception:
            return False

    def region_indices(self):
        if self.own_profile is None or self.src_sketch is None:
            return []
        return sorted(set(_prof.region_at(self.src_sketch, s0) for s0 in self.own_profile.Seeds) - {-1})

    def toggle_region(self, loc):
        """Click on a profile during Extrude: add or remove it (Fusion)."""
        sk = self.src_sketch
        if sk is None or self._done:
            return
        i = _prof.region_at(sk, loc)
        if i < 0:
            return
        if self.own_profile is None:
            self.own_profile = _prof.make_region_profile(self.body, sk, [loc])
            mark_aux(self.own_profile)
            self.profile = self.own_profile
        else:
            seeds = list(self.own_profile.Seeds)
            if any(_prof.region_at(sk, s0) == i for s0 in seeds):
                seeds = [s0 for s0 in seeds if _prof.region_at(sk, s0) != i]
            else:
                seeds.append(App.Vector(loc.x, loc.y, 0))
            if not seeds:
                self.msg.setText("Select at least one profile.")
                return
            self.own_profile.Seeds = seeds
        self.doc.recompute()
        self._probe_cache = None
        self._built_op = None             # rebuild the features on the new profile
        self.build()
        if _manip is not None:
            try:
                _manip.update(force=True)
            except Exception:
                pass

    def _schedule(self):
        if not self._done and not self.timer.isActive():
            self.timer.start()

    def _dist_changed(self, v):
        self._auto_op()
        self._schedule()

    def _op_user(self, i):
        self.auto_op = False
        self._schedule()

    # -- model ----------------------------------------------------------------------------
    def _clear(self, defer=False):
        """Take the preview features out of the model. With defer=True the objects are only detached
        and their names returned; the caller deletes them after the replacement exists, so a new
        feature never reuses the name/memory of the one it replaces (the model tree on Windows then
        showed the new feature outside its body)."""
        dead = []
        for f in reversed(self.features):
            try:
                b = body_of(f)
                if b is not None:
                    b.removeObject(f)
                dead.append(f.Name)
            except Exception:
                pass
        self.features = []
        self.main = None
        if self.new_body is not None:
            try:
                nb = self.new_body
                for o in list(nb.Group):
                    nb.removeObject(o)
                    dead.append(o.Name)
                dead.append(nb.Name)
            except Exception:
                pass
            self.new_body = None
        if self.prev_tip is not None:
            try:
                self.body.Tip = self.prev_tip
                self.prev_tip.Visibility = True
            except Exception:
                pass
        self._built_op = None
        if defer:
            return dead
        self._delete(dead)
        return []

    def _delete(self, names):
        for n in names:
            try:
                if self.doc.getObject(n) is not None:
                    self.doc.removeObject(n)
            except Exception:
                pass

    @staticmethod
    def _setup(f, length, along_normal, symmetric, taper, is_pocket):
        L = abs(length) if abs(length) > 1e-6 else 0.01
        rev = (not along_normal) if not is_pocket else along_normal
        if abs(f.Length.Value - L) > 1e-9:
            f.Length = L
        if f.Reversed != rev:
            f.Reversed = rev
        if "SideType" in f.PropertiesList:
            st = "Symmetric" if symmetric else "One side"
            if f.SideType != st:
                f.SideType = st
        elif "Midplane" in f.PropertiesList:
            f.Midplane = symmetric
        if "TaperAngle" in f.PropertiesList and abs(f.TaperAngle.Value - taper) > 1e-9:
            f.TaperAngle = taper

    def _closed_edges(self):
        """Edge names of the sketch that belong to closed wires (None if all wires are closed)."""
        sk = self.profile
        if isinstance(sk, tuple) or not sk.isDerivedFrom("Sketcher::SketchObject"):
            return None
        try:
            wires = sk.Shape.Wires
            if all(w.isClosed() for w in wires):
                return None
            closed = [e for w in wires if w.isClosed() for e in w.Edges]
            names = []
            for i, e in enumerate(sk.Shape.Edges):
                if any(e.isSame(c) for c in closed):
                    names.append("Edge%d" % (i + 1))
            return names or None
        except Exception:
            return None

    def _profile_for_body(self):
        """Fusion extrudes only closed profiles: open sketch lines are left out."""
        edges = self._closed_edges()
        if edges is None:
            return self.profile, None
        b = self.body.newObject("PartDesign::SubShapeBinder", "Profile")
        b.Support = [(self.profile, tuple(edges))]
        b.Visibility = False
        mark_aux(b)
        return b, b

    def _create(self, op):
        dead = self._clear(defer=True)
        try:
            self._create_new(op)
        finally:
            self._delete(dead)
        for f in self.features + ([self.main] if self.main is not None else []):
            # belt and braces: every preview feature of Join/Cut/Intersect sits in the body
            try:
                if op != "New Body" and f is not None and body_of(f) is None and f.isDerivedFrom("PartDesign::Feature"):
                    self.body.addObject(f)
            except Exception:
                pass

    def _create_new(self, op):
        if op in ("Join", "Cut"):
            typ = "PartDesign::Pad" if op == "Join" else "PartDesign::Pocket"
            prof, binder = self._profile_for_body()
            if binder is not None:
                self.features.append(binder)
            f = self.body.newObject(typ, "Extrude")
            f.Profile = prof
            self.features.append(f)
            self.main = f
        else:
            nb = self.doc.addObject("PartDesign::Body", "Body")
            self.new_body = nb
            binder = nb.newObject("PartDesign::SubShapeBinder", "Profile")
            mark_aux(binder)
            edges = self._closed_edges()
            if isinstance(self.profile, tuple):
                binder.Support = [(self.profile[0], tuple(self.profile[1]))]
            elif edges is not None:
                binder.Support = [(self.profile, tuple(edges))]
            else:
                binder.Support = [(self.profile, ("",))]
            binder.Visibility = False
            f = nb.newObject("PartDesign::Pad", "Extrude")
            f.Profile = binder
            self.main = f
            if op == "Intersect":
                bo = self.body.newObject("PartDesign::Boolean", "Intersect")
                bo.Type = "Common"
                if hasattr(bo, "addObject"):
                    bo.addObject(nb)
                else:
                    bo.Group = [nb]
                self.features.append(bo)
        self._built_op = op

    def build(self):
        if self._done:
            return
        op = self.op.currentText()
        d = self.distance.value()
        sym = self.direction.currentIndex() == 1
        taper = self.taper.value()
        prof_obj = self.profile[0] if isinstance(self.profile, tuple) else self.profile
        try:
            if op != self._built_op or self.main is None:
                self._create(op)
            self._setup(self.main, d, d >= 0, sym, taper, op == "Cut")
            prof_obj.Visibility = False
            if self.src_sketch is not None and self.src_sketch.Visibility:
                self.src_sketch.Visibility = False
            self.doc.recompute()
            for f in self.features:
                f.Visibility = not f.isDerivedFrom("PartDesign::SubShapeBinder")
            if self.new_body is not None:
                self.new_body.Visibility = (op == "New Body")
            if self.prev_tip is not None and self.features:
                self.prev_tip.Visibility = False
            bad = [f for f in self.features if not f.isValid() and not f.isDerivedFrom("PartDesign::SubShapeBinder")]
            if self.new_body is not None and not self.new_body.isValid():
                bad.append(self.new_body)
            if op in ("Cut", "Intersect") and self.prev_tip is None:
                bad.append(None)
            self.msg.setText("" if not bad else "This operation does not produce a valid solid here.")
        except Exception as e:
            self.msg.setText(str(e))

    # -- task dialog API ----------------------------------------------------------------
    def getStandardButtons(self):
        b = QtWidgets.QDialogButtonBox.StandardButton.Ok | QtWidgets.QDialogButtonBox.StandardButton.Cancel
        try:
            return int(b)
        except TypeError:
            return b.value

    def _drop_manip(self):
        if _manip is not None:
            _manip.remove()

    def accept(self):
        if self._done:                      # second OK click while the dialog is closing
            return True
        hud = getattr(_manip, "hud", None) if _manip is not None else None
        if hud is not None:
            try:                            # a value typed into the box but not yet confirmed
                hud.interpretText()
                if abs(hud.value() - self.distance.value()) > 1e-9:
                    self.distance.setValue(hud.value())
            except Exception:
                pass
        self._drop_manip()
        self.timer.stop()
        self.build()
        self._done = True
        log_event("extrude accepted: %s %s" % (self.op.currentText(), [f.Name for f in self.features]))
        self.doc.commitTransaction()
        Gui.Control.closeDialog()
        Gui.Selection.clearSelection()
        clear_region_selection()
        _extrude_panel[0] = None
        _region_picker._redraw_active()
        return True

    def reject(self):
        if self._done:                      # already accepted - never undo a finished extrude
            log_event("extrude reject ignored (already accepted)")
            return True
        self._done = True
        log_event("extrude rejected")
        self._drop_manip()
        self.timer.stop()
        self._clear()
        self.doc.abortTransaction()
        try:
            prof_obj = self.profile[0] if isinstance(self.profile, tuple) else self.profile
            if prof_obj.isDerivedFrom("Sketcher::SketchObject"):
                prof_obj.Visibility = True
            if self.prev_tip is not None:
                self.prev_tip.Visibility = True
        except Exception:
            pass
        try:
            if self.src_sketch is not None:
                self.src_sketch.Visibility = True
        except Exception:
            pass
        self.doc.recompute()
        Gui.Control.closeDialog()
        _extrude_panel[0] = None
        _region_picker._redraw_active()
        return True


class LoftPanel(object):
    """Fusion-style Loft: click faces or sketch profiles one after another (in order); the
    preview updates live. Faces of other bodies are referenced through helper binders."""

    def __init__(self, doc):
        self.doc = doc
        self.items = []          # [(obj, sub)]
        self.features = []
        self.helpers = []
        self.body = None
        self.new_body = None
        self.prev_tip = None
        self._built = None
        self._done = False
        doc.openTransaction("Loft")
        self.form = QtWidgets.QWidget()
        self.form.setWindowTitle("Loft")
        lay = QtWidgets.QFormLayout(self.form)
        self.list = QtWidgets.QListWidget()
        self.list.setMaximumHeight(96)
        lay.addRow("Profiles", self.list)
        row = QtWidgets.QHBoxLayout()
        rm = QtWidgets.QPushButton("Remove last")
        rm.clicked.connect(self._remove_last)
        clr = QtWidgets.QPushButton("Clear")
        clr.clicked.connect(self._clear_all)
        row.addWidget(rm)
        row.addWidget(clr)
        lay.addRow("", row)
        self.op = QtWidgets.QComboBox()
        for o in ("Join", "Cut", "New Body"):
            self.op.addItem(_op_icon(o), o)
        lay.addRow("Operation", self.op)
        self.ruled = QtWidgets.QCheckBox("Straight (ruled) sides")
        lay.addRow("", self.ruled)
        self.closed = QtWidgets.QCheckBox("Closed (back to the first profile)")
        lay.addRow("", self.closed)
        self.msg = QtWidgets.QLabel("Click the first face or sketch profile.")
        self.msg.setWordWrap(True)
        self.msg.setStyleSheet("color: %s;" % dim_color(self.msg, 0.75))
        lay.addRow(self.msg)
        self.timer = QtCore.QTimer()
        self.timer.setSingleShot(True)
        self.timer.setInterval(60)
        self.timer.timeout.connect(self.build)
        self.op.currentIndexChanged.connect(lambda *_: self.timer.start())
        self.ruled.toggled.connect(lambda *_: self.timer.start())
        self.closed.toggled.connect(lambda *_: self.timer.start())
        for sel in Gui.Selection.getSelectionEx():
            for sub in (sel.SubElementNames or ("",)):
                self._add(sel.Object, sub)
        Gui.Selection.clearSelection()
        Gui.Selection.addObserver(self)
        self._sync_list()
        self.timer.start()

    # -- selection ---------------------------------------------------------------------------
    def _ours(self, o):
        return o in self.features or o in self.helpers or o is self.new_body

    def addSelection(self, doc, obj, sub, pnt):
        if self._done or doc != self.doc.Name:
            return
        o = self.doc.getObject(obj)
        if o is None:
            return
        sub = (sub or "").split(".")[-1]
        QtCore.QTimer.singleShot(0, lambda: (self._add(o, sub), self._sync_list(), self.timer.start(),
                                             Gui.Selection.clearSelection()))

    def _add(self, o, sub):
        if o is None or self._ours(o):
            return
        if o.isDerivedFrom("Sketcher::SketchObject"):
            sub = ""
        elif not sub.startswith("Face"):
            return
        key = (o.Name, sub)
        for i, (oo, ss) in enumerate(self.items):
            if (oo.Name, ss) == key:          # clicking a chosen profile again removes it
                del self.items[i]
                return
        self.items.append((o, sub))

    def _remove_last(self):
        if self.items:
            self.items.pop()
            self._sync_list()
            self.timer.start()

    def _clear_all(self):
        self.items = []
        self._sync_list()
        self.timer.start()

    def _sync_list(self):
        self.list.clear()
        for i, (o, sub) in enumerate(self.items):
            self.list.addItem("%d.  %s%s" % (i + 1, o.Label, (" / " + sub) if sub else ""))
        if len(self.items) < 2:
            self.msg.setText("Click the %s face or sketch profile." % ("first" if not self.items else "next"))
        else:
            self.msg.setText("Add more profiles in order, or press OK.")

    # -- model -----------------------------------------------------------------------------
    def _target_body(self):
        for o, sub in self.items:
            b = o if o.isDerivedFrom("PartDesign::Body") else body_of(o)
            if b is not None:
                return b
        try:
            b = Gui.ActiveDocument.ActiveView.getActiveObject("pdbody")
            if b is not None:
                return b
        except Exception:
            pass
        return None

    def _clear(self):
        names = []
        for f in reversed(self.features + self.helpers):
            try:
                b = body_of(f)
                if b is not None:
                    b.removeObject(f)
                names.append(f.Name)
            except Exception:
                pass
        if self.new_body is not None:
            names.append(self.new_body.Name)
        if self.body is not None and self.prev_tip is not None:
            try:
                self.body.Tip = self.prev_tip
                self.prev_tip.Visibility = True
            except Exception:
                pass
        for n in names:
            try:
                if self.doc.getObject(n) is not None:
                    self.doc.removeObject(n)
            except Exception:
                pass
        self.features, self.helpers, self.new_body = [], [], None
        self._built = None

    def _ref(self, body, o, sub):
        if o.isDerivedFrom("Sketcher::SketchObject") and body_of(o) is body:
            return (o, [""])
        if sub and body_of(o) is body:
            return (o, [sub])
        bd = body.newObject("PartDesign::SubShapeBinder", "LoftProfile")
        bd.Support = [(o, (sub,))] if sub else [(o, ("",))]
        mark_aux(bd)
        bd.Visibility = False
        self.helpers.append(bd)
        return (bd, [""])

    def build(self):
        if self._done:
            return
        key = (tuple((o.Name, s) for o, s in self.items), self.op.currentText(), self.ruled.isChecked(),
               self.closed.isChecked())
        if key == self._built:
            return
        self._clear()
        if len(self.items) < 2:
            self.doc.recompute()
            return
        op = self.op.currentText()
        try:
            body = self._target_body()
            if op == "New Body" or body is None:
                body = self.doc.addObject("PartDesign::Body", "Body")
                self.new_body = body
                self.prev_tip = None
            else:
                self.prev_tip = body.Tip
            self.body = body
            refs = [self._ref(body, o, s) for o, s in self.items]
            if op == "Cut" and body.Tip is None:
                self.msg.setText("Cut needs a body with a solid to cut from.")
                return
            f = body.newObject("PartDesign::SubtractiveLoft" if op == "Cut" else "PartDesign::AdditiveLoft", "Loft")
            f.Profile = refs[0]
            f.Sections = [r for r in refs[1:]]
            f.Ruled = self.ruled.isChecked()
            f.Closed = self.closed.isChecked()
            self.features.append(f)
            self.doc.recompute()
            for o, s in self.items:
                if o.isDerivedFrom("Sketcher::SketchObject"):
                    o.Visibility = False
            if self.prev_tip is not None and f.isValid():
                self.prev_tip.Visibility = False
            ok = f.isValid()
            self.msg.setText("" if ok else "These profiles do not give a valid loft (check order and shapes).")
            if ok and len(self.items) >= 2:
                self._sync_list()
        except Exception as e:
            self.msg.setText(str(e))
        self._built = key

    # -- task dialog API ---------------------------------------------------------------------
    def getStandardButtons(self):
        b = QtWidgets.QDialogButtonBox.StandardButton.Ok | QtWidgets.QDialogButtonBox.StandardButton.Cancel
        try:
            return int(b)
        except TypeError:
            return b.value

    def _stop(self):
        try:
            Gui.Selection.removeObserver(self)
        except Exception:
            pass
        self.timer.stop()

    def accept(self):
        if self._done:
            return True
        self._stop()
        self._built = None
        self.build()
        self._done = True
        if len(self.items) < 2 or not self.features:
            self._clear()
            self.doc.abortTransaction()
        else:
            self.doc.commitTransaction()
            log_event("loft accepted: %s" % [f.Name for f in self.features])
        self.doc.recompute()
        Gui.Control.closeDialog()
        Gui.Selection.clearSelection()
        return True

    def reject(self):
        if self._done:
            return True
        self._done = True
        self._stop()
        self._clear()
        self.doc.abortTransaction()
        for o, s in self.items:
            try:
                if o.isDerivedFrom("Sketcher::SketchObject"):
                    o.Visibility = True
            except Exception:
                pass
        self.doc.recompute()
        Gui.Control.closeDialog()
        return True


# ----------------------------------------------------------------------------------------
# Rib / Web (thin features) and Thread - Fusion tools FreeCAD does not have
# ----------------------------------------------------------------------------------------

def _selected_sketch():
    for o in Gui.Selection.getSelection():
        if o.isDerivedFrom("Sketcher::SketchObject"):
            return o
    gd = Gui.ActiveDocument
    vp = gd.getInEdit() if gd else None
    if vp is not None and vp.Object.isDerivedFrom("Sketcher::SketchObject"):
        sk = vp.Object
        gd.resetEdit()
        return sk
    return None


class ThinPanel(object):
    """Rib or Web with a live preview (one undo step)."""

    def __init__(self, kind, sketch, body):
        self.kind = kind
        self.doc = body.Document
        self._done = False
        self.doc.openTransaction(kind)
        make = _feat.make_rib if kind == "Rib" else _feat.make_web
        self.prof, self.obj = make(body, sketch)
        mark_aux(self.prof)
        self.form = QtWidgets.QWidget()
        self.form.setWindowTitle(kind)
        lay = QtWidgets.QFormLayout(self.form)
        lay.addRow("Profile", QtWidgets.QLabel(sketch.Label))
        self.thick = QtWidgets.QDoubleSpinBox()
        self.thick.setRange(0.01, 10000)
        self.thick.setSuffix(" mm")
        self.thick.setValue(2.0)
        lay.addRow("Thickness", self.thick)
        if kind == "Web":
            self.depth = QtWidgets.QDoubleSpinBox()
            self.depth.setRange(0.01, 100000)
            self.depth.setSuffix(" mm")
            self.depth.setValue(10.0)
            lay.addRow("Depth", self.depth)
            self.dir = QtWidgets.QComboBox()
            self.dir.addItems(["One Side", "Symmetric", "Flip"])
            lay.addRow("Direction", self.dir)
            self.depth.valueChanged.connect(self.update)
            self.dir.currentIndexChanged.connect(self.update)
        else:
            self.flip = QtWidgets.QCheckBox("Fill the other side")
            lay.addRow("Direction", self.flip)
            self.flip.toggled.connect(self.update)
        self.thick.valueChanged.connect(self.update)
        self.msg = QtWidgets.QLabel("")
        self.msg.setWordWrap(True)
        lay.addRow(self.msg)
        self.update()

    def update(self, *a):
        o, pr = self.obj, self.prof
        if self.kind == "Web":
            pr.Thickness = self.thick.value()
            o.Length = self.depth.value()
            _feat._symmetric(o, self.dir.currentIndex() == 1)
            o.Reversed = self.dir.currentIndex() == 2
        else:
            o.Length = self.thick.value()
            pr.Flip = self.flip.isChecked()
        self.doc.recompute()
        bad = not o.isValid()
        self.msg.setText("Nothing to build here - check the sketch%s." % (" or try the other side" if self.kind == "Rib" else "")
                         if bad else "")

    def getStandardButtons(self):
        b = QtWidgets.QDialogButtonBox.StandardButton.Ok | QtWidgets.QDialogButtonBox.StandardButton.Cancel
        try:
            return int(b)
        except TypeError:
            return b.value

    def accept(self):
        if self._done:
            return True
        self._done = True
        self.doc.commitTransaction()
        Gui.Control.closeDialog()
        return True

    def reject(self):
        if self._done:
            return True
        self._done = True
        self.doc.abortTransaction()
        self.doc.recompute()
        Gui.Control.closeDialog()
        return True


# ----------------------------------------------------------------------------------------
# Move/Copy (M): Fusion's one tool for bodies, sketches and sketch curves
# ----------------------------------------------------------------------------------------

def _attached(o):
    try:
        return hasattr(o, "AttachmentOffset") and getattr(o, "MapMode", "Deactivated") != "Deactivated" \
            and bool(getattr(o, "AttachmentSupport", None) or getattr(o, "Support", None))
    except Exception:
        return False


_move_panels = []


class MovePanel(object):
    """Move/Copy for sketches and other attached objects: the offset goes into AttachmentOffset
    (X/Y in the sketch plane, Z along its normal), optionally on a copy. One undo step."""

    def __init__(self, objs, copy=False, title="Move/Copy"):
        _move_panels.append(self)
        del _move_panels[:-3]
        self.doc = objs[0].Document
        self.src = list(objs)
        self.copies = []
        self._done = False
        self.doc.openTransaction("Move/Copy")
        self.base = {o.Name: App.Placement(o.AttachmentOffset) for o in self.src}
        self.form = QtWidgets.QWidget()
        self.form.setWindowTitle(title)
        lay = QtWidgets.QFormLayout(self.form)
        lay.addRow("Objects", QtWidgets.QLabel(", ".join(o.Label for o in self.src)))
        self.copy = QtWidgets.QCheckBox("Create Copy")
        lay.addRow("", self.copy)
        self.boxes = []
        for name, suf, rng in (("X Distance", " mm", 1e6), ("Y Distance", " mm", 1e6),
                               ("Z Distance", " mm", 1e6), ("Angle", " °", 360.0)):
            b = QtWidgets.QDoubleSpinBox()
            b.setRange(-rng, rng)
            b.setDecimals(2)
            b.setSuffix(suf)
            b.setKeyboardTracking(False)
            b.valueChanged.connect(self.update)
            lay.addRow(name, b)
            self.boxes.append(b)
        hint = QtWidgets.QLabel("X and Y move along the sketch plane, Z along its normal; "
                                "the angle turns it about the normal.")
        hint.setWordWrap(True)
        hint.setStyleSheet("color: %s;" % dim_color(self.form))
        lay.addRow(hint)
        self.copy.setChecked(bool(copy))
        self.copy.toggled.connect(self._toggle_copy)
        if copy:
            self._toggle_copy(True)
        QtCore.QTimer.singleShot(150, lambda: (self.boxes[0].setFocus(), self.boxes[0].selectAll()))

    def targets(self):
        return self.copies if self.copy.isChecked() else self.src

    def _toggle_copy(self, on):
        if on and not self.copies:
            for o in self.src:
                c = self.doc.copyObject(o, False)
                c = c[0] if isinstance(c, (list, tuple)) else c
                body = body_of(o)
                if body is not None and body_of(c) is None:
                    body.addObject(c)
                self.base[c.Name] = App.Placement(o.AttachmentOffset)
                self.copies.append(c)
            for o in self.src:
                o.AttachmentOffset = self.base[o.Name]
        elif not on and self.copies:
            for c in self.copies:
                try:
                    b = body_of(c)
                    if b is not None:
                        b.removeObject(c)
                    self.doc.removeObject(c.Name)
                except Exception:
                    warn_exc("move/copy: remove copy")
            self.copies = []
        self.update()

    def delta(self):
        x, y, z, a = (b.value() for b in self.boxes)
        return App.Placement(App.Vector(x, y, z), App.Rotation(App.Vector(0, 0, 1), a))

    def update(self, *a):
        d = self.delta()
        for o in self.targets():
            try:
                base = self.base[o.Name]
                # offset in the attachment's own axes, applied after the object's existing offset
                o.AttachmentOffset = App.Placement(base.Base + base.Rotation.multVec(d.Base),
                                                   base.Rotation.multiply(d.Rotation))
            except Exception:
                warn_exc("move/copy")
        self.doc.recompute()

    def getStandardButtons(self):
        b = QtWidgets.QDialogButtonBox.StandardButton.Ok | QtWidgets.QDialogButtonBox.StandardButton.Cancel
        try:
            return int(b)
        except TypeError:
            return b.value

    def accept(self):
        if self._done:
            return True
        self._done = True
        self.doc.recompute()
        self.doc.commitTransaction()
        log_event("move/copy %s%s" % ([o.Name for o in self.targets()], " (copy)" if self.copy.isChecked() else ""))
        Gui.Control.closeDialog()
        return True

    def reject(self):
        if self._done:
            return True
        self._done = True
        self.doc.abortTransaction()
        self.doc.recompute()
        Gui.Control.closeDialog()
        return True


def _sketch_tool_active():
    """A Sketcher drawing/editing tool is running (its parameter widget is on screen)."""
    try:
        for w in Gui.getMainWindow().findChildren(QtWidgets.QWidget, "SketcherGui__SketcherToolDefaultWidget"):
            if w.isVisible():
                return True
    except Exception:
        pass
    return False


def start_move(objs=None, copy=False):
    try:
        mw = Gui.getMainWindow()
        sk = SketchSnapper.sketch_in_edit()
        if sk is not None:
            subs = [n for x in Gui.Selection.getSelectionEx() for n in x.SubElementNames
                    if n.split(".")[-1].startswith(("Edge", "Vertex"))]
            if subs:
                run_cmd("Sketcher_Translate")
            else:
                mw.statusBar().showMessage("Select the sketch curves to move first "
                                           "(Ctrl+C / Ctrl+V duplicates them)", 6000)
            return
        if Gui.Control.activeDialog():
            mw.statusBar().showMessage("Finish the current command first", 5000)
            return
        objs = objs or Gui.Selection.getSelection()
        if not objs:
            mw.statusBar().showMessage("Select a body, a component or a sketch to move", 6000)
            return
        att = [o for o in objs if _attached(o)]
        if att and len(att) == len(objs):
            Gui.Control.showDialog(MovePanel(att, copy=copy))
            return
        if Gui.Command.get("Std_TransformManip").isActive():
            run_cmd("Std_TransformManip")
        elif att:
            Gui.Control.showDialog(MovePanel(att, copy=copy))
        else:
            mw.statusBar().showMessage("This selection cannot be moved", 6000)
    except Exception:
        warn_exc("move/copy")


def start_thin(kind):
    if _feat is None:
        return
    if Gui.Control.activeDialog():
        gd = Gui.ActiveDocument
        vp = gd.getInEdit() if gd else None
        if vp is None or not vp.Object.isDerivedFrom("Sketcher::SketchObject"):
            Gui.getMainWindow().statusBar().showMessage("Finish the current command first", 5000)
            return
    sk = _selected_sketch()
    body = body_of(sk) if sk is not None else None
    if sk is None or body is None:
        QtWidgets.QMessageBox.information(Gui.getMainWindow(), kind,
                                          "Select a sketch in a body first (%s)." % (
                                              "an open curve between two walls of the part" if kind == "Rib"
                                              else "lines or curves for the walls"))
        return
    try:
        Gui.Control.showDialog(ThinPanel(kind, sk, body))
    except Exception:
        warn_exc(kind.lower())


def _selected_cylinder():
    for sx in Gui.Selection.getSelectionEx("", 0):
        for sub in (sx.SubElementNames or []):
            leaf = sub.split(".")[-1]
            if not leaf.startswith("Face"):
                continue
            target = sx.Object.getSubObject(sub, 1) if "." in sub else sx.Object
            if target is None:
                target = sx.Object
            if target.isDerivedFrom("PartDesign::Body"):
                target = target.Tip
            try:
                f = target.Shape.getElement(leaf)
                if "Cylinder" in f.Surface.TypeId:
                    return target, leaf
            except Exception:
                continue
    return None, None


class ThreadPanel(object):
    def __init__(self, obj, sub, body):
        self.doc = body.Document
        self.body, self.src, self.sub = body, obj, sub
        self._done = False
        start, axis, r, flen, hole = _feat.cylinder_info(obj, sub)
        nom, p = _feat.iso_size(2 * r, internal=hole)
        self.hole = hole
        self.doc.openTransaction("Thread")
        self.form = QtWidgets.QWidget()
        self.form.setWindowTitle("Thread")
        lay = QtWidgets.QFormLayout(self.form)
        lay.addRow("Type", QtWidgets.QLabel("ISO Metric profile, %s" % ("internal (hole)" if hole else "external")))
        self.size = QtWidgets.QComboBox()
        for n, pp in _feat.ISO_COARSE:
            self.size.addItem("M%g x %g" % (n, pp), (n, pp))
        self.size.setCurrentIndex([n for n, pp in _feat.ISO_COARSE].index(nom))
        lay.addRow("Size", self.size)
        self.pitch = QtWidgets.QDoubleSpinBox()
        self.pitch.setRange(0.1, 10)
        self.pitch.setDecimals(2)
        self.pitch.setSuffix(" mm")
        self.pitch.setValue(p)
        lay.addRow("Pitch", self.pitch)
        self.length = QtWidgets.QDoubleSpinBox()
        self.length.setRange(0.1, 100000)
        self.length.setSuffix(" mm")
        self.length.setValue(flen)
        lay.addRow("Length", self.length)
        note = QtWidgets.QLabel("Modelled thread (FreeCAD helix). The face diameter is not changed.")
        note.setWordWrap(True)
        lay.addRow(note)
        self.size.currentIndexChanged.connect(lambda i: self.pitch.setValue(self.size.itemData(i)[1]))
        self.pitch.valueChanged.connect(self.update)
        self.length.valueChanged.connect(self.update)
        self.helix = None
        self.build()

    def build(self):
        self.helix, nom, p = _feat.make_thread(self.body, self.src, self.sub, self.pitch.value(), self.length.value())
        try:
            prof = self.helix.Profile
            mark_aux(prof[0] if isinstance(prof, (tuple, list)) else prof)   # one Thread item on the timeline
        except Exception:
            pass
        self.doc.recompute()

    def update(self, *a):
        if self.helix is None:
            return
        self.helix.Pitch = self.pitch.value()
        self.helix.Height = self.length.value()
        self.doc.recompute()

    def getStandardButtons(self):
        b = QtWidgets.QDialogButtonBox.StandardButton.Ok | QtWidgets.QDialogButtonBox.StandardButton.Cancel
        try:
            return int(b)
        except TypeError:
            return b.value

    def accept(self):
        if self._done:
            return True
        self._done = True
        self.doc.commitTransaction()
        Gui.Control.closeDialog()
        return True

    def reject(self):
        if self._done:
            return True
        self._done = True
        self.doc.abortTransaction()
        self.doc.recompute()
        Gui.Control.closeDialog()
        return True


def start_thread():
    if _feat is None:
        return
    obj, sub = _selected_cylinder()
    body = body_of(obj) if obj is not None else None
    if obj is None or body is None:
        QtWidgets.QMessageBox.information(Gui.getMainWindow(), "Thread",
                                          "Select a cylindrical face of a body (a shaft or a hole).")
        return
    try:
        Gui.Control.showDialog(ThreadPanel(obj, sub, body))
    except Exception:
        warn_exc("thread")


class AnalysisOverlay(object):
    """Inspect > Zebra / Draft analysis drawn over the visible solids (nothing is changed in the
    document). Rebuilt when the model changes."""
    NAME = "FusionLookAnalysis"

    def __init__(self):
        self.mode = None
        self._sig = None

    MODES = {"zebra": "fl:Zebra", "draft": "fl:DraftAnalysis", "curvature": "fl:Curvature",
             "minradius": "fl:MinRadius", "iso": "fl:Isocurve", "access": "fl:Accessibility"}

    def set_mode(self, mode):
        self.mode = mode
        for k, key in self.MODES.items():
            if k != mode:
                a = _fl_actions.get(key)
                if a is not None and a.isChecked():
                    a.blockSignals(True)
                    a.setChecked(False)
                    a.blockSignals(False)
        self._sig = None
        QtWidgets.QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            self.refresh()
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()

    def _solids(self, doc):
        out = []
        for o in doc.Objects:
            try:
                if o.ViewObject is None or not o.ViewObject.Visibility:
                    continue
                if o.isDerivedFrom("PartDesign::Body") or (o.isDerivedFrom("Part::Feature") and body_of(o) is None
                                                           and o.Shape.Solids and not o.isDerivedFrom("Part::Datum")):
                    if not o.Shape.isNull():
                        out.append(o)
            except Exception:
                pass
        return out

    def _clear(self, v):
        try:
            sg = v.getSceneGraph()
            for i in range(sg.getNumChildren() - 1, -1, -1):
                if sg.getChild(i).getName().getString() == self.NAME:
                    sg.removeChild(i)
        except Exception:
            pass

    def refresh(self):
        gd = Gui.ActiveDocument
        if gd is None:
            return
        v = gd.ActiveView
        doc = gd.Document
        if self.mode is None:
            self._clear(v)
            self._sig = None
            return
        solids = self._solids(doc)
        sig = (self.mode, doc.Name, P().GetFloat("MinRadiusAnalysis", 2.0),
               tuple((o.Name, o.Shape.hashCode()) for o in solids))
        if sig == self._sig:
            return
        self._sig = sig
        self._clear(v)
        from pivy import coin
        root = coin.SoSeparator()
        root.setName(self.NAME)
        ps = coin.SoPickStyle()
        ps.style = coin.SoPickStyle.UNPICKABLE
        po = coin.SoPolygonOffset()
        po.factor = -1.0
        po.units = -1.0
        root.addChild(ps)
        root.addChild(po)
        try:
            if self.mode == "zebra":
                self._zebra(root, solids, coin)
            elif self.mode == "draft":
                self._draft(root, solids, coin)
            elif self.mode == "iso":
                self._isocurves(root, solids, coin)
            else:
                self._colored(root, solids, coin)
        except Exception:
            warn_exc("analysis")
        v.getSceneGraph().addChild(root)

    @staticmethod
    def _mesh(shape):
        import MeshPart
        d = max(0.02, shape.BoundBox.DiagonalLength / 800.0)
        return MeshPart.meshFromShape(Shape=shape, LinearDeflection=d, AngularDeflection=0.15, Relative=False)

    def _zebra(self, root, solids, coin):
        lm = coin.SoLightModel()
        lm.model = coin.SoLightModel.BASE_COLOR
        root.addChild(lm)
        tex = coin.SoTexture2()
        w, h = 4, 128
        data = bytearray()
        for y in range(h):
            c = 255 if (y // 8) % 2 == 0 else 20
            data += bytes([c]) * w
        tex.image.setValue(coin.SbVec2s(w, h), 1, bytes(data))
        tex.model = coin.SoTexture2.REPLACE
        root.addChild(tex)
        root.addChild(coin.SoTextureCoordinateEnvironment())
        for o in solids:
            # per face, with exact surface normals: no averaging across sharp edges
            pts, nrm, idx = [], [], []
            dev = max(0.01, o.Shape.BoundBox.DiagonalLength / 1500.0)
            for f in o.Shape.Faces:
                try:
                    vs, tris = f.tessellate(dev)
                except Exception:
                    continue
                base = len(pts)
                for p in vs:
                    try:
                        uv = f.Surface.parameter(p)
                        n = f.normalAt(uv[0], uv[1])
                    except Exception:
                        n = App.Vector(0, 0, 1)
                    pts.append((p.x, p.y, p.z))
                    nrm.append((n.x, n.y, n.z))
                for a, b, c in tris:
                    idx += [base + a, base + b, base + c, -1]
            if not pts:
                continue
            sep = coin.SoSeparator()
            co = coin.SoCoordinate3()
            co.point.setValues(0, len(pts), pts)
            nm = coin.SoNormal()
            nm.vector.setValues(0, len(nrm), nrm)
            nb = coin.SoNormalBinding()
            nb.value = coin.SoNormalBinding.PER_VERTEX_INDEXED
            fs = coin.SoIndexedFaceSet()
            fs.coordIndex.setValues(0, len(idx), idx)
            fs.normalIndex.setValues(0, len(idx), idx)
            for n in (co, nm, nb, fs):
                sep.addChild(n)
            root.addChild(sep)

    def _draft(self, root, solids, coin):
        pull = App.Vector(0, 0, 1)
        lim = math.sin(math.radians(P().GetFloat("DraftAnalysisAngle", 1.0)))
        groups = {"pos": [], "neg": [], "zero": []}
        for o in solids:
            for f in o.Shape.Faces:
                try:
                    u0, u1, v0, v1 = f.ParameterRange
                    n = f.normalAt((u0 + u1) / 2.0, (v0 + v1) / 2.0)     # already follows the face orientation
                    k = n.dot(pull)
                    groups["pos" if k > lim else "neg" if k < -lim else "zero"].append(f)
                except Exception:
                    continue
        colors = {"pos": (0.30, 0.75, 0.35), "neg": (0.90, 0.25, 0.22), "zero": (0.98, 0.82, 0.20)}
        for key, faces in groups.items():
            pts, idx = [], []
            for f in faces:
                try:
                    vs, tris = f.tessellate(max(0.02, f.BoundBox.DiagonalLength / 300.0))
                except Exception:
                    continue
                base = len(pts)
                pts += [(p.x, p.y, p.z) for p in vs]
                for a, b, c in tris:
                    idx += [base + a, base + b, base + c, -1]
            if not pts:
                continue
            sep = coin.SoSeparator()
            m = coin.SoMaterial()
            m.diffuseColor = colors[key]
            co = coin.SoCoordinate3()
            co.point.setValues(0, len(pts), pts)
            fs = coin.SoIndexedFaceSet()
            fs.coordIndex.setValues(0, len(idx), idx)
            sh = coin.SoShapeHints()
            sh.vertexOrdering = coin.SoShapeHints.UNKNOWN_ORDERING
            for n in (m, sh, co, fs):
                sep.addChild(n)
            root.addChild(sep)


    # --- per-vertex colour maps: Curvature Map, Minimum Radius, Accessibility -------------------------
    @staticmethod
    def _size(solids):
        bb = App.BoundBox()
        for o in solids:
            bb.add(o.Shape.BoundBox)
        return max(1.0, bb.DiagonalLength)

    @staticmethod
    def _ramp(t):
        c = QtGui.QColor.fromHsvF(0.62 * (1.0 - max(0.0, min(1.0, t))), 0.72, 0.96)
        return (c.redF(), c.greenF(), c.blueF())

    def _sample(self, solids, size):
        """[(obj, pts, normals, kmax, tri_index)] - exact normals and the larger principal curvature."""
        out = []
        dev = max(0.01, size / 1500.0)
        for o in solids:
            pts, nrm, kk, idx = [], [], [], []
            for f in o.Shape.Faces:
                try:
                    vs, tris = f.tessellate(dev)
                except Exception:
                    continue
                planar = type(f.Surface).__name__ == "Plane"
                base = len(pts)
                for p in vs:
                    k = 0.0
                    try:
                        uv = f.Surface.parameter(p)
                        n = f.normalAt(uv[0], uv[1])
                        if not planar:
                            k = max(abs(c) for c in f.curvatureAt(uv[0], uv[1]))
                    except Exception:
                        n = App.Vector(0, 0, 1)
                    pts.append((p.x, p.y, p.z))
                    nrm.append((n.x, n.y, n.z))
                    kk.append(k)
                for a, b, c in tris:
                    idx += [base + a, base + b, base + c, -1]
            if pts:
                out.append((o, pts, nrm, kk, idx))
        return out

    @staticmethod
    def _occluded(samples, d, size):
        """For every sampled vertex: is something above it when looking along -d (ray towards +d)?"""
        import numpy as np
        d = np.array([d.x, d.y, d.z], float)
        d /= np.linalg.norm(d)
        e1 = np.cross(d, [1.0, 0, 0] if abs(d[0]) < 0.9 else [0, 1.0, 0])
        e1 /= np.linalg.norm(e1)
        e2 = np.cross(d, e1)
        R = np.stack([e1, e2, d])
        tris = []
        for _o, pts, _n, _k, idx in samples:
            P3 = np.asarray(pts, float) @ R.T
            I = np.asarray(idx, int).reshape(-1, 4)[:, :3]
            tris.append(P3[I])
        T = np.concatenate(tris) if tris else np.zeros((0, 3, 3))
        a, b, c = T[:, 0], T[:, 1], T[:, 2]
        v0 = b[:, :2] - a[:, :2]
        v1 = c[:, :2] - a[:, :2]
        den = v0[:, 0] * v1[:, 1] - v1[:, 0] * v0[:, 1]
        ok = np.abs(den) > 1e-12
        a, b, c, v0, v1, den = a[ok], b[ok], c[ok], v0[ok], v1[ok], den[ok]
        lo = np.minimum(np.minimum(a[:, :2], b[:, :2]), c[:, :2])
        hi = np.maximum(np.maximum(a[:, :2], b[:, :2]), c[:, :2])
        eps = size * 2e-4
        result = []
        for _o, pts, _n, _k, _idx in samples:
            Q = np.asarray(pts, float) @ R.T
            occ = np.zeros(len(Q), bool)
            for s0 in range(0, len(Q), 128):
                q = Q[s0:s0 + 128]
                inb = ((q[:, None, 0] >= lo[None, :, 0]) & (q[:, None, 0] <= hi[None, :, 0])
                       & (q[:, None, 1] >= lo[None, :, 1]) & (q[:, None, 1] <= hi[None, :, 1]))
                qi, ti = np.nonzero(inb)
                if not len(qi):
                    continue
                w = q[qi, :2] - a[ti, :2]
                u = (w[:, 0] * v1[ti, 1] - v1[ti, 0] * w[:, 1]) / den[ti]
                v = (v0[ti, 0] * w[:, 1] - w[:, 0] * v0[ti, 1]) / den[ti]
                z = a[ti, 2] + u * (b[ti, 2] - a[ti, 2]) + v * (c[ti, 2] - a[ti, 2])
                hit = (u >= -1e-9) & (v >= -1e-9) & (u + v <= 1 + 1e-9) & (z > q[qi, 2] + eps)
                occ[s0 + qi[hit]] = True
            result.append(occ)
        return result

    def _colored(self, root, solids, coin):
        size = self._size(solids)
        samples = self._sample(solids, size)
        occl = None
        pull = App.Vector(0, 0, 1)
        if self.mode == "access":
            occl = self._occluded(samples, pull, size)
        rmin = P().GetFloat("MinRadiusAnalysis", 2.0)
        grey = (0.72, 0.74, 0.77)
        for i, (o, pts, nrm, kk, idx) in enumerate(samples):
            cols = []
            for j, k in enumerate(kk):
                if self.mode == "curvature":
                    t = 0.0 if k <= 1e-9 else math.log(max(1.0, k * size / 4.0)) / math.log(60.0)
                    cols.append(self._ramp(t))
                elif self.mode == "minradius":
                    r = 1.0 / k if k > 1e-9 else 1e9
                    cols.append((0.90, 0.22, 0.20) if r < rmin - 1e-6 else
                                (0.98, 0.80, 0.20) if r < 1.5 * rmin else grey)
                else:
                    n = nrm[j]
                    facing = n[0] * pull.x + n[1] * pull.y + n[2] * pull.z
                    cols.append((0.30, 0.75, 0.35) if facing > 0.02 and not occl[i][j] else
                                (0.98, 0.82, 0.20) if abs(facing) <= 0.02 and not occl[i][j] else
                                (0.90, 0.25, 0.22))
            sep = coin.SoSeparator()
            co = coin.SoCoordinate3()
            co.point.setValues(0, len(pts), pts)
            nm = coin.SoNormal()
            nm.vector.setValues(0, len(nrm), nrm)
            nb = coin.SoNormalBinding()
            nb.value = coin.SoNormalBinding.PER_VERTEX_INDEXED
            m = coin.SoMaterial()
            m.diffuseColor.setValues(0, len(cols), cols)
            mb = coin.SoMaterialBinding()
            mb.value = coin.SoMaterialBinding.PER_VERTEX_INDEXED
            fs = coin.SoIndexedFaceSet()
            fs.coordIndex.setValues(0, len(idx), idx)
            fs.normalIndex.setValues(0, len(idx), idx)
            fs.materialIndex.setValues(0, len(idx), idx)
            for n in (co, nm, nb, m, mb, fs):
                sep.addChild(n)
            root.addChild(sep)

    # --- Isocurve analysis: U and V parameter lines on every curved face ----------------------------------
    def _isocurves(self, root, solids, coin):
        pts, nums = [], []
        lines, samples = 6, 24
        for o in solids:
            for f in o.Shape.Faces:
                if type(f.Surface).__name__ == "Plane":
                    continue
                try:
                    u0, u1, v0, v1 = f.ParameterRange
                except Exception:
                    continue
                for along_u in (True, False):
                    for i in range(1, lines + 1):
                        t = i / float(lines + 1)
                        run = []
                        for j in range(samples + 1):
                            s_ = j / float(samples)
                            u = u0 + (u1 - u0) * (s_ if along_u else t)
                            v = v0 + (v1 - v0) * (t if along_u else s_)
                            try:
                                inside = f.isPartOfDomain(u, v)
                                q = f.valueAt(u, v) if inside else None
                            except Exception:
                                q = None
                            if q is not None:
                                run.append((q.x, q.y, q.z))
                            elif run:
                                if len(run) > 1:
                                    pts.extend(run)
                                    nums.append(len(run))
                                run = []
                        if len(run) > 1:
                            pts.extend(run)
                            nums.append(len(run))
        if not pts:
            return
        sep = coin.SoSeparator()
        lm = coin.SoLightModel()
        lm.model = coin.SoLightModel.BASE_COLOR
        m = coin.SoMaterial()
        m.diffuseColor = (0.12, 0.53, 0.90)
        ds = coin.SoDrawStyle()
        ds.lineWidth = 1.5
        co = coin.SoCoordinate3()
        co.point.setValues(0, len(pts), pts)
        ls = coin.SoLineSet()
        ls.numVertices.setValues(0, len(nums), nums)
        for n in (lm, m, ds, co, ls):
            sep.addChild(n)
        root.addChild(sep)


_analysis = AnalysisOverlay()


def toggle_min_radius(on):
    if on:
        r, ok = QtWidgets.QInputDialog.getDouble(Gui.getMainWindow(), "Minimum Radius Analysis",
                                                 "Show where the surface radius is smaller than (mm):",
                                                 P().GetFloat("MinRadiusAnalysis", 2.0), 0.01, 10000.0, 2)
        if not ok:
            a = _fl_actions.get("fl:MinRadius")
            if a is not None:
                a.blockSignals(True)
                a.setChecked(False)
                a.blockSignals(False)
            return
        P().SetFloat("MinRadiusAnalysis", r)
    _analysis.set_mode("minradius" if on else None)


def start_rect3():
    """Fusion's 3-Point Rectangle: FreeCAD's rectangle tool in its '3 corners' mode."""
    run_cmd("Sketcher_CreateRectangle")

    def pick(tries=[0]):
        tries[0] += 1
        for cb in Gui.getMainWindow().findChildren(QtWidgets.QComboBox):
            par = cb.parent()
            if not cb.isVisible() or par is None or "SketcherToolDefaultWidget" not in par.objectName():
                continue
            texts = [cb.itemText(i).lower() for i in range(cb.count())]
            i = next((k for k, t in enumerate(texts) if "3 corner" in t), 2 if cb.count() == 4 else -1)
            if i >= 0:
                cb.setCurrentIndex(i)
                return
        if tries[0] < 20:
            QtCore.QTimer.singleShot(50, pick)

    QtCore.QTimer.singleShot(0, pick)


def start_loft():
    try:
        if Gui.Control.activeDialog():
            Gui.Control.closeDialog()
        doc = App.ActiveDocument
        if doc is None:
            return
        panel = LoftPanel(doc)
        Gui.Control.showDialog(panel)
        return panel
    except Exception:
        warn_exc("loft")


def start_extrude():
    try:
        if Gui.Control.activeDialog():
            gd = Gui.ActiveDocument
            vp = gd.getInEdit() if gd else None
            if vp is None or not vp.Object.isDerivedFrom("Sketcher::SketchObject"):
                Gui.getMainWindow().statusBar().showMessage("Finish the current command first", 5000)
                return
        profile, body = find_profile()
        if profile is None or body is None:
            QtWidgets.QMessageBox.information(Gui.getMainWindow(), "Extrude",
                                              "Select a sketch or a planar face to extrude.")
            return
        try:
            Gui.ActiveDocument.ActiveView.setActiveObject("pdbody", body)
        except Exception:
            pass
        seeds = region_selection(profile) if not isinstance(profile, tuple) else []
        Gui.Control.showDialog(ExtrudePanel(profile, body, seeds))
        _region_picker._redraw_active()
    except Exception:
        warn_exc("extrude")


def safe_icon(pm):
    """FreeCAD icon by name without FreeCAD's 'Cannot find icon' notification for unknown names."""
    if not pm:
        return QtGui.QIcon()
    try:
        if os.path.isabs(pm):
            return QtGui.QIcon(pm) if os.path.isfile(pm) else QtGui.QIcon()
        known = False
        try:
            known = bool(Gui.isIconCached(pm))
        except Exception:
            pass
        if not known:
            known = any(QtCore.QFile.exists(":/icons/" + pm + ext) for ext in (".svg", ".png", ".xpm", ""))
        return Gui.getIcon(pm) if known else QtGui.QIcon()
    except Exception:
        return QtGui.QIcon()


def cmd_icon(name):
    try:
        acts = Gui.Command.get(name).getAction()
        if acts:
            return acts[0].icon()
        return safe_icon(Gui.Command.get(name).getInfo().get("pixmap"))
    except Exception:
        return QtGui.QIcon()


FL_FALLBACK = {"fl:CreateSketch": "PartDesign_NewSketch", "fl:Extrude": "PartDesign_Pad",
               "fl:PressPull": "PartDesign_Pad"}

# Our own toolbar actions ("fl:" names in the layout tables)
_fl_actions = {}


def fl_action(key):
    a = _fl_actions.get(key)
    if a is not None:
        return a
    mw = Gui.getMainWindow()
    if key == "fl:CreateSketch":
        a = QAction(nice_icon("fl:CreateSketch", cmd_icon("PartDesign_NewSketch")), "Create Sketch", mw)
        a.setToolTip("<b>Create Sketch</b><br>Click a plane or a planar face to start sketching.")
        a.triggered.connect(lambda: _controller.picker.start())
    elif key == "fl:Extrude":
        a = QAction(nice_icon("fl:Extrude", cmd_icon("PartDesign_Pad")), "Extrude", mw)
        a.setToolTip("<b>Extrude</b><br>Join, Cut, Intersect or New Body. Negative distance cuts into the model.")
        a.triggered.connect(start_extrude)
    elif key == "fl:PressPull":
        a = QAction(nice_icon("fl:PressPull", cmd_icon("PartDesign_Pad")), "Press Pull", mw)
        a.setToolTip("<b>Press Pull</b><br>Extrude the selected face in or out.")
        a.triggered.connect(start_extrude)
    elif key == "fl:Export":
        a = QAction(nice_icon("fl:Export", cmd_icon("Std_Export")), "Export...", mw)
        a.setToolTip("<b>Export</b><br>Save bodies as STL, 3MF, OBJ, STEP, IGES or BREP with mesh settings.")
        a.triggered.connect(open_export_dialog)
    elif key == "fl:Loft":
        a = QAction(nice_icon("fl:Loft", cmd_icon("PartDesign_AdditiveLoft")), "Loft", mw)
        a.setToolTip("<b>Loft</b><br>Click two or more faces or sketch profiles in order; a solid connects them.")
        a.triggered.connect(start_loft)
    elif key == "fl:Home":
        a = QAction(nice_icon("fl:Home", make_icon("gear")), "Home", mw)
        a.setToolTip("<b>Home</b><br>Recent designs, projects and examples.")
        a.triggered.connect(lambda: show_home(True))
    elif key == "fl:Rib":
        a = QAction(nice_icon("fl:Rib", cmd_icon("PartDesign_Pad")), "Rib", mw)
        a.setToolTip("<b>Rib</b><br>Select a sketch with an open curve between two walls: a thin support fills the gap.")
        a.triggered.connect(lambda: start_thin("Rib"))
    elif key == "fl:Web":
        a = QAction(nice_icon("fl:Web", cmd_icon("PartDesign_Pad")), "Web", mw)
        a.setToolTip("<b>Web</b><br>Select a sketch: thin walls are built along its curves.")
        a.triggered.connect(lambda: start_thin("Web"))
    elif key == "fl:Thread":
        a = QAction(nice_icon("fl:Thread", cmd_icon("PartDesign_Hole")), "Thread", mw)
        a.setToolTip("<b>Thread</b><br>Select a cylindrical face (shaft or hole): a modelled ISO metric thread.")
        a.triggered.connect(start_thread)
    elif key == "fl:Zebra":
        a = QAction(nice_icon("fl:Zebra", cmd_icon("Part_CheckGeometry")), "Zebra Analysis", mw)
        a.setCheckable(True)
        a.setToolTip("<b>Zebra Analysis</b><br>Reflection stripes on the bodies show how smoothly surfaces meet.")
        a.toggled.connect(lambda on: _analysis.set_mode("zebra" if on else None))
    elif key == "fl:DraftAnalysis":
        a = QAction(nice_icon("fl:DraftAnalysis", cmd_icon("PartDesign_Draft")), "Draft Analysis", mw)
        a.setCheckable(True)
        a.setToolTip("<b>Draft Analysis</b><br>Faces coloured by their draft against the Z direction: "
                     "green positive, red negative, yellow less than 1 degree.")
        a.toggled.connect(lambda on: _analysis.set_mode("draft" if on else None))
    elif key == "fl:MoveCopy":
        a = QAction(nice_icon("fl:MoveCopy", cmd_icon("Std_TransformManip")), "Move/Copy", mw)
        a.setToolTip("<b>Move/Copy</b><br>Move bodies, sketches or sketch curves. "
                     "Tick Create Copy to duplicate a sketch.")
        a.triggered.connect(lambda: start_move())
    elif key == "fl:Curvature":
        a = QAction(nice_icon("fl:Curvature", cmd_icon("Part_CheckGeometry")), "Curvature Map Analysis", mw)
        a.setCheckable(True)
        a.setToolTip("<b>Curvature Map Analysis</b><br>Surfaces coloured by how strongly they curve: "
                     "blue flat, through green and yellow to red for tight radii.")
        a.toggled.connect(lambda on: _analysis.set_mode("curvature" if on else None))
    elif key == "fl:Isocurve":
        a = QAction(nice_icon("fl:Isocurve", cmd_icon("Part_CheckGeometry")), "Isocurve Analysis", mw)
        a.setCheckable(True)
        a.setToolTip("<b>Isocurve Analysis</b><br>U and V parameter lines on every curved face.")
        a.toggled.connect(lambda on: _analysis.set_mode("iso" if on else None))
    elif key == "fl:MinRadius":
        a = QAction(nice_icon("fl:MinRadius", cmd_icon("PartDesign_Fillet")), "Minimum Radius Analysis", mw)
        a.setCheckable(True)
        a.setToolTip("<b>Minimum Radius Analysis</b><br>Red where a surface curves tighter than the radius you "
                     "enter (for example the smallest cutter), yellow close to it.")
        a.toggled.connect(toggle_min_radius)
    elif key == "fl:Accessibility":
        a = QAction(nice_icon("fl:Accessibility", cmd_icon("Part_CheckGeometry")), "Accessibility Analysis", mw)
        a.setCheckable(True)
        a.setToolTip("<b>Accessibility Analysis</b><br>Seen from the top (+Z): green faces can be reached, "
                     "red ones face away or are hidden under other geometry.")
        a.toggled.connect(lambda on: _analysis.set_mode("access" if on else None))
    elif key == "fl:Rect3Point":
        a = QAction(nice_icon("fl:Rect3Point", cmd_icon("Sketcher_CreateRectangle")), "3-Point Rectangle", mw)
        a.setToolTip("<b>3-Point Rectangle</b><br>Two corners set one side and its angle, the third the width.")
        a.triggered.connect(start_rect3)
    elif key == "fl:Interference":
        a = QAction(nice_icon("fl:Interference", cmd_icon("Part_CheckGeometry")), "Interference", mw)
        a.setToolTip("<b>Interference</b><br>Find where bodies overlap. Select bodies first, or check all visible ones.")
        a.triggered.connect(open_interference)
    elif key == "fl:Toolbox":
        a = QAction(nice_icon("fl:Toolbox", make_icon("gear")), "Toolbox", mw)
        a.setToolTip("<b>Toolbox</b><br>Search and run any command (S).")
        a.triggered.connect(open_toolbox)
    else:
        return None
    _fl_actions[key] = a
    return a


# ----------------------------------------------------------------------------------------
# Home: Fusion-like start screen (recent designs, projects, examples) instead of the
# FreeCAD start page. Covers the whole window while no design is open; the grid button
# in the top left corner (or File > Home) brings it back at any time.
# ----------------------------------------------------------------------------------------

def _theme_is_dark():
    mg = App.ParamGet("User parameter:BaseApp/Preferences/MainWindow")
    name = (mg.GetString("Theme", "") + " " + mg.GetString("StyleSheet", "")).lower()
    if "dark" in name:
        return True
    if "light" in name:
        return False
    try:
        return Gui.getMainWindow().statusBar().palette().color(QtGui.QPalette.ColorRole.Window).lightness() < 110
    except Exception:
        return False


def _recent_files():
    g = App.ParamGet("User parameter:BaseApp/Preferences/RecentFiles")
    out = []
    for i in range(g.GetInt("RecentFiles", 10) + 5):
        f = g.GetString("MRU%d" % i, "")
        if f and f not in out:
            out.append(f)
    return out


def _fcstd_thumb(path, size):
    """Thumbnail stored inside an .FCStd file (FreeCAD saves one by default)."""
    import zipfile
    try:
        with zipfile.ZipFile(path) as z:
            for n in ("thumbnails/Thumbnail.png", "thumbnails/thumbnail.png"):
                if n in z.namelist():
                    pm = QtGui.QPixmap()
                    if pm.loadFromData(z.read(n)) and not pm.isNull():
                        return pm.scaled(size, Qt.AspectRatioMode.KeepAspectRatio,
                                         Qt.TransformationMode.SmoothTransformation)
    except Exception:
        pass
    return None


class HomePage(QtWidgets.QWidget):
    THUMB = QtCore.QSize(208, 140)

    def __init__(self, mw):
        super(HomePage, self).__init__(mw)
        self.setObjectName("FusionLookHome")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.mw = mw
        self.section = "recent"
        self.project = None
        self._thumbs = {}
        dark = _theme_is_dark()
        bg, side, card, text, sub, line = (("#1e2023", "#25282c", "#2d3035", "#e8eaed", "#9aa0a6", "#3a3e44")
                                           if dark else
                                           ("#f3f4f6", "#ffffff", "#ffffff", "#1f2328", "#5f6670", "#dcdfe3"))
        self.setStyleSheet("""
#FusionLookHome { background: %(bg)s; }
#FusionLookHome QLabel { color: %(text)s; background: transparent; }
#FusionLookHome QLabel[flRole="sub"] { color: %(sub)s; }
#FusionLookHome QLabel[flRole="h1"] { font-size: 18pt; font-weight: 600; }
#FusionLookHome QLabel[flRole="h2"] { font-size: 12pt; font-weight: 600; }
#FusionLookHome QFrame#flHomeSide { background: %(side)s; border-right: 1px solid %(line)s; }
#FusionLookHome QPushButton[flRole="nav"] { text-align: left; padding: 9px 14px; border: none; border-radius: 6px;
    color: %(text)s; background: transparent; font-size: 10pt; }
#FusionLookHome QPushButton[flRole="nav"]:hover { background: rgba(6,150,215,40); }
#FusionLookHome QPushButton[flRole="nav"]:checked { background: rgba(6,150,215,70); font-weight: 600; }
#FusionLookHome QPushButton[flRole="primary"] { background: #0696D7; color: white; border: none; border-radius: 6px;
    padding: 9px 16px; font-weight: 600; font-size: 10pt; }
#FusionLookHome QPushButton[flRole="primary"]:hover { background: #1aa6e6; }
#FusionLookHome QPushButton[flRole="secondary"] { background: transparent; color: %(text)s; border: 1px solid %(line)s;
    border-radius: 6px; padding: 8px 14px; font-size: 10pt; }
#FusionLookHome QPushButton[flRole="secondary"]:hover { border-color: #0696D7; }
#FusionLookHome QLineEdit { background: %(card)s; color: %(text)s; border: 1px solid %(line)s; border-radius: 6px;
    padding: 7px 10px; }
#FusionLookHome QListWidget { background: transparent; border: none; color: %(text)s; outline: none; }
#FusionLookHome QListWidget::item { background: %(card)s; border: 1px solid %(line)s; border-radius: 8px;
    padding: 8px; margin: 6px; color: %(text)s; }
#FusionLookHome QListWidget::item:hover { border-color: #0696D7; }
#FusionLookHome QListWidget::item:selected { border: 2px solid #0696D7; background: %(card)s; color: %(text)s; }
""" % dict(bg=bg, side=side, card=card, text=text, sub=sub, line=line))
        self._card = QtGui.QColor(card)
        self._sub = QtGui.QColor(sub)

        root = QtWidgets.QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        side_f = QtWidgets.QFrame()
        side_f.setObjectName("flHomeSide")
        side_f.setFixedWidth(230)
        sl = QtWidgets.QVBoxLayout(side_f)
        sl.setContentsMargins(16, 20, 16, 16)
        sl.setSpacing(6)
        brand = QtWidgets.QLabel("FreeCAD  <span style='color:#0696D7'>FusionLook</span>")
        brand.setProperty("flRole", "h2")
        brand.setTextFormat(Qt.TextFormat.RichText)
        sl.addWidget(brand)
        sl.addSpacing(16)
        new_b = QtWidgets.QPushButton("+  New Design")
        new_b.setProperty("flRole", "primary")
        new_b.clicked.connect(self._new)
        sl.addWidget(new_b)
        open_b = QtWidgets.QPushButton("Open...")
        open_b.setProperty("flRole", "secondary")
        open_b.clicked.connect(self._open)
        sl.addWidget(open_b)
        sl.addSpacing(18)
        self.nav = {}
        grp = QtWidgets.QButtonGroup(self)
        for key, title in (("recent", "Recent"), ("projects", "Projects"), ("examples", "Examples")):
            b = QtWidgets.QPushButton(title)
            b.setProperty("flRole", "nav")
            b.setCheckable(True)
            b.clicked.connect(lambda checked=False, k=key: self.show_section(k))
            grp.addButton(b)
            sl.addWidget(b)
            self.nav[key] = b
        sl.addStretch(1)
        self.back_b = QtWidgets.QPushButton("Back to design  →")
        self.back_b.setProperty("flRole", "secondary")
        self.back_b.clicked.connect(lambda: show_home(False))
        sl.addWidget(self.back_b)
        root.addWidget(side_f)

        main = QtWidgets.QWidget()
        ml = QtWidgets.QVBoxLayout(main)
        ml.setContentsMargins(28, 22, 28, 16)
        ml.setSpacing(10)
        top = QtWidgets.QHBoxLayout()
        self.title = QtWidgets.QLabel("Recent")
        self.title.setProperty("flRole", "h1")
        self.title.setMinimumWidth(320)
        self.title.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Preferred)
        top.addWidget(self.title, 1)
        top.addStretch(1)
        self.search = QtWidgets.QLineEdit()
        self.search.setPlaceholderText("Search designs")
        self.search.setFixedWidth(260)
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(lambda *_: self.refresh())
        top.addWidget(self.search)
        self.folder_b = QtWidgets.QPushButton("Projects folder...")
        self.folder_b.setProperty("flRole", "secondary")
        self.folder_b.clicked.connect(self._pick_root)
        top.addWidget(self.folder_b)
        self.newproj_b = QtWidgets.QPushButton("New Project")
        self.newproj_b.setProperty("flRole", "secondary")
        self.newproj_b.clicked.connect(self._new_project)
        top.addWidget(self.newproj_b)
        ml.addLayout(top)
        self.crumb = QtWidgets.QLabel("")
        self.crumb.setProperty("flRole", "sub")
        self.crumb.setTextFormat(Qt.TextFormat.RichText)
        self.crumb.linkActivated.connect(lambda *_: self.open_project(None))
        ml.addWidget(self.crumb)
        self.grid = QtWidgets.QListWidget()
        self.grid.setViewMode(QtWidgets.QListView.ViewMode.IconMode)
        self.grid.setIconSize(self.THUMB)
        self.grid.setGridSize(QtCore.QSize(self.THUMB.width() + 40, self.THUMB.height() + 74))
        self.grid.setResizeMode(QtWidgets.QListView.ResizeMode.Adjust)
        self.grid.setMovement(QtWidgets.QListView.Movement.Static)
        self.grid.setWordWrap(True)
        self.grid.setUniformItemSizes(True)
        self.grid.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.SingleSelection)
        self.grid.itemActivated.connect(self._activated)
        self.grid.itemClicked.connect(self._clicked)
        ml.addWidget(self.grid, 1)
        self.empty = QtWidgets.QLabel("")
        self.empty.setProperty("flRole", "sub")
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty.setWordWrap(True)
        ml.addWidget(self.empty)
        root.addWidget(main, 1)
        self.show_section("recent")

    # -- data ------------------------------------------------------------------------------
    @staticmethod
    def projects_root():
        r = P().GetString("HomeProjectsDir", "")
        if r and os.path.isdir(r):
            return r
        try:
            docs = QtCore.QStandardPaths.writableLocation(QtCore.QStandardPaths.StandardLocation.DocumentsLocation)
        except Exception:
            docs = os.path.expanduser("~")
        cand = os.path.join(docs, "FreeCAD Projects")
        return cand

    def _projects(self):
        out = []
        root = self.projects_root()
        if os.path.isdir(root):
            for n in sorted(os.listdir(root), key=lambda x: x.lower()):
                d = os.path.join(root, n)
                if os.path.isdir(d) and not n.startswith("."):
                    out.append(d)
        for f in _recent_files():
            d = os.path.dirname(f)
            if d and os.path.isdir(d) and d not in out and os.path.normcase(d) != os.path.normcase(root):
                out.append(d)
        return out

    @staticmethod
    def _designs_in(folder):
        try:
            fs = [os.path.join(folder, n) for n in os.listdir(folder) if n.lower().endswith(".fcstd")]
        except Exception:
            return []
        return sorted(fs, key=lambda f: -os.path.getmtime(f))

    def _thumb(self, path):
        try:
            key = (path, os.path.getmtime(path))
        except Exception:
            key = (path, 0)
        if key not in self._thumbs:
            pm = _fcstd_thumb(path, self.THUMB)
            self._thumbs[key] = self._framed(pm)
        return self._thumbs[key]

    def _framed(self, pm, kind="design"):
        """Thumbnail centred on a fixed-size card image (all cards the same size)."""
        canvas = QtGui.QPixmap(self.THUMB)
        canvas.fill(Qt.GlobalColor.transparent)
        p = QtGui.QPainter(canvas)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QtGui.QPainter.RenderHint.SmoothPixmapTransform)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QtGui.QColor(self._card).darker(106))
        p.drawRoundedRect(QtCore.QRectF(0, 0, self.THUMB.width(), self.THUMB.height()), 6, 6)
        if pm is not None and not pm.isNull():
            p.drawPixmap(int((self.THUMB.width() - pm.width()) / 2), int((self.THUMB.height() - pm.height()) / 2), pm)
        else:
            ic = (_icons.icon("part") if kind == "design" and _icons is not None else None)
            if kind == "folder":
                c = QtGui.QColor(6, 150, 215)
                w, h = 92, 66
                x, y = (self.THUMB.width() - w) / 2.0, (self.THUMB.height() - h) / 2.0
                p.setBrush(c.lighter(130))
                p.drawRoundedRect(QtCore.QRectF(x, y, w * 0.45, 16), 4, 4)
                p.setBrush(c)
                p.drawRoundedRect(QtCore.QRectF(x, y + 9, w, h - 9), 6, 6)
            elif ic is not None:
                ic.paint(p, QtCore.QRect(int(self.THUMB.width() / 2 - 36), int(self.THUMB.height() / 2 - 36), 72, 72))
        p.end()
        return QtGui.QIcon(canvas)

    # -- views -----------------------------------------------------------------------------
    def show_section(self, key):
        self.section = key
        self.project = None
        for k, b in self.nav.items():
            b.setChecked(k == key)
        self.refresh()

    def open_project(self, folder):
        self.project = folder
        self.refresh()

    def refresh(self):
        import time
        q = self.search.text().strip().lower()
        self.grid.clear()
        projects = self.section == "projects"
        self.folder_b.setVisible(projects)
        self.newproj_b.setVisible(projects)
        self.back_b.setVisible(bool(App.listDocuments()))
        self.crumb.setText("")
        items = []
        if self.section == "recent":
            self.title.setText("Recent")
            items = [("design", f) for f in _recent_files()
                     if os.path.isfile(f) and f.lower().endswith(".fcstd")]
            empty = "No recent designs yet. Start with New Design."
        elif self.section == "examples":
            self.title.setText("Examples")
            ex = os.path.join(App.getResourceDir(), "examples")
            items = [("design", f) for f in self._designs_in(ex)]
            empty = "No examples found in %s" % ex
        elif self.project is None:
            self.title.setText("Projects")
            self.crumb.setText("Projects live in %s" % self.projects_root())
            items = [("folder", d) for d in self._projects()]
            empty = ("No projects yet. 'New Project' creates a folder in\n%s,\nor pick another folder with "
                     "'Projects folder...'." % self.projects_root())
        else:
            self.title.setText(os.path.basename(self.project) or self.project)
            self.crumb.setText("<a href='#' style='color:#0696D7; text-decoration:none'>Projects</a>  /  %s"
                               % os.path.basename(self.project))
            items = [("design", f) for f in self._designs_in(self.project)]
            empty = "This project has no designs yet."
        for kind, path in items:
            name = os.path.splitext(os.path.basename(path))[0] if kind == "design" else os.path.basename(path)
            if q and q not in name.lower() and q not in path.lower():
                continue
            if kind == "design":
                try:
                    when = time.strftime("%d.%m.%Y %H:%M", time.localtime(os.path.getmtime(path)))
                except Exception:
                    when = ""
                it = QtWidgets.QListWidgetItem(self._thumb(path), "%s\n%s" % (name, when))
            else:
                n = len(self._designs_in(path))
                it = QtWidgets.QListWidgetItem(self._framed(None, "folder"),
                                               "%s\n%d design%s" % (name, n, "" if n == 1 else "s"))
            it.setData(Qt.ItemDataRole.UserRole, (kind, path))
            it.setToolTip(path)
            it.setTextAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)
            self.grid.addItem(it)
        self.empty.setText(empty if self.grid.count() == 0 else "")
        self.empty.setVisible(self.grid.count() == 0)

    # -- actions ---------------------------------------------------------------------------
    def _clicked(self, it):
        kind, path = it.data(Qt.ItemDataRole.UserRole)
        if kind == "folder":
            self.open_project(path)

    def _activated(self, it):
        kind, path = it.data(Qt.ItemDataRole.UserRole)
        if kind == "folder":
            self.open_project(path)
            return
        show_home(False)
        try:
            for d in App.listDocuments().values():
                if os.path.normcase(d.FileName or "") == os.path.normcase(path):
                    Gui.getDocument(d.Name).ActiveView.setFocus() if Gui.getDocument(d.Name).ActiveView else None
                    App.setActiveDocument(d.Name)
                    return
            App.openDocument(path)
        except Exception as e:
            QtWidgets.QMessageBox.warning(self.mw, "Open", "Could not open %s:\n%s" % (path, e))

    def _new(self):
        show_home(False)
        run_cmd("Std_New")
        target = self.project if self.section == "projects" else None
        if target:
            P().SetString("HomeLastProject", target)

    def _open(self):
        run_cmd("Std_Open")          # Home hides itself once a design is open (Cancel keeps it)

    def _pick_root(self):
        d = QtWidgets.QFileDialog.getExistingDirectory(self, "Projects folder", self.projects_root())
        if d:
            P().SetString("HomeProjectsDir", d)
            self.open_project(None)

    def _new_project(self):
        name, ok = QtWidgets.QInputDialog.getText(self, "New Project", "Project name:")
        name = "".join(c for c in (name or "") if c not in '<>:"/\\|?*').strip()
        if not ok or not name:
            return
        root = self.projects_root()
        try:
            os.makedirs(os.path.join(root, name), exist_ok=True)
        except Exception as e:
            QtWidgets.QMessageBox.warning(self, "New Project", str(e))
            return
        P().SetString("HomeProjectsDir", root)
        self.open_project(os.path.join(root, name))

    # -- placement -------------------------------------------------------------------------
    def place(self):
        r = self.mw.rect()
        top = 0
        try:
            if self.mw.menuBar().isVisible():
                top = self.mw.menuBar().geometry().bottom() + 1
        except Exception:
            pass
        self.setGeometry(0, top, r.width(), r.height() - top)
        self.raise_()

    def keyPressEvent(self, ev):
        if ev.key() == Qt.Key.Key_Escape and App.listDocuments():
            show_home(False)
            return
        super(HomePage, self).keyPressEvent(ev)


_home = None


def show_home(on):
    global _home
    mw = Gui.getMainWindow()
    if on:
        if _home is None:
            _home = HomePage(mw)
        _home.refresh()
        _home.place()
        _home.show()
        _home.raise_()
        _home.setFocus()
        # on Windows the first paint can be skipped while the main window is still coming up
        for ms in (50, 300, 1200):
            QtCore.QTimer.singleShot(ms, lambda: (_home.place(), _home.repaint()) if _home is not None and _home.isVisible() else None)
    elif _home is not None:
        _home.hide()


def close_start_page(mw):
    """FreeCAD's own start page is replaced by Home."""
    for area in mw.findChildren(QtWidgets.QMdiArea):
        for sub in area.subWindowList():
            w = sub.widget()
            try:
                cls = w.metaObject().className() if w is not None else ""
            except Exception:
                cls = ""
            if "StartView" in cls:
                sub.close()
                return True
    return False


# ----------------------------------------------------------------------------------------
# Export dialog (Fusion: File > Export / right click a body > Save As Mesh)
# ----------------------------------------------------------------------------------------

EXPORT_TYPES = [("STL Files (*.stl)", "stl", True), ("3MF Files (*.3mf)", "3mf", True),
                ("OBJ Files (*.obj)", "obj", True), ("STEP Files (*.step)", "step", False),
                ("IGES Files (*.iges)", "iges", False), ("BREP Files (*.brep)", "brep", False)]
EXPORT_UNITS = [("Millimeter", 1.0), ("Centimeter", 10.0), ("Meter", 1000.0), ("Inch", 25.4), ("Foot", 304.8)]
# surface deviation as a share of the body's diagonal, normal deviation in degrees
EXPORT_REFINE = [("Low", 0.0012, 30.0), ("Medium", 0.0004, 15.0), ("High", 0.0001, 8.0), ("Custom", None, None)]


def _exportable_objects(doc):
    """Bodies first, then other visible solids that are not inside a body."""
    out = []
    if doc is None:
        return out
    for o in doc.Objects:
        try:
            if o.isDerivedFrom("PartDesign::Body"):
                if o.Shape and not o.Shape.isNull() and o.Shape.Volume > 1e-12:
                    out.append(o)
        except Exception:
            pass
    for o in doc.Objects:
        try:
            if not o.isDerivedFrom("Part::Feature") or o.isDerivedFrom("PartDesign::Feature") \
                    or o.isDerivedFrom("Part::Part2DObject") or o.isDerivedFrom("PartDesign::Body"):
                continue
            if body_of(o) is not None or not o.ViewObject or not o.ViewObject.Visibility:
                continue
            if o.Shape.isNull() or not o.Shape.Solids:
                continue
            if any(p.isDerivedFrom("Part::Feature") for p in o.InList):     # consumed by a boolean etc.
                continue
            out.append(o)
        except Exception:
            pass
    return out


class ExportDialog(QtWidgets.QDialog):
    def __init__(self, doc, preselect=None):
        super(ExportDialog, self).__init__(Gui.getMainWindow())
        self.setWindowTitle("Export")
        self.setMinimumWidth(430)
        self.doc = doc
        self.objs = _exportable_objects(doc)
        prm = P()
        lay = QtWidgets.QVBoxLayout(self)
        form = QtWidgets.QFormLayout()
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        lay.addLayout(form)

        self.what = QtWidgets.QComboBox()
        for o in self.objs:
            self.what.addItem(o.Label, o.Name)
        if len(self.objs) > 1:
            self.what.addItem("All bodies (one file)", "*")
        if preselect is not None:
            i = self.what.findData(preselect.Name)
            if i >= 0:
                self.what.setCurrentIndex(i)
        form.addRow("Body", self.what)

        self.name = QtWidgets.QLineEdit()
        form.addRow("Name", self.name)

        self.type = QtWidgets.QComboBox()
        for title, ext, mesh in EXPORT_TYPES:
            self.type.addItem(title, ext)
        self.type.setCurrentIndex(max(0, self.type.findData(prm.GetString("ExportType", "stl"))))
        form.addRow("Type", self.type)

        row = QtWidgets.QHBoxLayout()
        self.folder = QtWidgets.QLineEdit(prm.GetString("ExportDir", "") or self._default_dir())
        browse = QtWidgets.QPushButton("...")
        browse.setFixedWidth(32)
        browse.clicked.connect(self._browse)
        row.addWidget(self.folder)
        row.addWidget(browse)
        form.addRow("Location", row)

        # mesh options
        self.mesh_box = QtWidgets.QGroupBox("Mesh")
        mf = QtWidgets.QFormLayout(self.mesh_box)
        mf.setLabelAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.fmt = QtWidgets.QComboBox()
        self.fmt.addItems(["Binary", "ASCII"])
        self.fmt.setCurrentIndex(1 if prm.GetBool("ExportAscii", False) else 0)
        self.fmt_label = QtWidgets.QLabel("Format")
        mf.addRow(self.fmt_label, self.fmt)
        self.units = QtWidgets.QComboBox()
        for title, f in EXPORT_UNITS:
            self.units.addItem(title, f)
        self.units.setCurrentIndex(max(0, self.units.findText(prm.GetString("ExportUnits", "Millimeter"))))
        mf.addRow("Unit type", self.units)
        self.refine = QtWidgets.QComboBox()
        for title, _, _ in EXPORT_REFINE:
            self.refine.addItem(title)
        self.refine.setCurrentIndex(max(0, self.refine.findText(prm.GetString("ExportRefine", "Medium"))))
        mf.addRow("Refinement", self.refine)
        self.dev = QtWidgets.QDoubleSpinBox()
        self.dev.setDecimals(4)
        self.dev.setRange(0.0001, 100.0)
        self.dev.setSingleStep(0.01)
        self.dev.setSuffix(" mm")
        self.dev.setValue(prm.GetFloat("ExportDeviation", 0.02))
        self.ang = QtWidgets.QDoubleSpinBox()
        self.ang.setDecimals(1)
        self.ang.setRange(1.0, 60.0)
        self.ang.setSuffix(" deg")
        self.ang.setValue(prm.GetFloat("ExportNormalDeviation", 15.0))
        self.dev_label = QtWidgets.QLabel("Surface deviation")
        self.ang_label = QtWidgets.QLabel("Normal deviation")
        mf.addRow(self.dev_label, self.dev)
        mf.addRow(self.ang_label, self.ang)
        self.tri = QtWidgets.QLabel("")
        self.tri.setStyleSheet("color: %s;" % dim_color(self.tri, 0.7))
        mf.addRow("Triangles", self.tri)
        lay.addWidget(self.mesh_box)

        self.msg = QtWidgets.QLabel("")
        self.msg.setWordWrap(True)
        self.msg.setStyleSheet("color: #c0392b;")
        lay.addWidget(self.msg)
        bb = QtWidgets.QDialogButtonBox()
        self.ok = bb.addButton("Export", QtWidgets.QDialogButtonBox.ButtonRole.AcceptRole)
        bb.addButton(QtWidgets.QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(self._export)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

        self._count_timer = QtCore.QTimer(self)
        self._count_timer.setSingleShot(True)
        self._count_timer.setInterval(350)
        self._count_timer.timeout.connect(self._count)
        for w in (self.refine, self.type, self.what):
            w.currentIndexChanged.connect(self._sync)
        for w in (self.dev, self.ang):
            w.valueChanged.connect(lambda *_: self._count_timer.start())
        self.what.currentIndexChanged.connect(self._default_name)
        self._default_name()
        self._sync()
        if not self.objs:
            self.msg.setText("There is no solid body to export in this design.")
            self.ok.setEnabled(False)

    # -- helpers ------------------------------------------------------------------------
    @staticmethod
    def _default_dir():
        try:
            docs = QtCore.QStandardPaths.writableLocation(QtCore.QStandardPaths.StandardLocation.DocumentsLocation)
            return docs or os.path.expanduser("~")
        except Exception:
            return os.path.expanduser("~")

    def _browse(self):
        d = QtWidgets.QFileDialog.getExistingDirectory(self, "Export location", self.folder.text())
        if d:
            self.folder.setText(d)

    def _default_name(self, *_):
        key = self.what.currentData()
        if key == "*" or key is None:
            base = self.doc.Label if self.doc is not None else "Design"
        else:
            o = self.doc.getObject(key)
            base = o.Label if o is not None else key
            if self.doc is not None and len(self.objs) > 1:
                base = "%s - %s" % (self.doc.Label, base) if self.doc.Label not in base else base
        self.name.setText("".join(c for c in base if c not in '<>:"/\\|?*').strip() or "Export")

    def _is_mesh(self):
        return EXPORT_TYPES[self.type.currentIndex()][2]

    def _sync(self, *_):
        mesh = self._is_mesh()
        self.mesh_box.setVisible(mesh)
        stl = self.type.currentData() == "stl"
        self.fmt.setVisible(stl)
        self.fmt_label.setVisible(stl)
        custom = self.refine.currentText() == "Custom"
        if not custom:
            d, a = self._preset_values()
            if d is not None:
                self.dev.blockSignals(True)
                self.ang.blockSignals(True)
                self.dev.setValue(d)
                self.ang.setValue(a)
                self.dev.blockSignals(False)
                self.ang.blockSignals(False)
        for w in (self.dev, self.ang):
            w.setEnabled(custom)
        self.adjustSize()
        if mesh:
            self._count_timer.start()

    def _shapes(self):
        import Part
        key = self.what.currentData()
        objs = self.objs if key == "*" else [self.doc.getObject(key)]
        return [o for o in objs if o is not None], [Part.getShape(o) for o in objs if o is not None]

    def _preset_values(self):
        name = self.refine.currentText()
        for title, rel, ang in EXPORT_REFINE:
            if title == name and rel is not None:
                try:
                    _, shapes = self._shapes()
                    diag = max(s.BoundBox.DiagonalLength for s in shapes) if shapes else 100.0
                except Exception:
                    diag = 100.0
                return max(0.001, min(1.0, rel * diag)), ang
        return None, None

    def _mesh(self, shapes):
        import Mesh
        import MeshPart
        out = Mesh.Mesh()
        for sh in shapes:
            out.addMesh(MeshPart.meshFromShape(Shape=sh, LinearDeflection=self.dev.value(),
                                               AngularDeflection=math.radians(self.ang.value()), Relative=False))
        f = self.units.currentData() or 1.0
        if abs(f - 1.0) > 1e-12:
            m = App.Matrix()
            m.scale(1.0 / f, 1.0 / f, 1.0 / f)
            out.transform(m)
        return out

    def _count(self):
        if not self._is_mesh() or not self.objs:
            return
        try:
            QtWidgets.QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
            _, shapes = self._shapes()
            self.tri.setText("{:,}".format(self._mesh(shapes).CountFacets).replace(",", " "))
        except Exception as e:
            self.tri.setText("-")
            self.msg.setText(str(e))
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()

    # -- export -----------------------------------------------------------------------------
    def _export(self):
        ext = self.type.currentData()
        folder = self.folder.text().strip() or self._default_dir()
        name = self.name.text().strip() or "Export"
        if not os.path.isdir(folder):
            self.msg.setText("The folder does not exist: %s" % folder)
            return
        path = os.path.join(folder, name + "." + ext)
        if os.path.exists(path):
            r = QtWidgets.QMessageBox.question(self, "Export", "%s already exists. Replace it?" % os.path.basename(path))
            if r != QtWidgets.QMessageBox.StandardButton.Yes:
                return
        objs, shapes = self._shapes()
        QtWidgets.QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            if self._is_mesh():
                mesh = self._mesh(shapes)
                if ext == "stl":
                    mesh.write(path, "AST" if self.fmt.currentIndex() == 1 else "STL")
                else:
                    mesh.write(path)
            elif ext == "step":
                import Import
                Import.export(objs, path)
            else:
                import Part
                sh = shapes[0] if len(shapes) == 1 else Part.makeCompound(shapes)
                (sh.exportIges if ext == "iges" else sh.exportBrep)(path)
        except Exception as e:
            QtWidgets.QApplication.restoreOverrideCursor()
            self.msg.setText("Export failed: %s" % e)
            return
        QtWidgets.QApplication.restoreOverrideCursor()
        prm = P()
        prm.SetString("ExportDir", folder)
        prm.SetString("ExportType", ext)
        prm.SetString("ExportUnits", self.units.currentText())
        prm.SetString("ExportRefine", self.refine.currentText())
        prm.SetBool("ExportAscii", self.fmt.currentIndex() == 1)
        prm.SetFloat("ExportDeviation", self.dev.value())
        prm.SetFloat("ExportNormalDeviation", self.ang.value())
        log_event("exported %s" % path)
        try:
            Gui.getMainWindow().statusBar().showMessage("Exported %s" % path, 8000)
        except Exception:
            pass
        self.exported = path
        self.accept()


# ----------------------------------------------------------------------------------------
# Inspect > Interference: overlapping volume between bodies, shown in red while the dialog
# is open; "Create Bodies" keeps the overlaps as solids (one undo step).
# ----------------------------------------------------------------------------------------

def _interference_candidates(doc):
    sel = [o for o in Gui.Selection.getSelection(doc.Name) if hasattr(o, "Shape")]
    if len(sel) >= 2:
        return sel
    out = []
    for o in doc.Objects:
        try:
            if not hasattr(o, "Shape") or o.isDerivedFrom("Part::Datum") or o.isDerivedFrom("App::Origin"):
                continue
            if o.Name.startswith("Interference"):
                continue
            if not o.isDerivedFrom("PartDesign::Body") and o.isDerivedFrom("PartDesign::Feature"):
                continue                                    # features: the Body stands for them
            vo = getattr(o, "ViewObject", None)
            if vo is None or not vo.Visibility or not o.Shape.Solids:
                continue
            out.append(o)
        except Exception:
            continue
    return out


def find_interference(objs):
    """[(a, b, common shape, volume)] for every overlapping pair."""
    import Part
    shapes = []
    for o in objs:
        try:
            shapes.append((o, Part.getShape(o)))
        except Exception:
            pass
    res = []
    for i in range(len(shapes)):
        for j in range(i + 1, len(shapes)):
            (a, sa), (b, sb) = shapes[i], shapes[j]
            try:
                if not sa.BoundBox.intersect(sb.BoundBox):
                    continue
                c = sa.common(sb)
                v = c.Volume
                if v > 1e-6:
                    res.append((a, b, c, v))
            except Exception:
                continue
    return res


class InterferenceDialog(QtWidgets.QDialog):
    def __init__(self, doc, parent=None):
        QtWidgets.QDialog.__init__(self, parent)
        self.setWindowTitle("Interference")
        self.setObjectName("FusionLookInterference")
        self.doc = doc
        self.temp = []
        lay = QtWidgets.QVBoxLayout(self)
        objs = _interference_candidates(doc)
        self.hits = find_interference(objs)
        info = QtWidgets.QLabel("%d bodies checked, %d interference%s found." % (
            len(objs), len(self.hits), "" if len(self.hits) == 1 else "s"))
        lay.addWidget(info)
        self.table = QtWidgets.QTableWidget(len(self.hits), 3)
        self.table.setHorizontalHeaderLabels(["Body", "Body", "Volume"])
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.NoEditTriggers)
        for r, (a, b, c, v) in enumerate(self.hits):
            for col, txt in enumerate((a.Label, b.Label, App.Units.Quantity(v, App.Units.Volume).UserString)):
                self.table.setItem(r, col, QtWidgets.QTableWidgetItem(txt))
        self.table.resizeColumnsToContents()
        lay.addWidget(self.table)
        self.keep = QtWidgets.QCheckBox("Create Bodies")
        self.keep.setToolTip("Keep the overlapping volumes as separate solids.")
        lay.addWidget(self.keep)
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Ok)
        bb.accepted.connect(self.accept)
        lay.addWidget(bb)
        self._show()

    def _ghost(self, on):
        """See-through bodies while the red overlap is shown (like Fusion)."""
        if on:
            self._tr = {}
            for a, b, c, v in self.hits:
                for o in (a, b):
                    vo = getattr(o, "ViewObject", None)
                    if vo is not None and o.Name not in self._tr and hasattr(vo, "Transparency"):
                        self._tr[o.Name] = vo.Transparency
                        vo.Transparency = 75
        else:
            for n, t in getattr(self, "_tr", {}).items():
                o = self.doc.getObject(n)
                if o is not None and getattr(o, "ViewObject", None) is not None:
                    o.ViewObject.Transparency = t
            self._tr = {}

    def _show(self):
        if not self.hits:
            return
        self._ghost(True)
        self.doc.openTransaction("Interference")
        for i, (a, b, c, v) in enumerate(self.hits):
            o = self.doc.addObject("Part::Feature", "Interference")
            o.Label = "Interference %s / %s" % (a.Label, b.Label)
            o.Shape = c
            vo = getattr(o, "ViewObject", None)
            if vo is not None:
                try:
                    vo.ShapeColor = (0.9, 0.12, 0.1)
                except Exception:
                    pass
                try:
                    vo.Transparency = 20
                except Exception:
                    pass
            self.temp.append(o.Name)
        self.doc.recompute()

    def done(self, r):
        if self.temp:
            try:
                if self.keep.isChecked():
                    self.doc.commitTransaction()
                else:
                    self.doc.abortTransaction()
                    for n in self.temp:              # abort normally removes them; be sure
                        if self.doc.getObject(n) is not None:
                            self.doc.removeObject(n)
            except Exception:
                pass                                 # document already closed
            self.temp = []
        try:
            self._ghost(False)                       # after the transaction, or undo would revert it
        except Exception:
            pass
        QtWidgets.QDialog.done(self, r)


def open_interference():
    doc = App.ActiveDocument
    if doc is None:
        return
    try:
        for old in Gui.getMainWindow().findChildren(QtWidgets.QDialog, "FusionLookInterference"):
            old.close()
        dlg = InterferenceDialog(doc, Gui.getMainWindow())
        dlg.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        dlg.resize(460, 260)
        dlg.show()
    except Exception:
        warn_exc("interference")


def open_export_dialog():
    doc = App.ActiveDocument
    if doc is None:
        return None
    pre = None
    for s in Gui.Selection.getSelection():
        b = s if s.isDerivedFrom("PartDesign::Body") else body_of(s)
        pre = b or s
        break
    if pre is None:
        try:
            pre = Gui.ActiveDocument.ActiveView.getActiveObject("pdbody")
        except Exception:
            pre = None
    dlg = ExportDialog(doc, pre)
    dlg.show()
    return dlg


# ----------------------------------------------------------------------------------------
# Extrude manipulator: blue arrow at the end of the extrusion, drag it in the canvas;
# a small value box (heads-up display) follows the arrow, as in Fusion.
# ----------------------------------------------------------------------------------------

_manip = None


class HudBox(QtWidgets.QDoubleSpinBox):
    """Value box at the extrude arrow: type a number, Enter = OK, Esc = Cancel (as in Fusion)."""
    panel = None

    def keyPressEvent(self, ev):
        k = ev.key()
        if self.panel is not None and k in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.interpretText()
            QtCore.QTimer.singleShot(0, self.panel.accept)
            return
        if self.panel is not None and k == Qt.Key.Key_Escape:
            QtCore.QTimer.singleShot(0, self.panel.reject)
            return
        QtWidgets.QDoubleSpinBox.keyPressEvent(self, ev)


class _HudKeys(QtCore.QObject):
    """While the extrude arrow is shown, keys typed over the canvas go to the value box:
    digits start a new value, Enter = OK (Fusion behaviour)."""

    def __init__(self, hud):
        QtCore.QObject.__init__(self, hud)
        self.hud = hud

    def eventFilter(self, obj, ev):
        try:
            t = ev.type()
            if t not in (QtCore.QEvent.Type.KeyPress, QtCore.QEvent.Type.ShortcutOverride) or self.hud.panel is None:
                return False
            if ev.modifiers() & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier):
                return False
            k, txt = ev.key(), ev.text()
            if t == QtCore.QEvent.Type.ShortcutOverride:
                # digits are view shortcuts in FreeCAD (1 = front...): claim them for the value
                if k in (Qt.Key.Key_Return, Qt.Key.Key_Enter) or (txt and txt in "0123456789.,-"):
                    ev.accept()
                    return True
                return False
            if k in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                self.hud.interpretText()
                QtCore.QTimer.singleShot(0, self.hud.panel.accept)
                return True
            if txt and txt in "0123456789.,-":
                self.hud.setFocus()
                if not getattr(self, "typing", False):    # first key starts a new value
                    self.typing = True
                    self.hud.selectAll()
                self.hud.lineEdit().insert(txt)
                return True
        except Exception:
            pass
        return False


class ExtrudeManipulator(object):
    HIT = 16.0

    def __init__(self, panel):
        from pivy import coin
        self.coin = coin
        self.panel = panel
        self.view = Gui.ActiveDocument.ActiveView if Gui.ActiveDocument else None
        self.dragging = False
        self.hover = False
        self.root = None
        self.hud = None
        self._key = None
        pr = panel._probe()
        if pr is None or self.view is None:
            raise RuntimeError("no profile")
        self.c, self.n = pr[0], App.Vector(pr[1]).normalize()
        sw = coin.SoSeparator()
        t = coin.SoType.fromName("SoSkipBoundingGroup")
        grp = t.createInstance() if not t.isBad() else coin.SoSeparator()
        sw.addChild(grp)
        ps = coin.SoPickStyle()
        ps.style = coin.SoPickStyle.UNPICKABLE
        grp.addChild(ps)
        dt = coin.SoDepthBuffer() if hasattr(coin, "SoDepthBuffer") else None
        if dt is not None:
            dt.test = False          # always on top, like Fusion's manipulators
            grp.addChild(dt)
        self.mat = coin.SoMaterial()
        self.mat.diffuseColor = (0.05, 0.45, 0.85)
        self.mat.emissiveColor = (0.02, 0.25, 0.55)
        grp.addChild(self.mat)
        ds = coin.SoDrawStyle()
        ds.lineWidth = 2.5
        grp.addChild(ds)
        self.coords = coin.SoCoordinate3()
        grp.addChild(self.coords)
        ls = coin.SoLineSet()
        ls.numVertices = 2
        grp.addChild(ls)
        self.xf = coin.SoTransform()
        grp.addChild(self.xf)
        self.cone = coin.SoCone()
        grp.addChild(self.cone)
        self.root = sw
        self.view.getSceneGraph().addChild(sw)
        self._make_hud()
        self.update(force=True)

    # -- geometry -------------------------------------------------------------------------
    def tip(self):
        d = self.panel.distance.value()
        if self.panel.direction.currentIndex() == 1:
            d = d / 2.0
        return self.c + self.n * d

    def _scale(self):
        try:
            cam = self.view.getCameraNode()
            if cam.isOfType(self.coin.SoOrthographicCamera.getClassTypeId()):
                S = cam.height.getValue()
            else:
                S = 2.0 * cam.focalDistance.getValue() * math.tan(cam.heightAngle.getValue() / 2.0)
            return max(S, 1e-3)
        except Exception:
            return 100.0

    def update(self, force=False):
        if self.root is None:
            return
        tip = self.tip()
        S = self._scale()
        key = (round(tip.x, 6), round(tip.y, 6), round(tip.z, 6), round(S, 4), self.hover or self.dragging)
        if key != self._key or force:
            self._key = key
            L = S * 0.06
            d = self.panel.distance.value()
            sign = 1.0 if d >= 0 else -1.0
            axis = self.n * sign
            base = tip
            end = tip + axis * L
            self.coords.point.setValues(0, 2, [tuple(base), tuple(end)])
            self.cone.height = S * 0.025
            self.cone.bottomRadius = S * 0.009
            # SoCone points along +Y: rotate +Y onto the arrow axis
            rot = App.Rotation(App.Vector(0, 1, 0), axis)
            self.xf.rotation.setValue(*rot.Q)
            pos = end + axis * (S * 0.0125)
            self.xf.translation = tuple(pos)
            hot = self.hover or self.dragging
            self.mat.diffuseColor = (0.25, 0.62, 1.0) if hot else (0.05, 0.45, 0.85)
        self._place_hud()

    def screen_tip(self, nav):
        x, y = self.view.getPointOnViewport(self.tip() + self.n * (self._scale() * 0.06 *
                                                                   (1 if self.panel.distance.value() >= 0 else -1)))
        r = nav.dpr()
        return QtCore.QPointF(x / r, nav.vp.height() - y / r)

    # -- heads-up value box ----------------------------------------------------------------
    def _viewport(self):
        try:
            return self.view.graphicsView().viewport()
        except Exception:
            return None

    def _make_hud(self):
        vp = self._viewport()
        if vp is None:
            return
        box = HudBox(vp)
        box.panel = self.panel
        box.setObjectName("FusionLookHUD")
        box.setRange(-100000.0, 100000.0)
        box.setDecimals(2)
        box.setSuffix(" mm")
        box.setKeyboardTracking(False)
        box.setValue(self.panel.distance.value())
        box.setFixedWidth(104)
        box.setStyleSheet("QDoubleSpinBox { background: white; color: #1b1b1b; border: 1px solid #0696D7;"
                          " border-radius: 3px; padding: 1px 3px; selection-background-color: #0696D7;"
                          " selection-color: white; }")
        box.valueChanged.connect(self._hud_changed)
        self.panel.distance.valueChanged.connect(self._panel_changed)
        box.show()
        self.hud = box
        keys = _HudKeys(box)
        for w in (vp, vp.parentWidget()):
            if w is not None:
                w.installEventFilter(keys)
        QtCore.QTimer.singleShot(150, lambda: (box.setFocus(), box.selectAll()) if self.hud is box else None)

    def _hud_changed(self, v):
        if abs(self.panel.distance.value() - v) > 1e-9:
            self.panel.distance.setValue(v)

    def _panel_changed(self, v):
        if self.hud is not None and abs(self.hud.value() - v) > 1e-9:
            self.hud.blockSignals(True)
            self.hud.setValue(v)
            self.hud.blockSignals(False)
        self.update()

    def _place_hud(self):
        if self.hud is None:
            return
        vp = self._viewport()
        if vp is None:
            return
        try:
            x, y = self.view.getPointOnViewport(self.tip())
            r = float(vp.devicePixelRatioF())
            qx, qy = x / r + 26, vp.height() - y / r - 12
            qx = max(4, min(vp.width() - self.hud.width() - 4, qx))
            qy = max(4, min(vp.height() - self.hud.height() - 4, qy))
            self.hud.move(int(qx), int(qy))
            self.hud.raise_()
        except Exception:
            pass

    # -- mouse ------------------------------------------------------------------------------
    def _ray(self, nav, pos):
        v = self.view
        pf = v.getPointOnFocalPlane(nav.to_inv(pos))
        cam = v.getCameraNode()
        if nav._is_ortho(cam):
            return pf, v.getViewDirection()
        c = cam.position.getValue()
        p0 = App.Vector(c[0], c[1], c[2])
        return p0, pf - p0

    def _param_at(self, nav, pos):
        p0, D = self._ray(nav, pos)
        N = self.n
        w0 = self.c - p0
        a, b, c = N.dot(N), N.dot(D), D.dot(D)
        d, e = N.dot(w0), D.dot(w0)
        den = a * c - b * b
        if abs(den) < 1e-12:
            return None
        return (b * e - c * d) / den

    def handle(self, nav, ev):
        ET = QtCore.QEvent.Type
        pos = nav._pos(ev)
        try:
            st = self.screen_tip(nav)
        except Exception:
            return False
        near = math.hypot(st.x() - pos.x(), st.y() - pos.y()) <= self.HIT
        if ev.type() == ET.MouseButtonPress and ev.button() == Qt.MouseButton.LeftButton and near:
            self.dragging = True
            nav.vp.setCursor(Qt.CursorShape.SizeAllCursor)
            self.update(force=True)
            return True
        if ev.type() == ET.MouseMove:
            if self.dragging:
                t = self._param_at(nav, pos)
                if t is not None:
                    if self.panel.direction.currentIndex() == 1:
                        t *= 2.0
                    self.panel.distance.setValue(round(t, 2))
                return True
            if near != self.hover:
                self.hover = near
                if near:
                    nav.vp.setCursor(Qt.CursorShape.SizeAllCursor)
                else:
                    nav.vp.unsetCursor()
                self.update(force=True)
            return False
        if ev.type() == ET.MouseButtonRelease and self.dragging and ev.button() == Qt.MouseButton.LeftButton:
            self.dragging = False
            nav.vp.unsetCursor()
            self.update(force=True)
            return True
        return False

    def remove(self):
        global _manip
        try:
            if self.root is not None:
                self.view.getSceneGraph().removeChild(self.root)
        except Exception:
            pass
        self.root = None
        try:
            if self.hud is not None:
                self.hud.hide()
                self.hud.deleteLater()
        except Exception:
            pass
        self.hud = None
        if _manip is self:
            _manip = None


# ----------------------------------------------------------------------------------------
# Marking menu (right-click in the canvas): radial menu + overflow list, as in Fusion
# ----------------------------------------------------------------------------------------

class MarkingMenu(QtWidgets.QWidget):
    R_IN = 26
    R_ITEM = 96
    ROW_H = 24

    def __init__(self, items, rows, center_global, on_more=None):
        # NoDropShadowWindowHint: Windows draws a rectangular shadow around translucent popups otherwise
        super(MarkingMenu, self).__init__(Gui.getMainWindow(), Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint
                                          | Qt.WindowType.NoDropShadowWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setMouseTracking(True)
        self.items = items        # 8 entries (N, NE, E, SE, S, SW, W, NW): (label, icon, fn) or None
        self.rows = rows          # overflow list: (label, icon, fn)
        self.hot = None
        self.W, self.H0 = 360, 250
        self.setFixedSize(self.W, self.H0 + 8 + len(rows) * self.ROW_H + 8)
        self.cx, self.cy = self.W / 2.0, self.H0 / 2.0
        self.move(int(center_global.x() - self.cx), int(center_global.y() - self.cy))

    def _item_rect(self, i):
        ang = math.radians(90 - i * 45)
        x = self.cx + self.R_ITEM * math.cos(ang)
        y = self.cy - self.R_ITEM * math.sin(ang) * 0.82
        w = 128
        return QtCore.QRectF(x - w / 2, y - 13, w, 26)

    def _row_rect(self, j):
        top = self.H0 + 8
        return QtCore.QRectF(self.W / 2 - 100, top + j * self.ROW_H, 200, self.ROW_H)

    def _hit(self, p):
        for j in range(len(self.rows)):
            if self._row_rect(j).contains(p):
                return ("row", j)
        dx, dy = p.x() - self.cx, p.y() - self.cy
        if p.y() <= self.H0 and math.hypot(dx, dy) > self.R_IN:
            ang = (math.degrees(math.atan2(-dy, dx)) + 360) % 360
            i = int(round((90 - ang) / 45.0)) % 8
            if self.items[i] is not None:
                return ("item", i)
        return None

    def paintEvent(self, ev):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        f = p.font()
        f.setPointSizeF(9)
        p.setFont(f)
        # centre
        p.setPen(QtGui.QPen(QtGui.QColor(0, 0, 0, 90), 1))
        p.setBrush(QtGui.QColor(255, 255, 255, 235))
        p.drawEllipse(QtCore.QPointF(self.cx, self.cy), self.R_IN, self.R_IN)
        if self.hot and self.hot[0] == "item":
            ang = 90 - self.hot[1] * 45
            p.setPen(QtGui.QPen(ACCENT, 4))
            p.drawArc(QtCore.QRectF(self.cx - self.R_IN + 4, self.cy - self.R_IN + 4,
                                    2 * self.R_IN - 8, 2 * self.R_IN - 8), int((ang - 22) * 16), int(44 * 16))
        for i, it in enumerate(self.items):
            if it is None:
                continue
            r = self._item_rect(i)
            hot = self.hot == ("item", i)
            p.setPen(QtGui.QPen(ACCENT if hot else QtGui.QColor(0, 0, 0, 80), 1.2))
            p.setBrush(QtGui.QColor(225, 240, 252) if hot else QtGui.QColor(255, 255, 255, 240))
            p.drawRoundedRect(r, 4, 4)
            icon = it[1]
            tx = r.x() + 8
            if icon is not None and not icon.isNull():
                p.drawPixmap(int(r.x() + 6), int(r.y() + 5), icon.pixmap(16, 16))
                tx += 20
            p.setPen(QtGui.QColor(30, 30, 30))
            p.drawText(QtCore.QRectF(tx, r.y(), r.right() - tx - 4, r.height()),
                       int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft), it[0])
        if self.rows:
            box = QtCore.QRectF(self.W / 2 - 100, self.H0 + 6, 200, len(self.rows) * self.ROW_H + 4)
            p.setPen(QtGui.QPen(QtGui.QColor(0, 0, 0, 80), 1))
            p.setBrush(QtGui.QColor(255, 255, 255, 245))
            p.drawRoundedRect(box, 4, 4)
            for j, row in enumerate(self.rows):
                r = self._row_rect(j)
                if self.hot == ("row", j):
                    p.setPen(Qt.PenStyle.NoPen)
                    p.setBrush(QtGui.QColor(225, 240, 252))
                    p.drawRect(r.adjusted(2, 1, -2, -1))
                if row[1] is not None and not row[1].isNull():
                    p.drawPixmap(int(r.x() + 8), int(r.y() + 4), row[1].pixmap(16, 16))
                p.setPen(QtGui.QColor(30, 30, 30))
                p.drawText(r.adjusted(30, 0, -6, 0), int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft),
                           row[0])
        p.end()

    def mouseMoveEvent(self, ev):
        pos = ev.position() if hasattr(ev, "position") else ev.localPos()
        h = self._hit(pos)
        if h != self.hot:
            self.hot = h
            self.update()

    def mouseReleaseEvent(self, ev):
        pos = ev.position() if hasattr(ev, "position") else ev.localPos()
        h = self._hit(pos)
        self.close()
        if h is None:
            return
        fn = self.items[h[1]][2] if h[0] == "item" else self.rows[h[1]][2]
        QtCore.QTimer.singleShot(0, fn)

    def keyPressEvent(self, ev):
        if ev.key() == Qt.Key.Key_Escape:
            self.close()


def _cmd_entry(name, label=None):
    if name.startswith("fl:"):
        a = fl_action(name)
        if a is None:
            return None
        return (label or a.text(), a.icon(), a.trigger)
    if name not in all_commands():
        return None
    acts = cmd_actions(name)
    icon = nice_icon(name, acts[0].icon() if acts else cmd_icon(name))
    text = label or (acts[0].text().replace("&", "") if acts else name)
    return (text, icon, lambda n=name: run_cmd(n))


def show_marking_menu(nav, ev):
    gp = nav._gpos(ev).toPoint()
    layout = [("fl:CreateSketch", "Sketch"), ("Std_Redo", "Redo"), ("fl:Extrude", "Press Pull"),
              ("PartDesign_Fillet", "Fillet"), ("Std_Delete", "Delete"), ("PartDesign_Hole", "Hole"),
              ("fl:MoveCopy", "Move/Copy"), ("Std_Undo", "Undo")]
    items = [_cmd_entry(n, l) for n, l in layout]
    rows = [r for r in (_cmd_entry("fl:Toolbox", "Toolbox (S)"), _cmd_entry("Std_Measure", "Measure"),
                        _cmd_entry("Std_SetAppearance", "Appearance"),
                        _cmd_entry("Std_ToggleVisibility", "Show/Hide"),
                        _cmd_entry("fl:Export", "Export..."),
                        _cmd_entry("Std_ViewFitAll", "Fit All")) if r is not None]
    pos = nav._pos(ev)

    def classic():
        # hand a right click to FreeCAD so it opens its own context menu
        for t, btns in ((QtCore.QEvent.Type.MouseButtonPress, Qt.MouseButton.RightButton),
                        (QtCore.QEvent.Type.MouseButtonRelease, Qt.MouseButton.NoButton)):
            ne = QtGui.QMouseEvent(t, pos, nav._gpos(ev), Qt.MouseButton.RightButton, btns,
                                   Qt.KeyboardModifier.NoModifier)
            nav._sending = True
            try:
                QtWidgets.QApplication.sendEvent(nav.vp, ne)
            finally:
                nav._sending = False

    rows.append(("More (FreeCAD menu)...", QtGui.QIcon(), classic))
    m = MarkingMenu(items, rows, gp)
    m.show()


# ----------------------------------------------------------------------------------------
# Toolbox (S): search and run any command
# ----------------------------------------------------------------------------------------

_cmd_index = []


def command_index():
    if _cmd_index:
        return _cmd_index
    for name in sorted(all_commands()):
        try:
            info = Gui.Command.get(name).getInfo()
        except Exception:
            continue
        text = (info.get("menuText") or "").replace("&", "").strip()
        if not text or text.endswith("..."):
            text = text.rstrip(".")
        if not text:
            continue
        _cmd_index.append((name, text, (info.get("toolTip") or "")))
    return _cmd_index


FAVORITES = ["fl:CreateSketch", "fl:Extrude", "PartDesign_Revolution", "PartDesign_Fillet", "PartDesign_Chamfer",
             "PartDesign_Hole", "PartDesign_Thickness", "PartDesign_LinearPattern", "PartDesign_Mirrored",
             "Std_Measure", "Std_SetAppearance"]


class Toolbox(QtWidgets.QFrame):
    def __init__(self, at):
        super(Toolbox, self).__init__(Gui.getMainWindow(), Qt.WindowType.Popup | Qt.WindowType.NoDropShadowWindowHint)
        self.setObjectName("FusionLookToolbox")
        self.setStyleSheet("#FusionLookToolbox { background: palette(window); border: 1px solid palette(mid);"
                           " border-radius: 4px; }")
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        v = QtWidgets.QVBoxLayout(self)
        v.setContentsMargins(6, 6, 6, 6)
        self.edit = QtWidgets.QLineEdit()
        self.edit.setPlaceholderText("Search commands...")
        self.edit.setClearButtonEnabled(True)
        v.addWidget(self.edit)
        self.list = QtWidgets.QListWidget()
        self.list.setIconSize(QtCore.QSize(20, 20))
        self.list.setMinimumWidth(320)
        self.list.setMinimumHeight(300)
        v.addWidget(self.list)
        self.edit.textChanged.connect(self.fill)
        self.edit.returnPressed.connect(self.run_current)
        self.list.itemActivated.connect(lambda it: self.run_item(it))
        self.edit.installEventFilter(self)
        self.fill("")
        self.adjustSize()
        self.move(at.x() - 40, at.y() - 20)
        # keep it inside the FreeCAD window (it used to hang over the timeline at the bottom)
        mw = Gui.getMainWindow()
        r = QtCore.QRect(mw.mapToGlobal(QtCore.QPoint(0, 0)), mw.size())
        x = max(r.left() + 8, min(self.x(), r.right() - self.width() - 8))
        y = max(r.top() + 8, min(self.y(), r.bottom() - self.height() - 40))
        self.move(x, y)

    def eventFilter(self, obj, ev):
        if obj is self.edit and ev.type() == QtCore.QEvent.Type.KeyPress and ev.key() in (
                Qt.Key.Key_Down, Qt.Key.Key_Up):
            row = self.list.currentRow() + (1 if ev.key() == Qt.Key.Key_Down else -1)
            self.list.setCurrentRow(max(0, min(self.list.count() - 1, row)))
            return True
        return False

    def fill(self, text):
        self.list.clear()
        q = text.strip().lower()
        if not q:
            entries = []
            for n in FAVORITES:
                e = _cmd_entry(n)
                if e is not None:
                    entries.append((n, e[0], e[1]))
        else:
            entries = []
            for name, label, tip in command_index():
                hay = (label + " " + name).lower()
                if all(w in hay for w in q.split()):
                    score = (0 if label.lower().startswith(q) else 1, len(label))
                    entries.append((score, name, label))
            entries.sort()
            area = {"PartDesign": "Solid", "Part": "Part", "Sketcher": "Sketch", "Std": "", "Mesh": "Mesh",
                    "Surface": "Surface", "TechDraw": "Drawing", "Assembly": "Assembly"}
            out = []
            for _, n, l in entries[:40]:
                pre = n.split("_")[0]
                tag = area.get(pre, pre)
                out.append((n, l + ("   \u2014 " + tag if tag else ""), None))
            entries = out
            for extra in ("fl:Extrude", "fl:CreateSketch"):
                a = fl_action(extra)
                if a is not None and q in a.text().lower():
                    entries.insert(0, (extra, a.text(), a.icon()))
        for name, label, icon in entries:
            it = QtWidgets.QListWidgetItem(icon if icon is not None else nice_icon(name, cmd_icon(name)), label)
            it.setData(Qt.ItemDataRole.UserRole, name)
            self.list.addItem(it)
        if self.list.count():
            self.list.setCurrentRow(0)

    def run_current(self):
        it = self.list.currentItem()
        if it is not None:
            self.run_item(it)

    def run_item(self, it):
        name = it.data(Qt.ItemDataRole.UserRole)
        self.close()
        if name.startswith("fl:"):
            QtCore.QTimer.singleShot(0, fl_action(name).trigger)
        else:
            QtCore.QTimer.singleShot(0, lambda: finish_sketch_then(name))


def open_toolbox():
    tb = Toolbox(QtGui.QCursor.pos())
    tb.show()
    tb.edit.setFocus()


# ----------------------------------------------------------------------------------------
# Fusion behaviour helpers
# ----------------------------------------------------------------------------------------

SKETCH_PREFIXES = ("Sketcher_",)


def finish_sketch_then(name):
    """Fusion: a 3D command started while sketching finishes the sketch first."""
    sk = SketchSnapper.sketch_in_edit()
    if sk is not None and not name.startswith(SKETCH_PREFIXES) and not name.startswith("Std_"):
        try:
            Gui.ActiveDocument.resetEdit()
        except Exception:
            pass
        QtCore.QTimer.singleShot(150, lambda: run_cmd(name))
    else:
        run_cmd(name)


_proxies = []


class ProxyAction(QAction):
    """Ribbon button for a FreeCAD command that also works while a sketch is open."""

    def __init__(self, real, name, parent):
        super(ProxyAction, self).__init__(real.icon(), real.text(), parent)
        self.real = real
        self.name = name
        self.setToolTip(real.toolTip())
        self.setStatusTip(real.statusTip())
        self.triggered.connect(lambda checked=False: finish_sketch_then(self.name))
        _proxies.append(self)

    def sync(self, editing_sketch):
        try:
            en = True if (editing_sketch and not self.name.startswith(SKETCH_PREFIXES)) else self.real.isEnabled()
        except Exception:
            en = True
        if en != self.isEnabled():
            self.setEnabled(en)


def sync_actions(ctx):
    for a in list(_proxies):
        try:
            a.sync(ctx.editing_sketch)
        except RuntimeError:
            _proxies.remove(a)
    a = _fl_actions.get("fl:CreateSketch")
    if a is not None:
        a.setEnabled(not ctx.editing_sketch)
        a.setToolTip("<b>Create Sketch</b><br>" + ("Finish the current sketch first." if ctx.editing_sketch else
                                                  "Click a plane or a planar face to start sketching."))


# ----------------------------------------------------------------------------------------
# Fusion keyboard shortcuts
# ----------------------------------------------------------------------------------------

KEYMAP = [  # (command, key)  - FreeCAD commands get the key through FreeCAD's own shortcut system
    ("PartDesign_Hole", "H"), ("PartDesign_Fillet", "F"),
    ("Std_SetAppearance", "A"), ("Std_Measure", "I"),
    ("Sketcher_CreateLine", "L"), ("Sketcher_CreateRectangle", "R"), ("Sketcher_CreateCircle", "C"),
    ("Sketcher_Trimming", "T"), ("Sketcher_Offset", "O"), ("Sketcher_Projection", "P"),
    ("Sketcher_ToggleConstruction", "X"), ("Sketcher_Dimension", "D"),
]
OWN_KEYS = [("fl:Extrude", "E"), ("fl:PressPull", "Q"), ("fl:Toolbox", "S"), ("fl:MoveCopy", "M")]


def _shortcut_backup():
    return App.ParamGet(PARAM_PATH + "/Backup/Shortcuts")


def apply_keymap():
    """Give commands their Fusion keys and free those keys elsewhere (old values backed up)."""
    if not P().GetBool("FusionKeys", True):
        return
    bk = _shortcut_backup()
    wanted = dict(KEYMAP)
    keys = set(wanted.values()) | set(k for _, k in OWN_KEYS)
    for name in all_commands():
        try:
            cmd = Gui.Command.get(name)
            sc = cmd.getShortcut() or ""
        except Exception:
            continue
        target = wanted.get(name)
        if target is not None:
            if sc != target and cmd.getAction():
                if not bk.GetString(name, ""):
                    bk.SetString(name, "=" + sc)
                cmd.setShortcut(target)
            continue
        if sc.strip() in keys and cmd.getAction():
            if not bk.GetString(name, ""):
                bk.SetString(name, "=" + sc)
            cmd.setShortcut("")
    mw = Gui.getMainWindow()
    for key_name, key in OWN_KEYS:
        a = fl_action(key_name)
        if a is None:
            continue
        if a.shortcut().toString() != key:
            a.setShortcut(QtGui.QKeySequence(key))
            a.setShortcutContext(Qt.ShortcutContext.WindowShortcut)
        if a not in mw.actions():
            mw.addAction(a)
    resolve_key_conflicts(mw)


_key_conflicts = []     # what was freed in this session (shown in the diagnostics report)
_events = []            # last few notable events (diagnostics report)


def log_event(text, ms=False):
    try:
        import time
        now = time.time()
        stamp = time.strftime("%H:%M:%S", time.localtime(now))
        if ms:
            stamp += ".%03d" % int((now % 1) * 1000)
        _events.append("%s %s" % (stamp, text))
        del _events[:-120]
    except Exception:
        pass


def _keys_in_use():
    return dict((k, n) for n, k in KEYMAP), dict((k, n) for n, k in OWN_KEYS)


def resolve_key_conflicts(mw=None):
    """Qt fires NO action when two actions share a shortcut ("ambiguous shortcut"). Commands that
    get created later (another workbench, an add-on) can bring a default single-letter key along, so
    look for such twins and free the key again."""
    if not P().GetBool("FusionKeys", True):
        return
    mw = mw or Gui.getMainWindow()
    by_key_cmd, by_key_own = _keys_in_use()
    allowed = {}
    for key, name in by_key_cmd.items():
        try:
            allowed[key] = set(id(a) for a in (Gui.Command.get(name).getAction() or []))
        except Exception:
            allowed[key] = set()
    for key, name in by_key_own.items():
        a = _fl_actions.get(name)
        allowed.setdefault(key, set())
        if a is not None:
            allowed[key].add(id(a))
    bk = _shortcut_backup()
    for a in mw.findChildren(QAction):
        try:
            key = a.shortcut().toString()
        except Exception:
            continue
        if key not in allowed or id(a) in allowed[key]:
            continue
        name = a.objectName()
        freed = False
        if name and name in all_commands():
            try:
                cmd = Gui.Command.get(name)
                if not bk.GetString(name, ""):
                    bk.SetString(name, "=" + (cmd.getShortcut() or ""))
                cmd.setShortcut("")
                freed = True
            except Exception:
                pass
        if a.shortcut().toString() == key:
            a.setShortcut(QtGui.QKeySequence())
            freed = True
        if freed:
            _key_conflicts.append("%s (%s) had %s" % (a.text().replace("&", ""), name or "-", key))
    try:
        QShortcut = QtGui.QShortcut
    except AttributeError:
        QShortcut = QtWidgets.QShortcut
    for sc in mw.findChildren(QShortcut):
        try:
            key = sc.key().toString()
        except Exception:
            continue
        if key in allowed and sc.isEnabled() and sc.parent() is mw \
                and sc.context() != Qt.ShortcutContext.WidgetShortcut:
            sc.setEnabled(False)
            _key_conflicts.append("QShortcut %s disabled (%s)" % (key, sc.objectName() or "-"))


def diagnostics_text():
    """Plain-text report for bug reports (FusionLook menu > Save Diagnostics Report)."""
    import platform
    out = []
    w = out.append
    try:
        ver = ".".join(str(x) for x in App.Version()[:4])
    except Exception:
        ver = "?"
    w("FusionLook %s | FreeCAD %s | Python %s | %s" % (__version__, ver, platform.python_version(),
                                                       platform.platform()))
    try:
        w("Qt %s | PySide %s" % (QtCore.qVersion(), getattr(QtCore, "__version__", "?")))
    except Exception:
        pass
    mwg = App.ParamGet("User parameter:BaseApp/Preferences/MainWindow")
    w("Theme: %s | StyleSheet: %s | QtStyle: %s" % (mwg.GetString("Theme", ""), mwg.GetString("StyleSheet", ""),
                                                    mwg.GetString("QtStyle", "")))
    try:
        scr = QtWidgets.QApplication.primaryScreen()
        w("Screen: %sx%s @ dpr %.2f" % (scr.size().width(), scr.size().height(), scr.devicePixelRatio()))
    except Exception:
        pass
    try:
        wb = Gui.activeWorkbench()
        w("Workbench: %s | dialog: %s" % (wb.name() if wb else "-", bool(Gui.Control.activeDialog())))
    except Exception:
        pass
    w("")
    w("[FusionLook settings]")
    for c in (P().GetContents() or []):
        w("  %s %s = %s" % c)
    w("")
    w("[Keys]")
    for name, key in KEYMAP:
        try:
            cmd = Gui.Command.get(name)
            acts = cmd.getAction() or []
            w("  %-5s %-28s shortcut=%r actions=%d action-keys=%s" % (
                key, name, cmd.getShortcut(), len(acts), [a.shortcut().toString() for a in acts]))
        except Exception as e:
            w("  %-5s %-28s (%s)" % (key, name, e))
    for key_name, key in OWN_KEYS:
        a = _fl_actions.get(key_name)
        w("  %-5s %-28s %s" % (key, key_name, a.shortcut().toString() if a is not None else "no action"))
    mw = Gui.getMainWindow()
    keys = set(k for _, k in KEYMAP) | set(k for _, k in OWN_KEYS)
    twins = {}
    for a in mw.findChildren(QAction):
        k = a.shortcut().toString()
        if k in keys:
            twins.setdefault(k, []).append("%s [%s] enabled=%s" % (a.text().replace("&", ""), a.objectName(),
                                                                      a.isEnabled()))
    for k in sorted(twins):
        w("  actions on %s: %s" % (k, "; ".join(twins[k])))
    for line in _key_conflicts:
        w("  freed: " + line)
    w("")
    w("[Panels]")
    for d in mw.findChildren(QtWidgets.QDockWidget):
        w("  dock %-20s visible=%s parent=%s" % (d.objectName(), d.isVisible(), _class(d.parentWidget())))
    ov = mw.findChild(QtWidgets.QWidget, "OverlayRight")
    if ov is not None:
        w("  OverlayRight visible=%s geometry=%s" % (ov.isVisible(), ov.geometry().getRect()))
    w("  palettes=%d" % len(mw.findChildren(QtWidgets.QFrame, "FusionLookSketchPalette")))
    try:
        bg, fg = theme_colors()
        w("  box colours bg=%s fg=%s" % (bg.name(), fg.name()))
    except Exception:
        pass
    w("")
    w("[Events]")
    for e in _events:
        w("  " + e)
    return "\n".join(out) + "\n"


def save_diagnostics(show=True):
    path = os.path.join(App.getUserAppDataDir(), "FusionLook-diagnostics.txt")
    try:
        with open(path, "w", encoding="utf-8") as f:
            f.write(diagnostics_text())
        if show:
            QtWidgets.QMessageBox.information(Gui.getMainWindow(), "FusionLook",
                                              "Diagnostics report saved to:\n%s\n\nAttach it to a GitHub issue." % path)
    except Exception:
        warn_exc("diagnostics")
    return path


def revert_keymap():
    bk = _shortcut_backup()
    for c in (bk.GetContents() or []):
        name, raw = c[1], c[2]
        try:
            Gui.Command.get(name).setShortcut(raw[1:] if raw.startswith("=") else raw)
        except Exception:
            pass
        bk.RemString(name)
    for key_name, _ in OWN_KEYS:
        a = _fl_actions.get(key_name)
        if a is not None:
            a.setShortcut(QtGui.QKeySequence())


# ----------------------------------------------------------------------------------------
# Compact Fusion-style dialogs and the Sketch Palette
# ----------------------------------------------------------------------------------------

class SketchPalette(QtWidgets.QFrame):
    def __init__(self):
        super(SketchPalette, self).__init__()
        self.setObjectName("FusionLookSketchPalette")
        v = QtWidgets.QVBoxLayout(self)
        v.setContentsMargins(8, 6, 8, 8)
        v.setSpacing(3)
        t = QtWidgets.QLabel("SKETCH PALETTE")
        t.setObjectName("flTitle")
        v.addWidget(t)
        row = QtWidgets.QHBoxLayout()
        for name, text in (("Sketcher_ToggleConstruction", "Construction"), ("Sketcher_ViewSketch", "Look At")):
            b = QtWidgets.QPushButton(text)
            acts = cmd_actions(name)
            if acts:
                b.setIcon(acts[0].icon())
            b.clicked.connect(lambda checked=False, n=name: run_cmd(n))
            row.addWidget(b)
        v.addLayout(row)
        self.checks = []

        def check(text, getter, setter):
            c = QtWidgets.QCheckBox(text)
            c.setChecked(bool(getter()))
            c.toggled.connect(setter)
            v.addWidget(c)
            self.checks.append((c, getter))

        check("Sketch Grid", lambda: P().GetBool("SketchGrid", True),
              lambda on: (P().SetBool("SketchGrid", on), GroundGrid.invalidate()))
        check("Snap to Grid", lambda: sketch_snap_get("SnapToGrid"), lambda on: sketch_snap_set("SnapToGrid", on))
        check("Snap to Points (magnet)", lambda: P().GetBool("SketchMagnet", True),
              lambda on: P().SetBool("SketchMagnet", on))
        check("Slice", self._slice_get, self._slice_set)
        check("Show Constraint && Element Lists", lambda: P().GetBool("ShowSketchLists", False),
              lambda on: P().SetBool("ShowSketchLists", on))
        fin = QtWidgets.QPushButton(make_icon("finish"), "  FINISH SKETCH")
        fin.setIconSize(QtCore.QSize(18, 18))
        fin.setStyleSheet("QPushButton { font-weight: 700; padding: 5px; }")
        fin.clicked.connect(lambda: run_cmd("Sketcher_LeaveSketch"))
        v.addSpacing(4)
        v.addWidget(fin)
        self.apply_colors()

    def _ref(self):
        w = self.parentWidget()
        while w is not None:
            for c in w.findChildren(QtWidgets.QWidget):
                if _class(c) == "SketcherGui::TaskSketcherMessages":
                    return c
            if _class(w) in ("QSint::ActionPanel", "Gui::TaskView::TaskPanel"):
                break
            w = w.parentWidget()
        return None

    def apply_colors(self):
        """Explicit colours on every text widget. FreeCAD's transparent overlay style re-colours
        plain labels and check boxes (dark text on a dark theme); a widget's OWN style sheet always
        wins over inherited ones, so each text widget gets one."""
        bg, fg = theme_colors(self._ref())
        rgb = lambda c, a=255: "rgba(%d,%d,%d,%d)" % (c.red(), c.green(), c.blue(), a)
        # an opaque box like FreeCAD's own task boxes, so the text colour fits in both overlay modes;
        # painted by hand because the overlay strips background attributes from its children
        self._bg = QtGui.QColor(bg)
        self._border = QtGui.QColor(fg.red(), fg.green(), fg.blue(), 60)
        for w in self.findChildren(QtWidgets.QLabel):
            extra = " font-weight: 700; font-size: 8pt; letter-spacing: 1px;" if w.objectName() == "flTitle" else ""
            w.setStyleSheet("QLabel { color: %s; background: transparent;%s }" % (rgb(fg, 200), extra))
        for w in self.findChildren(QtWidgets.QCheckBox):
            w.setStyleSheet("QCheckBox { color: %s; background: transparent; padding: 1px 0px; }" % rgb(fg))
        self._colors = (bg.rgba(), fg.rgba())

    def paintEvent(self, ev):
        bg = getattr(self, "_bg", None)
        if bg is not None:
            p = QtGui.QPainter(self)
            p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
            p.setPen(QtGui.QPen(self._border, 1))
            p.setBrush(bg)
            p.drawRoundedRect(QtCore.QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 3, 3)
            p.end()

    def showEvent(self, ev):
        try:
            bg, fg = theme_colors(self._ref())
            if getattr(self, "_colors", None) != (bg.rgba(), fg.rgba()):
                self.apply_colors()
        except Exception:
            pass
        super(SketchPalette, self).showEvent(ev)

    @staticmethod
    def _vp():
        gd = Gui.ActiveDocument
        return gd.getInEdit() if gd else None

    def _slice_get(self):
        try:
            return bool(self._vp().SectionView)
        except Exception:
            return False

    def _slice_set(self, on):
        try:
            if bool(self._vp().SectionView) != bool(on):
                run_cmd("Sketcher_ViewSection")
        except Exception:
            pass


def _class(w):
    try:
        return w.metaObject().className()
    except Exception:
        return ""


def _ancestor_of_class(w, names):
    while w is not None:
        if _class(w) in names:
            return w
        w = w.parentWidget()
    return None


def _parents(w, stop):
    out = []
    while w is not None and w is not stop:
        out.append(w)
        w = w.parentWidget()
    return out


def _has_sketch_messages(w):
    return any(_class(c) == "SketcherGui::TaskSketcherMessages" for c in w.findChildren(QtWidgets.QWidget))


def _set_overlay_transparent(ov, on):
    for a in ov.findChildren(QAction):
        if a.toolTip() == "Toggle transparent mode" and a.isCheckable():
            if a.isChecked() != bool(on):
                a.trigger()
            return


def _pin_overlay(ov, w, h):
    """FreeCAD's overlay jumps back to its saved size whenever the mouse enters or leaves it
    (the panel grew and shrank under the cursor). A maximum size holds it at our size.
    Every write of the saved size makes FreeCAD re-layout ALL overlays (the Browser and the
    command panel blinked together), so the saved height is only a generous ceiling, written
    once per window size; the real height comes from the maximum size alone."""
    if ov.maximumWidth() != int(w) or ov.maximumHeight() != int(h):
        ov.setMaximumSize(int(w), int(h))
    try:
        g = App.ParamGet("User parameter:BaseApp/MainWindow/DockWindows/" + ov.objectName())
        if g.GetInt("Width", 0) != int(w):
            g.SetInt("Width", int(w))
            log_event("param %s Width=%d" % (ov.objectName(), w))
        if g.GetInt("Height", 0) < int(h):        # only when the saved size is too small
            par = ov.parentWidget()
            ceiling = max(int(h), int(((par.height() if par is not None else 1000) * 0.9) // 100 * 100))
            g.SetInt("Height", ceiling)
            log_event("param %s Height=%d" % (ov.objectName(), ceiling))
    except Exception:
        pass


# ----------------------------------------------------------------------------------------
# Copy / paste like Fusion: Ctrl+C / Ctrl+V on bodies and sketches (no dependency dialogs),
# sketch elements inside a sketch, a copied sketch pasted into the open sketch.
# ----------------------------------------------------------------------------------------

_clip = {"doc": None, "names": [], "kind": None}


def _sketch_sel(sk):
    try:
        for s in Gui.Selection.getSelectionEx(sk.Document.Name):
            if s.Object == sk or (s.SubElementNames and any(n.startswith(sk.Name + ".") for n in s.SubElementNames)):
                if s.SubElementNames:
                    return True
    except Exception:
        pass
    return False


def fl_copy():
    sk = SketchSnapper.sketch_in_edit()
    if sk is not None and _sketch_sel(sk):
        run_cmd("Sketcher_CopyClipboard")
        _clip["kind"] = "elements"
        log_event("copy sketch elements")
        return True
    doc = App.ActiveDocument
    if doc is None:
        return False
    objs = []
    for o in Gui.Selection.getSelection(doc.Name):
        if o.isDerivedFrom("App::Origin") or o.isDerivedFrom("App::OriginFeature"):
            continue
        objs.append(o)
    if not objs:
        return False
    _clip["doc"], _clip["names"], _clip["kind"] = doc.Name, [o.Name for o in objs], "objects"
    log_event("copy %s" % _clip["names"])
    return True


def _clip_objects():
    try:
        src = App.getDocument(_clip["doc"])
    except Exception:
        return []
    return [o for o in (src.getObject(n) for n in _clip["names"]) if o is not None]


def _paste_sketch_into(src, dst):
    """Geometry and constraints of sketch `src` into the open sketch `dst` (one undo step)."""
    import Sketcher
    doc = dst.Document
    doc.openTransaction("Paste Sketch")
    try:
        base = len(dst.Geometry)
        geo = [g.copy() for g in src.Geometry]
        dst.addGeometry(geo, False)
        for i in range(len(geo)):
            if src.getConstruction(i):
                dst.setConstruction(base + i, True)
        def ok(i):                            # own geometry, the sketch axes, or unused
            return i >= 0 or i in (-1, -2, -2000)

        cons = []
        for c in src.Constraints:             # the list holds copies: safe to renumber
            if not (ok(c.First) and ok(c.Second) and ok(c.Third)):
                continue                      # constraints on projected geometry stay behind
            try:
                for attr in ("First", "Second", "Third"):
                    i = getattr(c, attr)
                    if i >= 0:
                        setattr(c, attr, i + base)
                cons.append(c)
            except Exception:
                pass
        if cons:
            dst.addConstraint(cons)
        doc.recompute()
        doc.commitTransaction()
    except Exception:
        doc.abortTransaction()
        warn_exc("paste sketch")


def fl_paste():
    doc = App.ActiveDocument
    if doc is None:
        return False
    sk = SketchSnapper.sketch_in_edit()
    objs = _clip_objects()
    if sk is not None:
        srcs = [o for o in objs if o.isDerivedFrom("Sketcher::SketchObject") and o != sk]
        if srcs and _clip.get("kind") == "objects":
            for s0 in srcs:
                _paste_sketch_into(s0, sk)
            log_event("paste sketch into sketch")
        else:
            run_cmd("Sketcher_Paste")
            log_event("paste sketch elements")
        return True
    if not objs:
        return False
    doc.openTransaction("Paste")
    new = []
    try:
        for o in objs:
            body = body_of(o)
            if o.isDerivedFrom("PartDesign::Body") or body is None:
                c = doc.copyObject(o, True)
                c = c[0] if isinstance(c, (list, tuple)) else c
                new.append(c)
            elif o.isDerivedFrom("Sketcher::SketchObject"):
                c = doc.copyObject(o, False)
                body.addObject(c)
                new.append(c)
        doc.recompute()
        doc.commitTransaction()
    except Exception:
        doc.abortTransaction()
        warn_exc("paste")
        return True
    if new:
        Gui.Selection.clearSelection()
        for c in new:
            Gui.Selection.addSelection(doc.Name, c.Name)
        log_event("paste -> %s" % [c.Name for c in new])
        if any(c.isDerivedFrom("PartDesign::Body") or body_of(c) is None for c in new):
            QtCore.QTimer.singleShot(50, lambda: run_cmd("Std_TransformManip"))   # Fusion: move the copy
        elif all(_attached(c) for c in new):
            QtCore.QTimer.singleShot(50, lambda n=list(new): start_move(n))
    return True


class _ClipKeys(QtCore.QObject):
    """Ctrl+C / Ctrl+V over the canvas or the Browser use Fusion's copy and paste."""

    def eventFilter(self, obj, ev):
        try:
            t = ev.type()
            if t not in (QtCore.QEvent.Type.ShortcutOverride, QtCore.QEvent.Type.KeyPress):
                return False
            mods = ev.modifiers() & ~Qt.KeyboardModifier.KeypadModifier
            if mods != Qt.KeyboardModifier.ControlModifier or ev.key() not in (Qt.Key.Key_C, Qt.Key.Key_V):
                return False
            if not P().GetBool("FusionKeys", True):
                return False
            if t == QtCore.QEvent.Type.ShortcutOverride:
                ev.accept()
                return True
            if ev.key() == Qt.Key.Key_C:
                if not fl_copy():
                    run_cmd("Std_Copy")
            else:
                if not fl_paste():
                    run_cmd("Std_Paste")
            return True
        except Exception:
            warn_exc("copy/paste")
            return False


_clip_keys = None


def install_clip_keys(mw):
    global _clip_keys
    if _clip_keys is None:
        _clip_keys = _ClipKeys(mw)
    targets = []
    for c in ("QGraphicsView",):
        targets += [w for w in mw.findChildren(QtWidgets.QGraphicsView)]
    targets += [w for w in mw.findChildren(QtWidgets.QTreeWidget) if _class(w) == "Gui::TreeWidget"]
    for w in targets:
        if not w.property("flClipKeys"):
            w.setProperty("flClipKeys", True)
            w.installEventFilter(_clip_keys)


class _OverlayWatch(QtCore.QObject):
    """Records when FreeCAD shows or hides an overlay panel (diagnostics: blinking panels)."""

    def eventFilter(self, obj, ev):
        try:
            t = ev.type()
            if t in (QtCore.QEvent.Type.Show, QtCore.QEvent.Type.Hide):
                log_event("%s %s %dx%d" % (obj.objectName(), "show" if t == QtCore.QEvent.Type.Show else "hide",
                                           obj.width(), obj.height()), ms=True)
        except Exception:
            pass
        return False


_ov_watch = None


def watch_overlays(mw):
    global _ov_watch
    if _ov_watch is None:
        _ov_watch = _OverlayWatch(mw)
    for n in ("OverlayLeft", "OverlayRight", "OverlayTop", "OverlayBottom"):
        w = mw.findChild(QtWidgets.QWidget, n)
        if w is not None and not w.property("flWatched"):
            w.setProperty("flWatched", True)
            w.installEventFilter(_ov_watch)


_dock_cache = {}


def find_dock(mw, names):
    """Dock widget by object name (cached: findChildren over the whole window is slow)."""
    key = tuple(names)
    d = _dock_cache.get(key)
    if d is not None:
        try:
            if d.objectName() in names:
                return d
        except Exception:
            pass
    for d in mw.findChildren(QtWidgets.QDockWidget):
        if d.objectName() in names:
            _dock_cache[key] = d
            return d
    return None


def manage_task_panel(mw, ctx):
    """Narrow, content-high task panel on the right of the canvas; Sketch Palette while sketching;
    nothing on the right when no command is running (as in Fusion)."""
    if not P().GetBool("CompactDialogs", True):
        return
    tasks = find_dock(mw, ("Tasks",))
    if tasks is None:
        return
    in_overlay = _class(tasks.parentWidget()) == "Gui::OverlaySplitter"
    ov = mw.findChild(QtWidgets.QWidget, "OverlayRight") if in_overlay else None
    try:
        busy = bool(Gui.Control.activeDialog())
    except Exception:
        busy = True

    # 1) the Sketch Palette lives only in the panel of the sketch being edited
    for pal in tasks.findChildren(QtWidgets.QFrame, "FusionLookSketchPalette"):
        owner = _ancestor_of_class(pal.parentWidget(), ("QSint::ActionPanel", "Gui::TaskView::TaskPanel"))
        if not ctx.editing_sketch or owner is None or not _has_sketch_messages(owner):
            pal.hide()
            pal.setParent(None)
            pal.deleteLater()
    if ctx.editing_sketch:
        show_lists = P().GetBool("ShowSketchLists", False)
        for panel in tasks.findChildren(QtWidgets.QWidget):
            if _class(panel) not in ("QSint::ActionPanel", "Gui::TaskView::TaskPanel"):
                continue
            if not any(_class(c) == "SketcherGui::TaskSketcherMessages" for c in panel.children()):
                continue
            for w in panel.findChildren(QtWidgets.QWidget):
                if _class(w) in ("SketcherGui::TaskSketcherConstraints", "SketcherGui::TaskSketcherElements"):
                    if w.isVisible() != show_lists:
                        w.setVisible(show_lists)
            if panel.findChild(QtWidgets.QFrame, "FusionLookSketchPalette") is None and panel.layout() is not None:
                pal = SketchPalette()
                lay = panel.layout()
                idx = 1 if lay.count() > 1 else lay.count()
                try:
                    lay.insertWidget(idx, pal)
                except Exception:
                    lay.addWidget(pal)
            break

    # 2) idle: no empty dark panel on the canvas. Hiding it fought with FreeCAD's overlay
    # manager (it shows the panel again on many events) and made the panel blink.
    # So the panel is collapsed to nothing instead: whatever FreeCAD shows stays invisible.
    if ov is not None and not busy and not ctx.editing_sketch and ctx.design:
        if ov.maximumWidth() != 0 or ov.maximumHeight() != 0:
            ov.setMaximumSize(0, 0)
        return
    if not tasks.isVisible():
        return

    # 3) size: fixed width, height fitted to the content
    width = P().GetInt("DialogWidth", 330)
    areas = [a for a in tasks.findChildren(QtWidgets.QScrollArea) if a.isVisible() and a.widget() is not None
             and _ancestor_of_class(a.parentWidget(), ("QScrollArea",)) is None
             and not any(isinstance(x, QtWidgets.QScrollArea) for x in _parents(a.parentWidget(), tasks))]
    for a in areas:
        if a.horizontalScrollBarPolicy() != Qt.ScrollBarPolicy.ScrollBarAlwaysOff:
            a.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    if ov is not None and ov.isVisible() and ov.maximumHeight() == 0:
        # coming back from idle: give the panel room first, measure it on the next tick
        ov.setMaximumSize(width, 16777215)
        g = ov.geometry()
        par = ov.parentWidget()
        right = par.width() if par is not None else g.x() + g.width()
        ov.setGeometry(right - width, g.y(), width, 420)
        QtCore.QTimer.singleShot(60, lambda: manage_task_panel(mw, ctx))
        return
    if ov is not None and ov.isVisible():
        g = ov.geometry()
        par = ov.parentWidget()
        avail = (par.height() if par is not None else g.y() + g.height()) - g.y() - 60
        if areas:
            overhead = g.height() - sum(a.viewport().height() for a in areas)
            content = sum(max(a.widget().sizeHint().height(), a.widget().minimumSizeHint().height()) for a in areas)
            want_h = overhead + content + 4
        else:
            want_h = g.height()
        h = int(max(120, min(want_h, avail)))
        right = g.x() + g.width()
        # opaque like Fusion's command dialogs; the see-through mode re-sized the panel on hover
        _set_overlay_transparent(ov, False)
        _pin_overlay(ov, width, h)
        if abs(g.width() - width) > 2 or abs(g.height() - h) > 3:
            ov.setGeometry(right - width, g.y(), width, h)
    elif not in_overlay:
        try:
            if abs(tasks.width() - width) > 4 and mw.dockWidgetArea(tasks) != Qt.DockWidgetArea.NoDockWidgetArea:
                mw.resizeDocks([tasks], [width], Qt.Orientation.Horizontal)
        except Exception:
            pass


def manage_property_panel(mw):
    show = P().GetBool("ShowPropertyPanel", False)
    for w in mw.findChildren(QtWidgets.QWidget):
        if _class(w) == "Gui::PropertyView":
            if w.isVisible() != show:
                w.setVisible(show)


# ----------------------------------------------------------------------------------------
# Controller
# ----------------------------------------------------------------------------------------

class Controller(QtCore.QObject):
    def __init__(self):
        super(Controller, self).__init__()
        self.mw = Gui.getMainWindow()
        self.ctx = current_context()
        self._hidden = {}          # toolbar objectName -> True (global) / False (workbench)
        self._menubar_h = None

        self.bar = FusionBar(self)
        first = None
        best = None
        for tb in self.mw.findChildren(QtWidgets.QToolBar):
            if self.mw.toolBarArea(tb) != Qt.ToolBarArea.TopToolBarArea or tb.isFloating():
                continue
            k = (tb.y(), tb.x())
            if best is None or k < best:
                best, first = k, tb
        if first is not None:
            self.mw.insertToolBar(first, self.bar)
            self.mw.insertToolBarBreak(first)
        else:
            self.mw.addToolBar(Qt.ToolBarArea.TopToolBarArea, self.bar)

        self.picker = SketchPicker(self)
        self.dock = TimelineDock(self)
        self.mw.addDockWidget(Qt.DockWidgetArea.BottomDockWidgetArea, self.dock)
        self.grid = GroundGrid()

        self.mw.installEventFilter(self)
        self.timer = QtCore.QTimer(self)
        self.timer.setInterval(300)
        self.timer.timeout.connect(self.tick)
        self.timer.start()
        ensure_modules()
        if not P().GetBool("FirstRunDone", False) or (
                P().GetBool("PresetApplied", False) and P().GetInt("PresetVersion", 1) < PRESET_VERSION):
            P().SetBool("FirstRunDone", True)
            apply_preset(silent=True)
        self._check_theme()
        self.tick()

    def _check_theme(self):
        """UI theme switched light <-> dark: switch the canvas colours with it."""
        try:
            if P().GetBool("PresetApplied", False):
                dark = _theme_is_dark()
                if dark != P().GetBool("PresetDark", False):
                    apply_canvas_colors(dark)
        except Exception:
            pass

    # -- settings menu ------------------------------------------------------------------
    def settings_menu(self, parent):
        m = QtWidgets.QMenu(parent)

        def opt(title, key, default):
            a = m.addAction(title)
            a.setCheckable(True)
            a.setChecked(P().GetBool(key, default))
            a.toggled.connect(lambda on, k=key: P().SetBool(k, on))
            m.aboutToShow.connect(lambda a=a, k=key, d=default: a.setChecked(P().GetBool(k, d)))

        opt("Home screen instead of the start page", "ShowHome", True)
        opt("Fusion toolbar", "ShowToolbar", True)
        opt("Document tabs in the top bar", "TopBarTabs", True)
        opt("Browser floating over the canvas", "FloatingBrowser", True)
        opt("Timeline", "ShowTimeline", True)
        opt("Navigation bar in the canvas", "ShowNavBar", True)
        opt("Layout grid", "ShowGroundGrid", True)
        m.addSeparator()
        opt("Fusion mouse navigation", "FusionNavigation", True)
        opt("Reverse zoom direction", "ReverseZoom", False)
        fo = m.addAction("Free orbit (default: constrained, like Fusion)")
        fo.setCheckable(True)
        fo.setChecked(P().GetString("OrbitType", "constrained") == "free")
        fo.toggled.connect(lambda on: P().SetString("OrbitType", "free" if on else "constrained"))
        m.aboutToShow.connect(lambda a=fo: a.setChecked(P().GetString("OrbitType", "constrained") == "free"))
        opt("Marking menu (right click)", "MarkingMenu", True)
        opt("Fusion keyboard shortcuts", "FusionKeys", True)
        opt("Compact command dialogs", "CompactDialogs", True)
        opt("Property panel under the Browser", "ShowPropertyPanel", False)
        opt("FusionLook icons", "FusionIcons", True)
        m.addSeparator()
        opt("Hide classic toolbars", "HideClassicToolbars", True)
        opt("Hide classic menu bar (it stays under File)", "HideMenuBar", True)
        m.addSeparator()
        m.addAction("Apply Fusion mouse and colours", lambda: apply_preset())
        m.addAction("Restore my previous mouse and colours", revert_preset)
        m.addSeparator()
        m.addAction("Save Diagnostics Report...", lambda: save_diagnostics(True))
        m.addAction("FusionLook %s" % __version__).setEnabled(False)
        return m

    # -- event filter: give the classic toolbars back before FreeCAD saves its layout -----
    def eventFilter(self, obj, ev):
        try:
            if obj is self.mw and ev.type() == QtCore.QEvent.Type.Close:
                self._restore_toolbars(force_all=True)
                self._restore_menubar()
        except Exception:
            pass
        return False

    # -- periodic update ------------------------------------------------------------------
    def tick(self):
        # smooth navigation: nothing to do while a mouse button is held (orbit, pan, drag)
        try:
            if QtWidgets.QApplication.mouseButtons() != Qt.MouseButton.NoButton:
                return
        except Exception:
            pass
        # never while a document recomputes (FreeCAD can process events in the middle of a
        # recompute, and half-built shapes can make OpenCascade hang) or from inside a tick
        if getattr(self, "_in_tick", False):
            return
        try:
            if any(getattr(d, "Recomputing", False) for d in App.listDocuments().values()):
                return
        except Exception:
            pass
        self._in_tick = True
        try:
            self._tick()
        finally:
            self._in_tick = False

    def _tick(self):
        try:
            ctx = current_context()
            self.ctx = ctx
        except Exception:
            return
        self._n = getattr(self, "_n", 0) + 1
        # M belongs to Move/Copy, except while a Sketcher tool runs (there M switches the tool's mode)
        try:
            a = _fl_actions.get("fl:MoveCopy")
            if a is not None:
                want = not (ctx.editing_sketch and _sketch_tool_active())
                if a.isEnabled() != want:
                    a.setEnabled(want)
        except Exception:
            pass
        # the "make sure" housekeeping (toolbars, panels, navigators...) runs on every third tick,
        # or at once when the context changes
        sig = (ctx.key(), len(App.listDocuments()))
        heavy = self._n % 3 == 0 or sig != getattr(self, "_heavy_sig", None)
        self._heavy_sig = sig
        if not ctx.editing_sketch:
            try:
                SketchSnapper.sync_native(None, False)
                _snapper.forget_targets()
            except Exception:
                pass
        else:
            try:
                sk = SketchSnapper.sketch_in_edit()
                key = (sk.Document.Name, sk.Name) if sk is not None else None
                done = self.__dict__.setdefault("_projected", set())
                if key is not None and key not in done:
                    done.add(key)
                    auto_project_face(sk)
            except Exception:
                warn_exc("auto project")
        try:
            _region_picker.tick()
        except Exception:
            warn_exc("profiles")
        try:
            self._manage_home()
        except Exception:
            warn_exc("home")
        try:
            self._manage_browser()
        except Exception:
            warn_exc("browser")
        show_bar = P().GetBool("ShowToolbar", True)
        try:
            if self.bar.isVisible() != show_bar:
                self.bar.setVisible(show_bar)
            if show_bar:
                self.bar.update_context(ctx)
        except Exception:
            warn_exc("toolbar")
        try:
            if heavy:
                self._manage_toolbars(ctx, show_bar)
                self._manage_menubar(show_bar)
        except Exception:
            warn_exc("classic toolbars")
        try:
            show_tl = P().GetBool("ShowTimeline", True)
            if self.dock.isVisible() != show_tl:
                self.dock.setVisible(show_tl)
            if show_tl:
                self.dock.panel.refresh()
        except Exception:
            warn_exc("timeline")
        if heavy:
            update_synth_actions()
        icons_on = P().GetBool("FusionIcons", True)
        if icons_on != getattr(self, "_icons_on", icons_on):
            _proxy_cache.clear()
            del _proxies[:]
            for k, a in _fl_actions.items():
                a.setIcon(nice_icon(k, cmd_icon(FL_FALLBACK.get(k, "")) if k in FL_FALLBACK else make_icon("gear")))
            self.bar.rebuild()
            self.dock.panel._icon_cache.clear()
            self.dock.panel._sig = None
        self._icons_on = icons_on
        try:
            sync_actions(ctx)
            if heavy:
                watch_overlays(self.mw)
            manage_task_panel(self.mw, ctx)
            if heavy:
                manage_property_panel(self.mw)
            if _manip is not None:
                _manip.update()
            key = (ctx.key(), P().GetBool("FusionKeys", True))
            if key != getattr(self, "_keys_ctx", None):
                self._keys_ctx = key
                if key[1]:
                    apply_keymap()
                else:
                    revert_keymap()
            if key[1] and self._n % 10 == 0:
                resolve_key_conflicts(self.mw)
            if self._n % 10 == 5:
                self._check_theme()
            if self._n % 5 == 2:
                install_clip_keys(self.mw)
            self._manage_nav_indicator()
        except Exception:
            warn_exc("fusion extras")
        try:
            if heavy:
                self._manage_window_bits(show_bar)
                if _analysis.mode is not None:
                    _analysis.refresh()
        except Exception:
            warn_exc("window")
        try:
            self.grid.update(ctx)
        except Exception:
            warn_exc("grid")
        try:
            if heavy:
                self._manage_navbars()
                attach_navigators(self.mw)
        except Exception:
            warn_exc("navbar")

    # Classic toolbars are "collapsed" to zero size instead of hidden: FreeCAD then keeps
    # its own visibility bookkeeping untouched and every shortcut keeps working.
    def _toolbars_in_areas(self):
        for tb in self.mw.findChildren(QtWidgets.QToolBar):
            if tb is self.bar:
                continue
            area = self.mw.toolBarArea(tb)
            if area == Qt.ToolBarArea.NoToolBarArea or tb.isFloating():
                continue
            yield tb, area

    def _manage_toolbars(self, ctx, show_bar):
        hide = show_bar and ctx.design and P().GetBool("HideClassicToolbars", True)
        if not hide:
            self._restore_toolbars()
            return
        for tb, area in self._toolbars_in_areas():
            if tb.property("flCollapsed"):
                continue
            tb.setProperty("flCollapsed", True)
            tb.setProperty("flMaxH", tb.maximumHeight())
            tb.setProperty("flMaxW", tb.maximumWidth())
            tb.setMaximumSize(0, 0)
            self._hidden[tb.objectName()] = True

    def _restore_toolbars(self, force_all=False):
        if not self._hidden:
            return
        for tb in self.mw.findChildren(QtWidgets.QToolBar):
            if tb.property("flCollapsed"):
                tb.setMaximumHeight(tb.property("flMaxH") or 16777215)
                tb.setMaximumWidth(tb.property("flMaxW") or 16777215)
                tb.setProperty("flCollapsed", False)
        self._hidden.clear()

    def _manage_menubar(self, show_bar):
        mb = self.mw.menuBar()
        hide = show_bar and P().GetBool("HideMenuBar", True)
        if hide:
            # Keep the menu bar "visible" for Qt (so all shortcuts keep working) but 0 px tall.
            if self._menubar_h is None:
                self._menubar_h = mb.maximumHeight()
                mb.setMaximumHeight(0)
        else:
            self._restore_menubar()

    def _restore_menubar(self):
        if self._menubar_h is not None:
            self.mw.menuBar().setMaximumHeight(self._menubar_h)
            self._menubar_h = None

    def _manage_window_bits(self, on):
        """Document tabs above the canvas and the model tree titled BROWSER, as in Fusion."""
        for area in self.mw.findChildren(QtWidgets.QMdiArea):
            if on:
                if area.property("flTabPos") is None:
                    area.setProperty("flTabPos", int(area.tabPosition().value)
                                     if hasattr(area.tabPosition(), "value") else int(area.tabPosition()))
                if area.tabPosition() != QtWidgets.QTabWidget.TabPosition.North:
                    area.setTabPosition(QtWidgets.QTabWidget.TabPosition.North)
            elif area.property("flTabPos") is not None:
                area.setTabPosition(QtWidgets.QTabWidget.TabPosition(area.property("flTabPos")))
                area.setProperty("flTabPos", None)
        top_tabs = on and P().GetBool("TopBarTabs", True)
        for area in self.mw.findChildren(QtWidgets.QMdiArea):
            bar = area.findChild(QtWidgets.QTabBar)
            if bar is None:
                continue
            if top_tabs:
                if bar.property("flMaxH") is None:
                    bar.setProperty("flMaxH", bar.maximumHeight())
                    bar.setProperty("flQss", bar.styleSheet())
                    # QMdiArea keeps a margin as tall as the tab bar's size hint: make that 0
                    bar.setStyleSheet("QTabBar::tab { height: 0px; min-height: 0px; max-height: 0px; padding: 0px;"
                                      " margin: 0px; border: none; font-size: 1px; }")
                    _refresh_mdi_tabs(area)
                if bar.maximumHeight() != 0:
                    bar.setMaximumHeight(0)
            elif bar.property("flMaxH") is not None:
                bar.setMaximumHeight(int(bar.property("flMaxH")))
                bar.setStyleSheet(bar.property("flQss") or "")
                bar.setProperty("flMaxH", None)
                _refresh_mdi_tabs(area)
        try:
            self.bar.doc_tabs.setVisible(top_tabs)
            if top_tabs:
                self.bar.doc_tabs.sync()
        except Exception:
            pass
        if on and not top_tabs:
            self._fix_tabs()
        for dock in self.mw.findChildren(QtWidgets.QDockWidget):
            name = dock.objectName()
            if name not in ("Model", "Tree view", "Combo View", "ComboView", "TreeView"):
                continue
            if on:
                if dock.property("flTitle") is None:
                    dock.setProperty("flTitle", dock.windowTitle())
                if dock.windowTitle() != "BROWSER":
                    dock.setWindowTitle("BROWSER")
            elif dock.property("flTitle") is not None:
                dock.setWindowTitle(dock.property("flTitle"))
                dock.setProperty("flTitle", None)

    def _manage_browser(self):
        """Browser floating over the canvas (Fusion): the model tree lives in FreeCAD's left
        overlay, see-through, about 250 px wide and only as tall as its content."""
        want = P().GetBool("FloatingBrowser", True) and P().GetBool("ShowToolbar", True)
        tree = find_dock(self.mw, ("Model", "Tree view", "Combo View", "ComboView", "TreeView"))
        if tree is None:
            return
        in_ov = _class(tree.parentWidget()) == "Gui::OverlaySplitter"
        if want != in_ov and tree.isVisible() and getattr(self, "_browser_tries", 0) < 3:
            self._browser_tries = getattr(self, "_browser_tries", 0) + 1
            tw = tree.findChild(QtWidgets.QTreeWidget) or tree.widget()
            prev = QtWidgets.QApplication.focusWidget()
            try:
                tw.setFocus()
                log_event("browser -> overlay toggle")
                Gui.runCommand("Std_DockOverlayToggle")
            finally:
                if prev is not None and prev is not tw:
                    try:
                        prev.setFocus()
                    except Exception:
                        pass
            return
        if want == in_ov:
            self._browser_tries = 0
        if not (want and in_ov):
            return
        ov = self.mw.findChild(QtWidgets.QWidget, "OverlayLeft")
        if ov is None or not ov.isVisible():
            return
        tw = tree.findChild(QtWidgets.QTreeWidget)
        rows = 0
        rowh = 20
        if tw is not None:
            idx = tw.model().index(0, 0)
            while idx.isValid() and rows < 400:       # indexBelow walks the expanded rows only
                rows += 1
                if rows == 1:
                    rowh = max(16, tw.visualRect(idx).height() or 20)
                idx = tw.indexBelow(idx)
        par = ov.parentWidget()
        avail = (par.height() if par is not None else 800) - ov.y() - 40
        w = P().GetInt("BrowserWidth", 250)
        h = int(max(160, min(avail * 0.75, rows * rowh + 70)))
        # only when our target changes: re-applying every tick made FreeCAD's overlay manager
        # re-layout (and flash the task panel on the right)
        target = (w, int(h / 10))
        if target == getattr(self, "_browser_target", None):
            return
        self._browser_target = target
        _set_overlay_transparent(ov, True)
        _pin_overlay(ov, w, h)
        g = ov.geometry()
        if abs(g.width() - w) > 2 or abs(g.height() - h) > 6:
            ov.setGeometry(g.x(), g.y(), w, h)

    def _manage_home(self):
        """Home instead of FreeCAD's start page: shown while no design is open, hidden as soon
        as one is created or opened."""
        on = P().GetBool("ShowHome", True)
        n = len(App.listDocuments())
        prev = getattr(self, "_ndocs", None)
        self._ndocs = n
        if not on:
            if _home is not None and _home.isVisible():
                show_home(False)
            if not getattr(self, "_start_restored", False):
                self._start_restored = True
                App.ParamGet("User parameter:BaseApp/Preferences/Mod/Start").SetBool("ShowOnStartup", True)
            return
        self._start_restored = False
        # FreeCAD's own start page is not opened any more (it would sit under Home). It is never
        # closed from here: closing it while it initialises crashes FreeCAD 1.1.
        sp = App.ParamGet("User parameter:BaseApp/Preferences/Mod/Start")
        if sp.GetBool("ShowOnStartup", True):
            sp.SetBool("ShowOnStartup", False)
        if n == 0 and (prev is None or prev > 0 or _home is None or not _home.isVisible()):
            show_home(True)               # no design open: never leave an empty window
        elif n > (prev or 0) and _home is not None and _home.isVisible():
            show_home(False)
        if _home is not None and _home.isVisible():
            _home.place()

    def _fix_tabs(self):
        """Document tabs like Fusion: just the name, with * while there are unsaved changes
        ("Bracket*" instead of "Bracket : 1*")."""
        import re
        for area in self.mw.findChildren(QtWidgets.QMdiArea):
            bar = area.findChild(QtWidgets.QTabBar)
            if bar is None:
                continue
            subs = area.subWindowList(QtWidgets.QMdiArea.WindowOrder.CreationOrder)
            if len(subs) != bar.count():
                continue
            bases = []
            parsed = []
            for sub in subs:
                t = sub.windowTitle().replace("[*]", "")
                m = re.match(r"^(.*) : (\d+)$", t)
                parsed.append((m.group(1), m.group(2)) if m else (t, None))
                bases.append(parsed[-1][0])
            for i, sub in enumerate(subs):
                base, num = parsed[i]
                label = base if (num is None or bases.count(base) == 1) else "%s : %s" % (base, num)
                modified = sub.isWindowModified() or (sub.widget() is not None and sub.widget().isWindowModified())
                if modified:
                    label += "*"
                if bar.tabText(i) != label:
                    bar.setTabText(i, label)
                if not sub.property("flTabHook"):
                    sub.setProperty("flTabHook", True)
                    try:
                        sub.windowTitleChanged.connect(lambda *_: QtCore.QTimer.singleShot(0, self._fix_tabs))
                    except Exception:
                        pass

    def _manage_nav_indicator(self):
        """The status bar names the navigation style; with FusionLook navigation on it is Fusion's."""
        btn = getattr(self, "_nav_ind", None)
        if btn is None:
            btn = self.mw.statusBar().findChild(QtWidgets.QWidget, "NavigationIndicator")
            self._nav_ind = btn
        if btn is None or not hasattr(btn, "setText"):
            return
        if P().GetBool("FusionNavigation", True):
            if btn.text().strip() != "Fusion":
                btn.setText("Fusion  ")
                btn.setToolTip("FusionLook navigation: middle button pans, Shift + middle button orbits,"
                               " wheel zooms at the cursor.\nThe menu picks FreeCAD's fallback style.")
        elif btn.text().strip() == "Fusion":
            st = App.ParamGet("User parameter:BaseApp/Preferences/View").GetString("NavigationStyle", "")
            btn.setText(st.split("::")[-1].replace("NavigationStyle", "") + "  ")

    def _manage_navbars(self):
        show = P().GetBool("ShowNavBar", True)
        areas = self.mw.findChildren(QtWidgets.QMdiArea)
        for area in areas:
            for sub in area.subWindowList():
                w = sub.widget()
                if w is None:
                    continue
                try:
                    cls = w.metaObject().className()
                except Exception:
                    cls = ""
                if "View3DInventor" not in cls:
                    continue
                nb = w.findChild(QtWidgets.QFrame, "FusionLookNavBar")
                if nb is None:
                    if not show:
                        continue
                    nb = NavBar(w)
                if show:
                    nb.place()
                elif nb.isVisible():
                    nb.hide()


_controller = None


def start():
    global _controller
    if _controller is not None:
        return _controller
    try:
        _controller = Controller()
        App.Console.PrintLog("FusionLook %s started\n" % __version__)
    except Exception:
        App.Console.PrintError("FusionLook failed:\n%s\n" % traceback.format_exc())
    return _controller
