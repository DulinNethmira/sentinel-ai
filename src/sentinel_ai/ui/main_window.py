"""Main desktop application window for SENTINEL AI."""

from __future__ import annotations

from PySide6.QtGui import QCloseEvent, QIcon, QResizeEvent
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from sentinel_ai import __app_name__, __version__
from sentinel_ai.ui.icons import make_brand_pixmap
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
        "Overview of analyzed matches, skill progression, and quick actions",
    ),
    "recording_studio": (
        "Recording Studio",
        "Configure display capture, quality presets, audio, and local recordings",
    ),
    "match_analysis": (
        "Match Analysis",
        "Inspect completed recordings, structured AI reports, and round evidence",
    ),
    "coaching_centre": (
        "Coaching Centre",
        "Voice debrief playback, personalized drills, training plans, and match Q&A",
    ),
    "player_profile": (
        "Player Profile",
        "Evidence-backed longitudinal metrics across skills, maps, and agents",
    ),
    "competitive_profile": (
        "Competitive Profile",
        "Rank-adaptive coaching calibration, Riot account status, and career statistics",
    ),
    "match_history": (
        "Match History",
        "Search and manage all locally recorded and analyzed matches",
    ),
    "ai_settings": (
        "AI Settings",
        "Manage Gemini credentials, models, voice synthesis, storage, and privacy",
    ),
}


class SentinelMainWindow(QMainWindow):
    """Primary PySide6 window housing the 7-section SENTINEL AI desktop workspace."""

    def __init__(self, controller: AppController, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._controller = controller
        self._current_key = "dashboard"

        self.setWindowTitle(f"{__app_name__} v{__version__} — Competitive Gameplay Intelligence")
        self.setWindowIcon(QIcon(make_brand_pixmap(64)))
        self.resize(1380, 880)
        self.setMinimumSize(1060, 700)

        root = QWidget()
        root.setObjectName("SentinelRoot")
        self.setCentralWidget(root)

        outer = QHBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # Left navigation rail
        self.sidebar = SidebarRail()
        self.sidebar.section_selected.connect(lambda key: self.navigate_to(key))
        outer.addWidget(self.sidebar)

        # Right content column
        content_col = QVBoxLayout()
        content_col.setContentsMargins(0, 0, 0, 0)
        content_col.setSpacing(0)

        # Top header bar
        header = QFrame()
        header.setObjectName("TopHeaderBar")
        header.setFixedHeight(68)
        h_layout = QHBoxLayout(header)
        h_layout.setContentsMargins(26, 10, 26, 10)
        h_layout.setSpacing(12)

        title_stack = QVBoxLayout()
        title_stack.setSpacing(2)
        self.header_title = QLabel("Dashboard")
        self.header_title.setStyleSheet("font-size: 18px; font-weight: 700;")
        self.header_subtitle = QLabel("")
        self.header_subtitle.setProperty("role", "muted")
        title_stack.addWidget(self.header_title)
        title_stack.addWidget(self.header_subtitle)
        h_layout.addLayout(title_stack, 1)

        self.header_live_badge = StatusBadge("● RECORDING LIVE", "danger")
        self.header_live_badge.setVisible(False)
        h_layout.addWidget(self.header_live_badge)

        self.quick_record_btn = QPushButton("Recording Studio")
        self.quick_record_btn.clicked.connect(lambda: self.navigate_to("recording_studio"))
        h_layout.addWidget(self.quick_record_btn)

        content_col.addWidget(header)

        # Loading indicator strip
        loading_wrap = QWidget()
        lw_layout = QVBoxLayout(loading_wrap)
        lw_layout.setContentsMargins(26, 10, 26, 0)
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

        # Floating toast notifications
        self.toast_manager = ToastManager(root)

        # Connect controller signals
        self._controller.navigation_requested.connect(self.navigate_to)
        self._controller.toast_requested.connect(self.toast_manager.show_toast)
        self._controller.loading_changed.connect(self.loading_banner.set_loading)
        self._controller.credentials_changed.connect(self.sidebar.set_api_key_status)
        self._controller.recording_state_changed.connect(self._on_recording_state_changed)
        self._controller.recording_tick.connect(self._on_recording_tick)

        self.sidebar.set_api_key_status(self._controller.has_api_key())
        self.navigate_to("dashboard")

    def navigate_to(self, key: str, item_id: str = "") -> None:
        if key not in self._pages:
            return
        self._current_key = key
        page = self._pages[key]
        self.stack.setCurrentWidget(page)
        self.sidebar.set_active_section(key)

        title, subtitle = _PAGE_META.get(key, (key.title(), ""))
        self.header_title.setText(title)
        self.header_subtitle.setText(subtitle)

        if key == "match_analysis" and item_id and isinstance(page, MatchAnalysisPage):
            page.select_recording(item_id)
        elif key == "coaching_centre" and item_id and isinstance(page, CoachingCentrePage):
            page.select_report(item_id)

    def current_section(self) -> str:
        return self._current_key

    def _on_recording_state_changed(self, is_recording: bool, _status: str) -> None:
        elapsed = AppController.format_timer_hms(self._controller.recording_elapsed_seconds)
        self.sidebar.set_recording_active(is_recording, elapsed)
        self.header_live_badge.setVisible(is_recording)

    def _on_recording_tick(self, elapsed_sec: int) -> None:
        text = AppController.format_timer_hms(elapsed_sec)
        self.sidebar.set_recording_active(True, text)
        self.header_live_badge.setText(f"● RECORDING LIVE · {text}")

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
