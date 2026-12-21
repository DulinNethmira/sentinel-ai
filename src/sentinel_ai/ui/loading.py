"""OBSIDIAN GLASS reusable loading animation system and central LoadingManager."""

from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QLinearGradient,
    QPainter,
    QPen,
)
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from sentinel_ai.ui.icons import make_brand_pixmap, make_icon
from sentinel_ai.ui.theme import PALETTE
from sentinel_ai.ui.widgets.common import EmptyState, GlassCard

SentinelEmptyState = EmptyState


class LoadingManager(QWidget):
    """Central tracker preventing duplicate submissions and coordinating active loaders."""

    active_tasks_changed = Signal(int)
    task_state_changed = Signal(str, bool, str)  # (key, active, message)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.hide()
        self._active: dict[str, str] = {}
        self.reduced_motion: bool = False

    def begin_task(self, key: str, message: str = "Working...") -> bool:
        """Register an operation key; returns False if already running (prevents duplicates)."""
        if key in self._active:
            return False
        self._active[key] = message
        self.task_state_changed.emit(key, True, message)
        self.active_tasks_changed.emit(len(self._active))
        return True

    def update_task(self, key: str, message: str) -> None:
        if key in self._active:
            self._active[key] = message
            self.task_state_changed.emit(key, True, message)

    def end_task(self, key: str) -> None:
        if key in self._active:
            del self._active[key]
            self.task_state_changed.emit(key, False, "")
            self.active_tasks_changed.emit(len(self._active))

    def is_busy(self, key: str | None = None) -> bool:
        if key is None:
            return bool(self._active)
        return key in self._active

    def active_keys(self) -> list[str]:
        return list(self._active.keys())


def set_button_loading(btn: QPushButton, active: bool, busy_text: str = "") -> None:
    """Toggle a button into a disabled loading state while preserving its original label."""
    if active:
        if btn.property("_orig_text") is None:
            btn.setProperty("_orig_text", btn.text())
        if busy_text:
            btn.setText(busy_text)
        btn.setEnabled(False)
        btn.setProperty("loading", "true")
    else:
        orig = btn.property("_orig_text")
        if orig is not None:
            btn.setText(str(orig))
            btn.setProperty("_orig_text", None)
        btn.setEnabled(True)
        btn.setProperty("loading", "false")
    btn.style().unpolish(btn)
    btn.style().polish(btn)


class SentinelSpinner(QWidget):
    """Lightweight QPainter arc spinner that automatically halts its timer when hidden."""

    def __init__(
        self,
        *,
        size: int = 24,
        stroke: float = 2.4,
        color: str = PALETTE.accent_blue,
        secondary_color: str = PALETTE.accent_purple,
        reduced_motion: bool = False,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setFixedSize(size, size)
        self._stroke = stroke
        self._color = QColor(color)
        self._secondary = QColor(secondary_color)
        self._angle = 0.0
        self._reduced = reduced_motion
        self._running = False

        self._timer = QTimer(self)
        self._timer.setInterval(33)  # ~30 FPS low-CPU animation
        self._timer.timeout.connect(self._advance)

    def start(self) -> None:
        self._running = True
        if not self._reduced and self.isVisible():
            self._timer.start()
        self.update()

    def stop(self) -> None:
        self._running = False
        self._timer.stop()
        self.update()

    def set_reduced_motion(self, reduced: bool) -> None:
        self._reduced = reduced
        if reduced:
            self._timer.stop()
        elif self._running and self.isVisible():
            self._timer.start()

    def showEvent(self, event: object) -> None:  # noqa: N802
        super().showEvent(event)  # type: ignore[arg-type]
        if self._running and not self._reduced:
            self._timer.start()

    def hideEvent(self, event: object) -> None:  # noqa: N802
        self._timer.stop()
        super().hideEvent(event)  # type: ignore[arg-type]

    def _advance(self) -> None:
        self._angle = (self._angle + 8.0) % 360.0
        self.update()

    def paintEvent(self, event: object) -> None:  # noqa: N802
        del event
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        pad = self._stroke + 1.5
        rect = QRectF(pad, pad, self.width() - 2 * pad, self.height() - 2 * pad)

        track_pen = QPen(QColor(255, 255, 255, 24), self._stroke)
        track_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(track_pen)
        p.drawEllipse(rect)

        grad = QLinearGradient(rect.left(), rect.top(), rect.right(), rect.bottom())
        grad.setColorAt(0.0, self._secondary)
        grad.setColorAt(1.0, self._color)
        arc_pen = QPen(grad, self._stroke)
        arc_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(arc_pen)
        p.drawArc(rect, int(-self._angle * 16), int(115 * 16))
        p.end()


class SentinelProgressBar(QProgressBar):
    """Consistent OBSIDIAN GLASS gradient progress bar with determinate/indeterminate modes."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setRange(0, 100)
        self.setValue(0)
        self.setTextVisible(False)
        self.setFixedHeight(7)

    def set_indeterminate(self, indeterminate: bool) -> None:
        if indeterminate:
            self.setRange(0, 0)
        else:
            if self.maximum() == 0:
                self.setRange(0, 100)


class SentinelStatusIndicator(QWidget):
    """Compact semantic status dot + label matching OBSIDIAN GLASS states."""

    _COLORS = {
        "idle": "#6B7B94",
        "active": "#65D9FF",
        "success": "#10B981",
        "warning": "#F59E0B",
        "error": "#EF4444",
    }

    def __init__(
        self, text: str = "Ready", state: str = "idle", parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)

        self.dot = QLabel("●")
        self.label = QLabel(text)
        self.label.setProperty("role", "subtitle")
        row.addWidget(self.dot)
        row.addWidget(self.label)
        self.set_state(state, text)

    def set_state(self, state: str, text: str | None = None) -> None:
        color = self._COLORS.get(state, self._COLORS["idle"])
        self.dot.setStyleSheet(f"color: {color}; font-size: 9px;")
        if text is not None:
            self.label.setText(text)


class SentinelProgressStep(QFrame):
    """Single timeline row for multistage startup or Gemini match-analysis progress."""

    def __init__(self, title: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setProperty("material", "panel")
        self._state = "pending"

        row = QHBoxLayout(self)
        row.setContentsMargins(10, 6, 10, 6)
        row.setSpacing(9)

        self.dot = QLabel("○")
        self.dot.setFixedWidth(16)
        self.dot.setAlignment(Qt.AlignmentFlag.AlignCenter)
        row.addWidget(self.dot)

        self.title_lbl = QLabel(title)
        self.title_lbl.setStyleSheet(
            "font-size: 12px; font-weight: 500; border: none; background: transparent;"
        )
        row.addWidget(self.title_lbl, 1)

        self.status_lbl = QLabel("Pending")
        self.status_lbl.setStyleSheet(
            "font-size: 11px; color: #536079; border: none; background: transparent;"
        )
        row.addWidget(self.status_lbl)

        self.set_state("pending")

    def set_state(self, state: str, detail: str = "") -> None:
        self._state = state
        if state == "completed":
            self.dot.setText("✓")
            self.dot.setStyleSheet(
                "color: #10B981; font-weight: 700; border: none; background: transparent;"
            )
            self.title_lbl.setStyleSheet(
                "font-size: 12px; font-weight: 500; color: #E2E8F0; "
                "border: none; background: transparent;"
            )
            self.status_lbl.setText(detail or "Done")
            self.status_lbl.setStyleSheet(
                "font-size: 11px; color: #6EE7B7; border: none; background: transparent;"
            )
            self.setStyleSheet(
                "SentinelProgressStep { background-color: rgba(16, 185, 129, 0.08); "
                "border: 1px solid rgba(16, 185, 129, 0.24); border-radius: 8px; }"
            )
        elif state == "active":
            self.dot.setText("●")
            self.dot.setStyleSheet(
                "color: #65D9FF; font-size: 10px; border: none; background: transparent;"
            )
            self.title_lbl.setStyleSheet(
                "font-size: 12px; font-weight: 600; color: #FFFFFF; "
                "border: none; background: transparent;"
            )
            self.status_lbl.setText(detail or "In progress")
            self.status_lbl.setStyleSheet(
                "font-size: 11px; color: #65D9FF; font-weight: 600; "
                "border: none; background: transparent;"
            )
            self.setStyleSheet(
                "SentinelProgressStep { background-color: rgba(101, 217, 255, 0.11); "
                "border: 1px solid rgba(101, 217, 255, 0.36); border-radius: 8px; }"
            )
        elif state == "failed":
            self.dot.setText("!")
            self.dot.setStyleSheet(
                "color: #EF4444; font-weight: 800; border: none; background: transparent;"
            )
            self.title_lbl.setStyleSheet(
                "font-size: 12px; font-weight: 600; color: #FCA5A5; "
                "border: none; background: transparent;"
            )
            self.status_lbl.setText(detail or "Failed")
            self.status_lbl.setStyleSheet(
                "font-size: 11px; color: #FCA5A5; border: none; background: transparent;"
            )
            self.setStyleSheet(
                "SentinelProgressStep { background-color: rgba(239, 68, 68, 0.12); "
                "border: 1px solid rgba(239, 68, 68, 0.38); border-radius: 8px; }"
            )
        else:
            self.dot.setText("○")
            self.dot.setStyleSheet(
                "color: #536079; font-size: 10px; border: none; background: transparent;"
            )
            self.title_lbl.setStyleSheet(
                "font-size: 12px; font-weight: 400; color: #6B7B94; "
                "border: none; background: transparent;"
            )
            self.status_lbl.setText(detail or "Pending")
            self.status_lbl.setStyleSheet(
                "font-size: 11px; color: #536079; border: none; background: transparent;"
            )
            self.setStyleSheet(
                "SentinelProgressStep { background-color: rgba(255, 255, 255, 0.02); "
                "border: 1px solid rgba(255, 255, 255, 0.06); border-radius: 8px; }"
            )


class SentinelLoadingOverlay(QFrame):
    """Translucent glass overlay covering a parent panel during async work."""

    cancel_requested = Signal()

    def __init__(self, parent: QWidget | None = None, *, cancellable: bool = False) -> None:
        super().__init__(parent)
        self.setStyleSheet(
            "QFrame { background-color: rgba(9, 11, 18, 0.80); border-radius: 12px; }"
        )
        outer = QVBoxLayout(self)
        outer.setAlignment(Qt.AlignmentFlag.AlignCenter)

        card = GlassCard(elevated=True, padding=22)
        card.setMaximumWidth(360)
        card.body_layout().setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.spinner = SentinelSpinner(size=34, stroke=3.0)
        card.body_layout().addWidget(self.spinner, alignment=Qt.AlignmentFlag.AlignCenter)

        self.title_lbl = QLabel("Processing...")
        self.title_lbl.setProperty("role", "sectionTitle")
        self.title_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        card.body_layout().addWidget(self.title_lbl)

        self.status_lbl = QLabel("")
        self.status_lbl.setProperty("role", "muted")
        self.status_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.status_lbl.setWordWrap(True)
        card.body_layout().addWidget(self.status_lbl)

        self.progress = SentinelProgressBar()
        card.body_layout().addWidget(self.progress)

        self.cancel_btn = QPushButton("Cancel")
        self.cancel_btn.setProperty("variant", "danger")
        self.cancel_btn.clicked.connect(self.cancel_requested.emit)
        self.cancel_btn.setVisible(cancellable)
        card.body_layout().addWidget(self.cancel_btn, alignment=Qt.AlignmentFlag.AlignCenter)

        outer.addWidget(card)
        self.hide()

    def show_loading(
        self, title: str, status: str = "", *, progress: int | None = None
    ) -> None:
        self.title_lbl.setText(title)
        self.status_lbl.setText(status)
        if progress is None:
            self.progress.set_indeterminate(True)
        else:
            self.progress.set_indeterminate(False)
            self.progress.setValue(max(0, min(100, progress)))
        parent = self.parentWidget()
        if parent is not None:
            self.setGeometry(parent.rect())
        self.show()
        self.raise_()
        self.spinner.start()

    def hide_loading(self) -> None:
        self.spinner.stop()
        self.hide()


class SentinelLoadingDialog(QDialog):
    """Modal OBSIDIAN GLASS loading dialog for explicit user-awaited tasks."""

    cancel_requested = Signal()

    def __init__(
        self,
        title: str,
        status: str = "",
        *,
        cancellable: bool = True,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setModal(True)
        self.setFixedWidth(380)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        card = GlassCard(elevated=True, padding=24)
        card.body_layout().setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.spinner = SentinelSpinner(size=36, stroke=3.0)
        card.body_layout().addWidget(self.spinner, alignment=Qt.AlignmentFlag.AlignCenter)

        self.title_lbl = QLabel(title)
        self.title_lbl.setProperty("role", "sectionTitle")
        self.title_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        card.body_layout().addWidget(self.title_lbl)

        self.status_lbl = QLabel(status)
        self.status_lbl.setProperty("role", "muted")
        self.status_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.status_lbl.setWordWrap(True)
        card.body_layout().addWidget(self.status_lbl)

        self.progress = SentinelProgressBar()
        self.progress.set_indeterminate(True)
        card.body_layout().addWidget(self.progress)

        self.cancel_btn = QPushButton("Cancel")
        self.cancel_btn.setProperty("variant", "danger")
        self.cancel_btn.clicked.connect(self.cancel_requested.emit)
        self.cancel_btn.setVisible(cancellable)
        card.body_layout().addWidget(self.cancel_btn, alignment=Qt.AlignmentFlag.AlignCenter)
        root.addWidget(card)

    def showEvent(self, event: object) -> None:  # noqa: N802
        super().showEvent(event)  # type: ignore[arg-type]
        self.spinner.start()

    def hideEvent(self, event: object) -> None:  # noqa: N802
        self.spinner.stop()
        super().hideEvent(event)  # type: ignore[arg-type]


class VoiceWaveIndicator(QWidget):
    """Compact audio-wave QPainter indicator active strictly during voice generation."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(36, 18)
        self._phase = 0.0
        self._active = False
        self._reduced = False
        self._timer = QTimer(self)
        self._timer.setInterval(55)
        self._timer.timeout.connect(self._tick)

    def set_active(self, active: bool) -> None:
        self._active = active
        if active and not self._reduced and self.isVisible():
            self._timer.start()
        else:
            self._timer.stop()
        self.update()

    def set_reduced_motion(self, reduced: bool) -> None:
        self._reduced = reduced
        if reduced:
            self._timer.stop()
        elif self._active and self.isVisible():
            self._timer.start()

    def showEvent(self, event: object) -> None:  # noqa: N802
        super().showEvent(event)  # type: ignore[arg-type]
        if self._active and not self._reduced:
            self._timer.start()

    def hideEvent(self, event: object) -> None:  # noqa: N802
        self._timer.stop()
        super().hideEvent(event)  # type: ignore[arg-type]

    def _tick(self) -> None:
        self._phase = (self._phase + 0.35) % (2.0 * math.pi)
        self.update()

    def paintEvent(self, event: object) -> None:  # noqa: N802
        del event
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        bar_count = 5
        bar_w = 3.5
        gap = 3.5
        start_x = (self.width() - (bar_count * bar_w + (bar_count - 1) * gap)) / 2.0
        mid_y = self.height() / 2.0

        for idx in range(bar_count):
            if self._active and not self._reduced:
                h = 5.0 + 10.0 * abs(math.sin(self._phase + idx * 0.72))
            else:
                h = 5.0 + (idx % 3) * 2.5
            x = start_x + idx * (bar_w + gap)
            color = QColor("#65D9FF" if idx % 2 == 0 else "#9366FF")
            if not self._active:
                color.setAlpha(90)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(color)
            p.drawRoundedRect(QRectF(x, mid_y - h / 2.0, bar_w, h), 1.8, 1.8)
        p.end()


class _AnalysisRadarWidget(QWidget):
    """Restrained geometric radar ring encircling the official SENTINEL AI emblem."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(104, 104)
        self._angle = 0.0
        self._running = False
        self._reduced = False
        self._logo = make_brand_pixmap(48)
        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self._tick)

    def start(self) -> None:
        self._running = True
        if not self._reduced and self.isVisible():
            self._timer.start()
        self.update()

    def stop(self) -> None:
        self._running = False
        self._timer.stop()
        self.update()

    def set_reduced_motion(self, reduced: bool) -> None:
        self._reduced = reduced
        if reduced:
            self._timer.stop()
        elif self._running and self.isVisible():
            self._timer.start()

    def showEvent(self, event: object) -> None:  # noqa: N802
        super().showEvent(event)  # type: ignore[arg-type]
        if self._running and not self._reduced:
            self._timer.start()

    def hideEvent(self, event: object) -> None:  # noqa: N802
        self._timer.stop()
        super().hideEvent(event)  # type: ignore[arg-type]

    def _tick(self) -> None:
        self._angle = (self._angle + 3.2) % 360.0
        self.update()

    def paintEvent(self, event: object) -> None:  # noqa: N802
        del event
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        cx, cy = self.width() / 2.0, self.height() / 2.0

        # Outer hairline ring
        p.setPen(QPen(QColor(255, 255, 255, 22), 1.0))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(QPointF(cx, cy), 46.0, 46.0)

        # Sweeping violet/blue scan arc
        arc_rect = QRectF(cx - 46.0, cy - 46.0, 92.0, 92.0)
        grad = QLinearGradient(arc_rect.left(), arc_rect.top(), arc_rect.right(), arc_rect.bottom())
        grad.setColorAt(0.0, QColor("#9366FF"))
        grad.setColorAt(1.0, QColor("#65D9FF"))
        pen = QPen(grad, 2.4)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        p.drawArc(arc_rect, int(-self._angle * 16), int(85 * 16))

        # Orbiting indicator dot
        rad = math.radians(self._angle)
        ox = cx + math.cos(rad) * 38.0
        oy = cy + math.sin(rad) * 38.0
        p.setPen(QPen(QColor(255, 255, 255, 16), 1.0))
        p.drawEllipse(QPointF(cx, cy), 38.0, 38.0)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#65D9FF"))
        p.drawEllipse(QPointF(ox, oy), 2.8, 2.8)

        # Center logo
        lw, lh = 48.0, 48.0
        p.drawPixmap(QRectF(cx - lw / 2, cy - lh / 2, lw, lh).toRect(), self._logo)
        p.end()


ANALYSIS_STAGE_LABELS: tuple[tuple[str, str], ...] = (
    ("prepare", "Preparing recording"),
    ("metadata", "Reading video metadata"),
    ("segments", "Processing gameplay segments"),
    ("upload", "Uploading media to Gemini"),
    ("waiting", "Waiting for AI analysis"),
    ("evaluate", "Evaluating gameplay observations"),
    ("coaching", "Generating coaching recommendations"),
    ("save", "Saving match report"),
)


class AnalysisIntelligencePanel(GlassCard):
    """Specialized Gemini post-match analysis visualization with real stage timeline."""

    cancel_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(elevated=True, padding=18, parent=parent)
        top = QHBoxLayout()
        top.setSpacing(18)

        self.radar = _AnalysisRadarWidget()
        top.addWidget(self.radar)

        info_col = QVBoxLayout()
        info_col.setSpacing(6)
        hdr = QLabel("SENTINEL INTELLIGENCE ENGINE")
        hdr.setStyleSheet(
            "font-size: 10.5px; font-weight: 700; color: #B49AFF; letter-spacing: 1px;"
        )
        self.status_lbl = QLabel("Preparing post-match review...")
        self.status_lbl.setProperty("role", "sectionTitle")
        self.status_lbl.setWordWrap(True)

        self.progress_bar = SentinelProgressBar()
        info_col.addWidget(hdr)
        info_col.addWidget(self.status_lbl)
        info_col.addWidget(self.progress_bar)

        btn_row = QHBoxLayout()
        self.pct_lbl = QLabel("0%")
        self.pct_lbl.setProperty("role", "muted")
        btn_row.addWidget(self.pct_lbl, 1)
        self.cancel_btn = QPushButton("  Cancel Analysis")
        self.cancel_btn.setProperty("variant", "danger")
        self.cancel_btn.setIcon(make_icon("stop", "#FCA5A5", 13))
        self.cancel_btn.clicked.connect(self.cancel_requested.emit)
        btn_row.addWidget(self.cancel_btn)
        info_col.addLayout(btn_row)
        top.addLayout(info_col, 1)
        self.body_layout().addLayout(top)

        self._steps: list[tuple[str, SentinelProgressStep]] = []
        steps_grid = QVBoxLayout()
        steps_grid.setSpacing(5)
        for key, label in ANALYSIS_STAGE_LABELS:
            step = SentinelProgressStep(label)
            self._steps.append((key, step))
            steps_grid.addWidget(step)
        self.body_layout().addLayout(steps_grid)
        self.hide()

    def set_reduced_motion(self, reduced: bool) -> None:
        self.radar.set_reduced_motion(reduced)

    def update_progress(self, active: bool, pct: int, message: str) -> None:
        self.setVisible(active)
        if not active:
            self.radar.stop()
            return
        self.radar.start()
        clamped = max(0, min(100, pct))
        self.status_lbl.setText(message or "Processing gameplay recording...")
        if clamped <= 0:
            self.progress_bar.set_indeterminate(True)
            self.pct_lbl.setText("Working...")
        else:
            self.progress_bar.set_indeterminate(False)
            self.progress_bar.setValue(clamped)
            self.pct_lbl.setText(f"{clamped}%")

        # Map real PostMatchAnalysisService percentage bands onto the 8 stages
        stage_idx = 0
        if clamped >= 95:
            stage_idx = 7
        elif clamped >= 88:
            stage_idx = 6
        elif clamped >= 75:
            stage_idx = 5
        elif clamped >= 56:
            stage_idx = 4
        elif clamped >= 44:
            stage_idx = 3
        elif clamped >= 15:
            stage_idx = 2
        elif clamped >= 5:
            stage_idx = 1

        for idx, (_key, step) in enumerate(self._steps):
            if idx < stage_idx:
                step.set_state("completed")
            elif idx == stage_idx:
                step.set_state("active", "Active")
            else:
                step.set_state("pending")
