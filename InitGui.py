# FusionLook - Fusion-style interface for FreeCAD (toolbar, timeline, layout grid).
# FreeCAD executes this file at GUI start-up. Everything lives in FusionLookGui.py
# and starts once the main window and the event loop are up.
# (No helper functions here on purpose: FreeCAD exec()s this file inside a function,
#  so module-level names would not be visible from a callback.)

try:
    from PySide import QtCore  # FreeCAD's PySide shim (Qt5 or Qt6)
except ImportError:
    from PySide6 import QtCore

QtCore.QTimer.singleShot(1200, lambda: __import__("FusionLookGui").start())
