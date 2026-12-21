"""OBSIDIAN GLASS reusable UI component library and backward-compatible primitives."""

from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QPointF, QPropertyAnimation, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QLinearGradient, QMouseEvent, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QToolTip,
    QVBoxLayout,
    QWidget,
)

from sentinel_ai.ui.icons import make_icon
from sentinel_ai.ui.theme import PALETTE


class GlassCard(QFrame):
    """Layered obsidian glass container (standard, elevated, or subtle panel)."""

    def __init__(
        self,
        *,
        interactive: bool = False,
        subtle: bool = False,
        elevated: bool = False,
        padding: int = 18,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        if elevated:
            self.setProperty("material", "card-elevated")
        elif subtle:
            self.setProperty("material", "panel")
        else:
            self.setProperty("material", "card")
        if interactive and not subtle:
            self.setProperty("cardInteractive", "true")
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(padding, padding, padding, padding)
        self._layout.setSpacing(10)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)

    def body_layout(self) -> QVBoxLayout:
        return self._layout


CardFrame = GlassCard


class GlassPanel(GlassCard):
    """Subtle floating obsidian panel for grouped controls and inset regions."""

    def __init__(self, *, padding: int = 14, parent: QWidget | None = None) -> None:
        super().__init__(subtle=True, padding=padding, parent=parent)


class GlassButton(QPushButton):
    """Glassmorphic push button supporting standard, primary, and danger variants."""

    def __init__(
        self,
        text: str = "",
        *,
        variant: str = "default",
        icon_name: str | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(text, parent)
        if variant != "default":
            self.setProperty("variant", variant)
        if icon_name:
            icon_hex = "#FFFFFF" if variant == "primary" else "#CBD5E1"
            self.setIcon(make_icon(icon_name, icon_hex, 15))
        self.setCursor(Qt.CursorShape.PointingHandCursor)


class IconButton(QPushButton):
    """Compact square icon-only glass button with consistent sizing and hover ring."""

    def __init__(
        self,
        icon_name: str,
        *,
        tooltip: str = "",
        color: str = "#CBD5E1",
        size: int = 32,
        variant: str = "default",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        if variant != "default":
            self.setProperty("variant", variant)
        self.setFixedSize(size, size)
        self.setIcon(make_icon(icon_name, color, max(14, size // 2)))
        if tooltip:
            self.setToolTip(tooltip)
            self.setAccessibleName(tooltip)
        self.setCursor(Qt.CursorShape.PointingHandCursor)


class SearchField(QLineEdit):
    """Translucent search input with leading vector search icon action."""

    def __init__(self, placeholder: str = "Search...", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setPlaceholderText(placeholder)
        self.setClearButtonEnabled(True)
        self.addAction(make_icon("search", "#6B7B94", 15), QLineEdit.ActionPosition.LeadingPosition)


class ModernComboBox(QComboBox):
    """Consistent themed combo box across glass forms."""


class ModernToggle(QCheckBox):
    """Styled toggle checkbox adhering to OBSIDIAN GLASS tokens."""


class GlassSlider(QSlider):
    """Styled horizontal slider with violet-to-blue gradient progress."""


class ModernDialog(QDialog):
    """Glass modal dialog base adhering to centralized OBSIDIAN GLASS material."""


class ModernTooltip:
    """Helper for consistent styled popover tooltips at global cursor positions."""

    @staticmethod
    def show(global_pos: object, text: str, widget: QWidget | None = None) -> None:
        QToolTip.showText(global_pos, text, widget)  # type: ignore[arg-type]


class CustomScrollArea(QScrollArea):
    """Frameless scroll container preserving glass backgrounds without horizontal overflow."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)


class SectionHeader(QWidget):
    """Reusable structured header with title, subtitle, and right-aligned accessory slot."""

    def __init__(
        self,
        title: str,
        subtitle: str = "",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(10)

        col = QVBoxLayout()
        col.setSpacing(2)
        self.title_label = QLabel(title)
        self.title_label.setProperty("role", "sectionTitle")
        col.addWidget(self.title_label)

        self.subtitle_label = QLabel(subtitle)
        self.subtitle_label.setProperty("role", "muted")
        self.subtitle_label.setVisible(bool(subtitle))
        col.addWidget(self.subtitle_label)

        row.addLayout(col, 1)
        self.actions_layout = QHBoxLayout()
        self.actions_layout.setSpacing(8)
        row.addLayout(self.actions_layout)


class ChartContainer(GlassCard):
    """Glass chart frame pairing a SectionHeader and disclaimer badge with any QPainter chart."""

    def __init__(
        self,
        title: str,
        subtitle: str = "",
        badge_text: str = "",
        badge_tone: str = "blue",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(padding=18, parent=parent)
        self.header = SectionHeader(title, subtitle)
        if badge_text:
            self.badge = StatusBadge(badge_text, badge_tone)
            self.header.actions_layout.addWidget(self.badge)
        else:
            self.badge = None
        self.body_layout().addWidget(self.header)


class StatusBadge(QLabel):
    """Pill badge with translucent glass semantic tinting."""

    _STYLES = {
        "neutral": ("rgba(148, 163, 184, 0.12)", "#CBD5E1", "rgba(148, 163, 184, 0.24)"),
        "purple": ("rgba(147, 102, 255, 0.18)", "#D8C7FF", "rgba(180, 154, 255, 0.44)"),
        "blue": ("rgba(101, 217, 255, 0.14)", "#9CE8FF", "rgba(101, 217, 255, 0.38)"),
        "success": ("rgba(16, 185, 129, 0.15)", "#6EE7B7", "rgba(16, 185, 129, 0.38)"),
        "warning": ("rgba(245, 158, 11, 0.16)", "#FCD34D", "rgba(245, 158, 11, 0.42)"),
        "danger": ("rgba(239, 68, 68, 0.18)", "#FCA5A5", "rgba(239, 68, 68, 0.46)"),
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
            "border-radius: 9px; padding: 3px 10px; font-size: 11px; font-weight: 600;"
        )


class MetricCard(GlassCard):
    """KPI glass card displaying an icon, title, primary metric, optional badge, and caption."""

    def __init__(
        self,
        title: str,
        value: str = "—",
        caption: str = "",
        badge_text: str = "",
        badge_tone: str = "neutral",
        icon_name: str | None = None,
        accent_hex: str = "#65D9FF",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(padding=14, parent=parent)
        self.setMinimumWidth(0)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Minimum)
        top = QHBoxLayout()
        top.setSpacing(8)
        if icon_name:
            icon_lbl = QLabel()
            icon_lbl.setFixedSize(26, 26)
            icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            icon_lbl.setPixmap(make_icon(icon_name, accent_hex, 15).pixmap(15, 15))
            icon_lbl.setStyleSheet(
                "background-color: rgba(255, 255, 255, 0.05); "
                "border: 1px solid rgba(255, 255, 255, 0.09); border-radius: 7px;"
            )
            top.addWidget(icon_lbl)

        self.title_label = QLabel(title)
        self.title_label.setProperty("role", "subtitle")
        self.title_label.setWordWrap(True)
        top.addWidget(self.title_label, 1)

        self.badge = StatusBadge(badge_text, badge_tone)
        self.badge.setVisible(bool(badge_text))
        top.addWidget(self.badge)
        self._layout.addLayout(top)

        self.value_label = QLabel(value)
        self.value_label.setProperty("role", "kpiValue")
        self.value_label.setMinimumHeight(28)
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


StatCard = MetricCard


class EmptyState(GlassCard):
    """Consistent obsidian glass empty state with vector icon and optional CTA."""

    action_clicked = Signal()

    def __init__(
        self,
        title: str,
        description: str,
        action_label: str | None = None,
        icon_name: str = "activity",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(subtle=True, padding=18, parent=parent)
        self.setMinimumWidth(0)
        self._layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        emblem = QLabel()
        emblem.setFixedSize(40, 40)
        emblem.setAlignment(Qt.AlignmentFlag.AlignCenter)
        emblem.setPixmap(make_icon(icon_name, PALETTE.accent_lavender, 20).pixmap(20, 20))
        emblem.setStyleSheet(
            "background-color: rgba(147, 102, 255, 0.14); "
            "border: 1px solid rgba(180, 154, 255, 0.28); border-radius: 11px;"
        )
        self._layout.addWidget(emblem, alignment=Qt.AlignmentFlag.AlignCenter)

        self.title_label = QLabel(title)
        self.title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.title_label.setProperty("role", "sectionTitle")
        self._layout.addWidget(self.title_label)

        self.desc_label = QLabel(description)
        self.desc_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.desc_label.setProperty("role", "subtitle")
        self.desc_label.setWordWrap(True)
        self.desc_label.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        self._layout.addWidget(self.desc_label)

        self.action_btn = QPushButton(action_label or "")
        self.action_btn.setProperty("variant", "primary")
        self.action_btn.clicked.connect(self.action_clicked.emit)
        self.action_btn.setVisible(bool(action_label))
        self._layout.addWidget(self.action_btn, alignment=Qt.AlignmentFlag.AlignCenter)


EmptyStateWidget = EmptyState


class LoadingIndicator(QFrame):
    """Non-blocking activity strip shown during async Gemini/FFmpeg/capture tasks."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setAccessibleName("Background activity banner")
        self.setStyleSheet(
            "background: qlineargradient(x1:0,y1:0,x2:1,y2:0,"
            "stop:0 rgba(101, 217, 255, 0.11), stop:1 rgba(147, 102, 255, 0.09)); "
            "border: 1px solid rgba(101, 217, 255, 0.30); border-radius: 10px;"
        )
        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 7, 14, 7)
        layout.setSpacing(10)

        self._pulse_on = True
        self._pulse_dot = QLabel("●")
        self._pulse_dot.setStyleSheet("color: #65D9FF; font-size: 10px;")
        layout.addWidget(self._pulse_dot)

        self.label = QLabel("Working...")
        self.label.setStyleSheet("color: #E0F2FE; font-size: 12px; font-weight: 600;")
        layout.addWidget(self.label, 1)

        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setFixedWidth(180)
        self.progress.setFixedHeight(6)
        layout.addWidget(self.progress)

        self._pulse_timer = QTimer(self)
        self._pulse_timer.setInterval(450)
        self._pulse_timer.timeout.connect(self._tick_pulse)
        self.setVisible(False)

    def _tick_pulse(self) -> None:
        self._pulse_on = not self._pulse_on
        color = "#65D9FF" if self._pulse_on else "#3B82F6"
        self._pulse_dot.setStyleSheet(f"color: {color}; font-size: 10px;")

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


LoadingBanner = LoadingIndicator


class SkillProgressBar(QWidget):
    """Labeled skill dimension bar that refuses to show fake numeric data."""

    def __init__(self, label: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 2, 0, 2)
        layout.setSpacing(5)

        row = QHBoxLayout()
        self.name_label = QLabel(label)
        self.name_label.setStyleSheet("font-size: 12.5px; font-weight: 500; color: #E2E8F0;")
        row.addWidget(self.name_label, 1)

        self.score_label = QLabel("No data")
        self.score_label.setStyleSheet("font-size: 12px; font-weight: 600; color: #A5B4CB;")
        row.addWidget(self.score_label)
        layout.addLayout(row)

        self.bar = QProgressBar()
        self.bar.setRange(0, 100)
        self.bar.setValue(0)
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(7)
        layout.addWidget(self.bar)

    def set_score(self, value: float | None) -> None:
        if value is None:
            self.score_label.setText("No supporting data")
            self.score_label.setStyleSheet("font-size: 11.5px; color: #6B7B94;")
            self.bar.setValue(0)
            return
        clamped = max(0.0, min(100.0, value))
        self.score_label.setText(f"{clamped:.1f} / 100")
        self.score_label.setStyleSheet("font-size: 12px; font-weight: 600; color: #F1F5F9;")
        self.bar.setValue(int(round(clamped)))


class SparklineChartWidget(QWidget):
    """Interactive QPainter area trend chart with hover tooltips for real skill snapshots."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._series: list[tuple[str, float]] = []
        self._points: list[QPointF] = []
        self.setMinimumHeight(176)
        self.setMouseTracking(True)

    def set_series(self, points: list[tuple[str, float]]) -> None:
        self._series = list(points)
        self._points = []
        self.update()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt override
        if self._points and len(self._points) == len(self._series):
            pos = event.position()
            nearest_idx = min(
                range(len(self._points)),
                key=lambda i: (self._points[i].x() - pos.x()) ** 2
                + (self._points[i].y() - pos.y()) ** 2,
            )
            pt = self._points[nearest_idx]
            if (pt.x() - pos.x()) ** 2 + (pt.y() - pos.y()) ** 2 <= 22.0**2:
                label, val = self._series[nearest_idx]
                QToolTip.showText(
                    event.globalPosition().toPoint(),
                    f"{label}\nApp Coaching Score: {val:.1f} / 100",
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
            self._points = []
            p.setPen(QColor(PALETTE.text_muted))
            p.drawText(
                rect.adjusted(14, 14, -14, -14),
                Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap,
                "Analyze at least 2 matches to visualize real improvement progression over time.",
            )
            p.end()
            return

        left, top, right, bottom = 38.0, 18.0, rect.width() - 16.0, rect.height() - 28.0
        w = max(10.0, right - left)
        h = max(10.0, bottom - top)

        p.setPen(QPen(QColor(255, 255, 255, 18), 1))
        for ref_val in (0, 50, 100):
            y = bottom - (ref_val / 100.0) * h
            p.drawLine(QPointF(left, y), QPointF(right, y))
            p.setPen(QColor(PALETTE.text_muted))
            p.drawText(QRectF(2, y - 8, 30, 16), Qt.AlignmentFlag.AlignRight, str(ref_val))
            p.setPen(QPen(QColor(255, 255, 255, 18), 1))

        count = len(self._series)
        pts: list[QPointF] = []
        for idx, (_, val) in enumerate(self._series):
            x = left + (idx / max(1, count - 1)) * w
            clamped = max(0.0, min(100.0, val))
            y = bottom - (clamped / 100.0) * h
            pts.append(QPointF(x, y))
        self._points = pts

        area = QPainterPath()
        area.moveTo(pts[0].x(), bottom)
        for pt in pts:
            area.lineTo(pt)
        area.lineTo(pts[-1].x(), bottom)
        area.closeSubpath()

        grad = QLinearGradient(0, top, 0, bottom)
        grad.setColorAt(0.0, QColor(147, 102, 255, 86))
        grad.setColorAt(1.0, QColor(101, 217, 255, 6))
        p.fillPath(area, grad)

        line = QPainterPath()
        line.moveTo(pts[0])
        for pt in pts[1:]:
            line.lineTo(pt)
        p.setPen(QPen(QColor(PALETTE.accent_blue), 2.2))
        p.drawPath(line)

        for pt in pts:
            p.setBrush(QColor(PALETTE.accent_purple))
            p.setPen(QPen(QColor("#F8FAFC"), 1.5))
            p.drawEllipse(pt, 3.8, 3.8)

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


class ToastNotification(QFrame):
    """Floating obsidian glass toast alert."""

    closed = Signal(object)

    _TONES = {
        "success": ("#10B981", "rgba(16, 185, 129, 0.16)"),
        "error": ("#EF4444", "rgba(239, 68, 68, 0.18)"),
        "warning": ("#F59E0B", "rgba(245, 158, 11, 0.17)"),
        "info": ("#65D9FF", "rgba(101, 217, 255, 0.14)"),
    }

    def __init__(self, level: str, title: str, message: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        accent, bg_tint = self._TONES.get(level, self._TONES["info"])
        self.setFixedWidth(364)
        self.setStyleSheet(
            f"QFrame {{ background-color: rgba(15, 20, 36, 0.96); "
            f"border: 1px solid rgba(255, 255, 255, 0.12); "
            f"border-left: 4px solid {accent}; border-radius: 12px; }}"
        )
        outer = QVBoxLayout(self)
        outer.setContentsMargins(14, 11, 12, 11)
        outer.setSpacing(5)

        head = QHBoxLayout()
        t_lbl = QLabel(title)
        t_lbl.setStyleSheet(
            f"color: #F8FAFC; font-weight: 600; font-size: 12.5px; background: {bg_tint}; "
            "padding: 2px 8px; border-radius: 6px; border: none;"
        )
        head.addWidget(t_lbl, 0)
        head.addStretch(1)

        close_btn = QPushButton()
        close_btn.setFixedSize(22, 22)
        close_btn.setIcon(make_icon("close", "#A5B4CB", 12))
        close_btn.setAccessibleName("Dismiss notification")
        close_btn.setStyleSheet(
            "background: transparent; border: none; border-radius: 5px; padding: 0;"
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


_ToastCard = ToastNotification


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
        self._cards: list[ToastNotification] = []
        self.reduced_motion = False
        self.hide()

    def show_toast(self, level: str, title: str, message: str, timeout_ms: int = 5000) -> None:
        card = ToastNotification(level, title, message, self)
        card.closed.connect(self._remove_card)
        self._layout.addWidget(card)
        self._cards.append(card)
        if len(self._cards) > 4:
            self._remove_card(self._cards[0])
        self.show()
        self.reposition()
        if not self.reduced_motion:
            anim = QPropertyAnimation(card, b"maximumHeight", card)
            anim.setDuration(140)
            anim.setEasingCurve(QEasingCurve.Type.OutCubic)
            anim.setStartValue(0)
            anim.setEndValue(max(72, card.sizeHint().height() + 12))
            anim.start()
        timer = QTimer(card)
        timer.setSingleShot(True)
        timer.timeout.connect(lambda c=card: self._remove_card(c))
        timer.start(timeout_ms)

    def _remove_card(self, card: ToastNotification) -> None:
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
        w = 372
        h = min(parent.height() - 56, max(90, self.sizeHint().height()))
        self.setGeometry(parent.width() - w - 20, parent.height() - h - 20, w, h)
        self.raise_()
