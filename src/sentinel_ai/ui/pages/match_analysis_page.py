"""Match Analysis page: trigger Gemini reviews, track progress, and inspect reports."""

from __future__ import annotations

import os
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from sentinel_ai.persistence import MatchAnalysisReport, RecordingSession, StructuredFinding
from sentinel_ai.ui.icons import make_icon
from sentinel_ai.ui.state import AppController
from sentinel_ai.ui.widgets import (
    CardFrame,
    EmptyStateWidget,
    SkillProgressBar,
    StatusBadge,
    VideoTimelineWidget,
)

_SOURCE_LABELS = {
    "screen_visual": ("On-Screen Visual", "blue"),
    "minimap_indicator": ("Minimap Indicator", "purple"),
    "hud_readout": ("HUD Readout", "success"),
    "audio_cue": ("Audio Cue", "neutral"),
    "uncertain": ("Uncertain", "warning"),
}


class MatchAnalysisPage(QWidget):
    """Select completed recordings, run Gemini analysis, and inspect structured reports."""

    def __init__(self, controller: AppController, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._controller = controller
        self._selected_recording_id: str | None = None
        self._current_report: MatchAnalysisReport | None = None
        self._loading_combo = False

        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        root_layout.addWidget(scroll)

        container = QWidget()
        scroll.setWidget(container)
        main = QVBoxLayout(container)
        main.setContentsMargins(24, 18, 24, 24)
        main.setSpacing(16)

        # Recording-active guardrail banner
        self.live_guard_banner = QFrame()
        self.live_guard_banner.setStyleSheet(
            "background-color: rgba(239, 68, 68, 0.12); "
            "border: 1px solid rgba(239, 68, 68, 0.45); border-radius: 10px;"
        )
        lg_layout = QHBoxLayout(self.live_guard_banner)
        lg_layout.setContentsMargins(14, 10, 14, 10)
        lg_lbl = QLabel(
            "Live capture in progress — Post-match analysis is locked until recording stops."
        )
        lg_lbl.setStyleSheet("color: #FCA5A5; font-weight: 600;")
        lg_layout.addWidget(lg_lbl)
        self.live_guard_banner.setVisible(False)
        main.addWidget(self.live_guard_banner)

        # Top Selector & Actions Bar
        toolbar = CardFrame(padding=16)
        tb_row = QHBoxLayout()
        tb_row.setSpacing(10)

        sel_lbl = QLabel("Completed Recording")
        sel_lbl.setProperty("role", "subtitle")
        tb_row.addWidget(sel_lbl)

        self.rec_combo = QComboBox()
        self.rec_combo.setMinimumWidth(260)
        self.rec_combo.currentIndexChanged.connect(self._on_recording_selected)
        tb_row.addWidget(self.rec_combo, 1)

        self.import_btn = QPushButton("  Import")
        self.import_btn.setIcon(make_icon("import", "#E2E8F0", 15))
        self.import_btn.clicked.connect(self._on_import_clicked)
        tb_row.addWidget(self.import_btn)

        self.analyze_btn = QPushButton("Analyze Recording")
        self.analyze_btn.setProperty("variant", "primary")
        self.analyze_btn.clicked.connect(self._on_analyze_clicked)
        tb_row.addWidget(self.analyze_btn)

        self.open_folder_btn = QPushButton()
        self.open_folder_btn.setToolTip("Show recording in folder")
        self.open_folder_btn.setIcon(make_icon("folder", "#CBD5E1", 16))
        self.open_folder_btn.clicked.connect(self._on_open_folder)
        tb_row.addWidget(self.open_folder_btn)

        self.delete_btn = QPushButton()
        self.delete_btn.setToolTip("Delete recording from library")
        self.delete_btn.setProperty("variant", "danger")
        self.delete_btn.setIcon(make_icon("trash", "#FCA5A5", 16))
        self.delete_btn.clicked.connect(self._on_delete_clicked)
        tb_row.addWidget(self.delete_btn)

        toolbar.body_layout().addLayout(tb_row)
        main.addWidget(toolbar)

        # Inline Analysis Progress & Cancellation Card
        self.progress_card = CardFrame(padding=16)
        pr_row = QHBoxLayout()
        pr_row.setSpacing(12)
        pr_col = QVBoxLayout()
        pr_col.setSpacing(6)
        self.progress_lbl = QLabel("Preprocessing video for Gemini review...")
        self.progress_lbl.setStyleSheet("font-weight: 600;")
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        pr_col.addWidget(self.progress_lbl)
        pr_col.addWidget(self.progress_bar)
        pr_row.addLayout(pr_col, 1)

        self.cancel_analysis_btn = QPushButton("Cancel Analysis")
        self.cancel_analysis_btn.setProperty("variant", "danger")
        self.cancel_analysis_btn.clicked.connect(self._controller.cancel_post_match_analysis)
        pr_row.addWidget(self.cancel_analysis_btn)
        self.progress_card.body_layout().addLayout(pr_row)
        self.progress_card.setVisible(False)
        main.addWidget(self.progress_card)

        # Stacked body: 0 = No recordings, 1 = Recording selected (no report yet), 2 = Report view
        self.body_stack = QStackedWidget()
        main.addWidget(self.body_stack, 1)

        # State 0: Empty library
        self.empty_library = EmptyStateWidget(
            "No Completed Recordings Selected",
            "Record a match in Recording Studio or import a local gameplay video to inspect "
            "metadata and generate a post-match coaching report.",
            "Import Video Recording",
        )
        self.empty_library.action_clicked.connect(self._on_import_clicked)
        self.body_stack.addWidget(self.empty_library)

        # State 1: Recording metadata + awaiting analysis
        await_container = QWidget()
        await_layout = QVBoxLayout(await_container)
        await_layout.setContentsMargins(0, 0, 0, 0)
        await_layout.setSpacing(14)

        self.meta_card = CardFrame(padding=18)
        m_title = QLabel("Selected Recording Details")
        m_title.setProperty("role", "sectionTitle")
        self.meta_card.body_layout().addWidget(m_title)
        self.meta_grid = QGridLayout()
        self.meta_grid.setSpacing(10)
        self.meta_labels: dict[str, QLabel] = {}
        fields = [
            ("title", "Title"),
            ("status", "Status"),
            ("resolution", "Resolution & FPS"),
            ("duration", "Duration"),
            ("size", "File Size"),
            ("source", "Capture Source"),
        ]
        for idx, (key, caption) in enumerate(fields):
            box = QFrame()
            box.setProperty("cardSubtle", "true")
            bl = QVBoxLayout(box)
            bl.setContentsMargins(12, 8, 12, 8)
            bl.setSpacing(2)
            cap_lbl = QLabel(caption)
            cap_lbl.setProperty("role", "muted")
            val_lbl = QLabel("—")
            val_lbl.setStyleSheet("font-weight: 600;")
            val_lbl.setWordWrap(True)
            bl.addWidget(cap_lbl)
            bl.addWidget(val_lbl)
            self.meta_labels[key] = val_lbl
            self.meta_grid.addWidget(box, idx // 3, idx % 3)
        self.meta_card.body_layout().addLayout(self.meta_grid)
        await_layout.addWidget(self.meta_card)

        self.no_report_empty = EmptyStateWidget(
            "No Analysis Report Generated Yet",
            "Click 'Analyze Recording' above to preprocess keyframes, upload the selected "
            "footage to Google Gemini, and generate a structured post-match review.",
            "Analyze Recording",
        )
        self.no_report_empty.action_clicked.connect(self._on_analyze_clicked)
        await_layout.addWidget(self.no_report_empty)
        await_layout.addStretch(1)
        self.body_stack.addWidget(await_container)

        # State 2: Full Analysis Report Viewer
        report_container = QWidget()
        rep_layout = QVBoxLayout(report_container)
        rep_layout.setContentsMargins(0, 0, 0, 0)
        rep_layout.setSpacing(14)

        self.report_header_card = CardFrame(padding=18)
        rh_row = QHBoxLayout()
        rh_row.setSpacing(14)

        rh_left = QVBoxLayout()
        rh_left.setSpacing(6)
        self.rep_title_lbl = QLabel("Match Report")
        self.rep_title_lbl.setProperty("role", "pageTitle")
        self.rep_sub_lbl = QLabel("")
        self.rep_sub_lbl.setProperty("role", "subtitle")
        rh_left.addWidget(self.rep_title_lbl)
        rh_left.addWidget(self.rep_sub_lbl)

        badge_row = QHBoxLayout()
        badge_row.setSpacing(8)
        self.rep_outcome_badge = StatusBadge("", "neutral")
        self.rep_conf_badge = StatusBadge("", "purple")
        self.rep_model_badge = StatusBadge("", "blue")
        self.rep_tokens_badge = StatusBadge("", "neutral")
        badge_row.addWidget(self.rep_outcome_badge)
        badge_row.addWidget(self.rep_conf_badge)
        badge_row.addWidget(self.rep_model_badge)
        badge_row.addWidget(self.rep_tokens_badge)
        badge_row.addStretch(1)
        rh_left.addLayout(badge_row)
        rh_row.addLayout(rh_left, 1)

        rh_right = QVBoxLayout()
        rh_right.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        score_cap = QLabel("APP COACHING SCORE (NOT AN OFFICIAL RANK)")
        score_cap.setProperty("role", "muted")
        score_cap.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.rep_score_lbl = QLabel("—")
        self.rep_score_lbl.setProperty("role", "kpiValue")
        self.rep_score_lbl.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.open_coaching_btn = QPushButton("Open in Coaching Centre")
        self.open_coaching_btn.setProperty("variant", "primary")
        self.open_coaching_btn.clicked.connect(self._on_open_in_coaching)
        rh_right.addWidget(score_cap)
        rh_right.addWidget(self.rep_score_lbl)
        rh_right.addWidget(self.open_coaching_btn)
        rh_row.addLayout(rh_right)

        self.report_header_card.body_layout().addLayout(rh_row)
        rep_layout.addWidget(self.report_header_card)

        self.report_tabs = QTabWidget()
        rep_layout.addWidget(self.report_tabs, 1)

        # Tab 1: Overview, Skills, Important Timestamps & Areas for Review
        tab_overview = QWidget()
        ov_layout = QGridLayout(tab_overview)
        ov_layout.setContentsMargins(16, 16, 16, 16)
        ov_layout.setSpacing(14)

        summaries_col = QVBoxLayout()
        summaries_col.setSpacing(10)
        self.summary_labels: dict[str, QLabel] = {}
        for key, heading in (
            ("executive", "Executive Summary"),
            ("mechanical", "Mechanical Assessment"),
            ("tactical", "Tactical & Utility Assessment"),
            ("economy", "Economy Management"),
        ):
            box = CardFrame(subtle=True, padding=14)
            h_lbl = QLabel(heading)
            h_lbl.setProperty("role", "sectionTitle")
            body_lbl = QLabel("—")
            body_lbl.setProperty("role", "subtitle")
            body_lbl.setWordWrap(True)
            box.body_layout().addWidget(h_lbl)
            box.body_layout().addWidget(body_lbl)
            self.summary_labels[key] = body_lbl
            summaries_col.addWidget(box)

        self.timestamps_layout = QVBoxLayout()
        self.timestamps_layout.setSpacing(6)
        ts_box = CardFrame(subtle=True, padding=14)
        ts_hdr = QLabel("Important Timestamps")
        ts_hdr.setProperty("role", "sectionTitle")
        ts_box.body_layout().addWidget(ts_hdr)
        ts_box.body_layout().addLayout(self.timestamps_layout)
        summaries_col.addWidget(ts_box)
        summaries_col.addStretch(1)

        right_col = QVBoxLayout()
        right_col.setSpacing(12)
        skills_card = CardFrame(subtle=True, padding=16)
        sk_title = QLabel("Skill Dimensions (0–100)")
        sk_title.setProperty("role", "sectionTitle")
        skills_card.body_layout().addWidget(sk_title)
        self.skill_bars: dict[str, SkillProgressBar] = {}
        for key, title in (
            ("crosshair_placement", "Crosshair Placement"),
            ("duel_mechanics", "Duel Mechanics"),
            ("positioning", "Positioning"),
            ("utility_usage", "Utility Usage"),
            ("economy_management", "Economy Management"),
            ("map_awareness", "Map Awareness"),
        ):
            bar = SkillProgressBar(title)
            self.skill_bars[key] = bar
            skills_card.body_layout().addWidget(bar)
        right_col.addWidget(skills_card)

        review_box = CardFrame(subtle=True, padding=14)
        rv_title = QLabel("Areas Requiring Further Review")
        rv_title.setProperty("role", "sectionTitle")
        review_box.body_layout().addWidget(rv_title)
        self.review_areas_layout = QVBoxLayout()
        self.review_areas_layout.setSpacing(6)
        review_box.body_layout().addLayout(self.review_areas_layout)
        right_col.addWidget(review_box)
        right_col.addStretch(1)

        ov_layout.addLayout(summaries_col, 0, 0)
        ov_layout.addLayout(right_col, 0, 1)
        ov_layout.setColumnStretch(0, 3)
        ov_layout.setColumnStretch(1, 2)
        self.report_tabs.addTab(tab_overview, "Overview · Skills")

        # Tab 2: Mechanical & Tactical Mistakes
        tab_mistakes = QWidget()
        mk_layout = QVBoxLayout(tab_mistakes)
        mk_layout.setContentsMargins(16, 16, 16, 16)
        mk_layout.setSpacing(10)

        filter_row = QHBoxLayout()
        filter_row.addWidget(QLabel("Severity Filter:"))
        self.sev_filter = QComboBox()
        self.sev_filter.addItems(["All Severities", "critical", "high", "medium", "low"])
        self.sev_filter.currentIndexChanged.connect(self._render_mistakes)
        filter_row.addWidget(self.sev_filter)
        filter_row.addStretch(1)
        mk_layout.addLayout(filter_row)

        self.mistakes_list_layout = QVBoxLayout()
        self.mistakes_list_layout.setSpacing(10)
        mk_layout.addLayout(self.mistakes_list_layout)
        mk_layout.addStretch(1)
        self.report_tabs.addTab(tab_mistakes, "Mistakes · Evidence")

        # Tab 3: Positive Decisions & Uncertain Observations
        tab_pos_unc = QWidget()
        pu_grid = QGridLayout(tab_pos_unc)
        pu_grid.setContentsMargins(16, 16, 16, 16)
        pu_grid.setSpacing(14)

        pos_card = CardFrame(subtle=True, padding=14)
        pos_hdr = QLabel("Positive Decisions")
        pos_hdr.setProperty("role", "sectionTitle")
        pos_card.body_layout().addWidget(pos_hdr)
        self.positive_layout = QVBoxLayout()
        self.positive_layout.setSpacing(8)
        pos_card.body_layout().addLayout(self.positive_layout)
        pos_card.body_layout().addStretch(1)

        unc_card = CardFrame(subtle=True, padding=14)
        unc_hdr = QLabel("Uncertain Observations")
        unc_hdr.setProperty("role", "sectionTitle")
        unc_card.body_layout().addWidget(unc_hdr)
        self.uncertain_layout = QVBoxLayout()
        self.uncertain_layout.setSpacing(8)
        unc_card.body_layout().addLayout(self.uncertain_layout)
        unc_card.body_layout().addStretch(1)

        pu_grid.addWidget(pos_card, 0, 0)
        pu_grid.addWidget(unc_card, 0, 1)
        pu_grid.setColumnStretch(0, 1)
        pu_grid.setColumnStretch(1, 1)
        self.report_tabs.addTab(tab_pos_unc, "Positive · Uncertain")

        # Tab 4: Observable Events
        tab_events = QWidget()
        ev_layout = QVBoxLayout(tab_events)
        ev_layout.setContentsMargins(16, 16, 16, 16)
        self.events_table = QTableWidget(0, 5)
        self.events_table.setHorizontalHeaderLabels(
            ["Time", "Source", "Confidence", "Observation", "Visual / Audio Evidence"]
        )
        self.events_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        self.events_table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        self.events_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.events_table.setAlternatingRowColors(True)
        self.events_table.verticalHeader().setVisible(False)
        self.events_table.setMinimumHeight(240)
        self.events_table.cellDoubleClicked.connect(self._on_event_cell_double_clicked)
        ev_layout.addWidget(self.events_table)
        self.report_tabs.addTab(tab_events, "Observable Events")

        # Tab 5: Round Breakdown
        tab_rounds = QWidget()
        rd_layout = QVBoxLayout(tab_rounds)
        rd_layout.setContentsMargins(16, 16, 16, 16)
        self.rounds_table = QTableWidget(0, 6)
        self.rounds_table.setHorizontalHeaderLabels(
            ["Round", "Side", "Buy Type", "Outcome", "Key Events", "Mistake Codes"]
        )
        self.rounds_table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        self.rounds_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.rounds_table.setAlternatingRowColors(True)
        self.rounds_table.verticalHeader().setVisible(False)
        self.rounds_table.setMinimumHeight(260)
        rd_layout.addWidget(self.rounds_table)
        self.report_tabs.addTab(tab_rounds, "Round-by-Round")

        # Tab 6: Recommendations
        tab_recs = QWidget()
        rc_layout = QVBoxLayout(tab_recs)
        rc_layout.setContentsMargins(16, 16, 16, 16)
        rc_layout.setSpacing(10)

        rc_head = QHBoxLayout()
        rc_head.addStretch(1)
        self.send_drills_btn = QPushButton("Send Drills to Coaching Training Plan")
        self.send_drills_btn.setProperty("variant", "primary")
        self.send_drills_btn.clicked.connect(self._on_send_drills)
        rc_head.addWidget(self.send_drills_btn)
        rc_layout.addLayout(rc_head)

        self.recs_layout = QVBoxLayout()
        self.recs_layout.setSpacing(10)
        rc_layout.addLayout(self.recs_layout)
        rc_layout.addStretch(1)
        self.report_tabs.addTab(tab_recs, "Recommendations")

        # Tab 7: Synchronized Interactive Video Timeline
        tab_timeline = QWidget()
        tl_layout = QVBoxLayout(tab_timeline)
        tl_layout.setContentsMargins(16, 16, 16, 16)
        self.timeline_widget = VideoTimelineWidget()
        self.timeline_widget.speak_observation_requested.connect(self._on_speak_timeline_event)
        tl_layout.addWidget(self.timeline_widget)
        self.report_tabs.addTab(tab_timeline, "Interactive Video Timeline")

        # Tab 8: Personalized Development & Cross-Match Memory
        tab_dev = QWidget()
        dv_layout = QVBoxLayout(tab_dev)
        dv_layout.setContentsMargins(16, 16, 16, 16)
        dv_layout.setSpacing(12)
        self.dev_tab_layout = QVBoxLayout()
        self.dev_tab_layout.setSpacing(10)
        dv_layout.addLayout(self.dev_tab_layout)
        dv_layout.addStretch(1)
        self.report_tabs.addTab(tab_dev, "Personalized Development")

        self.body_stack.addWidget(report_container)

        self._controller.data_changed.connect(self.refresh)
        self._controller.recording_state_changed.connect(self._on_recording_state)
        self._controller.analysis_progress.connect(self._on_analysis_progress)
        self.refresh()

    def select_recording(self, recording_id: str) -> None:
        self._selected_recording_id = recording_id
        idx = self.rec_combo.findData(recording_id)
        if idx >= 0:
            self.rec_combo.setCurrentIndex(idx)
        else:
            self.refresh()

    def refresh(self) -> None:
        recordings = self._controller.list_recordings()
        self._loading_combo = True
        try:
            prev_id = self._selected_recording_id or self.rec_combo.currentData()
            self.rec_combo.clear()
            for rec in recordings:
                label = (
                    f"{rec.title}  [{rec.status.upper()}] · "
                    f"{rec.created_at.strftime('%b %d %H:%M')}"
                )
                self.rec_combo.addItem(label, rec.id)
            if prev_id:
                idx = self.rec_combo.findData(prev_id)
                if idx >= 0:
                    self.rec_combo.setCurrentIndex(idx)
        finally:
            self._loading_combo = False

        self._load_current_selection()

    def _on_recording_selected(self) -> None:
        if self._loading_combo:
            return
        self._selected_recording_id = self.rec_combo.currentData()
        self._load_current_selection()

    def _load_current_selection(self) -> None:
        rec_id = self.rec_combo.currentData()
        has_recs = bool(rec_id)
        can_run = (
            has_recs and not self._controller.is_recording and not self._controller.is_analyzing
        )
        self.analyze_btn.setEnabled(can_run)
        self.no_report_empty.action_btn.setEnabled(can_run)
        self.open_folder_btn.setEnabled(has_recs)
        self.delete_btn.setEnabled(has_recs)

        if not rec_id:
            self._current_report = None
            self.body_stack.setCurrentIndex(0)
            return

        rec: RecordingSession | None = self._controller.recordings_repo.get(rec_id)
        if rec is None:
            self._current_report = None
            self.body_stack.setCurrentIndex(0)
            return

        report = self._controller.get_report_for_recording(rec.id)
        self._current_report = report

        if report is None:
            self.meta_labels["title"].setText(rec.title)
            self.meta_labels["status"].setText(rec.status.upper())
            res = f"{rec.width}×{rec.height} @ {rec.fps} FPS" if rec.width else f"{rec.fps} FPS"
            self.meta_labels["resolution"].setText(res)
            self.meta_labels["duration"].setText(AppController.format_duration(rec.duration_seconds))
            self.meta_labels["size"].setText(AppController.format_bytes(rec.file_size_bytes))
            self.meta_labels["source"].setText(rec.source_name)
            self.analyze_btn.setText("Analyze Recording")
            self.body_stack.setCurrentIndex(1)
            return

        self.analyze_btn.setText("Re-Analyze Recording")
        self._populate_report(rec, report)
        self.body_stack.setCurrentIndex(2)

    def _populate_report(self, rec: RecordingSession, report: MatchAnalysisReport) -> None:
        self.rep_title_lbl.setText(f"{report.map_name} · {report.agent_name} ({report.scoreline})")
        self.rep_sub_lbl.setText(
            f"Recording: {rec.title} · Analyzed {report.created_at.strftime('%Y-%m-%d %H:%M')}"
        )
        outcome_tone = {"win": "success", "loss": "danger", "draw": "warning"}.get(
            report.match_outcome, "neutral"
        )
        self.rep_outcome_badge.setText(f"{report.match_outcome.upper()} · {report.agent_role}")
        self.rep_outcome_badge.set_tone(outcome_tone)

        map_pct = int(round(report.map_confidence * 100))
        ag_pct = int(round(report.agent_confidence * 100))
        self.rep_conf_badge.setText(f"ID Confidence: Map {map_pct}% · Agent {ag_pct}%")

        self.rep_model_badge.setText(f"Model: {report.model_used}")
        self.rep_tokens_badge.setText(f"Tokens: {report.token_usage.total_tokens:,}")
        self.rep_score_lbl.setText(f"{report.overall_rating:.1f} / 100")

        self.summary_labels["executive"].setText(report.executive_summary)
        self.summary_labels["mechanical"].setText(report.mechanical_summary)
        self.summary_labels["tactical"].setText(report.tactical_summary)
        self.summary_labels["economy"].setText(report.economy_summary)

        scores = report.skill_scores
        self.skill_bars["crosshair_placement"].set_score(scores.crosshair_placement)
        self.skill_bars["duel_mechanics"].set_score(scores.duel_mechanics)
        self.skill_bars["positioning"].set_score(scores.positioning)
        self.skill_bars["utility_usage"].set_score(scores.utility_usage)
        self.skill_bars["economy_management"].set_score(scores.economy_management)
        self.skill_bars["map_awareness"].set_score(scores.map_awareness)

        self._render_timestamps(report)
        self._render_review_areas(report)
        self._render_mistakes()
        self._render_findings(
            self.positive_layout,
            report.positive_decisions,
            "No Positive Decisions Logged",
            "Positive plays and disciplined decisions will appear here.",
            tone="success",
        )
        self._render_findings(
            self.uncertain_layout,
            report.uncertain_observations,
            "No Uncertain Observations",
            "Ambiguous or visually obscured moments are surfaced here when confidence is low.",
            tone="warning",
        )
        self._render_observable_events(report)
        self._render_rounds(report)
        self._render_recommendations(report)
        self.timeline_widget.load_match(rec, report)
        self._render_personalized_development(report)

    def _render_timestamps(self, report: MatchAnalysisReport) -> None:
        self._clear_layout(self.timestamps_layout)
        if not report.important_timestamps:
            lbl = QLabel("No specific highlight timestamps extracted.")
            lbl.setProperty("role", "muted")
            self.timestamps_layout.addWidget(lbl)
            return
        for item in report.important_timestamps[:10]:
            row = QHBoxLayout()
            row.setSpacing(8)
            jump_btn = QPushButton(AppController.format_duration(item.timestamp_seconds))
            jump_btn.setProperty("variant", "ghost")
            jump_btn.clicked.connect(
                lambda _c=False, ts=item.timestamp_seconds: self._jump_timeline(ts)
            )
            row.addWidget(jump_btn)
            txt = QLabel(f"<b>{item.label}</b> — {item.summary}")
            txt.setProperty("role", "subtitle")
            txt.setWordWrap(True)
            row.addWidget(txt, 1)
            wrap = QWidget()
            wrap.setLayout(row)
            self.timestamps_layout.addWidget(wrap)

    def _render_review_areas(self, report: MatchAnalysisReport) -> None:
        self._clear_layout(self.review_areas_layout)
        if not report.areas_for_review:
            lbl = QLabel("No extra review zones flagged for this match.")
            lbl.setProperty("role", "muted")
            self.review_areas_layout.addWidget(lbl)
            return
        for area in report.areas_for_review[:8]:
            span = (
                f"{AppController.format_duration(area.start_seconds)}–"
                f"{AppController.format_duration(area.end_seconds)}"
            )
            txt = QLabel(f"<b>[{span}] {area.topic}:</b> {area.reason}")
            txt.setProperty("role", "subtitle")
            txt.setWordWrap(True)
            self.review_areas_layout.addWidget(txt)

    def _render_mistakes(self) -> None:
        self._clear_layout(self.mistakes_list_layout)
        if not self._current_report:
            return
        sev = self.sev_filter.currentText()
        items = [
            m
            for m in self._current_report.mistakes
            if sev == "All Severities" or m.severity == sev
        ]
        if not items:
            self.mistakes_list_layout.addWidget(
                EmptyStateWidget(
                    "No Mistake Evidence Matching Filter",
                    "No recorded mistake entries matched the selected severity filter.",
                )
            )
            return

        for m in items:
            card = CardFrame(subtle=True, padding=14)
            head = QHBoxLayout()
            rnd = f"Round {m.round_number}" if m.round_number is not None else "Match"
            ts = AppController.format_duration(m.timestamp_seconds)
            head.addWidget(StatusBadge(f"{rnd} · {ts}", "blue"))

            sev_tone = {
                "critical": "danger",
                "high": "warning",
                "medium": "purple",
                "low": "neutral",
            }.get(m.severity, "neutral")
            head.addWidget(StatusBadge(m.severity.upper(), sev_tone))

            src_label, src_tone = _SOURCE_LABELS.get(m.evidence_source, ("Visual", "neutral"))
            head.addWidget(StatusBadge(src_label, src_tone))
            head.addWidget(StatusBadge(f"Conf {int(round(m.confidence * 100))}%", "neutral"))
            head.addWidget(StatusBadge(m.mistake_code, "neutral"))
            head.addStretch(1)
            jump_mk_btn = QPushButton(f"Jump to {ts}")
            jump_mk_btn.setProperty("variant", "ghost")
            jump_mk_btn.clicked.connect(
                lambda _c=False, t_sec=m.timestamp_seconds: self._jump_timeline(t_sec)
            )
            head.addWidget(jump_mk_btn)
            card.body_layout().addLayout(head)

            body_row = QHBoxLayout()
            body_row.setSpacing(14)
            text_col = QVBoxLayout()
            text_col.setSpacing(4)

            title = QLabel(m.title)
            title.setStyleSheet("font-size: 14px; font-weight: 700;")
            title.setWordWrap(True)
            text_col.addWidget(title)

            for lbl_prefix, text in (
                ("Evidence", m.visual_evidence),
                ("Why It Matters", m.impact_explanation),
                ("Suggested Improvement", m.corrective_action),
            ):
                p = QLabel(f"<b>{lbl_prefix}:</b> {text}")
                p.setProperty("role", "subtitle")
                p.setWordWrap(True)
                text_col.addWidget(p)
            body_row.addLayout(text_col, 1)

            if m.thumbnail_path and Path(m.thumbnail_path).is_file():
                pix = QPixmap(m.thumbnail_path)
                if not pix.isNull():
                    thumb = QLabel()
                    thumb.setPixmap(
                        pix.scaled(
                            220,
                            124,
                            Qt.AspectRatioMode.KeepAspectRatio,
                            Qt.TransformationMode.SmoothTransformation,
                        )
                    )
                    thumb.setStyleSheet(
                        "border: 1px solid rgba(255, 255, 255, 0.14); border-radius: 8px;"
                    )
                    body_row.addWidget(thumb)

            card.body_layout().addLayout(body_row)
            self.mistakes_list_layout.addWidget(card)

    def _render_findings(
        self,
        layout: QVBoxLayout,
        findings: list[StructuredFinding],
        empty_title: str,
        empty_desc: str,
        *,
        tone: str,
    ) -> None:
        self._clear_layout(layout)
        if not findings:
            layout.addWidget(EmptyStateWidget(empty_title, empty_desc))
            return

        for f in findings:
            card = CardFrame(subtle=True, padding=12)
            head = QHBoxLayout()
            head.addWidget(StatusBadge(AppController.format_duration(f.timestamp_seconds), "blue"))
            src_label, src_tone = _SOURCE_LABELS.get(f.evidence_source, ("Visual", "neutral"))
            head.addWidget(StatusBadge(src_label, src_tone))
            head.addWidget(StatusBadge(f"Conf {int(round(f.confidence * 100))}%", tone))
            head.addStretch(1)
            card.body_layout().addLayout(head)

            obs = QLabel(f.observation)
            obs.setStyleSheet("font-weight: 700;")
            obs.setWordWrap(True)
            card.body_layout().addWidget(obs)

            for prefix, text in (
                ("Evidence", f.evidence),
                ("Why It Matters", f.why_it_matters),
                ("Suggested Action", f.suggested_improvement),
            ):
                lbl = QLabel(f"<b>{prefix}:</b> {text}")
                lbl.setProperty("role", "subtitle")
                lbl.setWordWrap(True)
                card.body_layout().addWidget(lbl)
            layout.addWidget(card)

    def _render_observable_events(self, report: MatchAnalysisReport) -> None:
        self.events_table.setRowCount(0)
        for row_idx, ev in enumerate(report.observable_events):
            self.events_table.insertRow(row_idx)
            self.events_table.setItem(
                row_idx, 0, QTableWidgetItem(AppController.format_duration(ev.timestamp_seconds))
            )
            src_label, _ = _SOURCE_LABELS.get(ev.evidence_source, ("Visual", "neutral"))
            self.events_table.setItem(row_idx, 1, QTableWidgetItem(src_label))
            self.events_table.setItem(
                row_idx, 2, QTableWidgetItem(f"{int(round(ev.confidence * 100))}%")
            )
            self.events_table.setItem(row_idx, 3, QTableWidgetItem(ev.observation))
            self.events_table.setItem(row_idx, 4, QTableWidgetItem(ev.evidence))

    def _render_rounds(self, report: MatchAnalysisReport) -> None:
        self.rounds_table.setRowCount(0)
        for row_idx, r in enumerate(report.round_summaries):
            self.rounds_table.insertRow(row_idx)
            self.rounds_table.setItem(row_idx, 0, QTableWidgetItem(f"R{r.round_number}"))
            self.rounds_table.setItem(row_idx, 1, QTableWidgetItem(r.side.title()))
            self.rounds_table.setItem(
                row_idx, 2, QTableWidgetItem(r.buy_type.replace("_", " ").title())
            )
            self.rounds_table.setItem(row_idx, 3, QTableWidgetItem(r.outcome.upper()))
            self.rounds_table.setItem(row_idx, 4, QTableWidgetItem(r.key_events))
            self.rounds_table.setItem(
                row_idx,
                5,
                QTableWidgetItem(", ".join(r.notable_mistake_codes) or "—"),
            )

    def _render_recommendations(self, report: MatchAnalysisReport) -> None:
        self._clear_layout(self.recs_layout)
        if not report.recommendations:
            self.recs_layout.addWidget(
                EmptyStateWidget(
                    "No Recommendations Listed",
                    "No prioritized recommendations were attached to this report.",
                )
            )
            return
        for rec in sorted(report.recommendations, key=lambda x: x.priority):
            card = CardFrame(subtle=True, padding=14)
            head = QHBoxLayout()
            head.addWidget(StatusBadge(f"Priority #{rec.priority}", "purple"))
            head.addWidget(StatusBadge(rec.category.title(), "blue"))
            head.addStretch(1)
            card.body_layout().addLayout(head)

            title = QLabel(rec.title)
            title.setStyleSheet("font-size: 14px; font-weight: 700;")
            title.setWordWrap(True)
            card.body_layout().addWidget(title)

            drill = QLabel(f"<b>Drill / Habit:</b> {rec.drill_or_habit}")
            drill.setProperty("role", "subtitle")
            drill.setWordWrap(True)
            impact = QLabel(f"<b>Expected Impact:</b> {rec.expected_impact}")
            impact.setProperty("role", "muted")
            impact.setWordWrap(True)
            card.body_layout().addWidget(drill)
            card.body_layout().addWidget(impact)
            self.recs_layout.addWidget(card)

    def _on_import_clicked(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Import VALORANT Gameplay Recording",
            str(self._controller.get_recordings_dir()),
            "Video Files (*.mp4 *.mkv *.mov *.avi);;All Files (*.*)",
        )
        if file_path:
            self._controller.import_recording_async(Path(file_path))

    def _on_analyze_clicked(self) -> None:
        rec_id = self.rec_combo.currentData()
        if not rec_id:
            return
        settings = self._controller.get_settings()
        if (
            settings.confirm_before_upload
            and not self._controller.is_recording
            and not settings.local_only_mode
            and self._controller.has_api_key()
        ):
            rec = self._controller.recordings_repo.get(rec_id)
            rec_name = rec.title if rec else "selected recording"
            existing = self._controller.get_report_for_recording(rec_id)
            re_note = (
                "\n\nNote: A completed match report already exists for this recording. "
                "Re-analyzing will upload a new proxy and incur additional Gemini token usage."
                if existing is not None
                else ""
            )
            ans = QMessageBox.question(
                self,
                "Confirm Gemini Cloud Upload",
                f"Upload a preprocessed video proxy and representative keyframes for '{rec_name}' "
                f"to Google Gemini ({settings.analysis_model}) for post-match review?\n\n"
                + (
                    "The remote Gemini file will be deleted automatically after analysis."
                    if settings.delete_remote_file_after_analysis
                    else "Remote file auto-deletion is disabled in AI Settings."
                )
                + re_note,
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Yes,
            )
            if ans != QMessageBox.StandardButton.Yes:
                return
        self._controller.request_post_match_analysis_async(rec_id)

    def _on_analysis_progress(self, active: bool, pct: int, message: str) -> None:
        self.progress_card.setVisible(active)
        if active:
            self.progress_bar.setValue(max(0, min(100, pct)))
            self.progress_lbl.setText(message)
        can_run = (
            bool(self.rec_combo.currentData())
            and not self._controller.is_recording
            and not active
        )
        self.analyze_btn.setEnabled(can_run)
        self.no_report_empty.action_btn.setEnabled(can_run)

    def _on_open_folder(self) -> None:
        rec_id = self.rec_combo.currentData()
        if not rec_id:
            return
        rec = self._controller.recordings_repo.get(rec_id)
        if rec and Path(rec.file_path).parent.is_dir():
            os.startfile(str(Path(rec.file_path).parent))  # noqa: S606

    def _on_delete_clicked(self) -> None:
        rec_id = self.rec_combo.currentData()
        if not rec_id:
            return
        rec = self._controller.recordings_repo.get(rec_id)
        if not rec:
            return
        ans = QMessageBox.question(
            self,
            "Delete Recording",
            f"Remove '{rec.title}' and any linked reports from the SENTINEL AI database?\n\n"
            "The local video file on disk will be preserved.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if ans == QMessageBox.StandardButton.Yes:
            self.timeline_widget.release_media()
            self._controller.delete_recording(rec_id, delete_file=False)

    def _on_open_in_coaching(self) -> None:
        if self._current_report:
            self._controller.navigation_requested.emit("coaching_centre", self._current_report.id)

    def _on_send_drills(self) -> None:
        if self._current_report:
            self._controller.import_recommendations_to_training_plan(self._current_report.id)

    def _on_event_cell_double_clicked(self, row: int, _col: int) -> None:
        if self._current_report and 0 <= row < len(self._current_report.observable_events):
            self._jump_timeline(self._current_report.observable_events[row].timestamp_seconds)

    def _jump_timeline(self, seconds: float) -> None:
        self.report_tabs.setCurrentIndex(6)  # Interactive Video Timeline tab
        self.timeline_widget.seek_to_seconds(seconds)

    def _on_speak_timeline_event(self, spoken_script: str, label: str) -> None:
        if self._current_report:
            self._controller.request_voice_generation(
                self._current_report.id,
                script_override=spoken_script,
                label=label,
                autoplay_override=True,
            )

    def _render_personalized_development(self, report: MatchAnalysisReport) -> None:
        self._clear_layout(self.dev_tab_layout)
        eval_summary = self._controller.evaluate_match_for_coaching(report)
        comp = self._controller.compare_report_with_previous(report)
        dev_rep = self._controller.get_development_report()

        # Comparison with previous match
        cmp_card = CardFrame(subtle=True, padding=14)
        c_title = QLabel("Personal Memory & Comparison With Previous Matches")
        c_title.setProperty("role", "sectionTitle")
        cmp_card.body_layout().addWidget(c_title)
        c_body = QLabel(comp.summary_text)
        c_body.setProperty("role", "subtitle")
        c_body.setWordWrap(True)
        cmp_card.body_layout().addWidget(c_body)

        if comp.weakness_trends:
            for tr in comp.weakness_trends[:4]:
                tone_map = {
                    "improving": "success",
                    "worsening": "danger",
                    "unchanged": "warning",
                    "inconclusive": "neutral",
                }
                row = QHBoxLayout()
                lbl = QLabel(f"• <b>{tr.title}:</b> {tr.summary}")
                lbl.setProperty("role", "muted")
                lbl.setWordWrap(True)
                row.addWidget(lbl, 1)
                row.addWidget(StatusBadge(tr.status.upper(), tone_map.get(tr.status, "neutral")))
                wrap = QWidget()
                wrap.setLayout(row)
                cmp_card.body_layout().addWidget(wrap)
        self.dev_tab_layout.addWidget(cmp_card)

        # Most important weakness & recommended training
        focus_card = CardFrame(subtle=True, padding=14)
        f_title = QLabel("Most Important Weakness & Recommended Training")
        f_title.setProperty("role", "sectionTitle")
        focus_card.body_layout().addWidget(f_title)
        if eval_summary.top_weaknesses:
            top = eval_summary.top_weaknesses[0]
            w_lbl = QLabel(
                f"<b>{top.title}:</b> {top.why_it_mattered}<br>"
                f"<b>Practice:</b> {top.what_to_practice}"
            )
            w_lbl.setProperty("role", "subtitle")
            w_lbl.setWordWrap(True)
            focus_card.body_layout().addWidget(w_lbl)
        else:
            focus_card.body_layout().addWidget(
                QLabel("No major weakness flagged in this match.")
            )
        if eval_summary.personalized_routines:
            r0 = eval_summary.personalized_routines[0]
            r_lbl = QLabel(
                f"<b>Targeted Routine ({r0.difficulty}, {r0.time_allocation}):</b> "
                f"{r0.drill_description}"
            )
            r_lbl.setProperty("role", "muted")
            r_lbl.setWordWrap(True)
            focus_card.body_layout().addWidget(r_lbl)
        self.dev_tab_layout.addWidget(focus_card)

        # Improvements backed by repeated multi-match evidence
        imp_card = CardFrame(subtle=True, padding=14)
        i_title = QLabel("Confirmed Improvements (Repeated Multi-Match Evidence)")
        i_title.setProperty("role", "sectionTitle")
        imp_card.body_layout().addWidget(i_title)
        for msg in dev_rep.confirmed_improvements:
            il = QLabel(f"• {msg}")
            il.setProperty("role", "subtitle")
            il.setWordWrap(True)
            imp_card.body_layout().addWidget(il)
        self.dev_tab_layout.addWidget(imp_card)

    def _on_recording_state(self, is_recording: bool, _status: str) -> None:
        self.live_guard_banner.setVisible(is_recording)
        can_run = (
            bool(self.rec_combo.currentData())
            and not is_recording
            and not self._controller.is_analyzing
        )
        self.analyze_btn.setEnabled(can_run)
        self.no_report_empty.action_btn.setEnabled(can_run)

    @staticmethod
    def _clear_layout(layout: QVBoxLayout) -> None:
        while layout.count():
            item = layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()
