"""Custom QPainter charts for player mechanical/tactical trends and bar analytics."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from sentinel_ai.ui.theme import PALETTE


class DualTrendChartWidget(QWidget):
    """Multi-series QPainter trend chart comparing Mechanical vs Tactical development."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._series: list[tuple[str, float, float]] = []
        self.setMinimumHeight(195)

    def set_series(self, points: list[tuple[str, float, float]]) -> None:
        """Accept list of (label, mechanical_score, tactical_score)."""
        self._series = list(points)
        self.update()

    def paintEvent(self, event: object) -> None:  # noqa: N802 - Qt override
        del event
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = self.rect()

        if len(self._series) < 2:
            p.setPen(QColor(PALETTE.text_muted))
            p.drawText(
                rect.adjusted(14, 14, -14, -14),
                Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap,
                "Insufficient evidence — analyze at least 2 matches to chart historical "
                "mechanical & tactical development.",
            )
            p.end()
            return

        left, top, right, bottom = 38.0, 28.0, rect.width() - 16.0, rect.height() - 28.0
        w = max(10.0, right - left)
        h = max(10.0, bottom - top)

        # Legend
        p.setPen(QColor(PALETTE.accent_blue))
        p.drawText(QRectF(left, 4, 150, 18), Qt.AlignmentFlag.AlignLeft, "● Mechanical (AI Est.)")
        p.setPen(QColor(PALETTE.accent_purple))
        p.drawText(
            QRectF(left + 155, 4, 150, 18), Qt.AlignmentFlag.AlignLeft, "● Tactical (AI Est.)"
        )

        # Grid lines
        p.setPen(QPen(QColor("#222838"), 1))
        for ref_val in (0, 50, 100):
            y = bottom - (ref_val / 100.0) * h
            p.drawLine(QPointF(left, y), QPointF(right, y))
            p.setPen(QColor(PALETTE.text_muted))
            p.drawText(QRectF(2, y - 8, 32, 16), Qt.AlignmentFlag.AlignRight, str(ref_val))
            p.setPen(QPen(QColor("#222838"), 1))

        count = len(self._series)
        mech_pts: list[QPointF] = []
        tac_pts: list[QPointF] = []
        for idx, (_, m_val, t_val) in enumerate(self._series):
            x = left + (idx / max(1, count - 1)) * w
            mech_y = bottom - (max(0.0, min(100.0, m_val)) / 100.0) * h
            tac_y = bottom - (max(0.0, min(100.0, t_val)) / 100.0) * h
            mech_pts.append(QPointF(x, mech_y))
            tac_pts.append(QPointF(x, tac_y))

        for pts, stroke_hex in (
            (mech_pts, PALETTE.accent_blue),
            (tac_pts, PALETTE.accent_purple),
        ):
            path = QPainterPath()
            path.moveTo(pts[0])
            for pt in pts[1:]:
                path.lineTo(pt)
            p.setPen(QPen(QColor(stroke_hex), 2.2))
            p.drawPath(path)
            for pt in pts:
                p.setBrush(QColor(stroke_hex))
                p.setPen(QPen(QColor("#F8FAFC"), 1.2))
                p.drawEllipse(pt, 3.5, 3.5)

        p.setPen(QColor(PALETTE.text_secondary))
        p.drawText(
            QRectF(left, bottom + 4, 120, 18),
            Qt.AlignmentFlag.AlignLeft,
            self._series[0][0],
        )
        p.drawText(
            QRectF(right - 120, bottom + 4, 120, 18),
            Qt.AlignmentFlag.AlignRight,
            self._series[-1][0],
        )
        p.end()


class HorizontalBarChartWidget(QWidget):
    """Horizontal dark-themed bar chart for mistake frequency, map/agent scores, or training."""

    def __init__(
        self,
        *,
        empty_message: str = "No supporting data available yet.",
        max_value: float = 100.0,
        bar_color: str = "#8B5CF6",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._items: list[tuple[str, float, str]] = []
        self._empty_message = empty_message
        self._max_value = max(1.0, max_value)
        self._bar_color = bar_color
        self.setMinimumHeight(165)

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
        label_w = min(175.0, rect.width() * 0.42)
        value_w = 78.0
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

            track_rect = QRectF(bar_x, y_top + (row_h - 10.0) / 2.0, bar_max_w, 10.0)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#1F2636"))
            p.drawRoundedRect(track_rect, 4.0, 4.0)

            ratio = max(0.0, min(1.0, val / self._max_value))
            fill_rect = QRectF(
                track_rect.x(),
                track_rect.y(),
                max(4.0, track_rect.width() * ratio) if val > 0 else 0.0,
                track_rect.height(),
            )
            if fill_rect.width() > 0:
                p.setBrush(QColor(self._bar_color))
                p.drawRoundedRect(fill_rect, 4.0, 4.0)

            p.setPen(QColor(PALETTE.text_secondary))
            p.drawText(
                QRectF(bar_x + bar_max_w + 6.0, y_top, value_w, row_h),
                Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight,
                suffix,
            )

        p.end()
