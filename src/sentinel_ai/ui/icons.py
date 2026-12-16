"""Crisp vector icon renderer using QPainter for consistent HiDPI iconography."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap


def make_icon(name: str, color: str = "#CBD5E1", size: int = 20) -> QIcon:
    """Draw a crisp geometric vector icon on a transparent 2x HiDPI pixmap."""
    scale = 2
    px = size * scale
    pixmap = QPixmap(px, px)
    pixmap.fill(Qt.GlobalColor.transparent)

    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.scale(scale, scale)

    c = QColor(color)
    pen = QPen(c, 1.7, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)

    _draw_glyph(painter, name, size, c)
    painter.end()

    icon = QIcon()
    icon.addPixmap(pixmap)
    return icon


def make_brand_pixmap(size: int = 34) -> QPixmap:
    """Render the SENTINEL AI tactical shield/eye emblem."""
    scale = 2
    pixmap = QPixmap(size * scale, size * scale)
    pixmap.fill(Qt.GlobalColor.transparent)

    p = QPainter(pixmap)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.scale(scale, scale)

    # Outer shield
    shield = QPainterPath()
    shield.moveTo(size * 0.5, size * 0.08)
    shield.lineTo(size * 0.88, size * 0.24)
    shield.lineTo(size * 0.82, size * 0.64)
    shield.quadTo(size * 0.68, size * 0.85, size * 0.5, size * 0.93)
    shield.quadTo(size * 0.32, size * 0.85, size * 0.18, size * 0.64)
    shield.lineTo(size * 0.12, size * 0.24)
    shield.closeSubpath()

    p.setPen(QPen(QColor("#8B5CF6"), 2.0))
    p.setBrush(QColor(139, 92, 246, 38))
    p.drawPath(shield)

    # Inner electric-blue diamond/crosshair core
    p.setPen(QPen(QColor("#38BDF8"), 1.8))
    p.setBrush(QColor("#38BDF8"))
    cx, cy = size * 0.5, size * 0.49
    p.drawEllipse(QPointF(cx, cy), size * 0.10, size * 0.10)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawLine(QPointF(cx, cy - size * 0.20), QPointF(cx, cy - size * 0.13))
    p.drawLine(QPointF(cx, cy + size * 0.13), QPointF(cx, cy + size * 0.20))
    p.drawLine(QPointF(cx - size * 0.20, cy), QPointF(cx - size * 0.13, cy))
    p.drawLine(QPointF(cx + size * 0.13, cy), QPointF(cx + size * 0.20, cy))

    p.end()
    pixmap.setDevicePixelRatio(scale)
    return pixmap


def _draw_glyph(p: QPainter, name: str, s: int, color: QColor) -> None:
    m = 3.0
    w = s - 2 * m
    if name == "dashboard":
        p.drawRoundedRect(QRectF(m, m, w * 0.44, w * 0.44), 2, 2)
        p.drawRoundedRect(QRectF(m + w * 0.56, m, w * 0.44, w * 0.44), 2, 2)
        p.drawRoundedRect(QRectF(m, m + w * 0.56, w * 0.44, w * 0.44), 2, 2)
        p.drawRoundedRect(QRectF(m + w * 0.56, m + w * 0.56, w * 0.44, w * 0.44), 2, 2)
    elif name == "record":
        p.drawEllipse(QRectF(m, m, w, w))
        p.setBrush(color)
        p.drawEllipse(QPointF(s / 2, s / 2), w * 0.22, w * 0.22)
    elif name == "stop":
        p.setBrush(color)
        p.drawRoundedRect(QRectF(s * 0.28, s * 0.28, s * 0.44, s * 0.44), 2, 2)
    elif name == "analysis":
        p.drawRoundedRect(QRectF(m, m, w, w), 2.5, 2.5)
        p.drawLine(QPointF(m + w * 0.25, m + w * 0.72), QPointF(m + w * 0.25, m + w * 0.48))
        p.drawLine(QPointF(m + w * 0.50, m + w * 0.72), QPointF(m + w * 0.50, m + w * 0.28))
        p.drawLine(QPointF(m + w * 0.75, m + w * 0.72), QPointF(m + w * 0.75, m + w * 0.40))
    elif name == "coaching":
        p.drawArc(QRectF(m + 1, m + 1, w - 2, w - 2), 0, 180 * 16)
        p.drawRoundedRect(QRectF(m, s * 0.48, 3.5, 6), 1.5, 1.5)
        p.drawRoundedRect(QRectF(s - m - 3.5, s * 0.48, 3.5, 6), 1.5, 1.5)
    elif name == "profile":
        p.drawEllipse(QPointF(s / 2, s * 0.36), w * 0.22, w * 0.22)
        path = QPainterPath()
        path.moveTo(m + 1, s - m)
        path.quadTo(s / 2, s * 0.55, s - m - 1, s - m)
        p.drawPath(path)
    elif name == "competitive":
        shield = QPainterPath()
        shield.moveTo(s * 0.50, m)
        shield.lineTo(s - m - 1, m + w * 0.20)
        shield.lineTo(s - m - 2, m + w * 0.62)
        shield.quadTo(s * 0.50, s - m, s * 0.50, s - m)
        shield.quadTo(s * 0.50, s - m, m + 2, m + w * 0.62)
        shield.lineTo(m + 1, m + w * 0.20)
        shield.closeSubpath()
        p.drawPath(shield)
        p.drawLine(QPointF(s * 0.36, s * 0.50), QPointF(s * 0.50, s * 0.36))
        p.drawLine(QPointF(s * 0.50, s * 0.36), QPointF(s * 0.64, s * 0.50))
    elif name == "history":
        p.drawEllipse(QRectF(m, m, w, w))
        p.drawLine(QPointF(s / 2, m + w * 0.24), QPointF(s / 2, s / 2))
        p.drawLine(QPointF(s / 2, s / 2), QPointF(s / 2 + w * 0.22, s / 2 + w * 0.14))
    elif name == "settings":
        p.drawEllipse(QPointF(s / 2, s / 2), w * 0.18, w * 0.18)
        p.drawEllipse(QPointF(s / 2, s / 2), w * 0.42, w * 0.42)
    elif name == "import":
        p.drawLine(QPointF(s / 2, m), QPointF(s / 2, s * 0.68))
        p.drawLine(QPointF(s * 0.32, s * 0.50), QPointF(s / 2, s * 0.68))
        p.drawLine(QPointF(s * 0.68, s * 0.50), QPointF(s / 2, s * 0.68))
        p.drawLine(QPointF(m, s - m), QPointF(s - m, s - m))
    elif name == "play":
        tri = QPainterPath()
        tri.moveTo(s * 0.34, s * 0.24)
        tri.lineTo(s * 0.76, s * 0.50)
        tri.lineTo(s * 0.34, s * 0.76)
        tri.closeSubpath()
        p.setBrush(color)
        p.drawPath(tri)
    elif name == "pause":
        p.setBrush(color)
        p.drawRoundedRect(QRectF(s * 0.30, s * 0.25, 3, s * 0.50), 1, 1)
        p.drawRoundedRect(QRectF(s * 0.56, s * 0.25, 3, s * 0.50), 1, 1)
    elif name == "folder":
        path = QPainterPath()
        path.moveTo(m, m + 2)
        path.lineTo(m + w * 0.38, m + 2)
        path.lineTo(m + w * 0.48, m + 4.5)
        path.lineTo(s - m, m + 4.5)
        path.lineTo(s - m, s - m)
        path.lineTo(m, s - m)
        path.closeSubpath()
        p.drawPath(path)
    elif name == "refresh":
        p.drawArc(QRectF(m + 1, m + 1, w - 2, w - 2), 35 * 16, 290 * 16)
        p.drawLine(QPointF(s - m - 1, m + 2), QPointF(s - m - 1, m + 6))
        p.drawLine(QPointF(s - m - 1, m + 6), QPointF(s - m - 5, m + 6))
    elif name == "trash":
        p.drawLine(QPointF(m + 1, m + 3), QPointF(s - m - 1, m + 3))
        p.drawRoundedRect(QRectF(m + 2.5, m + 3, w - 5, w - 3), 1.5, 1.5)
        p.drawLine(QPointF(s * 0.38, m + 1), QPointF(s * 0.62, m + 1))
    elif name == "check":
        p.drawLine(QPointF(s * 0.24, s * 0.52), QPointF(s * 0.44, s * 0.72))
        p.drawLine(QPointF(s * 0.44, s * 0.72), QPointF(s * 0.78, s * 0.30))
    else:
        p.drawEllipse(QPointF(s / 2, s / 2), w * 0.35, w * 0.35)
