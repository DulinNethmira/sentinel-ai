"""Reusable UI primitives, KPI cards, charts, empty/loading states, and toast alerts."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from sentinel_ai.ui.theme import PALETTE


class CardFrame(QFrame):
    """Styled dark charcoal rounded container."""

    def __init__(
        self,
        *,
        interactive: bool = False,
        subtle: bool = False,
        padding: int = 18,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setProperty("card" if not subtle else "cardSubtle", "true")
        if interactive and not subtle:
            self.setProperty("interactive", "true")
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(padding, padding, padding, padding)
        self._layout.setSpacing(10)

    def body_layout(self) -> QVBoxLayout:
        return self._layout


class StatusBadge(QLabel):
    """Pill badge with consistent semantic colors."""

    _STYLES = {
        "neutral": ("rgba(148, 163, 184, 0.12)", "#CBD5E1", "rgba(148, 163, 184, 0.25)"),
        "purple": ("rgba(139, 92, 246, 0.16)", "#C4B5FD", "rgba(139, 92, 246, 0.42)"),
        "blue": ("rgba(56, 189, 248, 0.15)", "#7DD3FC", "rgba(56, 189, 248, 0.40)"),
        "success": ("rgba(16, 185, 129, 0.15)", "#6EE7B7", "rgba(16, 185, 129, 0.40)"),
        "warning": ("rgba(245, 158, 11, 0.15)", "#FCD34D", "rgba(245, 158, 11, 0.42)"),
        "danger": ("rgba(239, 68, 68, 0.18)", "#FCA5A5", "rgba(239, 68, 68, 0.48)"),
    }

    def __init__(
        self, text: str = "", tone: str = "neutral", parent: QWidget | None = None
    ) -> None:
        super().__init__(text, parent)
        self.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.set_tone(tone)

    def set_tone(self, tone: str) -> None:
        bg, fg, border = self._STYLES.get(tone, self._STYLES["neutral"])
        self.setStyleSheet(
            f"background-color: {bg}; color: {fg}; border: 1px solid {border}; "
            "border-radius: 9px; padding: 3px 10px; font-size: 11.5px; font-weight: 600;"
        )


class StatCard(CardFrame):
    """KPI card displaying a metric title, value, and optional disclaimer/caption."""

    def __init__(
        self,
        title: str,
        value: str = "—",
        caption: str = "",
        badge_text: str = "",
        badge_tone: str = "neutral",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(padding=16, parent=parent)
        top = QHBoxLayout()
        top.setSpacing(8)
        self.title_label = QLabel(title)
        self.title_label.setProperty("role", "subtitle")
        top.addWidget(self.title_label, 1)

        self.badge = StatusBadge(badge_text, badge_tone)
        self.badge.setVisible(bool(badge_text))
        top.addWidget(self.badge)
        self._layout.addLayout(top)

        self.value_label = QLabel(value)
        self.value_label.setProperty("role", "kpiValue")
        self.value_label.setWordWrap(True)
        self._layout.addWidget(self.value_label)

        self.caption_label = QLabel(caption)
        self.caption_label.setProperty("role", "muted")
        self.caption_label.setWordWrap(True)
        self.caption_label.setVisible(bool(caption))
        self._layout.addWidget(self.caption_label)

    def set_data(
        self,
        value: str,
        caption: str | None = None,
        badge_text: str | None = None,
        badge_tone: str = "neutral",
    ) -> None:
        self.value_label.setText(value)
        if caption is not None:
            self.caption_label.setText(caption)
            self.caption_label.setVisible(bool(caption))
        if badge_text is not None:
            self.badge.setText(badge_text)
            self.badge.set_tone(badge_tone)
            self.badge.setVisible(bool(badge_text))


class EmptyStateWidget(CardFrame):
    """Clean, honest empty state card with optional action button."""

    action_clicked = Signal()

    def __init__(
        self,
        title: str,
        description: str,
        action_label: str = "",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(subtle=True, padding=24, parent=parent)
        self._layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.title_label = QLabel(title)
        self.title_label.setProperty("role", "sectionTitle")
        self.title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.title_label.setWordWrap(True)
        self._layout.addWidget(self.title_label)

        self.desc_label = QLabel(description)
        self.desc_label.setProperty("role", "subtitle")
        self.desc_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.desc_label.setWordWrap(True)
        self.desc_label.setMaximumWidth(520)
        self._layout.addWidget(self.desc_label, 0, Qt.AlignmentFlag.AlignHCenter)

        self.action_btn = QPushButton(action_label)
        self.action_btn.setProperty("variant", "primary")
        self.action_btn.setVisible(bool(action_label))
        self.action_btn.clicked.connect(self.action_clicked.emit)
        self._layout.addWidget(self.action_btn, 0, Qt.AlignmentFlag.AlignHCenter)


class LoadingBanner(QFrame):
    """Non-blocking activity strip shown during async background tasks."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setAccessibleName("Background activity banner")
        self.setStyleSheet(
            "background-color: rgba(56, 189, 248, 0.08); "
            "border: 1px solid rgba(56, 189, 248, 0.28); border-radius: 10px;"
        )
        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 8, 14, 8)
        layout.setSpacing(10)

        self._pulse_on = True
        self._pulse_dot = QLabel("●")
        self._pulse_dot.setStyleSheet("color: #38BDF8; font-size: 11px;")
        layout.addWidget(self._pulse_dot)

        self.label = QLabel("Working...")
        self.label.setStyleSheet("color: #E0F2FE; font-size: 12.5px; font-weight: 600;")
        layout.addWidget(self.label, 1)

        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setFixedWidth(180)
        self.progress.setFixedHeight(7)
        layout.addWidget(self.progress)

        self._pulse_timer = QTimer(self)
        self._pulse_timer.setInterval(450)
        self._pulse_timer.timeout.connect(self._tick_pulse)
        self.setVisible(False)

    def _tick_pulse(self) -> None:
        self._pulse_on = not self._pulse_on
        color = "#38BDF8" if self._pulse_on else "#0284C7"
        self._pulse_dot.setStyleSheet(f"color: {color}; font-size: 11px;")

    def set_loading(self, active: bool, message: str = "") -> None:
        if message:
            self.label.setText(message)
            self.setAccessibleDescription(message)
        self.setVisible(active)
        if active:
            self._pulse_on = True
            self._pulse_timer.start()
        else:
            self._pulse_timer.stop()


class SkillProgressBar(QWidget):
    """Named 0-100 performance meter with honest 'No data' fallback."""

    def __init__(self, label: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 2, 0, 2)
        layout.setSpacing(5)

        row = QHBoxLayout()
        self.name_label = QLabel(label)
        self.name_label.setStyleSheet("font-size: 13px; font-weight: 500; color: #E2E8F0;")
        row.addWidget(self.name_label, 1)

        self.score_label = QLabel("No data")
        self.score_label.setStyleSheet("font-size: 12.5px; font-weight: 600; color: #94A3B8;")
        row.addWidget(self.score_label)
        layout.addLayout(row)

        self.bar = QProgressBar()
        self.bar.setRange(0, 100)
        self.bar.setValue(0)
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(8)
        layout.addWidget(self.bar)

    def set_score(self, value: float | None) -> None:
        if value is None:
            self.score_label.setText("No supporting data")
            self.score_label.setStyleSheet("font-size: 12px; color: #64748B;")
            self.bar.setValue(0)
            return
        clamped = max(0.0, min(100.0, value))
        self.score_label.setText(f"{clamped:.1f} / 100")
        self.score_label.setStyleSheet("font-size: 12.5px; font-weight: 600; color: #E2E8F0;")
        self.bar.setValue(int(round(clamped)))


class SparklineChartWidget(QWidget):
    """Lightweight QPainter line chart for real historical skill snapshots."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._series: list[tuple[str, float]] = []
        self.setMinimumHeight(170)

    def set_series(self, points: list[tuple[str, float]]) -> None:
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
                rect.adjusted(12, 12, -12, -12),
                Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap,
                "Analyze at least 2 matches to visualize real improvement progression over time.",
            )
            p.end()
            return

        left, top, right, bottom = 36.0, 16.0, rect.width() - 16.0, rect.height() - 28.0
        w = max(10.0, right - left)
        h = max(10.0, bottom - top)

        # Horizontal reference lines (0, 50, 100)
        p.setPen(QPen(QColor("#222838"), 1))
        for ref_val in (0, 50, 100):
            y = bottom - (ref_val / 100.0) * h
            p.drawLine(QPointF(left, y), QPointF(right, y))
            p.setPen(QColor(PALETTE.text_muted))
            p.drawText(QRectF(2, y - 8, 30, 16), Qt.AlignmentFlag.AlignRight, str(ref_val))
            p.setPen(QPen(QColor("#222838"), 1))

        count = len(self._series)
        pts: list[QPointF] = []
        for idx, (_, val) in enumerate(self._series):
            x = left + (idx / max(1, count - 1)) * w
            clamped = max(0.0, min(100.0, val))
            y = bottom - (clamped / 100.0) * h
            pts.append(QPointF(x, y))

        # Area fill
        area = QPainterPath()
        area.moveTo(pts[0].x(), bottom)
        for pt in pts:
            area.lineTo(pt)
        area.lineTo(pts[-1].x(), bottom)
        area.closeSubpath()

        grad = QLinearGradient(0, top, 0, bottom)
        grad.setColorAt(0.0, QColor(139, 92, 246, 85))
        grad.setColorAt(1.0, QColor(56, 189, 248, 5))
        p.fillPath(area, grad)

        # Line stroke
        line = QPainterPath()
        line.moveTo(pts[0])
        for pt in pts[1:]:
            line.lineTo(pt)
        p.setPen(QPen(QColor(PALETTE.accent_blue), 2.2))
        p.drawPath(line)

        # Data nodes + first/last labels
        for pt in pts:
            p.setBrush(QColor(PALETTE.accent_purple))
            p.setPen(QPen(QColor("#F8FAFC"), 1.5))
            p.drawEllipse(pt, 3.8, 3.8)

        p.setPen(QColor(PALETTE.text_secondary))
        p.drawText(
            QRectF(left, bottom + 4, 110, 18),
            Qt.AlignmentFlag.AlignLeft,
            self._series[0][0],
        )
        p.drawText(
            QRectF(right - 110, bottom + 4, 110, 18),
            Qt.AlignmentFlag.AlignRight,
            self._series[-1][0],
        )
        p.end()


class _ToastCard(QFrame):
    """Single floating notification card."""

    closed = Signal(object)

    _TONES = {
        "success": ("#10B981", "rgba(16, 185, 129, 0.14)"),
        "error": ("#EF4444", "rgba(239, 68, 68, 0.16)"),
        "warning": ("#F59E0B", "rgba(245, 158, 11, 0.15)"),
        "info": ("#38BDF8", "rgba(56, 189, 248, 0.14)"),
    }

    def __init__(self, level: str, title: str, message: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        accent, bg_tint = self._TONES.get(level, self._TONES["info"])
        self.setFixedWidth(360)
        self.setStyleSheet(
            f"QFrame {{ background-color: #161B26; border: 1px solid {accent}; "
            f"border-left: 4px solid {accent}; border-radius: 10px; }}"
        )
        outer = QVBoxLayout(self)
        outer.setContentsMargins(14, 11, 12, 11)
        outer.setSpacing(4)

        head = QHBoxLayout()
        t_lbl = QLabel(title)
        t_lbl.setStyleSheet(
            f"color: #F8FAFC; font-weight: 700; font-size: 13px; background: {bg_tint}; "
            "padding: 2px 7px; border-radius: 6px; border: none;"
        )
        head.addWidget(t_lbl, 0)
        head.addStretch(1)

        close_btn = QPushButton("×")
        close_btn.setFixedSize(22, 22)
        close_btn.setStyleSheet(
            "background: transparent; border: none; color: #94A3B8; font-size: 16px; padding: 0;"
        )
        close_btn.clicked.connect(lambda: self.closed.emit(self))
        head.addWidget(close_btn)
        outer.addLayout(head)

        m_lbl = QLabel(message)
        m_lbl.setWordWrap(True)
        m_lbl.setStyleSheet(
            "color: #CBD5E1; font-size: 12px; border: none; background: transparent;"
        )
        outer.addWidget(m_lbl)


class ToastManager(QWidget):
    """Overlay container anchored inside the main window for non-blocking alerts."""

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, False)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(8)
        self._layout.addStretch(1)
        self._cards: list[_ToastCard] = []
        self.hide()

    def show_toast(self, level: str, title: str, message: str, timeout_ms: int = 5000) -> None:
        card = _ToastCard(level, title, message, self)
        card.closed.connect(self._remove_card)
        self._layout.addWidget(card)
        self._cards.append(card)
        if len(self._cards) > 4:
            self._remove_card(self._cards[0])
        self.show()
        self.reposition()
        timer = QTimer(card)
        timer.setSingleShot(True)
        timer.timeout.connect(lambda c=card: self._remove_card(c))
        timer.start(timeout_ms)

    def _remove_card(self, card: _ToastCard) -> None:
        if card not in self._cards:
            return
        self._cards.remove(card)
        self._layout.removeWidget(card)
        card.deleteLater()
        if not self._cards:
            self.hide()
        else:
            self.reposition()

    def reposition(self) -> None:
        parent = self.parentWidget()
        if parent is None:
            return
        self.adjustSize()
        w = 368
        h = min(parent.height() - 40, max(90, self.sizeHint().height()))
        self.setGeometry(parent.width() - w - 20, parent.height() - h - 20, w, h)
        self.raise_()
