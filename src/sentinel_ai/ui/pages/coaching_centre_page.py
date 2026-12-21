"""Coaching Centre: 6-part evaluations, voice playback, training routines, Q&A, and KB."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtMultimedia import QMediaPlayer
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSlider,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from sentinel_ai.coaching import CoachingFindingCard
from sentinel_ai.knowledge import COACHING_KNOWLEDGE_PILLARS, get_knowledge_pillar
from sentinel_ai.persistence import MatchAnalysisReport, MistakeCategory
from sentinel_ai.ui.icons import make_icon
from sentinel_ai.ui.loading import VoiceWaveIndicator, set_button_loading
from sentinel_ai.ui.state import AppController
from sentinel_ai.ui.widgets import CardFrame, EmptyStateWidget, StatusBadge


class CoachingCentrePage(QWidget):
    """Dedicated coaching workspace with 6-part evaluations, voice, routines, Q&A, and KB."""

    def __init__(self, controller: AppController, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._controller = controller
        self._selected_report_id: str | None = None
        self._loading_combo = False
        self._seeking = False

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

        # Active recording guard banner
        self.live_guard_banner = QFrame()
        self.live_guard_banner.setStyleSheet(
            "background-color: rgba(239, 68, 68, 0.12); "
            "border: 1px solid rgba(239, 68, 68, 0.45); border-radius: 10px;"
        )
        lg_row = QHBoxLayout(self.live_guard_banner)
        lg_row.setContentsMargins(14, 10, 14, 10)
        lg_lbl = QLabel(
            "Recording active — Tactical Q&A and voice synthesis are paused until the match ends."
        )
        lg_lbl.setStyleSheet("color: #FCA5A5; font-weight: 600;")
        lg_row.addWidget(lg_lbl)
        self.live_guard_banner.setVisible(False)
        main.addWidget(self.live_guard_banner)

        # Report Selector Header
        top_card = CardFrame(padding=16)
        top_row = QHBoxLayout()
        top_row.setSpacing(10)
        top_row.addWidget(QLabel("Coaching Review Target:"))

        self.report_combo = QComboBox()
        self.report_combo.setMinimumWidth(280)
        self.report_combo.currentIndexChanged.connect(self._on_report_selected)
        top_row.addWidget(self.report_combo, 1)

        self.gen_voice_btn = QPushButton("Generate Voice Debrief")
        self.gen_voice_btn.setProperty("variant", "primary")
        self.gen_voice_btn.clicked.connect(self._on_generate_voice)
        top_row.addWidget(self.gen_voice_btn)
        top_card.body_layout().addLayout(top_row)
        main.addWidget(top_card)

        # Voice Coaching Playback Card
        voice_card = CardFrame(padding=18)
        v_head = QHBoxLayout()
        v_title = QLabel("Voice Coaching Playback")
        v_title.setProperty("role", "sectionTitle")
        v_head.addWidget(v_title, 1)
        self.voice_model_badge = StatusBadge("Voice Config", "purple")
        v_head.addWidget(self.voice_model_badge)
        voice_card.body_layout().addLayout(v_head)

        asset_row = QHBoxLayout()
        asset_row.setSpacing(10)
        self.audio_combo = QComboBox()
        self.audio_combo.currentIndexChanged.connect(self._on_audio_asset_selected)
        asset_row.addWidget(self.audio_combo, 1)

        self.play_btn = QPushButton("  Play")
        self.play_btn.setAccessibleName("Play or pause voice debrief")
        self.play_btn.setToolTip("Play or pause the generated coaching audio")
        self.play_btn.setProperty("variant", "primary")
        self.play_btn.setIcon(make_icon("play", "#FFFFFF", 14))
        self.play_btn.clicked.connect(self._controller.toggle_audio_playback)
        asset_row.addWidget(self.play_btn)

        self.replay_btn = QPushButton("Replay")
        self.replay_btn.setAccessibleName("Replay voice debrief")
        self.replay_btn.setToolTip("Restart audio playback from the beginning")
        self.replay_btn.setIcon(make_icon("refresh", "#CBD5E1", 14))
        self.replay_btn.clicked.connect(self._controller.replay_audio_playback)
        asset_row.addWidget(self.replay_btn)

        self.stop_audio_btn = QPushButton("  Stop")
        self.stop_audio_btn.setAccessibleName("Stop voice debrief")
        self.stop_audio_btn.setToolTip("Stop voice playback and reset position")
        self.stop_audio_btn.setIcon(make_icon("stop", "#CBD5E1", 14))
        self.stop_audio_btn.clicked.connect(self._controller.stop_audio_playback)
        asset_row.addWidget(self.stop_audio_btn)

        self.clean_cache_btn = QPushButton("Clean Cache")
        self.clean_cache_btn.setAccessibleName("Clean voice audio cache")
        self.clean_cache_btn.setToolTip("Delete expired cached WAV files outside active playback")
        self.clean_cache_btn.setIcon(make_icon("trash", "#CBD5E1", 14))
        self.clean_cache_btn.clicked.connect(self._controller.cleanup_voice_cache)
        asset_row.addWidget(self.clean_cache_btn)
        voice_card.body_layout().addLayout(asset_row)

        live_ctrl_row = QHBoxLayout()
        live_ctrl_row.setSpacing(12)
        live_ctrl_row.addWidget(QLabel("Vol:"))
        self.voice_vol_slider = QSlider(Qt.Orientation.Horizontal)
        self.voice_vol_slider.setAccessibleName("Voice coach playback volume")
        self.voice_vol_slider.setToolTip("Adjust spoken coaching audio volume")
        self.voice_vol_slider.setRange(0, 100)
        self.voice_vol_slider.setFixedWidth(110)
        self.voice_vol_slider.sliderReleased.connect(
            lambda: self._controller.set_audio_volume_live(self.voice_vol_slider.value())
        )
        self.voice_vol_slider.valueChanged.connect(
            lambda val: (
                self._controller.set_audio_volume_live(val)
                if not self.voice_vol_slider.isSliderDown()
                else None
            )
        )
        live_ctrl_row.addWidget(self.voice_vol_slider)

        live_ctrl_row.addWidget(QLabel("Speed:"))
        self.voice_speed_combo = QComboBox()
        for sp in (0.85, 1.0, 1.15, 1.25, 1.5):
            self.voice_speed_combo.addItem(f"{sp:.2f}x", sp)
        self.voice_speed_combo.currentIndexChanged.connect(self._on_speed_combo_changed)
        live_ctrl_row.addWidget(self.voice_speed_combo)

        self.auto_play_voice_chk = QCheckBox("Auto-play generated voice")
        self.auto_play_voice_chk.toggled.connect(self._on_autoplay_toggled)
        live_ctrl_row.addWidget(self.auto_play_voice_chk)
        live_ctrl_row.addStretch(1)
        voice_card.body_layout().addLayout(live_ctrl_row)

        seek_row = QHBoxLayout()
        seek_row.setSpacing(10)
        self.audio_time_lbl = QLabel("00:00 / 00:00")
        self.audio_time_lbl.setProperty("role", "muted")
        self.seek_slider = QSlider(Qt.Orientation.Horizontal)
        self.seek_slider.setRange(0, 0)
        self.seek_slider.sliderPressed.connect(lambda: setattr(self, "_seeking", True))
        self.seek_slider.sliderReleased.connect(self._on_seek_released)
        seek_row.addWidget(self.seek_slider, 1)
        seek_row.addWidget(self.audio_time_lbl)
        voice_card.body_layout().addLayout(seek_row)

        self.script_preview = QLabel(
            "Select an analyzed match report to preview its coaching script and play "
            "synthesized audio."
        )
        self.script_preview.setProperty("role", "muted")
        self.script_preview.setWordWrap(True)
        voice_card.body_layout().addWidget(self.script_preview)

        self.voice_synth_row = QFrame()
        self.voice_synth_row.setProperty("material", "panel")
        vs_l = QHBoxLayout(self.voice_synth_row)
        vs_l.setContentsMargins(12, 8, 12, 8)
        vs_l.setSpacing(10)
        self.voice_wave = VoiceWaveIndicator()
        vs_l.addWidget(self.voice_wave)
        self.voice_synth_lbl = QLabel("Preparing your coaching session...")
        self.voice_synth_lbl.setStyleSheet("color: #9CE8FF; font-size: 12px; font-weight: 600;")
        vs_l.addWidget(self.voice_synth_lbl, 1)
        self.voice_synth_row.setVisible(False)
        voice_card.body_layout().addWidget(self.voice_synth_row)
        main.addWidget(voice_card)

        # Main Coaching Tabs
        self.tabs = QTabWidget()
        main.addWidget(self.tabs, 1)

        # Tab 1: Match Coaching Review (6-part format + Top 3 priorities)
        tab_review = QWidget()
        rev_l = QVBoxLayout(tab_review)
        rev_l.setContentsMargins(16, 16, 16, 16)
        rev_l.setSpacing(14)

        self.overview_box = CardFrame(subtle=True, padding=14)
        ov_title = QLabel("Coach Assessment")
        ov_title.setProperty("role", "sectionTitle")
        self.coach_overview_lbl = QLabel(
            "Analyze a match recording to receive an evidence-first professional coaching review."
        )
        self.coach_overview_lbl.setProperty("role", "subtitle")
        self.coach_overview_lbl.setWordWrap(True)
        self.overview_box.body_layout().addWidget(ov_title)
        self.overview_box.body_layout().addWidget(self.coach_overview_lbl)
        self.calibration_lbl = QLabel("")
        self.calibration_lbl.setProperty("role", "muted")
        self.calibration_lbl.setWordWrap(True)
        self.overview_box.body_layout().addWidget(self.calibration_lbl)
        rev_l.addWidget(self.overview_box)

        eval_grid = QGridLayout()
        eval_grid.setSpacing(12)
        self.eval_labels: dict[str, QLabel] = {}
        for idx, (key, heading) in enumerate(
            (
                ("mechanical", "Mechanical Evaluation"),
                ("tactical", "Tactical Evaluation"),
                ("decision", "Decision-Making (Visible-Info Standard)"),
            )
        ):
            box = CardFrame(subtle=True, padding=12)
            hl = QLabel(heading)
            hl.setStyleSheet("font-weight: 700; color: #C4B5FD;")
            bl = QLabel("—")
            bl.setProperty("role", "muted")
            bl.setWordWrap(True)
            box.body_layout().addWidget(hl)
            box.body_layout().addWidget(bl)
            self.eval_labels[key] = bl
            eval_grid.addWidget(box, 0, idx)
        rev_l.addLayout(eval_grid)

        self.findings_layout = QVBoxLayout()
        self.findings_layout.setSpacing(12)
        rev_l.addLayout(self.findings_layout)
        rev_l.addStretch(1)
        self.tabs.addTab(tab_review, "Match Coaching Review")

        # Tab 2: Personalized Training Plan (7-field structured routines)
        tab_plan = QWidget()
        pl_l = QVBoxLayout(tab_plan)
        pl_l.setContentsMargins(16, 16, 16, 16)
        pl_l.setSpacing(12)

        pl_head = QHBoxLayout()
        pl_title = QLabel("Personalized Practice Routines")
        pl_title.setProperty("role", "sectionTitle")
        pl_head.addWidget(pl_title, 1)
        self.import_recs_btn = QPushButton("Generate Routines from Top 3 Weaknesses")
        self.import_recs_btn.setProperty("variant", "primary")
        self.import_recs_btn.clicked.connect(self._on_import_match_drills)
        pl_head.addWidget(self.import_recs_btn)
        pl_l.addLayout(pl_head)

        add_card = CardFrame(subtle=True, padding=12)
        add_grid = QGridLayout()
        add_grid.setSpacing(8)
        self.drill_title_input = QLineEdit()
        self.drill_title_input.setPlaceholderText("Routine title (e.g., Sheriff Head-Height DM)")
        self.drill_cat_combo = QComboBox()
        for cat in ("mechanical", "tactical", "utility", "positioning", "economy", "awareness"):
            self.drill_cat_combo.addItem(cat.title(), cat)
        self.drill_time_input = QLineEdit("15 minutes")
        self.drill_diff_combo = QComboBox()
        self.drill_diff_combo.addItems(["Beginner", "Intermediate", "Advanced"])
        self.drill_diff_combo.setCurrentText("Intermediate")
        self.drill_exercise_input = QLineEdit()
        self.drill_exercise_input.setPlaceholderText(
            "Specific exercise & progress check (e.g., 2 Sheriff DMs focusing on head level)"
        )
        self.add_drill_btn = QPushButton("Add Routine")
        self.add_drill_btn.setProperty("variant", "primary")
        self.add_drill_btn.clicked.connect(self._on_add_drill)

        add_grid.addWidget(self.drill_title_input, 0, 0)
        add_grid.addWidget(self.drill_cat_combo, 0, 1)
        add_grid.addWidget(self.drill_time_input, 0, 2)
        add_grid.addWidget(self.drill_diff_combo, 0, 3)
        add_grid.addWidget(self.drill_exercise_input, 1, 0, 1, 3)
        add_grid.addWidget(self.add_drill_btn, 1, 3)
        add_grid.setColumnStretch(0, 2)
        add_card.body_layout().addLayout(add_grid)
        pl_l.addWidget(add_card)

        self.training_list_layout = QVBoxLayout()
        self.training_list_layout.setSpacing(10)
        pl_l.addLayout(self.training_list_layout)
        pl_l.addStretch(1)
        self.tabs.addTab(tab_plan, "Personalized Training Plan")

        # Tab 3: Ask Coach (Match Review Q&A)
        tab_qa = QWidget()
        qa_l = QVBoxLayout(tab_qa)
        qa_l.setContentsMargins(16, 16, 16, 16)
        qa_l.setSpacing(12)

        qa_head = QHBoxLayout()
        qa_title = QLabel("Interactive Voice & Text Coach")
        qa_title.setProperty("role", "sectionTitle")
        qa_head.addWidget(qa_title, 1)
        self.mic_status_badge = StatusBadge("Mic Idle", "neutral")
        qa_head.addWidget(self.mic_status_badge)
        self.qa_mode_badge = StatusBadge("Grounded in Report", "blue")
        qa_head.addWidget(self.qa_mode_badge)
        qa_l.addLayout(qa_head)

        qa_sub = QLabel(
            "Ask follow-up questions by voice or text about your completed match, training "
            "drills, or previous-match comparisons."
        )
        qa_sub.setProperty("role", "muted")
        qa_sub.setWordWrap(True)
        qa_l.addWidget(qa_sub)

        self.qa_history_layout = QVBoxLayout()
        self.qa_history_layout.setSpacing(8)
        qa_l.addLayout(self.qa_history_layout)

        quick_grid = QGridLayout()
        quick_grid.setSpacing(6)
        quick_prompts = (
            "Why was that a bad peek?",
            "What should I have done differently?",
            "How could I have played that round better?",
            "What is my biggest weakness?",
            "Give me a practice routine for this problem.",
            "Compare this match with my previous match.",
        )
        for idx, prompt_text in enumerate(quick_prompts):
            chip = QPushButton(prompt_text)
            chip.setProperty("variant", "ghost")
            chip.clicked.connect(
                lambda _c=False, txt=prompt_text: self._ask_question(txt)
            )
            quick_grid.addWidget(chip, idx // 3, idx % 3)
        qa_l.addLayout(quick_grid)

        ask_row = QHBoxLayout()
        ask_row.setSpacing(8)
        self.mic_btn = QPushButton("Talk to Coach (Mic)")
        self.mic_btn.setIcon(make_icon("coaching", "#CBD5E1", 14))
        self.mic_btn.clicked.connect(self._on_mic_clicked)
        ask_row.addWidget(self.mic_btn)

        self.qa_input = QLineEdit()
        self.qa_input.setPlaceholderText("Ask or speak to your coach about this match...")
        self.qa_input.returnPressed.connect(self._on_ask_clicked)
        ask_row.addWidget(self.qa_input, 1)

        self.speak_reply_chk = QCheckBox("Speak replies")
        self.speak_reply_chk.setChecked(True)
        ask_row.addWidget(self.speak_reply_chk)

        self.ask_btn = QPushButton("Ask Coach")
        self.ask_btn.setProperty("variant", "primary")
        self.ask_btn.clicked.connect(self._on_ask_clicked)
        ask_row.addWidget(self.ask_btn)
        qa_l.addLayout(ask_row)
        qa_l.addStretch(1)
        self.tabs.addTab(tab_qa, "Ask Coach (Q&A)")

        # Tab 4: Expandable 20-Pillar Knowledge Library & Reference Notes
        tab_kb = QWidget()
        kb_grid = QGridLayout(tab_kb)
        kb_grid.setContentsMargins(16, 16, 16, 16)
        kb_grid.setSpacing(14)

        # Left: 20-Pillar Curriculum Browser
        pillar_card = CardFrame(subtle=True, padding=14)
        pk_head = QHBoxLayout()
        pk_title = QLabel("Competitive VALORANT Curriculum (20 Pillars)")
        pk_title.setProperty("role", "sectionTitle")
        pk_head.addWidget(pk_title, 1)
        pillar_card.body_layout().addLayout(pk_head)

        self.pillar_combo = QComboBox()
        for p in COACHING_KNOWLEDGE_PILLARS:
            self.pillar_combo.addItem(p.topic_title, p.topic_key)
        self.pillar_combo.currentIndexChanged.connect(self._render_selected_pillar)
        pillar_card.body_layout().addWidget(self.pillar_combo)

        self.pillar_meta_lbl = QLabel("")
        self.pillar_meta_lbl.setProperty("role", "muted")
        self.pillar_meta_lbl.setWordWrap(True)
        pillar_card.body_layout().addWidget(self.pillar_meta_lbl)

        self.pillar_body_lbl = QLabel("")
        self.pillar_body_lbl.setProperty("role", "subtitle")
        self.pillar_body_lbl.setWordWrap(True)
        pillar_card.body_layout().addWidget(self.pillar_body_lbl)
        pillar_card.body_layout().addStretch(1)

        # Right: Personal Notes & External Reference Documents
        notes_card = CardFrame(subtle=True, padding=14)
        nt_head = QHBoxLayout()
        nt_title = QLabel("Personal Notes & External Reference Docs")
        nt_title.setProperty("role", "sectionTitle")
        nt_head.addWidget(nt_title, 1)
        self.import_doc_btn = QPushButton("Import .md / .txt")
        self.import_doc_btn.clicked.connect(self._on_import_reference_doc)
        nt_head.addWidget(self.import_doc_btn)
        notes_card.body_layout().addLayout(nt_head)

        self.note_title_input = QLineEdit()
        self.note_title_input.setPlaceholderText("Note title (e.g., Ascent Mid Smoke Timings)")
        self.note_content_input = QTextEdit()
        self.note_content_input.setPlaceholderText(
            "Write personal coaching takeaways, VOD notes, or reference checklists..."
        )
        self.note_content_input.setMaximumHeight(90)
        self.save_note_btn = QPushButton("Save Coaching Note")
        self.save_note_btn.setProperty("variant", "primary")
        self.save_note_btn.clicked.connect(self._on_save_note)
        notes_card.body_layout().addWidget(self.note_title_input)
        notes_card.body_layout().addWidget(self.note_content_input)
        notes_card.body_layout().addWidget(self.save_note_btn)

        self.notes_list_layout = QVBoxLayout()
        self.notes_list_layout.setSpacing(8)
        notes_card.body_layout().addLayout(self.notes_list_layout)
        notes_card.body_layout().addStretch(1)

        kb_grid.addWidget(pillar_card, 0, 0)
        kb_grid.addWidget(notes_card, 0, 1)
        kb_grid.setColumnStretch(0, 1)
        kb_grid.setColumnStretch(1, 1)
        self.tabs.addTab(tab_kb, "Knowledge Library · Notes")

        self._controller.data_changed.connect(self.refresh)
        self._controller.settings_changed.connect(self._sync_voice_badge)
        self._controller.credentials_changed.connect(lambda _: self._sync_qa_badge())
        self._controller.audio_state_changed.connect(self._sync_audio_controls)
        self._controller.recording_state_changed.connect(self._on_recording_state)
        self._controller.mic_state_changed.connect(self._on_mic_state)
        self._controller.voice_synthesis_changed.connect(self._on_voice_synthesis_state)

        self._render_selected_pillar()
        self.refresh()

    def _on_voice_synthesis_state(self, active: bool, message: str) -> None:
        self.voice_synth_row.setVisible(active)
        self.voice_wave.set_active(active)
        if message:
            self.voice_synth_lbl.setText(message)
        set_button_loading(self.gen_voice_btn, active, "Generating...")

    def select_report(self, report_id: str) -> None:
        self._selected_report_id = report_id
        idx = self.report_combo.findData(report_id)
        if idx >= 0:
            self.report_combo.setCurrentIndex(idx)
        else:
            self.refresh()

    def refresh(self) -> None:
        reports = self._controller.list_reports()
        self._loading_combo = True
        try:
            prev_id = self._selected_report_id or self.report_combo.currentData()
            self.report_combo.clear()
            for r in reports:
                label = (
                    f"{r.map_name} · {r.agent_name} ({r.scoreline}) · "
                    f"Score {r.overall_rating:.1f} · {r.created_at.strftime('%b %d')}"
                )
                self.report_combo.addItem(label, r.id)
            if prev_id:
                idx = self.report_combo.findData(prev_id)
                if idx >= 0:
                    self.report_combo.setCurrentIndex(idx)
        finally:
            self._loading_combo = False

        self._sync_voice_badge()
        self._sync_qa_badge()
        self._load_selected_report()
        self._render_training_plan()
        self._render_knowledge_notes()
        self._sync_audio_controls()

    def _on_report_selected(self) -> None:
        if self._loading_combo:
            return
        self._selected_report_id = self.report_combo.currentData()
        self._load_selected_report()

    def _load_selected_report(self) -> None:
        rep_id = self.report_combo.currentData()
        has_rep = bool(rep_id)
        is_rec = self._controller.is_recording
        self.gen_voice_btn.setEnabled(has_rep and not is_rec)
        self.import_recs_btn.setEnabled(has_rep)
        self.ask_btn.setEnabled(has_rep and not is_rec)
        self.mic_btn.setEnabled(has_rep and not is_rec)

        report: MatchAnalysisReport | None = (
            self._controller.analyses_repo.get_report(rep_id) if rep_id else None
        )

        self.audio_combo.blockSignals(True)
        self.audio_combo.clear()
        self._clear_layout(self.findings_layout)

        if report:
            assets = self._controller.list_audio_for_report(report.id)
            if assets:
                for asset in assets:
                    self.audio_combo.addItem(
                        f"{asset.voice_name} ({asset.model_used}) · "
                        f"{AppController.format_duration(asset.duration_seconds)}",
                        asset,
                    )
                self._controller.load_audio_asset(assets[0], autoplay=False)
            else:
                self.audio_combo.addItem("No synthesized voice audio for this match yet", None)

            self.script_preview.setText(
                f"Coaching Script Preview: {report.spoken_script or report.executive_summary}"
            )

            eval_summary = self._controller.evaluate_match_for_coaching(report)
            self.coach_overview_lbl.setText(eval_summary.coach_overview)
            self.calibration_lbl.setText(
                eval_summary.calibration_summary or "Using standard coaching calibration."
            )
            self.eval_labels["mechanical"].setText(eval_summary.mechanical_evaluation)
            self.eval_labels["tactical"].setText(eval_summary.tactical_evaluation)
            self.eval_labels["decision"].setText(eval_summary.decision_making_evaluation)

            if eval_summary.top_weaknesses:
                hdr = QLabel("Top Prioritized Weaknesses (Max 3 Impact Areas)")
                hdr.setProperty("role", "sectionTitle")
                self.findings_layout.addWidget(hdr)
                for card in eval_summary.top_weaknesses:
                    self.findings_layout.addWidget(self._build_finding_widget(card))

            if eval_summary.validated_strengths:
                s_hdr = QLabel("Validated Strengths")
                s_hdr.setProperty("role", "sectionTitle")
                self.findings_layout.addWidget(s_hdr)
                for card in eval_summary.validated_strengths:
                    self.findings_layout.addWidget(self._build_finding_widget(card))

            if not eval_summary.top_weaknesses and not eval_summary.validated_strengths:
                self.findings_layout.addWidget(
                    EmptyStateWidget(
                        "No Specific Findings Attached",
                        "This report contains high-level summaries without individual "
                        "timestamped findings.",
                    )
                )
        else:
            self.audio_combo.addItem("No match report available", None)
            self.script_preview.setText(
                "Analyze a completed match in Match Analysis to unlock coaching scripts, "
                "synthesized voice playback, and follow-up Q&A."
            )
            self.coach_overview_lbl.setText(
                "No analyzed match selected. Analyze a recording in Match Analysis, or browse "
                "the 20-pillar Knowledge Library and manage your Training Plan."
            )
            self.calibration_lbl.setText("")
            for lbl in self.eval_labels.values():
                lbl.setText("No supporting match data yet.")
            self.findings_layout.addWidget(
                EmptyStateWidget(
                    "No Match Report Selected",
                    "Complete a post-match review in Match Analysis to populate your 6-part "
                    "coaching breakdown.",
                )
            )
        self.audio_combo.blockSignals(False)

        self._render_qa_history(report)

    def _build_finding_widget(self, card: CoachingFindingCard) -> QFrame:
        frame = CardFrame(subtle=True, padding=14)
        head = QHBoxLayout()
        head.addWidget(
            StatusBadge(AppController.format_duration(card.timestamp_seconds), "blue")
        )
        head.addWidget(
            StatusBadge(
                card.severity_or_impact,
                "success" if card.is_positive else "warning",
            )
        )
        head.addWidget(StatusBadge(card.category.title(), "purple"))
        head.addWidget(StatusBadge(f"Conf {int(round(card.confidence * 100))}%", "neutral"))
        if card.is_repeated_pattern:
            head.addWidget(StatusBadge("Repeated Multi-Match Pattern", "danger"))
        head.addStretch(1)
        rep_id = self.report_combo.currentData()
        speak_btn = QPushButton("Speak Feedback")
        speak_btn.setIcon(make_icon("play", "#CBD5E1", 12))
        speak_btn.clicked.connect(
            lambda _c=False, rid=rep_id, cd=card: (
                self._controller.speak_finding_async(rid, cd) if rid else None
            )
        )
        head.addWidget(speak_btn)
        frame.body_layout().addLayout(head)

        rows = [
            ("1. What happened (Fact)", card.what_happened),
            ("2. Coaching Assessment", card.mistake_or_good_decision),
            ("3. Why it mattered", card.why_it_mattered),
            ("4. What a stronger player considers", card.stronger_player_consideration),
            ("5. What to practice", card.what_to_practice),
        ]
        for label, text in rows:
            p = QLabel(f"<b>{label}:</b> {text}")
            p.setProperty("role", "subtitle")
            p.setWordWrap(True)
            frame.body_layout().addWidget(p)

        if card.uncertainty_note:
            unc = QLabel(f"<b>Uncertainty Note:</b> {card.uncertainty_note}")
            unc.setStyleSheet("color: #FCD34D; font-size: 12px;")
            unc.setWordWrap(True)
            frame.body_layout().addWidget(unc)

        return frame

    def _render_training_plan(self) -> None:
        self._clear_layout(self.training_list_layout)
        items = self._controller.list_training_items()
        if not items:
            self.training_list_layout.addWidget(
                EmptyStateWidget(
                    "Training Plan Empty",
                    "Generate targeted routines from your top 3 match weaknesses or add a custom "
                    "practice routine above.",
                )
            )
            return

        for item in items:
            card = CardFrame(subtle=True, padding=12)
            top = QHBoxLayout()
            top.setSpacing(10)

            chk = QCheckBox()
            chk.setChecked(item.completed)
            chk.stateChanged.connect(
                lambda state, iid=item.id: self._controller.toggle_training_item(
                    iid, state == Qt.CheckState.Checked.value
                )
            )
            top.addWidget(chk)

            title = QLabel(item.title)
            title.setStyleSheet(
                "font-weight: 700; text-decoration: line-through; color: #64748B;"
                if item.completed
                else "font-weight: 700; color: #F1F5F9;"
            )
            title.setWordWrap(True)
            top.addWidget(title, 1)

            top.addWidget(StatusBadge(item.time_allocation, "blue"))
            top.addWidget(StatusBadge(item.difficulty, "purple"))
            top.addWidget(StatusBadge(item.category.title(), "neutral"))

            del_btn = QPushButton()
            del_btn.setProperty("variant", "ghost")
            del_btn.setIcon(make_icon("trash", "#94A3B8", 14))
            del_btn.clicked.connect(
                lambda _c=False, iid=item.id: self._controller.delete_training_item(iid)
            )
            top.addWidget(del_btn)
            card.body_layout().addLayout(top)

            details = [
                ("Skill", item.skill_being_trained),
                ("Reason", item.reason_for_training),
                ("Exercise", item.drill_description),
                ("Learning Objective", item.expected_learning_objective),
                ("Progress Evaluation", item.progress_evaluation),
            ]
            for lbl, val in details:
                if not val:
                    continue
                d_lbl = QLabel(f"<b>{lbl}:</b> {val}")
                d_lbl.setProperty("role", "muted")
                d_lbl.setWordWrap(True)
                card.body_layout().addWidget(d_lbl)

            self.training_list_layout.addWidget(card)

    def _render_selected_pillar(self) -> None:
        key = self.pillar_combo.currentData()
        pillar = get_knowledge_pillar(key) if key else None
        if pillar is None:
            return
        self.pillar_meta_lbl.setText(
            f"Source: {pillar.source} · Updated: {pillar.updated_at}"
        )
        principles = "\n".join(f"• {p}" for p in pillar.key_principles)
        errors = "\n".join(f"• {e}" for e in pillar.common_errors)
        cues = "\n".join(f"• {c}" for c in pillar.practice_cues)
        self.pillar_body_lbl.setText(
            f"{pillar.summary}\n\n"
            f"Key Principles:\n{principles}\n\n"
            f"Common Mistakes:\n{errors}\n\n"
            f"Practice Cues:\n{cues}"
        )

    def _render_knowledge_notes(self) -> None:
        self._clear_layout(self.notes_list_layout)
        entries = self._controller.list_knowledge_entries()
        if not entries:
            self.notes_list_layout.addWidget(
                EmptyStateWidget(
                    "No Personal Notes or Reference Docs Yet",
                    "Save your own coaching notes or import .md/.txt learning material.",
                )
            )
            return

        for entry in entries[:10]:
            card = CardFrame(subtle=True, padding=10)
            head = QHBoxLayout()
            t = QLabel(entry.title)
            t.setStyleSheet("font-weight: 700;")
            head.addWidget(t, 1)
            head.addWidget(
                StatusBadge(
                    "Reference Doc" if entry.entry_type == "reference_doc" else "Personal Note",
                    "blue",
                )
            )
            del_btn = QPushButton()
            del_btn.setProperty("variant", "ghost")
            del_btn.setIcon(make_icon("trash", "#94A3B8", 13))
            del_btn.clicked.connect(
                lambda _c=False, eid=entry.id: self._controller.delete_knowledge_entry(eid)
            )
            head.addWidget(del_btn)
            card.body_layout().addLayout(head)

            meta = QLabel(
                f"Topic: {entry.topic_key} · Source: {entry.source} · "
                f"Updated {entry.updated_at.strftime('%Y-%m-%d')}"
            )
            meta.setProperty("role", "muted")
            body = QLabel(entry.content[:320] + ("..." if len(entry.content) > 320 else ""))
            body.setProperty("role", "subtitle")
            body.setWordWrap(True)
            card.body_layout().addWidget(meta)
            card.body_layout().addWidget(body)
            self.notes_list_layout.addWidget(card)

    def _render_qa_history(self, report: MatchAnalysisReport | None) -> None:
        self._clear_layout(self.qa_history_layout)
        if report is None:
            self.qa_history_layout.addWidget(
                EmptyStateWidget(
                    "No Match Selected for Q&A",
                    "Once you have an analyzed match report, ask questions here to explore "
                    "round decisions and drills.",
                )
            )
            return

        entries = self._controller.list_qa_for_report(report.id)
        if not entries:
            self.qa_history_layout.addWidget(
                EmptyStateWidget(
                    "Ask Your First Question",
                    f"Ask about {report.map_name} ({report.agent_name}) — e.g. round mistakes, "
                    "utility timing, or buy decisions.",
                )
            )
            return

        for entry in entries[-8:]:
            card = CardFrame(subtle=True, padding=12)
            q_lbl = QLabel(f"You: {entry.question}")
            q_lbl.setStyleSheet("font-weight: 700; color: #C4B5FD;")
            q_lbl.setWordWrap(True)
            a_lbl = QLabel(entry.answer)
            a_lbl.setProperty("role", "subtitle")
            a_lbl.setWordWrap(True)
            card.body_layout().addWidget(q_lbl)
            card.body_layout().addWidget(a_lbl)
            self.qa_history_layout.addWidget(card)

    def _on_audio_asset_selected(self) -> None:
        asset = self.audio_combo.currentData()
        if asset is not None:
            self._controller.load_audio_asset(asset, autoplay=False)

    def _on_generate_voice(self) -> None:
        rep_id = self.report_combo.currentData()
        if rep_id:
            self._controller.request_voice_generation(rep_id)

    def _on_seek_released(self) -> None:
        self._seeking = False
        self._controller.seek_audio_ms(self.seek_slider.value())

    def _sync_audio_controls(self) -> None:
        player = self._controller.media_player
        is_playing = player.playbackState() == QMediaPlayer.PlaybackState.PlayingState
        self.play_btn.setText("  Pause" if is_playing else "  Play")
        self.play_btn.setIcon(make_icon("pause" if is_playing else "play", "#FFFFFF", 14))

        dur_ms = max(0, player.duration())
        pos_ms = max(0, player.position())
        if not self._seeking:
            self.seek_slider.setRange(0, dur_ms)
            self.seek_slider.setValue(pos_ms)

        self.audio_time_lbl.setText(
            f"{AppController.format_duration(pos_ms / 1000.0)} / "
            f"{AppController.format_duration(dur_ms / 1000.0)}"
        )

    def _sync_voice_badge(self) -> None:
        s = self._controller.get_settings()
        self.voice_model_badge.setText(
            f"{s.tts_model} · {s.tts_voice} · {s.speaking_speed:.2f}x · Vol {s.audio_volume}%"
        )
        self._loading_combo = True
        try:
            self.voice_vol_slider.setValue(s.audio_volume)
            self.auto_play_voice_chk.setChecked(s.auto_play_voice)
            best_idx = 0
            best_diff = 999.0
            for idx in range(self.voice_speed_combo.count()):
                val = float(self.voice_speed_combo.itemData(idx) or 1.0)
                if abs(val - s.speaking_speed) < best_diff:
                    best_diff = abs(val - s.speaking_speed)
                    best_idx = idx
            self.voice_speed_combo.setCurrentIndex(best_idx)
        finally:
            self._loading_combo = False

    def _sync_qa_badge(self) -> None:
        s = self._controller.get_settings()
        if self._controller.has_api_key() and not s.local_only_mode:
            self.qa_mode_badge.setText(f"Gemini ({s.analysis_model}) + 20-Pillar KB")
            self.qa_mode_badge.set_tone("purple")
        else:
            self.qa_mode_badge.setText("Local Report + 20-Pillar KB")
            self.qa_mode_badge.set_tone("blue")

    def _on_import_match_drills(self) -> None:
        rep_id = self.report_combo.currentData()
        if rep_id:
            self._controller.import_recommendations_to_training_plan(rep_id)

    def _on_add_drill(self) -> None:
        title = self.drill_title_input.text().strip()
        if not title:
            return
        cat: MistakeCategory = self.drill_cat_combo.currentData() or "mechanical"
        exercise = self.drill_exercise_input.text().strip() or "Focused custom practice routine"
        time_alloc = self.drill_time_input.text().strip() or "15 minutes"
        diff = self.drill_diff_combo.currentText() or "Intermediate"
        self._controller.add_training_item(
            title=title,
            category=cat,
            drill_description=exercise,
            time_allocation=time_alloc,
            difficulty=diff,
            reason_for_training="Player-defined training target",
            expected_learning_objective="Build consistent execution under ranked pressure.",
            progress_evaluation="Track consistency across your next 3 analyzed matches.",
            target_frequency=f"{time_alloc} pre-queue",
            report_id=self.report_combo.currentData(),
        )
        self.drill_title_input.clear()
        self.drill_exercise_input.clear()

    def _on_save_note(self) -> None:
        title = self.note_title_input.text().strip()
        content = self.note_content_input.toPlainText().strip()
        if not title or not content:
            self._controller.toast_requested.emit(
                "warning",
                "Missing Fields",
                "Provide both a title and note content before saving.",
            )
            return
        topic_key = self.pillar_combo.currentData() or "competitive_decision_making"
        self._controller.add_knowledge_note(
            topic_key=topic_key,
            title=title,
            content=content,
        )
        self.note_title_input.clear()
        self.note_content_input.clear()

    def _on_import_reference_doc(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Import Coaching Reference Document",
            "",
            "Text / Markdown (*.md *.txt);;All Files (*.*)",
        )
        if file_path:
            topic_key = self.pillar_combo.currentData() or "competitive_decision_making"
            self._controller.import_knowledge_document(Path(file_path), topic_key)

    def _on_ask_clicked(self) -> None:
        txt = self.qa_input.text().strip()
        if txt:
            self.qa_input.clear()
            self._ask_question(txt)

    def _ask_question(self, question: str) -> None:
        rep_id = self.report_combo.currentData()
        if rep_id:
            self._controller.ask_coaching_question_async(
                rep_id,
                question,
                speak_reply=self.speak_reply_chk.isChecked(),
            )

    def _on_mic_clicked(self) -> None:
        rep_id = self.report_combo.currentData()
        if rep_id:
            self._controller.toggle_mic_voice_question(
                rep_id,
                speak_reply=self.speak_reply_chk.isChecked(),
            )

    def _on_mic_state(self, is_listening: bool, label: str) -> None:
        self.mic_status_badge.setText(label or ("Listening..." if is_listening else "Mic Idle"))
        self.mic_status_badge.set_tone("danger" if is_listening else "neutral")
        self.mic_btn.setText("Send Voice Question" if is_listening else "Talk to Coach (Mic)")
        self.mic_btn.setProperty("variant", "danger" if is_listening else "")
        self.mic_btn.style().unpolish(self.mic_btn)
        self.mic_btn.style().polish(self.mic_btn)

    def _on_speed_combo_changed(self) -> None:
        if self._loading_combo:
            return
        sp = float(self.voice_speed_combo.currentData() or 1.0)
        self._controller.set_speaking_speed_live(sp)

    def _on_autoplay_toggled(self, checked: bool) -> None:
        if self._loading_combo:
            return
        self._controller.set_auto_play_voice(checked)

    def _on_recording_state(self, is_recording: bool, _status: str) -> None:
        self.live_guard_banner.setVisible(is_recording)
        has_rep = bool(self.report_combo.currentData())
        self.gen_voice_btn.setEnabled(has_rep and not is_recording)
        self.ask_btn.setEnabled(has_rep and not is_recording)
        self.mic_btn.setEnabled(has_rep and not is_recording)

    @staticmethod
    def _clear_layout(layout: QVBoxLayout) -> None:
        while layout.count():
            item = layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()
