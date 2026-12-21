"""Frameless OBSIDIAN GLASS desktop shell hosting all SENTINEL AI workspaces."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QCloseEvent, QIcon, QResizeEvent
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from sentinel_ai import __app_name__, __version__
from sentinel_ai.coaching import format_rank_display
from sentinel_ai.ui.chrome import CustomTitleBar, FramelessMainWindow
from sentinel_ai.ui.icons import make_brand_pixmap, make_icon
from sentinel_ai.ui.pages import (
    AISettingsPage,
    CoachingCentrePage,
    CompetitiveProfilePage,
    DashboardPage,
    MatchAnalysisPage,
    MatchHistoryPage,
    PlayerProfilePage,
    RecordingStudioPage,
)
from sentinel_ai.ui.state import AppController
from sentinel_ai.ui.widgets import LoadingBanner, SidebarRail, StatusBadge, ToastManager

_PAGE_META: dict[str, tuple[str, str]] = {
    "dashboard": (
        "Dashboard",
        "Match overview, longitudinal progression, and prioritized coaching focus",
    ),
    "recording_studio": (
        "Recording Studio",
        "Zero-copy desktop capture, NVENC quality presets, audio routing, and library",
    ),
    "match_analysis": (
        "Match Analysis",
        "Inspect completed recordings, structured Gemini evidence, and video timeline",
    ),
    "coaching_centre": (
        "Coaching Centre",
        "Natural voice debrief, 6-part coaching evaluations, drills, and Q&A",
    ),
    "player_profile": (
        "Player Profile",
        "Evidence-gated mechanical, tactical, map, and agent analytics",
    ),
    "competitive_profile": (
        "Competitive Profile",
        "Rank-adaptive coaching calibration, Riot Sign On status, and career statistics",
    ),
    "match_history": (
        "Match History",
        "Search, filter, and manage locally recorded and analyzed matches",
    ),
    "ai_settings": (
        "AI Settings",
        "Gemini credentials, models, voice, privacy, storage, and performance telemetry",
    ),
}


class SentinelMainWindow(FramelessMainWindow):
    """Frameless OBSIDIAN GLASS main window housing all 8 workspaces cleanly."""

    def __init__(self, controller: AppController, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._controller = controller
        self._current_key = "dashboard"

        self.setWindowTitle(f"{__app_name__} v{__version__} — Competitive Gameplay Intelligence")
        self.setWindowIcon(QIcon(make_brand_pixmap(64)))
        self._configure_responsive_bounds()

        # Root shell housing custom frameless title bar + workspace
        shell = QWidget()
        shell.setObjectName("WindowShell")
        shell.setProperty("maximized", "false")
        self.setCentralWidget(shell)

        shell_layout = QVBoxLayout(shell)
        shell_layout.setContentsMargins(0, 0, 0, 0)
        shell_layout.setSpacing(0)

        self.title_bar = CustomTitleBar()
        self.install_custom_title_bar(self.title_bar)
        shell_layout.addWidget(self.title_bar)

        workspace_row = QWidget()
        workspace_row.setObjectName("SentinelRoot")
        outer = QHBoxLayout(workspace_row)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # Left glass navigation rail
        self.sidebar = SidebarRail()
        self.sidebar.section_selected.connect(lambda key: self.navigate_to(key))
        outer.addWidget(self.sidebar)

        # Right content column
        content_col = QVBoxLayout()
        content_col.setContentsMargins(0, 0, 0, 0)
        content_col.setSpacing(0)

        # Compact obsidian glass workspace header bar
        header = QFrame()
        header.setObjectName("TopHeaderBar")
        header.setFixedHeight(58)
        h_layout = QHBoxLayout(header)
        h_layout.setContentsMargins(24, 8, 24, 8)
        h_layout.setSpacing(12)

        title_stack = QVBoxLayout()
        title_stack.setSpacing(1)
        crumb_row = QHBoxLayout()
        crumb_row.setSpacing(6)
        self.breadcrumb_lbl = QLabel("SENTINEL AI /")
        self.breadcrumb_lbl.setStyleSheet(
            "font-size: 10.5px; font-weight: 600; color: #6B7B94; letter-spacing: 0.7px;"
        )
        crumb_row.addWidget(self.breadcrumb_lbl)

        self.header_title = QLabel("Dashboard")
        self.header_title.setProperty("role", "pageTitle")
        self.header_title.setStyleSheet("font-size: 17px; font-weight: 600; color: #F1F5F9;")
        crumb_row.addWidget(self.header_title)
        crumb_row.addStretch(1)
        title_stack.addLayout(crumb_row)

        self.header_subtitle = QLabel("")
        self.header_subtitle.setProperty("role", "muted")
        title_stack.addWidget(self.header_subtitle)
        h_layout.addLayout(title_stack, 1)

        self.header_profile_badge = StatusBadge("Unranked", "neutral")
        self.header_profile_badge.setCursor(Qt.CursorShape.PointingHandCursor)
        self.header_profile_badge.setToolTip("Open Competitive Profile")
        h_layout.addWidget(self.header_profile_badge)

        self.header_live_badge = StatusBadge("● LIVE CAPTURE", "danger")
        self.header_live_badge.setVisible(False)
        h_layout.addWidget(self.header_live_badge)

        self.quick_record_btn = QPushButton("  Recording Studio")
        self.quick_record_btn.setIcon(make_icon("record", "#B49AFF", 14))
        self.quick_record_btn.setToolTip("Open Recording Studio")
        self.quick_record_btn.clicked.connect(lambda: self.navigate_to("recording_studio"))
        h_layout.addWidget(self.quick_record_btn)

        content_col.addWidget(header)

        # Non-blocking loading indicator strip
        loading_wrap = QWidget()
        lw_layout = QVBoxLayout(loading_wrap)
        lw_layout.setContentsMargins(24, 8, 24, 0)
        self.loading_banner = LoadingBanner()
        lw_layout.addWidget(self.loading_banner)
        content_col.addWidget(loading_wrap)

        # Stacked workspace pages
        self.stack = QStackedWidget()
        self._pages: dict[str, QWidget] = {
            "dashboard": DashboardPage(controller),
            "recording_studio": RecordingStudioPage(controller),
            "match_analysis": MatchAnalysisPage(controller),
            "coaching_centre": CoachingCentrePage(controller),
            "player_profile": PlayerProfilePage(controller),
            "competitive_profile": CompetitiveProfilePage(controller),
            "match_history": MatchHistoryPage(controller),
            "ai_settings": AISettingsPage(controller),
        }
        for page in self._pages.values():
            self.stack.addWidget(page)
        content_col.addWidget(self.stack, 1)

        outer.addLayout(content_col, 1)
        shell_layout.addWidget(workspace_row, 1)

        # Floating toast notifications inside the glass shell
        self.toast_manager = ToastManager(shell)

        # Connect controller signals
        self._controller.navigation_requested.connect(self.navigate_to)
        self._controller.toast_requested.connect(self.toast_manager.show_toast)
        self._controller.loading_changed.connect(self.loading_banner.set_loading)
        self._controller.recording_state_changed.connect(self._on_recording_state_changed)
        self._controller.recording_tick.connect(self._on_recording_tick)
        self._controller.credentials_changed.connect(self.sidebar.set_api_key_status)
        self._controller.data_changed.connect(self._refresh_header_context)
        self._controller.settings_changed.connect(self._apply_motion_preferences)

        self.sidebar.set_api_key_status(self._controller.has_api_key())
        self._apply_motion_preferences()
        self._refresh_header_context()
        self.navigate_to("dashboard")

    def _configure_responsive_bounds(self) -> None:
        self.setMinimumSize(1024, 650)
        screen = QApplication.primaryScreen()
        if screen is not None:
            avail = screen.availableGeometry()
            if avail.width() <= 1400 or avail.height() <= 800:
                self.resize(min(1260, avail.width() - 32), min(700, avail.height() - 24))
                return
        self.resize(1380, 860)

    def _apply_motion_preferences(self) -> None:
        reduced = bool(self._controller.get_settings().reduced_motion)
        self.sidebar.reduced_motion = reduced
        self.toast_manager.reduced_motion = reduced
        analysis_page = self._pages.get("match_analysis")
        if isinstance(analysis_page, MatchAnalysisPage):
            analysis_page.progress_card.set_reduced_motion(reduced)
        coaching_page = self._pages.get("coaching_centre")
        if isinstance(coaching_page, CoachingCentrePage):
            coaching_page.voice_wave.set_reduced_motion(reduced)

    def _refresh_header_context(self) -> None:
        profile = self._controller.get_profile()
        comp = self._controller.get_competitive_profile()
        rank_txt = format_rank_display(
            comp.current_rank, comp.rank_division, None
        )
        tag = profile.player_tag or comp.riot_id or "Local Player"
        self.header_profile_badge.setText(f"{tag} · {rank_txt}")
        self.header_profile_badge.set_tone(
            "success" if comp.rank_source == "riot_verified" else "purple"
        )

    def navigate_to(self, key: str, item_id: str = "") -> None:
        if key not in self._pages:
            return
        self._current_key = key
        page = self._pages[key]
        self.stack.setCurrentWidget(page)
        self.sidebar.set_active_section(key)

        title, subtitle = _PAGE_META.get(key, ("SENTINEL AI", ""))
        self.header_title.setText(title)
        self.header_subtitle.setText(subtitle)
        self.quick_record_btn.setVisible(key != "recording_studio")

        # Auto-compact sidebar on tighter laptop widths if needed
        if self.width() <= 1100 and not self.sidebar.is_collapsed:
            self.sidebar.set_collapsed(True)

        refresh_fn = getattr(page, "refresh", None)
        if callable(refresh_fn):
            refresh_fn()

        if key == "match_analysis" and item_id and isinstance(page, MatchAnalysisPage):
            page.select_recording(item_id)
        elif key == "coaching_centre" and item_id and isinstance(page, CoachingCentrePage):
            page.select_report(item_id)

    def current_section(self) -> str:
        return self._current_key

    def _on_recording_state_changed(self, is_recording: bool, _status: str) -> None:
        elapsed = AppController.format_timer_hms(self._controller.recording_elapsed_seconds)
        self.sidebar.set_recording_active(is_recording, elapsed)
        self.title_bar.set_recording_status(is_recording, elapsed)
        self.header_live_badge.setVisible(is_recording)

    def _on_recording_tick(self, elapsed_sec: int) -> None:
        text = AppController.format_timer_hms(elapsed_sec)
        self.sidebar.set_recording_active(True, text)
        self.title_bar.set_recording_status(True, text)
        self.header_live_badge.setText(f"● LIVE CAPTURE · {text}")

    def resizeEvent(self, event: QResizeEvent) -> None:  # noqa: N802 - Qt override
        super().resizeEvent(event)
        self.toast_manager.reposition()

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802 - Qt override
        if self._controller.is_recording:
            ans = QMessageBox.question(
                self,
                "Active Recording in Progress",
                "A gameplay recording is currently active. Stop and save the recording "
                "before closing?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Cancel,
            )
            if ans != QMessageBox.StandardButton.Yes:
                event.ignore()
                return
        match_page = self._pages.get("match_analysis")
        if isinstance(match_page, MatchAnalysisPage):
            match_page.timeline_widget.release_media()
        self._controller.shutdown()
        event.accept()
