"""OBSIDIAN GLASS QPainter analytical charts with interactive hover tooltips."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QLinearGradient, QMouseEvent, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QToolTip, QWidget

from sentinel_ai.ui.theme import PALETTE


class DualTrendChartWidget(QWidget):
    """Multi-series glass trend chart comparing Mechanical vs Tactical development."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._series: list[tuple[str, float, float]] = []
        self._mech_pts: list[QPointF] = []
        self._tac_pts: list[QPointF] = []
        self.setMinimumHeight(200)
        self.setMouseTracking(True)

    def set_series(self, points: list[tuple[str, float, float]]) -> None:
        """Accept list of (label, mechanical_score, tactical_score)."""
        self._series = list(points)
        self._mech_pts = []
        self._tac_pts = []
        self.update()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt override
        if self._mech_pts and len(self._mech_pts) == len(self._series):
            pos = event.position()
            idx = min(
                range(len(self._mech_pts)),
                key=lambda i: abs(self._mech_pts[i].x() - pos.x()),
            )
            mx, my = self._mech_pts[idx].x(), self._mech_pts[idx].y()
            ty = self._tac_pts[idx].y()
            near_x = abs(pos.x() - mx) <= 18.0
            near_y = abs(pos.y() - my) <= 22.0 or abs(pos.y() - ty) <= 22.0
            if near_x and near_y:
                lbl, m_val, t_val = self._series[idx]
                QToolTip.showText(
                    event.globalPosition().toPoint(),
                    f"{lbl}\nMechanical (AI Est.): {m_val:.1f}\nTactical (AI Est.): {t_val:.1f}",
                    self,
                )
                return
        super().mouseMoveEvent(event)

    def paintEvent(self, event: object) -> None:  # noqa: N802 - Qt override
        del event
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = self.rect()

        if len(self._series) < 2:
            self._mech_pts = []
            self._tac_pts = []
            p.setPen(QColor(PALETTE.text_muted))
            p.drawText(
                rect.adjusted(14, 14, -14, -14),
                Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap,
                "Insufficient evidence — analyze at least 2 matches to chart historical "
                "mechanical & tactical development.",
            )
            p.end()
            return

        left, top, right, bottom = 38.0, 30.0, rect.width() - 16.0, rect.height() - 28.0
        w = max(10.0, right - left)
        h = max(10.0, bottom - top)

        p.setPen(QColor(PALETTE.accent_blue))
        p.drawText(QRectF(left, 4, 160, 18), Qt.AlignmentFlag.AlignLeft, "Mechanical (AI Est.)")
        p.setPen(QColor(PALETTE.accent_purple))
        p.drawText(
            QRectF(left + 165, 4, 160, 18), Qt.AlignmentFlag.AlignLeft, "Tactical (AI Est.)"
        )

        p.setPen(QPen(QColor(255, 255, 255, 18), 1))
        for ref_val in (0, 50, 100):
            y = bottom - (ref_val / 100.0) * h
            p.drawLine(QPointF(left, y), QPointF(right, y))
            p.setPen(QColor(PALETTE.text_muted))
            p.drawText(QRectF(2, y - 8, 32, 16), Qt.AlignmentFlag.AlignRight, str(ref_val))
            p.setPen(QPen(QColor(255, 255, 255, 18), 1))

        count = len(self._series)
        mech_pts: list[QPointF] = []
        tac_pts: list[QPointF] = []
        for idx, (_, m_val, t_val) in enumerate(self._series):
            x = left + (idx / max(1, count - 1)) * w
            mech_y = bottom - (max(0.0, min(100.0, m_val)) / 100.0) * h
            tac_y = bottom - (max(0.0, min(100.0, t_val)) / 100.0) * h
            mech_pts.append(QPointF(x, mech_y))
            tac_pts.append(QPointF(x, tac_y))
        self._mech_pts = mech_pts
        self._tac_pts = tac_pts

        for pts, stroke_hex, fill_alpha in (
            (mech_pts, PALETTE.accent_blue, 36),
            (tac_pts, PALETTE.accent_purple, 32),
        ):
            area = QPainterPath()
            area.moveTo(pts[0].x(), bottom)
            for pt in pts:
                area.lineTo(pt)
            area.lineTo(pts[-1].x(), bottom)
            area.closeSubpath()
            grad_c = QColor(stroke_hex)
            grad = QLinearGradient(0, top, 0, bottom)
            grad.setColorAt(0.0, QColor(grad_c.red(), grad_c.green(), grad_c.blue(), fill_alpha))
            grad.setColorAt(1.0, QColor(grad_c.red(), grad_c.green(), grad_c.blue(), 0))
            p.fillPath(area, grad)

            path = QPainterPath()
            path.moveTo(pts[0])
            for pt in pts[1:]:
                path.lineTo(pt)
            p.setPen(QPen(QColor(stroke_hex), 2.2))
            p.drawPath(path)
            for pt in pts:
                p.setBrush(QColor(stroke_hex))
                p.setPen(QPen(QColor("#F8FAFC"), 1.2))
                p.drawEllipse(pt, 3.6, 3.6)

        p.setPen(QColor(PALETTE.text_secondary))
        p.drawText(
            QRectF(left, bottom + 5, 130, 18),
            Qt.AlignmentFlag.AlignLeft,
            self._series[0][0],
        )
        p.drawText(
            QRectF(right - 130, bottom + 5, 130, 18),
            Qt.AlignmentFlag.AlignRight,
            self._series[-1][0],
        )
        p.end()


class HorizontalBarChartWidget(QWidget):
    """Glass horizontal bar chart for mistake frequency, map/agent scores, and training."""

    def __init__(
        self,
        *,
        empty_message: str = "No supporting data available yet.",
        max_value: float = 100.0,
        bar_color: str = "#9366FF",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._items: list[tuple[str, float, str]] = []
        self._empty_message = empty_message
        self._max_value = max(1.0, max_value)
        self._bar_color = bar_color
        self.setMinimumHeight(168)

    def set_bars(
        self,
        items: list[tuple[str, float, str]],
        *,
        max_value: float | None = None,
    ) -> None:
        """Accept list of (label, numeric_value, display_suffix)."""
        self._items = list(items[:6])
        if max_value is not None:
            self._max_value = max(1.0, max_value)
        self.update()

    def paintEvent(self, event: object) -> None:  # noqa: N802 - Qt override
        del event
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = self.rect()

        if not self._items:
            p.setPen(QColor(PALETTE.text_muted))
            p.drawText(
                rect.adjusted(14, 14, -14, -14),
                Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap,
                self._empty_message,
            )
            p.end()
            return

        row_h = max(24.0, (rect.height() - 16.0) / max(1, len(self._items)))
        label_w = min(178.0, rect.width() * 0.42)
        value_w = 82.0
        bar_x = label_w + 8.0
        bar_max_w = max(40.0, rect.width() - bar_x - value_w - 10.0)

        for idx, (label, val, suffix) in enumerate(self._items):
            y_top = 8.0 + idx * row_h
            p.setPen(QColor(PALETTE.text_primary))
            elided = p.fontMetrics().elidedText(label, Qt.TextElideMode.ElideRight, int(label_w))
            p.drawText(
                QRectF(4.0, y_top, label_w, row_h),
                Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                elided,
            )

            track_rect = QRectF(bar_x, y_top + (row_h - 9.0) / 2.0, bar_max_w, 9.0)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(255, 255, 255, 16))
            p.drawRoundedRect(track_rect, 4.5, 4.5)

            ratio = max(0.0, min(1.0, val / self._max_value))
            fill_rect = QRectF(
                track_rect.x(),
                track_rect.y(),
                max(5.0, track_rect.width() * ratio) if val > 0 else 0.0,
                track_rect.height(),
            )
            if fill_rect.width() > 0:
                grad = QLinearGradient(fill_rect.left(), 0, fill_rect.right(), 0)
                base_c = QColor(self._bar_color)
                grad.setColorAt(0.0, base_c)
                grad.setColorAt(1.0, QColor(PALETTE.accent_blue))
                p.setBrush(grad)
                p.drawRoundedRect(fill_rect, 4.5, 4.5)

            p.setPen(QColor(PALETTE.text_secondary))
            p.drawText(
                QRectF(bar_x + bar_max_w + 6.0, y_top, value_w, row_h),
                Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight,
                suffix,
            )

        p.end()
