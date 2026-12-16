"""Left navigation sidebar rail for the 7 primary SENTINEL AI sections."""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from sentinel_ai.ui.icons import make_brand_pixmap, make_icon
from sentinel_ai.ui.widgets.common import StatusBadge


@dataclass(frozen=True, slots=True)
class NavSectionSpec:
    """Descriptor for a primary navigation item."""

    key: str
    label: str
    icon_name: str


NAV_SECTIONS: tuple[NavSectionSpec, ...] = (
    NavSectionSpec("dashboard", "Dashboard", "dashboard"),
    NavSectionSpec("recording_studio", "Recording Studio", "record"),
    NavSectionSpec("match_analysis", "Match Analysis", "analysis"),
    NavSectionSpec("coaching_centre", "Coaching Centre", "coaching"),
    NavSectionSpec("player_profile", "Player Profile", "profile"),
    NavSectionSpec("competitive_profile", "Competitive Profile", "competitive"),
    NavSectionSpec("match_history", "Match History", "history"),
    NavSectionSpec("ai_settings", "AI Settings", "settings"),
)


class SidebarRail(QFrame):
    """Fixed-width tactical navigation rail with live recording & API indicators."""

    section_selected = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("SidebarRail")
        self.setFixedWidth(238)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 18, 14, 16)
        layout.setSpacing(6)

        # Brand header
        brand_row = QHBoxLayout()
        brand_row.setSpacing(10)
        emblem = QLabel()
        emblem.setPixmap(make_brand_pixmap(34))
        brand_row.addWidget(emblem)

        brand_text = QVBoxLayout()
        brand_text.setSpacing(1)
        title = QLabel("SENTINEL AI")
        title.setStyleSheet("font-size: 15px; font-weight: 800; letter-spacing: 0.8px;")
        sub = QLabel("POST-MATCH COACH")
        sub.setStyleSheet("font-size: 10px; font-weight: 700; color: #8B5CF6; letter-spacing: 1px;")
        brand_text.addWidget(title)
        brand_text.addWidget(sub)
        brand_row.addLayout(brand_text, 1)
        layout.addLayout(brand_row)

        layout.addSpacing(14)

        nav_label = QLabel("WORKSPACE")
        nav_label.setStyleSheet(
            "font-size: 10.5px; font-weight: 700; color: #64748B; "
            "letter-spacing: 1px; padding-left: 8px;"
        )
        layout.addWidget(nav_label)

        self._buttons: dict[str, QPushButton] = {}
        for spec in NAV_SECTIONS:
            btn = QPushButton(f"  {spec.label}")
            btn.setAccessibleName(spec.label)
            btn.setToolTip(f"Open {spec.label}")
            btn.setProperty("navItem", "true")
            btn.setProperty("active", "false")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setIcon(make_icon(spec.icon_name, "#94A3B8", 18))
            btn.setIconSize(QSize(18, 18))
            btn.clicked.connect(lambda _checked=False, k=spec.key: self.section_selected.emit(k))
            self._buttons[spec.key] = btn
            layout.addWidget(btn)

        layout.addStretch(1)

        # Live recording indicator card in sidebar footer
        self.recording_card = QFrame()
        self.recording_card.setStyleSheet(
            "background-color: rgba(239, 68, 68, 0.14); "
            "border: 1px solid rgba(239, 68, 68, 0.45); border-radius: 10px;"
        )
        rec_layout = QVBoxLayout(self.recording_card)
        rec_layout.setContentsMargins(12, 10, 12, 10)
        rec_layout.setSpacing(4)
        self.recording_title = QLabel("● RECORDING LIVE")
        self.recording_title.setStyleSheet("color: #FCA5A5; font-size: 11px; font-weight: 800;")
        self.recording_timer = QLabel("00:00:00")
        self.recording_timer.setStyleSheet(
            "font-family: 'Cascadia Mono', 'Consolas', monospace; "
            "color: #FFFFFF; font-size: 15px; font-weight: 700;"
        )
        rec_layout.addWidget(self.recording_title)
        rec_layout.addWidget(self.recording_timer)
        self.recording_card.setVisible(False)
        layout.addWidget(self.recording_card)

        # Footer system readiness
        footer = QFrame()
        footer.setProperty("cardSubtle", "true")
        f_layout = QVBoxLayout(footer)
        f_layout.setContentsMargins(12, 10, 12, 10)
        f_layout.setSpacing(6)
        self.api_badge = StatusBadge("Gemini Key: Checking", "neutral")
        f_layout.addWidget(self.api_badge)
        integrity_note = QLabel("Post-match only · Zero in-game hooks")
        integrity_note.setProperty("role", "muted")
        integrity_note.setWordWrap(True)
        f_layout.addWidget(integrity_note)
        layout.addWidget(footer)

    def set_active_section(self, key: str) -> None:
        for spec in NAV_SECTIONS:
            btn = self._buttons[spec.key]
            is_active = spec.key == key
            btn.setProperty("active", "true" if is_active else "false")
            icon_color = "#C4B5FD" if is_active else "#94A3B8"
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
            self.api_badge.setText("Gemini Key: Not Set")
            self.api_badge.set_tone("warning")
