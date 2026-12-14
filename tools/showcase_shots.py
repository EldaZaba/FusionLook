# -*- coding: utf-8 -*-
"""Builds the showcase model and takes the README screenshots.

Run as a FreeCAD macro (FusionLook installed):  freecad tools/showcase_shots.py
Images go to $FL_SHOTS_DIR (default: docs/ next to this file).  License: MIT.
"""
import os
import traceback

import FreeCAD as App
import FreeCADGui as Gui
from PySide6 import QtCore, QtGui, QtWidgets
from PySide6.QtTest import QTest

HERE = os.environ.get("FL_TOOLS") or (os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals()
                                      else os.getcwd())
OUT = os.environ.get("FL_SHOTS_DIR") or os.path.join(os.path.dirname(HERE), "docs")
SAVE = os.environ.get("FL_SHOTS_FCSTD") or os.path.join(OUT, "FPV_Frame_3in.FCStd")
PREFIX = os.environ.get("FL_SHOTS_PREFIX", "")
W, H = int(os.environ.get("FL_SHOTS_W", "1600")), int(os.environ.get("FL_SHOTS_H", "1000"))
os.makedirs(OUT, exist_ok=True)
LOG = open(os.path.join(OUT, "shots.log"), "w")
V = App.Vector


def L(*a):
    LOG.write(" ".join(str(x) for x in a) + "\n")
    LOG.flush()


def mw():
    return Gui.getMainWindow()


def FL():
    import FusionLookGui
    return FusionLookGui


def shot(name, crop=None):
    QtWidgets.QApplication.processEvents()
    scr = QtGui.QGuiApplication.primaryScreen()
    pm = scr.grabWindow(0)
    g = mw().frameGeometry()
    pm = pm.copy(g)
    if crop is not None:
        pm = pm.copy(crop)
    path = os.path.join(OUT, PREFIX + name + ".png")
    pm.save(path)
    L("saved", path, pm.width(), pm.height())


def view():
    return Gui.ActiveDocument.ActiveView


def screen_of(pt):
    v = view()
    vp = v.graphicsView().viewport()
    x, y = v.getPointOnViewport(pt)
    r = vp.devicePixelRatioF()
    return vp, QtCore.QPoint(int(round(x / r)), int(round(vp.height() - y / r)))


def set_camera(direction=(-0.62, -0.78, -0.55), up=(0, 0, 1), fit=True, zoom=None):
    """Orthographic look along `direction`; fit; optional zoom factor (<1 = closer)."""
    from pivy import coin
    v = view()
    cam = v.getCameraNode()
    d = coin.SbVec3f(*direction)
    d.normalize()
    rot = coin.SbRotation(coin.SbVec3f(0, 0, -1), d)
    upv = rot.multVec(coin.SbVec3f(0, 1, 0))
    want = coin.SbVec3f(*up)
    # roll the camera so that "up" stays up
    proj = want - d * want.dot(d)
    proj.normalize()
    roll = coin.SbRotation(upv, proj)
    cam.orientation.setValue(rot * roll)
    if fit:
        v.fitAll()
    if zoom and hasattr(cam, "height"):
        cam.height.setValue(cam.height.getValue() * zoom)


steps = []


def step(fn):
    steps.append(fn)
    return fn


st = {}


@step
def s_setup():
    m = mw()
    m.setGeometry(0, 0, W, H)
    m.show()
    FL().show_home(False)
    exec(open(os.path.join(HERE, "showcase_model.py")).read(), globals())
    doc = build()                                          # noqa: F821 (from showcase_model)
    st["doc"] = doc
    Gui.activateWorkbench("PartDesignWorkbench")
    try:
        Gui.ActiveDocument.ActiveView.setActiveObject("pdbody", doc.getObject("Frame"))
    except Exception:
        pass
    for o in doc.Objects:
        if o.isDerivedFrom("App::Origin"):
            o.ViewObject.Visibility = False


def _save():
    doc = st["doc"]
    try:
        App.ParamGet("User parameter:BaseApp/Preferences/Document").SetBool("SaveThumbnail", True)
        doc.saveAs(SAVE)
        g = App.ParamGet("User parameter:BaseApp/Preferences/RecentFiles")
        g.SetString("MRU0", SAVE)
        g.SetInt("RecentFiles", max(1, g.GetInt("RecentFiles", 0)))
    except Exception:
        L("save failed", traceback.format_exc())


@step
def s_hero():
    set_camera(direction=(-0.55, -0.72, -0.42), zoom=0.62)
    Gui.Selection.clearSelection()
    tree = [w for w in mw().findChildren(QtWidgets.QTreeWidget) if FL()._class(w) == "Gui::TreeWidget"]
    if tree:
        tree[0].collapseAll()
        tree[0].expandToDepth(0)
    shot("hero")
    _save()


@step
def s_timeline():
    g = mw().geometry()
    dock = FL()._controller.dock
    r = dock.geometry()
    shot("timeline", QtCore.QRect(0, r.y() - 4, min(g.width(), 900), r.height() + 8))


def _move(vp, q):
    ev = QtGui.QMouseEvent(QtCore.QEvent.Type.MouseMove, QtCore.QPointF(q), QtCore.QPointF(vp.mapToGlobal(q)),
                           QtCore.Qt.MouseButton.NoButton, QtCore.Qt.MouseButton.NoButton,
                           QtCore.Qt.KeyboardModifier.NoModifier)
    QtWidgets.QApplication.sendEvent(vp, ev)


@step
def s_sketch_start():
    doc = st["doc"]
    doc.getObject("Props").ViewObject.Visibility = False
    tp = doc.getObject("TopPlate")
    tip = tp.Tip
    face = [i for i, f in enumerate(tip.Shape.Faces) if abs(f.CenterOfMass.z - 25) < 1e-6 and f.Area > 400][0]
    sk = tp.newObject("Sketcher::SketchObject", "BatterySketch")
    sk.AttachmentSupport = (tip, ["Face%d" % (face + 1)])
    sk.MapMode = "FlatFace"
    doc.recompute()
    st["sk"] = sk
    Gui.ActiveDocument.setEdit(sk.Name)


@step
def s_sketch_draw():
    import Part
    sk = st["sk"]
    sk.addGeometry(Part.LineSegment(V(-16, 12, 0), V(16, 12, 0)))      # across the plate: two profiles
    sk.addGeometry(Part.Circle(V(0, -15, 0), V(0, 0, 1), 3))
    st["doc"].recompute()
    Gui.runCommand("Sketcher_CreateLine", 0)


@step
def s_sketch_hover():
    gpl = st["sk"].getGlobalPlacement()
    vp, q = screen_of(gpl.multVec(V(16, -22, 0)))
    QTest.mouseMove(vp, q + QtCore.QPoint(6, -5))
    for k in range(3):
        _move(vp, q + QtCore.QPoint(6 - k, -5 + k))
        QtWidgets.QApplication.processEvents()
    shot("sketch")


@step
def s_sketch_end():
    QTest.keyClick(view().graphicsView(), QtCore.Qt.Key.Key_Escape)
    QtWidgets.QApplication.processEvents()
    Gui.ActiveDocument.resetEdit()
    sk = st["sk"]
    sk.ViewObject.Visibility = True
    st["doc"].getObject("Props").ViewObject.Visibility = True


@step
def s_profile_pick():
    set_camera(direction=(-0.45, -0.6, -0.66), zoom=0.55)
    view().getCameraNode()
    sk = st["sk"]
    gpl = sk.getGlobalPlacement()
    vp, q = screen_of(gpl.multVec(V(0, 17, 0)))                      # the strip beyond the line
    QTest.mouseMove(vp, q)
    QTest.mouseClick(vp, QtCore.Qt.MouseButton.LeftButton, QtCore.Qt.KeyboardModifier.NoModifier, q)
    QtWidgets.QApplication.processEvents()
    FL().start_extrude()


@step
def s_extrude():
    p = FL()._extrude_panel[0]
    if p is not None:
        p.distance.setValue(6.0)
        p.build()
    QtWidgets.QApplication.processEvents()
    shot("extrude")


@step
def s_extrude_ok():
    p = FL()._extrude_panel[0]
    if p is not None:
        p.reject()


@step
def s_tidy():
    doc = st["doc"]
    try:
        doc.getObject("TopPlate").removeObject(st["sk"])
        doc.removeObject(st["sk"].Name)
    except Exception:
        L("tidy", traceback.format_exc())
    doc.recompute()
    Gui.Selection.clearSelection()
    tree = [w for w in mw().findChildren(QtWidgets.QTreeWidget) if FL()._class(w) == "Gui::TreeWidget"]
    if tree:
        tree[0].collapseAll()
        tree[0].expandToDepth(0)


@step
def s_marking():
    set_camera(direction=(-0.55, -0.72, -0.42), zoom=0.62)
    vp = view().graphicsView().viewport()
    c = QtCore.QPoint(vp.width() // 2 + 160, vp.height() // 2 + 40)
    QTest.mousePress(vp, QtCore.Qt.MouseButton.RightButton, QtCore.Qt.KeyboardModifier.NoModifier, c)
    QTest.mouseRelease(vp, QtCore.Qt.MouseButton.RightButton, QtCore.Qt.KeyboardModifier.NoModifier, c)
    QtWidgets.QApplication.processEvents()


@step
def s_marking_shot():
    menus = [w for w in QtWidgets.QApplication.topLevelWidgets() if w.isVisible() and type(w).__name__ == "MarkingMenu"]
    if menus:
        m = menus[0]
        top = m.grab()
        m.setVisible(False)
        QtWidgets.QApplication.processEvents()
        QtCore.QThread.msleep(150)
        QtWidgets.QApplication.processEvents()
        base = QtGui.QGuiApplication.primaryScreen().grabWindow(0).copy(mw().frameGeometry())
        p = QtGui.QPainter(base)
        p.drawPixmap(m.frameGeometry().topLeft() - mw().frameGeometry().topLeft(), top)
        p.end()
        base.save(os.path.join(OUT, PREFIX + "marking-menu.png"))
        L("saved marking-menu (composited)", m.objectName())
        m.close()
    else:
        shot("marking-menu")
    QTest.keyClick(QtWidgets.QApplication.focusWidget() or mw(), QtCore.Qt.Key.Key_Escape)
    for w in QtWidgets.QApplication.topLevelWidgets():
        if w.isVisible() and w is not mw() and "Marking" in type(w).__name__:
            w.close()


@step
def s_zebra():
    doc = st["doc"]
    for n in ("Props", "TopPlate", "CameraMount"):
        doc.getObject(n).ViewObject.Visibility = False
    set_camera(direction=(-0.5, -0.7, -0.5), zoom=0.7)
    FL().fl_action("fl:Zebra").setChecked(True)
    QtWidgets.QApplication.processEvents()
    shot("zebra")
    FL().fl_action("fl:Zebra").setChecked(False)
    for n in ("Props", "TopPlate", "CameraMount"):
        doc.getObject(n).ViewObject.Visibility = True


@step
def s_curvature():
    doc = st["doc"]
    doc.getObject("Props").ViewObject.Visibility = False
    set_camera(direction=(-0.55, -0.65, -0.52), zoom=0.75)
    FL().fl_action("fl:Curvature").setChecked(True)
    QtWidgets.QApplication.processEvents()
    Gui.ActiveDocument.ActiveView.redraw()


@step
def s_curvature_shot():
    shot("curvature")
    FL().fl_action("fl:Curvature").setChecked(False)
    st["doc"].getObject("Props").ViewObject.Visibility = True


@step
def s_export():
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(st["doc"].Name, "Frame")
    QtCore.QTimer.singleShot(1200, lambda: (shot("export"), _close_dialogs()))
    FL().open_export_dialog()


def _close_dialogs():
    for w in QtWidgets.QApplication.topLevelWidgets():
        if isinstance(w, QtWidgets.QDialog) and w.isVisible():
            w.reject()


@step
def s_toolbox():
    _close_dialogs()
    Gui.Selection.clearSelection()
    vp = view().graphicsView()
    vp.setFocus()
    QTest.keyClick(vp, QtCore.Qt.Key.Key_S)
    QtWidgets.QApplication.processEvents()
    QtCore.QTimer.singleShot(400, lambda: shot("toolbox"))


@step
def s_home():
    QTest.keyClick(QtWidgets.QApplication.focusWidget() or mw(), QtCore.Qt.Key.Key_Escape)
    doc = st["doc"]
    try:
        doc.save()
    except Exception:
        pass
    App.closeDocument(doc.Name)


@step
def s_home_shot():
    shot("home")


@step
def s_done():
    L("done")
    QtWidgets.QApplication.instance().quit()


def runner(i=0):
    if i >= len(steps):
        return
    L("== step", steps[i].__name__)
    try:
        steps[i]()
    except Exception:
        L("STEP EXC", traceback.format_exc())
    QtCore.QTimer.singleShot(2200, lambda: runner(i + 1))


QtCore.QTimer.singleShot(4000, runner)
