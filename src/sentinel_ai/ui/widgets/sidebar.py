"""Collapsible OBSIDIAN GLASS navigation sidebar rail."""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, QSize, Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from sentinel_ai.ui.icons import make_brand_pixmap, make_icon
from sentinel_ai.ui.widgets.common import StatusBadge


@dataclass(frozen=True, slots=True)
class NavSectionSpec:
    """Descriptor for a primary navigation item."""

    key: str
    label: str
    icon_name: str
    group: str = "WORKSPACE"


NAV_SECTIONS: tuple[NavSectionSpec, ...] = (
    NavSectionSpec("dashboard", "Dashboard", "dashboard", "WORKSPACE"),
    NavSectionSpec("recording_studio", "Recording Studio", "record", "WORKSPACE"),
    NavSectionSpec("match_analysis", "Match Analysis", "analysis", "WORKSPACE"),
    NavSectionSpec("coaching_centre", "Coaching Centre", "coaching", "COACHING"),
    NavSectionSpec("player_profile", "Player Profile", "profile", "ANALYTICS"),
    NavSectionSpec("competitive_profile", "Competitive Profile", "competitive", "ANALYTICS"),
    NavSectionSpec("match_history", "Match History", "history", "ANALYTICS"),
    NavSectionSpec("ai_settings", "AI Settings", "settings", "SYSTEM"),
)


class NavigationItem(QPushButton):
    """Single glass navigation item with active violet bar and collapsed tooltip support."""

    def __init__(self, spec: NavSectionSpec, parent: QWidget | None = None) -> None:
        super().__init__(f"  {spec.label}", parent)
        self.spec = spec
        self.setAccessibleName(spec.label)
        self.setToolTip(f"Open {spec.label}")
        self.setProperty("navItem", "true")
        self.setProperty("active", "false")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setIcon(make_icon(spec.icon_name, "#A5B4CB", 18))
        self.setIconSize(QSize(18, 18))

    def set_compact(self, compact: bool) -> None:
        self.setText("" if compact else f"  {self.spec.label}")


class SidebarRail(QFrame):
    """Collapsible glass navigation rail supporting expanded and compact icon-only modes."""

    section_selected = Signal(str)

    _EXPANDED_W = 236
    _COLLAPSED_W = 68

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("SidebarRail")
        self.setFixedWidth(self._EXPANDED_W)
        self._collapsed = False
        self.reduced_motion = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 14, 12, 14)
        layout.setSpacing(5)

        # Compact navigation header + collapse button
        top_row = QHBoxLayout()
        top_row.setSpacing(8)
        self.emblem = QLabel()
        self.emblem.setPixmap(make_brand_pixmap(30))
        top_row.addWidget(self.emblem)

        self.brand_col = QWidget()
        bc_l = QVBoxLayout(self.brand_col)
        bc_l.setContentsMargins(0, 0, 0, 0)
        bc_l.setSpacing(0)
        title = QLabel("OBSIDIAN")
        title.setStyleSheet(
            "font-size: 11px; font-weight: 700; color: #F1F5F9; letter-spacing: 1.2px;"
        )
        sub = QLabel("COACHING SUITE")
        sub.setStyleSheet(
            "font-size: 9.5px; font-weight: 600; color: #B49AFF; letter-spacing: 0.9px;"
        )
        bc_l.addWidget(title)
        bc_l.addWidget(sub)
        top_row.addWidget(self.brand_col, 1)

        self.collapse_btn = QPushButton()
        self.collapse_btn.setFixedSize(28, 28)
        self.collapse_btn.setIcon(make_icon("collapse", "#A5B4CB", 14))
        self.collapse_btn.setAccessibleName("Toggle sidebar width")
        self.collapse_btn.setToolTip("Collapse sidebar")
        self.collapse_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.collapse_btn.clicked.connect(self.toggle_collapsed)
        top_row.addWidget(self.collapse_btn)
        layout.addLayout(top_row)

        layout.addSpacing(8)

        self._group_labels: list[QLabel] = []
        self._buttons: dict[str, NavigationItem] = {}
        current_group = ""
        for spec in NAV_SECTIONS:
            if spec.group != current_group:
                current_group = spec.group
                if self._group_labels:
                    layout.addSpacing(4)
                grp_lbl = QLabel(current_group)
                grp_lbl.setStyleSheet(
                    "font-size: 10px; font-weight: 600; color: #6B7B94; "
                    "letter-spacing: 1px; padding-left: 8px; padding-top: 2px;"
                )
                self._group_labels.append(grp_lbl)
                layout.addWidget(grp_lbl)

            btn = NavigationItem(spec)
            btn.clicked.connect(lambda _checked=False, k=spec.key: self.section_selected.emit(k))
            self._buttons[spec.key] = btn
            layout.addWidget(btn)

        layout.addStretch(1)

        # Live recording indicator card in sidebar footer
        self.recording_card = QFrame()
        self.recording_card.setStyleSheet(
            "background-color: rgba(239, 68, 68, 0.14); "
            "border: 1px solid rgba(239, 68, 68, 0.42); border-radius: 10px;"
        )
        rec_layout = QVBoxLayout(self.recording_card)
        rec_layout.setContentsMargins(10, 8, 10, 8)
        rec_layout.setSpacing(3)
        self.recording_title = QLabel("LIVE CAPTURE")
        self.recording_title.setStyleSheet("color: #FCA5A5; font-size: 10px; font-weight: 700;")
        self.recording_timer = QLabel("00:00:00")
        self.recording_timer.setStyleSheet(
            "font-family: 'Cascadia Mono', 'Consolas', monospace; "
            "color: #FFFFFF; font-size: 14px; font-weight: 700;"
        )
        rec_layout.addWidget(self.recording_title)
        rec_layout.addWidget(self.recording_timer)
        self.recording_card.setVisible(False)
        layout.addWidget(self.recording_card)

        # Footer system readiness
        self.footer_card = QFrame()
        self.footer_card.setProperty("material", "panel")
        f_layout = QVBoxLayout(self.footer_card)
        f_layout.setContentsMargins(10, 9, 10, 9)
        f_layout.setSpacing(5)
        self.api_badge = StatusBadge("Gemini Key: Checking", "neutral")
        f_layout.addWidget(self.api_badge)
        self.integrity_note = QLabel("Post-match only · Zero game hooks")
        self.integrity_note.setProperty("role", "muted")
        self.integrity_note.setWordWrap(True)
        f_layout.addWidget(self.integrity_note)
        layout.addWidget(self.footer_card)

    @property
    def is_collapsed(self) -> bool:
        return self._collapsed

    def toggle_collapsed(self) -> None:
        self.set_collapsed(not self._collapsed)

    def set_collapsed(self, collapsed: bool) -> None:
        self._collapsed = collapsed
        target_w = self._COLLAPSED_W if collapsed else self._EXPANDED_W
        self.brand_col.setVisible(not collapsed)
        self.footer_card.setVisible(not collapsed)
        self.recording_title.setVisible(not collapsed)
        for lbl in self._group_labels:
            lbl.setVisible(not collapsed)
        for btn in self._buttons.values():
            btn.set_compact(collapsed)

        self.collapse_btn.setIcon(make_icon("expand" if collapsed else "collapse", "#A5B4CB", 14))
        self.collapse_btn.setToolTip("Expand sidebar" if collapsed else "Collapse sidebar")

        if self.reduced_motion:
            self.setFixedWidth(target_w)
            return

        start_w = self.width()
        for prop in (b"minimumWidth", b"maximumWidth"):
            anim = QPropertyAnimation(self, prop, self)
            anim.setDuration(150)
            anim.setEasingCurve(QEasingCurve.Type.OutCubic)
            anim.setStartValue(start_w)
            anim.setEndValue(target_w)
            anim.start()

    def set_active_section(self, key: str) -> None:
        for spec in NAV_SECTIONS:
            btn = self._buttons[spec.key]
            is_active = spec.key == key
            btn.setProperty("active", "true" if is_active else "false")
            icon_color = "#FFFFFF" if is_active else "#A5B4CB"
            btn.setIcon(make_icon(spec.icon_name, icon_color, 18))
            btn.style().unpolish(btn)
            btn.style().polish(btn)

    def set_recording_active(self, active: bool, elapsed_text: str = "00:00:00") -> None:
        self.recording_card.setVisible(active)
        self.recording_timer.setText(elapsed_text)

    def set_api_key_status(self, configured: bool) -> None:
        if configured:
            self.api_badge.setText("Gemini Key: Configured")
            self.api_badge.set_tone("success")
        else:
            self.api_badge.setText("Gemini Key: Missing")
            self.api_badge.set_tone("warning")
