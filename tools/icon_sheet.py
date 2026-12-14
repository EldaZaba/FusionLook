# -*- coding: utf-8 -*-
"""Render every FusionLook icon into one PNG sheet (docs/icons.png).

Run with any Python that has PySide6 (FreeCAD's own works):
    QT_QPA_PLATFORM=offscreen python tools/icon_sheet.py [out.png] [dark]
"""

import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

try:
    from PySide6 import QtCore, QtGui
except ImportError:
    from PySide2 import QtCore, QtGui

app = QtGui.QGuiApplication.instance() or QtGui.QGuiApplication(sys.argv[:1])

import FusionLookIcons as I  # noqa: E402


def names():
    src = open(I.__file__, encoding="utf-8").read()
    body = src[src.index("def _draw("):src.index("_cache = {}")]
    found = re.findall(r'name == "(\w+)"', body)
    for tup in re.findall(r"name in \(([^)]*)\)", body):
        found += re.findall(r'"(\w+)"', tup)
    out = []
    for n in found:
        if n not in out and I.icon(n, 48) is not None:
            out.append(n)
    return sorted(out)


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(HERE), "docs", "icons.png")
    dark = len(sys.argv) > 2 and sys.argv[2] == "dark"
    ns = names()
    cols, cw, ch, isz = 10, 118, 92, 48
    rows = (len(ns) + cols - 1) // cols
    img = QtGui.QImage(cols * cw + 16, rows * ch + 16, QtGui.QImage.Format.Format_ARGB32)
    img.fill(QtGui.QColor(30, 31, 34) if dark else QtGui.QColor(246, 248, 250))
    p = QtGui.QPainter(img)
    p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
    f = p.font()
    f.setPixelSize(11)
    p.setFont(f)
    p.setPen(QtGui.QColor(200, 204, 210) if dark else QtGui.QColor(70, 76, 84))
    for i, n in enumerate(ns):
        x = 8 + (i % cols) * cw
        y = 8 + (i // cols) * ch
        pm = I.icon(n, isz).pixmap(isz, isz)
        p.drawPixmap(x + (cw - isz) // 2, y + 6, pm)
        r = QtCore.QRect(x, y + isz + 12, cw, 18)
        txt = p.fontMetrics().elidedText(n, QtCore.Qt.TextElideMode.ElideRight, cw - 6)
        p.drawText(r, QtCore.Qt.AlignmentFlag.AlignHCenter | QtCore.Qt.AlignmentFlag.AlignTop, txt)
    p.end()
    img.save(out)
    print("saved", out, len(ns), "icons")


if __name__ == "__main__":
    main()
