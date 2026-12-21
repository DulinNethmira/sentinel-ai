"""Crisp unified vector iconography rendered at 2x HiDPI via QPainter."""

from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap


def resolve_ui_asset(filename: str) -> Path | None:
    """Resolve a bundled UI image asset in source checkouts or frozen PyInstaller bundles."""
    candidates: list[Path] = [Path(__file__).resolve().parent / "assets" / filename]
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidates.append(Path(str(meipass)) / "sentinel_ai" / "ui" / "assets" / filename)
    for path in candidates:
        if path.is_file():
            return path
    return None


def make_icon(name: str, color: str = "#A5B4CB", size: int = 18) -> QIcon:
    """Draw a uniform 1.6px stroke geometric line icon at 2x HiDPI resolution."""
    scale = 2
    px = size * scale
    pixmap = QPixmap(px, px)
    pixmap.fill(Qt.GlobalColor.transparent)

    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.scale(scale, scale)

    c = QColor(color)
    pen = QPen(c, 1.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)

    _draw_glyph(painter, name, size, c)
    painter.end()

    pixmap.setDevicePixelRatio(scale)
    icon = QIcon()
    icon.addPixmap(pixmap)
    return icon


def make_brand_pixmap(size: int = 32) -> QPixmap:
    """Load the official SENTINEL AI logo icon at 2x HiDPI (vector fallback if missing)."""
    scale = 2
    target_px = size * scale
    asset = resolve_ui_asset("sentinel_logo.png")
    if asset is not None:
        raw = QPixmap(str(asset))
        if not raw.isNull():
            scaled = raw.scaled(
                target_px,
                target_px,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            scaled.setDevicePixelRatio(scale)
            return scaled

    pixmap = QPixmap(target_px, target_px)
    pixmap.fill(Qt.GlobalColor.transparent)

    p = QPainter(pixmap)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.scale(scale, scale)

    # Outer faceted obsidian shield
    shield = QPainterPath()
    shield.moveTo(size * 0.50, size * 0.08)
    shield.lineTo(size * 0.87, size * 0.24)
    shield.lineTo(size * 0.81, size * 0.64)
    shield.quadTo(size * 0.68, size * 0.85, size * 0.50, size * 0.92)
    shield.quadTo(size * 0.32, size * 0.85, size * 0.19, size * 0.64)
    shield.lineTo(size * 0.13, size * 0.24)
    shield.closeSubpath()

    grad = QLinearGradient(0, 0, size, size)
    grad.setColorAt(0.0, QColor(147, 102, 255, 92))
    grad.setColorAt(1.0, QColor(101, 217, 255, 42))
    p.setBrush(grad)
    p.setPen(QPen(QColor("#B49AFF"), 1.75))
    p.drawPath(shield)

    # Precision ice-blue tactical reticle core
    cx, cy = size * 0.50, size * 0.49
    p.setPen(QPen(QColor("#65D9FF"), 1.65))
    p.setBrush(QColor("#65D9FF"))
    p.drawEllipse(QPointF(cx, cy), size * 0.085, size * 0.085)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawLine(QPointF(cx, cy - size * 0.20), QPointF(cx, cy - size * 0.13))
    p.drawLine(QPointF(cx, cy + size * 0.13), QPointF(cx, cy + size * 0.20))
    p.drawLine(QPointF(cx - size * 0.20, cy), QPointF(cx - size * 0.13, cy))
    p.drawLine(QPointF(cx + size * 0.13, cy), QPointF(cx + size * 0.20, cy))

    p.end()
    pixmap.setDevicePixelRatio(scale)
    return pixmap


def make_banner_pixmap(width: int = 280, height: int = 148) -> QPixmap | None:
    """Load the official SENTINEL AI banner card scaled cleanly at 2x HiDPI."""
    asset = resolve_ui_asset("sentinel_banner.png")
    if asset is None:
        return None
    raw = QPixmap(str(asset))
    if raw.isNull():
        return None
    scale = 2
    scaled = raw.scaled(
        width * scale,
        height * scale,
        Qt.AspectRatioMode.KeepAspectRatio,
        Qt.TransformationMode.SmoothTransformation,
    )
    scaled.setDevicePixelRatio(scale)
    return scaled


def _draw_glyph(p: QPainter, name: str, s: int, color: QColor) -> None:
    m = 3.0
    w = s - 2 * m
    if name == "dashboard":
        p.drawRoundedRect(QRectF(m, m, w * 0.43, w * 0.43), 2, 2)
        p.drawRoundedRect(QRectF(m + w * 0.57, m, w * 0.43, w * 0.43), 2, 2)
        p.drawRoundedRect(QRectF(m, m + w * 0.57, w * 0.43, w * 0.43), 2, 2)
        p.drawRoundedRect(QRectF(m + w * 0.57, m + w * 0.57, w * 0.43, w * 0.43), 2, 2)
    elif name == "record":
        p.drawEllipse(QRectF(m, m, w, w))
        p.setBrush(color)
        p.drawEllipse(QPointF(s / 2, s / 2), w * 0.21, w * 0.21)
    elif name == "stop":
        p.setBrush(color)
        p.drawRoundedRect(QRectF(s * 0.29, s * 0.29, s * 0.42, s * 0.42), 2, 2)
    elif name == "analysis":
        p.drawRoundedRect(QRectF(m, m, w, w), 2.5, 2.5)
        p.drawLine(QPointF(m + w * 0.25, m + w * 0.72), QPointF(m + w * 0.25, m + w * 0.48))
        p.drawLine(QPointF(m + w * 0.50, m + w * 0.72), QPointF(m + w * 0.50, m + w * 0.28))
        p.drawLine(QPointF(m + w * 0.75, m + w * 0.72), QPointF(m + w * 0.75, m + w * 0.40))
    elif name == "coaching":
        p.drawArc(QRectF(m + 1, m + 1, w - 2, w - 2), 0, 180 * 16)
        p.drawRoundedRect(QRectF(m, s * 0.48, 3.2, 5.5), 1.5, 1.5)
        p.drawRoundedRect(QRectF(s - m - 3.2, s * 0.48, 3.2, 5.5), 1.5, 1.5)
    elif name == "profile":
        p.drawEllipse(QPointF(s / 2, s * 0.35), w * 0.21, w * 0.21)
        path = QPainterPath()
        path.moveTo(m + 1, s - m)
        path.quadTo(s / 2, s * 0.56, s - m - 1, s - m)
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
        p.drawLine(QPointF(s * 0.36, s * 0.52), QPointF(s * 0.50, s * 0.38))
        p.drawLine(QPointF(s * 0.50, s * 0.38), QPointF(s * 0.64, s * 0.52))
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
        p.drawRoundedRect(QRectF(s * 0.30, s * 0.25, 2.8, s * 0.50), 1, 1)
        p.drawRoundedRect(QRectF(s * 0.56, s * 0.25, 2.8, s * 0.50), 1, 1)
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
    elif name == "minimize":
        p.drawLine(QPointF(s * 0.28, s * 0.52), QPointF(s * 0.72, s * 0.52))
    elif name == "maximize":
        p.drawRoundedRect(QRectF(s * 0.27, s * 0.27, s * 0.46, s * 0.46), 1.5, 1.5)
    elif name == "restore":
        p.drawRoundedRect(QRectF(s * 0.24, s * 0.36, s * 0.40, s * 0.40), 1.2, 1.2)
        p.drawLine(QPointF(s * 0.36, s * 0.36), QPointF(s * 0.36, s * 0.24))
        p.drawLine(QPointF(s * 0.36, s * 0.24), QPointF(s * 0.76, s * 0.24))
        p.drawLine(QPointF(s * 0.76, s * 0.24), QPointF(s * 0.76, s * 0.64))
        p.drawLine(QPointF(s * 0.76, s * 0.64), QPointF(s * 0.64, s * 0.64))
    elif name == "close":
        p.drawLine(QPointF(s * 0.28, s * 0.28), QPointF(s * 0.72, s * 0.72))
        p.drawLine(QPointF(s * 0.72, s * 0.28), QPointF(s * 0.28, s * 0.72))
    elif name == "collapse":
        p.drawLine(QPointF(s * 0.64, s * 0.26), QPointF(s * 0.38, s * 0.50))
        p.drawLine(QPointF(s * 0.38, s * 0.50), QPointF(s * 0.64, s * 0.74))
    elif name == "expand":
        p.drawLine(QPointF(s * 0.38, s * 0.26), QPointF(s * 0.64, s * 0.50))
        p.drawLine(QPointF(s * 0.64, s * 0.50), QPointF(s * 0.38, s * 0.74))
    elif name == "activity":
        p.drawLine(QPointF(m, s * 0.54), QPointF(m + w * 0.24, s * 0.54))
        p.drawLine(QPointF(m + w * 0.24, s * 0.54), QPointF(m + w * 0.42, s * 0.26))
        p.drawLine(QPointF(m + w * 0.42, s * 0.26), QPointF(m + w * 0.62, s * 0.76))
        p.drawLine(QPointF(m + w * 0.62, s * 0.76), QPointF(m + w * 0.78, s * 0.48))
        p.drawLine(QPointF(m + w * 0.78, s * 0.48), QPointF(s - m, s * 0.48))
    elif name == "search":
        p.drawEllipse(QPointF(s * 0.44, s * 0.44), w * 0.28, w * 0.28)
        p.drawLine(QPointF(s * 0.64, s * 0.64), QPointF(s - m, s - m))
    else:
        p.drawEllipse(QPointF(s / 2, s / 2), w * 0.35, w * 0.35)
