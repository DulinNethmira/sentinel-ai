"""AI Settings page: credentials, Gemini models, voice/TTS, storage, and privacy."""

from __future__ import annotations

import os
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSlider,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from sentinel_ai.config import (
    ANALYSIS_MODEL_CHOICES,
    DEFAULT_ANALYSIS_MODEL,
    DEFAULT_TTS_MODEL,
    TTS_MODEL_CHOICES,
    AnalysisModelId,
    AppSettings,
    ThinkingLevel,
    TtsModelId,
    VideoProcessingMode,
)
from sentinel_ai.performance import PerformanceSnapshot
from sentinel_ai.recording import resolve_ffmpeg_executable
from sentinel_ai.ui.icons import make_icon
from sentinel_ai.ui.state import AppController
from sentinel_ai.ui.widgets import CardFrame, StatusBadge

_PRESET_VOICES = [
    "Orus",
    "Charon",
    "Kore",
    "Iapetus",
    "Schedar",
    "Aoede",
    "Fenrir",
    "Puck",
]


class AISettingsPage(QWidget):
    """Comprehensive settings panel backed by SettingsStore and Windows Credential Manager."""

    def __init__(self, controller: AppController, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._controller = controller
        self._loading = False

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

        # Sticky Save Bar
        top_bar = CardFrame(padding=14)
        tb_row = QHBoxLayout()
        tb_text = QVBoxLayout()
        tb_text.setSpacing(2)
        tb_title = QLabel("AI, Voice, Storage & Privacy Configuration")
        tb_title.setProperty("role", "sectionTitle")
        tb_sub = QLabel(
            "Settings persist atomically to settings.json. Your Gemini API key is stored "
            "exclusively in Windows Credential Manager."
        )
        tb_sub.setProperty("role", "muted")
        tb_text.addWidget(tb_title)
        tb_text.addWidget(tb_sub)
        tb_row.addLayout(tb_text, 1)

        self.reset_btn = QPushButton("Reset Defaults")
        self.reset_btn.clicked.connect(self._on_reset_defaults)
        tb_row.addWidget(self.reset_btn)

        self.save_btn = QPushButton("Save Settings")
        self.save_btn.setProperty("variant", "primary")
        self.save_btn.setIcon(make_icon("check", "#FFFFFF", 15))
        self.save_btn.clicked.connect(self._on_save_settings)
        tb_row.addWidget(self.save_btn)
        top_bar.body_layout().addLayout(tb_row)
        main.addWidget(top_bar)

        # 1. Gemini API Key (Secure Credential Storage)
        cred_card = CardFrame(padding=18)
        c_head = QHBoxLayout()
        c_title = QLabel("Gemini API Credentials")
        c_title.setProperty("role", "sectionTitle")
        c_head.addWidget(c_title, 1)
        self.cred_status_badge = StatusBadge("Checking...", "neutral")
        c_head.addWidget(self.cred_status_badge)
        cred_card.body_layout().addLayout(c_head)

        c_sub = QLabel(
            "Stored in Windows Credential Manager (never written to settings.json or logs)."
        )
        c_sub.setProperty("role", "muted")
        cred_card.body_layout().addWidget(c_sub)

        key_row = QHBoxLayout()
        key_row.setSpacing(8)
        self.api_key_input = QLineEdit()
        self.api_key_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.api_key_input.setPlaceholderText(
            "Paste your Google AI Studio Gemini API key (AIza...)"
        )
        key_row.addWidget(self.api_key_input, 1)

        self.toggle_key_btn = QPushButton("Show")
        self.toggle_key_btn.clicked.connect(self._on_toggle_key_visibility)
        key_row.addWidget(self.toggle_key_btn)

        self.save_key_btn = QPushButton("Save Key")
        self.save_key_btn.setProperty("variant", "primary")
        self.save_key_btn.clicked.connect(self._on_save_api_key)
        key_row.addWidget(self.save_key_btn)

        self.test_key_btn = QPushButton("Test Connection")
        self.test_key_btn.clicked.connect(self._controller.verify_api_key_async)
        key_row.addWidget(self.test_key_btn)

        self.clear_key_btn = QPushButton("Clear Key")
        self.clear_key_btn.setProperty("variant", "danger")
        self.clear_key_btn.clicked.connect(self._on_clear_api_key)
        key_row.addWidget(self.clear_key_btn)

        cred_card.body_layout().addLayout(key_row)
        main.addWidget(cred_card)

        # Grid for Model & Analysis + Voice & TTS
        mid_grid = QGridLayout()
        mid_grid.setSpacing(16)

        # 2. Analysis Model & Quality
        model_card = CardFrame(padding=18)
        m_title = QLabel("Analysis Model & Quality")
        m_title.setProperty("role", "sectionTitle")
        model_card.body_layout().addWidget(m_title)

        m_form = QFormLayout()
        m_form.setSpacing(12)

        self.analysis_model_combo = QComboBox()
        for model_id, label in ANALYSIS_MODEL_CHOICES:
            self.analysis_model_combo.addItem(label, model_id)
        m_form.addRow("Selected Analysis Model", self.analysis_model_combo)

        self.processing_mode_combo = QComboBox()
        self.processing_mode_combo.addItem("Agentic Video Understanding (Adaptive)", "agentic")
        self.processing_mode_combo.addItem("Static Round Clipping (Fixed FPS)", "static")
        m_form.addRow("Video Processing Mode", self.processing_mode_combo)

        self.thinking_combo = QComboBox()
        self.thinking_combo.addItem("Low (Fastest turnaround)", "low")
        self.thinking_combo.addItem("Medium (Balanced depth)", "medium")
        self.thinking_combo.addItem("High (Maximum tactical reasoning)", "high")
        m_form.addRow("Analysis Quality / Depth", self.thinking_combo)

        self.upload_res_combo = QComboBox()
        self.upload_res_combo.addItem("720p Proxy (Lower token usage)", "720p")
        self.upload_res_combo.addItem("1080p Proxy (Crisper HUD text)", "1080p")
        m_form.addRow("Max Upload Resolution", self.upload_res_combo)

        model_card.body_layout().addLayout(m_form)
        model_card.body_layout().addStretch(1)

        # 3. Voice & TTS Settings
        voice_card = CardFrame(padding=18)
        v_title = QLabel("Voice & TTS Coaching")
        v_title.setProperty("role", "sectionTitle")
        voice_card.body_layout().addWidget(v_title)

        v_form = QFormLayout()
        v_form.setSpacing(12)

        self.tts_model_combo = QComboBox()
        for tts_id, label in TTS_MODEL_CHOICES:
            self.tts_model_combo.addItem(label, tts_id)
        v_form.addRow("Selected TTS Model", self.tts_model_combo)

        self.voice_combo = QComboBox()
        self.voice_combo.setEditable(True)
        for v in _PRESET_VOICES:
            self.voice_combo.addItem(v, v)
        v_form.addRow("Voice Selection", self.voice_combo)

        self.style_input = QLineEdit()
        v_form.addRow("Coaching Tone / Style", self.style_input)

        speed_wrap = QHBoxLayout()
        self.speed_slider = QSlider(Qt.Orientation.Horizontal)
        self.speed_slider.setRange(50, 200)
        self.speed_slider.setSingleStep(5)
        self.speed_val_lbl = QLabel("1.00x")
        self.speed_val_lbl.setMinimumWidth(46)
        self.speed_slider.valueChanged.connect(
            lambda val: self.speed_val_lbl.setText(f"{val / 100.0:.2f}x")
        )
        speed_wrap.addWidget(self.speed_slider, 1)
        speed_wrap.addWidget(self.speed_val_lbl)
        v_form.addRow("Speaking Speed", speed_wrap)

        vol_wrap = QHBoxLayout()
        self.volume_slider = QSlider(Qt.Orientation.Horizontal)
        self.volume_slider.setRange(0, 100)
        self.volume_val_lbl = QLabel("85%")
        self.volume_val_lbl.setMinimumWidth(46)
        self.volume_slider.valueChanged.connect(
            lambda val: self.volume_val_lbl.setText(f"{val}%")
        )
        vol_wrap.addWidget(self.volume_slider, 1)
        vol_wrap.addWidget(self.volume_val_lbl)
        v_form.addRow("Audio Volume", vol_wrap)

        voice_card.body_layout().addLayout(v_form)

        mid_grid.addWidget(model_card, 0, 0)
        mid_grid.addWidget(voice_card, 0, 1)
        mid_grid.setColumnStretch(0, 1)
        mid_grid.setColumnStretch(1, 1)
        main.addLayout(mid_grid)

        # Bottom Grid: API Usage & Privacy + Local Recording Storage
        bot_grid = QGridLayout()
        bot_grid.setSpacing(16)

        # 4. API Usage & Privacy
        priv_card = CardFrame(padding=18)
        p_title = QLabel("API Usage & Privacy Controls")
        p_title.setProperty("role", "sectionTitle")
        priv_card.body_layout().addWidget(p_title)

        self.confirm_upload_chk = QCheckBox(
            "Ask for confirmation before uploading a recording to Gemini"
        )
        self.delete_remote_chk = QCheckBox(
            "Delete uploaded media from Gemini Files API immediately after analysis"
        )
        self.auto_voice_chk = QCheckBox(
            "Automatically synthesize voice debrief after match report completes"
        )
        self.auto_play_chk = QCheckBox(
            "Automatically play spoken coaching when voice debrief finishes"
        )
        self.local_only_chk = QCheckBox(
            "Local-Only Mode (block all cloud uploads and Gemini API calls)"
        )
        self.reduced_motion_chk = QCheckBox(
            "Reduced Motion (disable sidebar & toast UI transitions)"
        )
        for chk in (
            self.confirm_upload_chk,
            self.delete_remote_chk,
            self.auto_voice_chk,
            self.auto_play_chk,
            self.local_only_chk,
            self.reduced_motion_chk,
        ):
            priv_card.body_layout().addWidget(chk)

        budget_form = QFormLayout()
        budget_form.setSpacing(10)
        self.token_budget_spin = QSpinBox()
        self.token_budget_spin.setRange(0, 50_000_000)
        self.token_budget_spin.setSingleStep(100_000)
        self.token_budget_spin.setSuffix(" tokens / mo")
        budget_form.addRow("Monthly Token Budget Target", self.token_budget_spin)
        priv_card.body_layout().addLayout(budget_form)
        priv_card.body_layout().addStretch(1)

        # 5. Local Recording Storage
        stor_card = CardFrame(padding=18)
        s_title = QLabel("Local Recording Storage & Tools")
        s_title.setProperty("role", "sectionTitle")
        stor_card.body_layout().addWidget(s_title)

        rec_dir_lbl = QLabel("Recordings Directory")
        rec_dir_lbl.setProperty("role", "subtitle")
        stor_card.body_layout().addWidget(rec_dir_lbl)

        rec_row = QHBoxLayout()
        self.rec_dir_input = QLineEdit()
        self.rec_dir_input.setPlaceholderText("Default: %LOCALAPPDATA%\\SentinelAI\\recordings")
        rec_row.addWidget(self.rec_dir_input, 1)
        browse_rec = QPushButton("Browse")
        browse_rec.clicked.connect(self._on_browse_rec_dir)
        open_rec = QPushButton("Open")
        open_rec.clicked.connect(self._on_open_rec_dir)
        rec_row.addWidget(browse_rec)
        rec_row.addWidget(open_rec)
        stor_card.body_layout().addLayout(rec_row)

        ff_lbl = QLabel("FFmpeg Executable Override (optional)")
        ff_lbl.setProperty("role", "subtitle")
        stor_card.body_layout().addWidget(ff_lbl)

        ff_row = QHBoxLayout()
        self.ffmpeg_input = QLineEdit()
        self.ffmpeg_input.setPlaceholderText("Auto-detected from system PATH")
        ff_row.addWidget(self.ffmpeg_input, 1)
        browse_ff = QPushButton("Browse")
        browse_ff.clicked.connect(self._on_browse_ffmpeg)
        detect_ff = QPushButton("Auto-Detect")
        detect_ff.clicked.connect(self._on_detect_ffmpeg)
        ff_row.addWidget(browse_ff)
        ff_row.addWidget(detect_ff)
        stor_card.body_layout().addLayout(ff_row)

        self.storage_stats_lbl = QLabel("")
        self.storage_stats_lbl.setProperty("role", "muted")
        self.storage_stats_lbl.setWordWrap(True)
        stor_card.body_layout().addWidget(self.storage_stats_lbl)

        clear_cache_btn = QPushButton("Clear Preprocessing && Thumbnail Cache")
        clear_cache_btn.clicked.connect(self._on_clear_cache)
        stor_card.body_layout().addWidget(clear_cache_btn)

        self.clear_history_btn = QPushButton("Delete All Player History && Voice Audio")
        self.clear_history_btn.setProperty("variant", "danger")
        self.clear_history_btn.clicked.connect(self._on_delete_history)
        stor_card.body_layout().addWidget(self.clear_history_btn)
        stor_card.body_layout().addStretch(1)

        bot_grid.addWidget(priv_card, 0, 0)
        bot_grid.addWidget(stor_card, 0, 1)
        bot_grid.setColumnStretch(0, 1)
        bot_grid.setColumnStretch(1, 1)
        main.addLayout(bot_grid)

        # 6. Performance Dashboard & Telemetry Monitor
        perf_card = CardFrame(padding=18)
        p_head = QHBoxLayout()
        p_title = QLabel("System Performance & Resource Telemetry")
        p_title.setProperty("role", "sectionTitle")
        p_head.addWidget(p_title, 1)
        self.perf_health_badge = StatusBadge("OPTIMAL", "success")
        p_head.addWidget(self.perf_health_badge)
        self.perf_refresh_btn = QPushButton("Sample Now")
        self.perf_refresh_btn.setToolTip("Measure current SENTINEL AI CPU, RAM, and NVENC usage")
        self.perf_refresh_btn.clicked.connect(self._refresh_performance_metrics)
        p_head.addWidget(self.perf_refresh_btn)
        perf_card.body_layout().addLayout(p_head)

        p_sub = QLabel(
            "Tracks only SENTINEL AI and its local FFmpeg capture child (never inspects "
            "VALORANT memory). Targets: <350 MB idle RAM, <700 MB recording RAM."
        )
        p_sub.setProperty("role", "muted")
        p_sub.setWordWrap(True)
        perf_card.body_layout().addWidget(p_sub)

        self.perf_metrics_lbl = QLabel("Click 'Sample Now' to read process & GPU metrics.")
        self.perf_metrics_lbl.setWordWrap(True)
        perf_card.body_layout().addWidget(self.perf_metrics_lbl)

        self.perf_warning_lbl = QLabel("")
        self.perf_warning_lbl.setStyleSheet("color: #FCD34D; font-weight: 600;")
        self.perf_warning_lbl.setWordWrap(True)
        self.perf_warning_lbl.setVisible(False)
        perf_card.body_layout().addWidget(self.perf_warning_lbl)
        main.addWidget(perf_card)

        main.addStretch(1)

        self._controller.settings_changed.connect(self._populate_from_settings)
        self._controller.credentials_changed.connect(lambda _: self._refresh_cred_badge())
        self._controller.data_changed.connect(self._refresh_storage_stats)
        self._controller.performance_snapshot_updated.connect(self._render_performance_snapshot)

        self.refresh()

    def refresh(self) -> None:
        self._populate_from_settings(self._controller.get_settings())
        self._refresh_cred_badge()
        self._refresh_storage_stats()
        self._refresh_performance_metrics()

    def _refresh_performance_metrics(self) -> None:
        snap = self._controller.sample_performance_now()
        self._render_performance_snapshot(snap)

    def _render_performance_snapshot(self, snap: PerformanceSnapshot) -> None:
        if snap.health == "overloaded":
            self.perf_health_badge.setText("OVERLOADED")
            self.perf_health_badge.set_tone("danger")
        elif snap.health == "elevated":
            self.perf_health_badge.setText("ELEVATED")
            self.perf_health_badge.set_tone("warning")
        else:
            self.perf_health_badge.setText("OPTIMAL")
            self.perf_health_badge.set_tone("success")

        gpu_line = (
            f"{snap.gpu.gpu_name} · GPU {snap.gpu.gpu_utilization_pct or 0:.0f}% · "
            f"NVENC {snap.gpu.encoder_utilization_pct or 0:.0f}% · "
            f"VRAM {snap.gpu.vram_used_mb or 0:.0f}/{snap.gpu.vram_total_mb or 0:.0f} MB"
            if snap.gpu.nvml_available
            else "NVIDIA NVML unavailable on current graphics adapter"
        )
        cap = snap.capture
        cap_line = (
            f"Live Capture: {cap.encode_fps:.1f} FPS · Speed {cap.encode_speed:.2f}x · "
            f"Drops {cap.dropped_frames} · Disk Write {cap.disk_write_mb_per_sec:.2f} MB/s · "
            f"Queue {cap.queue_pressure}"
            if snap.is_recording
            else "Live Capture: Idle (zero capture/AI background overhead)"
        )
        self.perf_metrics_lbl.setText(
            f"SENTINEL CPU: {snap.total_cpu_pct:.1f}% (UI {snap.sentinel_cpu_pct:.1f}% + "
            f"FFmpeg {snap.ffmpeg_cpu_pct:.1f}%)  |  RAM: {snap.total_ram_mb:.1f} MB "
            f"(UI {snap.sentinel_ram_mb:.1f} MB + FFmpeg {snap.ffmpeg_ram_mb:.1f} MB)\n"
            f"GPU Telemetry: {gpu_line}\n{cap_line}"
        )
        if snap.advisory_message:
            self.perf_warning_lbl.setText(f"Advisory: {snap.advisory_message}")
            self.perf_warning_lbl.setVisible(True)
        else:
            self.perf_warning_lbl.setVisible(False)

    def _populate_from_settings(self, s: AppSettings) -> None:
        self._loading = True
        try:
            self._select_combo_data(self.analysis_model_combo, s.analysis_model)
            self._select_combo_data(self.processing_mode_combo, s.video_processing_mode)
            self._select_combo_data(self.thinking_combo, s.analysis_thinking_level)
            self._select_combo_data(self.upload_res_combo, s.max_upload_resolution)
            self._select_combo_data(self.tts_model_combo, s.tts_model)

            v_idx = self.voice_combo.findText(s.tts_voice)
            if v_idx >= 0:
                self.voice_combo.setCurrentIndex(v_idx)
            else:
                self.voice_combo.setCurrentText(s.tts_voice)

            self.style_input.setText(s.tts_style)
            self.speed_slider.setValue(int(round(s.speaking_speed * 100)))
            self.volume_slider.setValue(s.audio_volume)

            self.confirm_upload_chk.setChecked(s.confirm_before_upload)
            self.delete_remote_chk.setChecked(s.delete_remote_file_after_analysis)
            self.auto_voice_chk.setChecked(s.auto_generate_voice)
            self.auto_play_chk.setChecked(s.auto_play_voice)
            self.local_only_chk.setChecked(s.local_only_mode)
            self.reduced_motion_chk.setChecked(s.reduced_motion)
            self.token_budget_spin.setValue(s.monthly_token_budget)

            self.rec_dir_input.setText(s.recordings_dir_override or "")
            self.ffmpeg_input.setText(s.ffmpeg_path or "")
        finally:
            self._loading = False

    def _refresh_cred_badge(self) -> None:
        hint = self._controller.get_masked_api_key_hint()
        has_key = self._controller.has_api_key()
        self.cred_status_badge.setText(hint)
        self.cred_status_badge.set_tone("success" if has_key else "warning")

    def _refresh_storage_stats(self) -> None:
        st = self._controller.get_storage_stats()
        self.storage_stats_lbl.setText(
            f"Recordings: {st.recordings_count} file(s) "
            f"({AppController.format_bytes(st.recordings_bytes)}) · "
            f"Cache: {AppController.format_bytes(st.cache_bytes)} · "
            f"Database: {AppController.format_bytes(st.database_bytes)}"
        )

    def _on_toggle_key_visibility(self) -> None:
        if self.api_key_input.echoMode() == QLineEdit.EchoMode.Password:
            self.api_key_input.setEchoMode(QLineEdit.EchoMode.Normal)
            self.toggle_key_btn.setText("Hide")
        else:
            self.api_key_input.setEchoMode(QLineEdit.EchoMode.Password)
            self.toggle_key_btn.setText("Show")

    def _on_save_api_key(self) -> None:
        raw = self.api_key_input.text().strip()
        if not raw:
            self._controller.toast_requested.emit(
                "warning",
                "Empty API Key",
                "Paste a valid Gemini API key before clicking Save Key.",
            )
            return
        try:
            self._controller.save_api_key(raw)
            self.api_key_input.clear()
        except Exception as exc:
            self._controller.toast_requested.emit("error", "Credential Error", str(exc))

    def _on_clear_api_key(self) -> None:
        if not self._controller.has_api_key():
            self._controller.toast_requested.emit(
                "info", "No Key Stored", "No API key is currently saved."
            )
            return
        ans = QMessageBox.question(
            self,
            "Clear Gemini API Key",
            "Remove your stored Gemini API key from Windows Credential Manager?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if ans == QMessageBox.StandardButton.Yes:
            self._controller.clear_api_key()

    def _on_save_settings(self) -> None:
        current = self._controller.get_settings()
        analysis_model: AnalysisModelId = (
            self.analysis_model_combo.currentData() or DEFAULT_ANALYSIS_MODEL
        )
        proc_mode: VideoProcessingMode = self.processing_mode_combo.currentData() or "agentic"
        thinking: ThinkingLevel = self.thinking_combo.currentData() or "medium"
        upload_res = self.upload_res_combo.currentData() or "720p"
        tts_model: TtsModelId = self.tts_model_combo.currentData() or DEFAULT_TTS_MODEL
        voice = self.voice_combo.currentText().strip() or "Orus"
        style = self.style_input.text().strip() or current.tts_style
        rec_override = self.rec_dir_input.text().strip() or None
        ffmpeg_override = self.ffmpeg_input.text().strip() or None

        updated = current.model_copy(
            update={
                "analysis_model": analysis_model,
                "video_processing_mode": proc_mode,
                "analysis_thinking_level": thinking,
                "max_upload_resolution": upload_res,
                "tts_model": tts_model,
                "tts_voice": voice,
                "tts_style": style,
                "speaking_speed": round(self.speed_slider.value() / 100.0, 2),
                "audio_volume": self.volume_slider.value(),
                "confirm_before_upload": self.confirm_upload_chk.isChecked(),
                "delete_remote_file_after_analysis": self.delete_remote_chk.isChecked(),
                "auto_generate_voice": self.auto_voice_chk.isChecked(),
                "auto_play_voice": self.auto_play_chk.isChecked(),
                "local_only_mode": self.local_only_chk.isChecked(),
                "reduced_motion": self.reduced_motion_chk.isChecked(),
                "monthly_token_budget": self.token_budget_spin.value(),
                "recordings_dir_override": rec_override,
                "ffmpeg_path": ffmpeg_override,
            }
        )
        self._controller.save_settings(updated)
        self._refresh_storage_stats()
        self._controller.toast_requested.emit(
            "success",
            "Settings Saved",
            "Preferences persisted locally to settings.json.",
        )

    def _on_reset_defaults(self) -> None:
        ans = QMessageBox.question(
            self,
            "Reset AI Settings",
            "Reset all AI, voice, and storage settings to defaults? "
            "(Your stored API key will be kept.)",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if ans == QMessageBox.StandardButton.Yes:
            self._controller.reset_settings_to_defaults()
            self._controller.toast_requested.emit(
                "info", "Defaults Restored", "Settings reset to defaults."
            )

    def _on_browse_rec_dir(self) -> None:
        chosen = QFileDialog.getExistingDirectory(
            self,
            "Select Local Recordings Folder",
            str(self._controller.get_recordings_dir()),
        )
        if chosen:
            self.rec_dir_input.setText(chosen)

    def _on_open_rec_dir(self) -> None:
        path_str = self.rec_dir_input.text().strip()
        target = Path(path_str) if path_str else self._controller.get_recordings_dir()
        target.mkdir(parents=True, exist_ok=True)
        os.startfile(str(target))  # noqa: S606

    def _on_browse_ffmpeg(self) -> None:
        chosen, _ = QFileDialog.getOpenFileName(
            self,
            "Locate ffmpeg.exe",
            "",
            "Executables (*.exe);;All Files (*.*)",
        )
        if chosen:
            self.ffmpeg_input.setText(chosen)

    def _on_detect_ffmpeg(self) -> None:
        detected = resolve_ffmpeg_executable(None)
        if detected:
            self.ffmpeg_input.setText(detected)
            self._controller.toast_requested.emit("success", "FFmpeg Found", detected)
        else:
            self._controller.toast_requested.emit(
                "warning",
                "FFmpeg Not Found on PATH",
                "Browse manually to ffmpeg.exe or install FFmpeg.",
            )

    def _on_clear_cache(self) -> None:
        self._controller.clear_cached_media()
        self._refresh_storage_stats()

    def _on_delete_history(self) -> None:
        ans = QMessageBox.question(
            self,
            "Delete All Stored Player History",
            "Delete all stored match analysis reports, skill snapshots, training plans, "
            "and generated voice audio files? Raw MP4 recordings will NOT be deleted.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        )
        if ans == QMessageBox.StandardButton.Yes:
            self._controller.delete_all_player_history(delete_recordings=False)
            self._refresh_storage_stats()

    @staticmethod
    def _select_combo_data(combo: QComboBox, value: str) -> None:
        idx = combo.findData(value)
        if idx >= 0:
            combo.setCurrentIndex(idx)
