"""Recording Studio page: capture capability detection, live capture, and recording library."""

from __future__ import annotations

import os
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from sentinel_ai.config import (
    AppSettings,
    CaptureBackendPreference,
    QualityPresetName,
    RecordingResolutionOption,
)
from sentinel_ai.persistence import CaptureSource
from sentinel_ai.recording import QUALITY_PRESET_SPECS
from sentinel_ai.ui.icons import make_icon
from sentinel_ai.ui.state import AppController
from sentinel_ai.ui.widgets import CardFrame, EmptyStateWidget, StatusBadge


class RecordingStudioPage(QWidget):
    """Dedicated local screen-recording studio with capability validation and library."""

    def __init__(self, controller: AppController, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._controller = controller
        self._sources: list[CaptureSource] = []
        self._pulse_on = True
        self._loading_ui = False

        self._pulse_timer = QTimer(self)
        self._pulse_timer.setInterval(600)
        self._pulse_timer.timeout.connect(self._toggle_pulse)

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

        # 1. Recording Status, Live Indicator & Timer Banner
        self.status_banner = CardFrame(elevated=True, padding=18)
        self.status_banner.setObjectName("LiveStatusBanner")
        b_row = QHBoxLayout()
        b_row.setSpacing(16)

        left_status = QVBoxLayout()
        left_status.setSpacing(6)

        ind_row = QHBoxLayout()
        ind_row.setSpacing(10)
        self.live_dot = QLabel("●")
        self.live_dot.setStyleSheet("color: #64748B; font-size: 16px;")
        ind_row.addWidget(self.live_dot)

        self.status_title = QLabel("Recorder Idle — Ready to Capture")
        self.status_title.setProperty("role", "sectionTitle")
        ind_row.addWidget(self.status_title)

        self.status_badge = StatusBadge("IDLE", "neutral")
        ind_row.addWidget(self.status_badge)
        ind_row.addStretch(1)
        left_status.addLayout(ind_row)

        self.integrity_notice = QLabel(
            "Gameplay integrity lock: Captures only standard Windows display/window surfaces. "
            "No VALORANT memory inspection, hooks, or live tactical advice."
        )
        self.integrity_notice.setProperty("role", "subtitle")
        self.integrity_notice.setWordWrap(True)
        left_status.addWidget(self.integrity_notice)
        b_row.addLayout(left_status, 1)

        timer_col = QVBoxLayout()
        timer_col.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        timer_lbl = QLabel("RECORDING DURATION")
        timer_lbl.setProperty("role", "muted")
        timer_lbl.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.timer_readout = QLabel("00:00:00")
        self.timer_readout.setProperty("role", "timerReadout")
        self.timer_readout.setAlignment(Qt.AlignmentFlag.AlignRight)
        timer_col.addWidget(timer_lbl)
        timer_col.addWidget(self.timer_readout)
        b_row.addLayout(timer_col)

        self.status_banner.body_layout().addLayout(b_row)

        ctrl_row = QHBoxLayout()
        ctrl_row.setSpacing(10)
        self.title_input = QLineEdit()
        self.title_input.setPlaceholderText(
            "Optional match title (auto-named with timestamp if left blank)"
        )
        ctrl_row.addWidget(self.title_input, 1)

        self.start_btn = QPushButton("  Start Recording")
        self.start_btn.setProperty("variant", "primary")
        self.start_btn.setIcon(make_icon("record", "#FFFFFF", 16))
        self.start_btn.setMinimumHeight(40)
        self.start_btn.clicked.connect(self._on_start_clicked)
        ctrl_row.addWidget(self.start_btn)

        self.stop_btn = QPushButton("  Stop Recording")
        self.stop_btn.setProperty("variant", "danger")
        self.stop_btn.setIcon(make_icon("stop", "#FCA5A5", 16))
        self.stop_btn.setMinimumHeight(40)
        self.stop_btn.setEnabled(False)
        self.stop_btn.clicked.connect(self._controller.stop_recording_async)
        ctrl_row.addWidget(self.stop_btn)

        self.status_banner.body_layout().addLayout(ctrl_row)
        main.addWidget(self.status_banner)

        # 2. Capture Configuration Grid
        cfg_grid = QGridLayout()
        cfg_grid.setSpacing(16)

        # Video & Encoder Card
        video_card = CardFrame(padding=18)
        v_head = QHBoxLayout()
        v_title = QLabel("Capture Source & Video Encoding")
        v_title.setProperty("role", "sectionTitle")
        v_head.addWidget(v_title, 1)
        self.refresh_displays_btn = QPushButton("Refresh Sources")
        self.refresh_displays_btn.setIcon(make_icon("refresh", "#CBD5E1", 14))
        self.refresh_displays_btn.clicked.connect(self._populate_devices)
        v_head.addWidget(self.refresh_displays_btn)
        video_card.body_layout().addLayout(v_head)

        v_form = QFormLayout()
        v_form.setSpacing(11)
        v_form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)

        self.display_combo = QComboBox()
        self.display_combo.currentIndexChanged.connect(self._on_studio_control_changed)
        v_form.addRow("Monitor / Source", self.display_combo)

        self.backend_combo = QComboBox()
        self.backend_combo.addItem("Auto (Prefer Desktop Duplication)", "auto")
        self.backend_combo.addItem("Windows Desktop Duplication (ddagrab)", "ddagrab")
        self.backend_combo.addItem("Windows GDI Capture (gdigrab)", "gdigrab")
        self.backend_combo.currentIndexChanged.connect(self._on_studio_control_changed)
        v_form.addRow("Capture API", self.backend_combo)

        self.resolution_combo = QComboBox()
        self.resolution_combo.addItem("Native Source Resolution", "native")
        self.resolution_combo.addItem("1920 × 1080 (Full HD)", "1920x1080")
        self.resolution_combo.addItem("1600 × 900", "1600x900")
        self.resolution_combo.addItem("1280 × 720 (HD)", "1280x720")
        self.resolution_combo.currentIndexChanged.connect(self._on_studio_control_changed)
        v_form.addRow("Resolution", self.resolution_combo)

        self.fps_combo = QComboBox()
        for fps_val in (30, 60, 120):
            self.fps_combo.addItem(f"{fps_val} FPS", fps_val)
        self.fps_combo.currentIndexChanged.connect(self._on_studio_control_changed)
        v_form.addRow("Frame Rate", self.fps_combo)

        self.quality_combo = QComboBox()
        for key, spec in QUALITY_PRESET_SPECS.items():
            self.quality_combo.addItem(str(spec["label"]), key)
        self.quality_combo.currentIndexChanged.connect(self._on_quality_changed)
        v_form.addRow("Quality Preset", self.quality_combo)

        self.bitrate_spin = QSpinBox()
        self.bitrate_spin.setRange(2000, 50000)
        self.bitrate_spin.setSingleStep(1000)
        self.bitrate_spin.setSuffix(" kbps")
        self.bitrate_spin.valueChanged.connect(self._on_bitrate_changed)
        v_form.addRow("Video Bitrate", self.bitrate_spin)

        self.encoder_combo = QComboBox()
        self.encoder_combo.addItem("Auto (Prefer NVIDIA NVENC)", "auto")
        self.encoder_combo.addItem("NVIDIA NVENC (h264_nvenc)", "h264_nvenc")
        self.encoder_combo.addItem("Intel Quick Sync (h264_qsv)", "h264_qsv")
        self.encoder_combo.addItem("AMD AMF (h264_amf)", "h264_amf")
        self.encoder_combo.addItem("Software CPU (libx264)", "libx264")
        self.encoder_combo.currentIndexChanged.connect(self._on_studio_control_changed)
        v_form.addRow("Video Encoder", self.encoder_combo)

        video_card.body_layout().addLayout(v_form)

        # Capability validation feedback box
        self.cap_box = QFrame()
        self.cap_box.setProperty("cardSubtle", "true")
        cap_l = QVBoxLayout(self.cap_box)
        cap_l.setContentsMargins(12, 10, 12, 10)
        cap_l.setSpacing(4)
        cap_head = QHBoxLayout()
        cap_hdr = QLabel("Hardware & Capture Validation")
        cap_hdr.setStyleSheet("font-size: 12px; font-weight: 700;")
        cap_head.addWidget(cap_hdr, 1)
        self.cap_badge = StatusBadge("Checking", "neutral")
        cap_head.addWidget(self.cap_badge)
        cap_l.addLayout(cap_head)
        self.encoder_info_lbl = QLabel("Probing encoders and display capabilities...")
        self.encoder_info_lbl.setProperty("role", "muted")
        self.encoder_info_lbl.setWordWrap(True)
        cap_l.addWidget(self.encoder_info_lbl)
        video_card.body_layout().addWidget(self.cap_box)

        # Audio & Destination Card
        audio_card = CardFrame(padding=18)
        a_title = QLabel("Audio Capture & Storage Destination")
        a_title.setProperty("role", "sectionTitle")
        audio_card.body_layout().addWidget(a_title)

        self.sys_audio_chk = QCheckBox(
            "Capture desktop audio (Windows WASAPI loopback)"
        )
        self.sys_audio_chk.stateChanged.connect(self._on_audio_toggled)
        audio_card.body_layout().addWidget(self.sys_audio_chk)

        a_form = QFormLayout()
        a_form.setSpacing(10)
        self.loopback_combo = QComboBox()
        self.loopback_combo.currentIndexChanged.connect(self._on_studio_control_changed)
        a_form.addRow("Desktop Output", self.loopback_combo)

        self.mic_chk = QCheckBox("Also capture microphone input track")
        self.mic_chk.stateChanged.connect(self._on_audio_toggled)
        audio_card.body_layout().addLayout(a_form)
        audio_card.body_layout().addWidget(self.mic_chk)

        mic_form = QFormLayout()
        mic_form.setSpacing(10)
        self.mic_combo = QComboBox()
        self.mic_combo.currentIndexChanged.connect(self._on_studio_control_changed)
        mic_form.addRow("Microphone", self.mic_combo)
        audio_card.body_layout().addLayout(mic_form)

        dest_lbl = QLabel("Local MP4 Destination Folder")
        dest_lbl.setProperty("role", "subtitle")
        audio_card.body_layout().addWidget(dest_lbl)

        dest_row = QHBoxLayout()
        dest_row.setSpacing(8)
        self.dest_input = QLineEdit()
        self.dest_input.setReadOnly(True)
        dest_row.addWidget(self.dest_input, 1)

        self.browse_dest_btn = QPushButton("Browse")
        self.browse_dest_btn.clicked.connect(self._on_browse_dest)
        dest_row.addWidget(self.browse_dest_btn)

        self.open_dest_btn = QPushButton("Open")
        self.open_dest_btn.setIcon(make_icon("folder", "#CBD5E1", 14))
        self.open_dest_btn.clicked.connect(self._on_open_dest)
        dest_row.addWidget(self.open_dest_btn)
        audio_card.body_layout().addLayout(dest_row)

        tip_box = QFrame()
        tip_box.setProperty("cardSubtle", "true")
        tl = QVBoxLayout(tip_box)
        tl.setContentsMargins(12, 10, 12, 10)
        tip = QLabel(
            "Crash-safe capture: Recordings stream as fragmented MP4 so partial match footage "
            "can be recovered if FFmpeg or power is interrupted. Set VALORANT to Windowed "
            "Fullscreen for best Desktop Duplication performance."
        )
        tip.setProperty("role", "muted")
        tip.setWordWrap(True)
        tl.addWidget(tip)
        audio_card.body_layout().addWidget(tip_box)
        audio_card.body_layout().addStretch(1)

        cfg_grid.addWidget(video_card, 0, 0)
        cfg_grid.addWidget(audio_card, 0, 1)
        cfg_grid.setColumnStretch(0, 1)
        cfg_grid.setColumnStretch(1, 1)
        for cb in (
            self.display_combo,
            self.backend_combo,
            self.resolution_combo,
            self.fps_combo,
            self.quality_combo,
            self.encoder_combo,
            self.loopback_combo,
            self.mic_combo,
        ):
            cb.setSizeAdjustPolicy(
                QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
            )
            cb.setMinimumContentsLength(12)
            cb.setMinimumWidth(0)
        main.addLayout(cfg_grid)

        # 3. Recording Library Card
        lib_card = CardFrame(padding=18)
        lib_head = QHBoxLayout()
        lib_title = QLabel("Local Recording Library")
        lib_title.setProperty("role", "sectionTitle")
        lib_head.addWidget(lib_title, 1)

        self.import_mp4_btn = QPushButton("  Import Existing MP4")
        self.import_mp4_btn.setIcon(make_icon("import", "#E2E8F0", 15))
        self.import_mp4_btn.clicked.connect(self._on_import_clicked)
        lib_head.addWidget(self.import_mp4_btn)
        lib_card.body_layout().addLayout(lib_head)

        self.library_layout = QVBoxLayout()
        self.library_layout.setSpacing(8)
        lib_card.body_layout().addLayout(self.library_layout)
        main.addWidget(lib_card)
        main.addStretch(1)

        self._controller.settings_changed.connect(self._sync_from_settings)
        self._controller.recording_state_changed.connect(self._on_recording_state)
        self._controller.recording_tick.connect(self._on_timer_tick)
        self._controller.data_changed.connect(self._refresh_library)

        self._populate_devices()
        self._on_recording_state(self._controller.is_recording, "Ready")
        self._refresh_library()

    def _populate_devices(self) -> None:
        self._loading_ui = True
        try:
            self._sources = self._controller.list_capture_sources(include_windows=True)
            self.display_combo.clear()
            for src in self._sources:
                self.display_combo.addItem(src.name, src.id)

            self.loopback_combo.clear()
            loopbacks = self._controller.list_desktop_audio_devices()
            if loopbacks:
                for dev in loopbacks:
                    suffix = " (Default)" if dev.is_default else ""
                    self.loopback_combo.addItem(f"{dev.name}{suffix}", dev.name)
            else:
                self.loopback_combo.addItem("No WASAPI loopback device found", "")

            self.mic_combo.clear()
            mics = self._controller.list_audio_inputs()
            if mics:
                for mic in mics:
                    self.mic_combo.addItem(mic, mic)
            else:
                self.mic_combo.addItem("No microphone detected", "")
        finally:
            self._loading_ui = False

        self._sync_from_settings(self._controller.get_settings())
        self._refresh_capability_status()

    def _sync_from_settings(self, settings: AppSettings) -> None:
        self._loading_ui = True
        try:
            if settings.preferred_display_id:
                idx = self.display_combo.findData(settings.preferred_display_id)
                if idx >= 0:
                    self.display_combo.setCurrentIndex(idx)

            for combo, val in (
                (self.backend_combo, settings.capture_backend),
                (self.resolution_combo, settings.recording_resolution),
                (self.fps_combo, settings.capture_fps),
                (self.quality_combo, settings.quality_preset),
                (self.encoder_combo, settings.preferred_encoder),
            ):
                idx = combo.findData(val)
                if idx >= 0:
                    combo.setCurrentIndex(idx)

            self.bitrate_spin.setValue(settings.video_bitrate_kbps)
            self.bitrate_spin.setEnabled(
                settings.quality_preset == "custom" and not self._controller.is_recording
            )

            self.sys_audio_chk.setChecked(settings.capture_audio)
            self.loopback_combo.setEnabled(
                settings.capture_audio and not self._controller.is_recording
            )
            if settings.desktop_audio_device:
                lb_idx = self.loopback_combo.findData(settings.desktop_audio_device)
                if lb_idx >= 0:
                    self.loopback_combo.setCurrentIndex(lb_idx)

            self.mic_chk.setChecked(settings.capture_microphone)
            self.mic_combo.setEnabled(
                settings.capture_microphone and not self._controller.is_recording
            )
            if settings.audio_input_device:
                mic_idx = self.mic_combo.findData(settings.audio_input_device)
                if mic_idx >= 0:
                    self.mic_combo.setCurrentIndex(mic_idx)

            self.dest_input.setText(str(self._controller.get_recordings_dir()))
        finally:
            self._loading_ui = False
        self._refresh_capability_status()

    def _on_quality_changed(self) -> None:
        if self._loading_ui:
            return
        preset: QualityPresetName = self.quality_combo.currentData() or "performance"
        self._loading_ui = True
        try:
            if preset != "custom":
                spec = QUALITY_PRESET_SPECS[preset]
                self.bitrate_spin.setValue(int(spec["bitrate_kbps"]))
                self.bitrate_spin.setEnabled(False)
                rec_fps = int(spec.get("recommended_fps", 30))
                fps_idx = self.fps_combo.findData(rec_fps)
                if fps_idx >= 0 and self.fps_combo.currentIndex() != fps_idx:
                    self.fps_combo.setCurrentIndex(fps_idx)
            else:
                self.bitrate_spin.setEnabled(not self._controller.is_recording)
        finally:
            self._loading_ui = False
        self._persist_studio_settings()

    def _on_bitrate_changed(self) -> None:
        if self._loading_ui:
            return
        self._persist_studio_settings()

    def _on_audio_toggled(self) -> None:
        self.loopback_combo.setEnabled(
            self.sys_audio_chk.isChecked() and not self._controller.is_recording
        )
        self.mic_combo.setEnabled(
            self.mic_chk.isChecked() and not self._controller.is_recording
        )
        self._persist_studio_settings()

    def _on_studio_control_changed(self) -> None:
        if self._loading_ui:
            return
        self._persist_studio_settings()

    def _persist_studio_settings(self) -> None:
        if self._loading_ui:
            return
        current = self._controller.get_settings()
        display_id = self.display_combo.currentData()
        backend: CaptureBackendPreference = self.backend_combo.currentData() or "auto"
        res_val: RecordingResolutionOption = self.resolution_combo.currentData() or "native"
        fps_val = int(self.fps_combo.currentData() or 30)
        qual_val: QualityPresetName = self.quality_combo.currentData() or "balanced"
        encoder_val = self.encoder_combo.currentData() or "auto"
        loopback_dev = self.loopback_combo.currentData() or None
        mic_device = self.mic_combo.currentData() or None

        updated = current.model_copy(
            update={
                "preferred_display_id": display_id,
                "capture_backend": backend,
                "recording_resolution": res_val,
                "capture_fps": fps_val,
                "quality_preset": qual_val,
                "video_bitrate_kbps": self.bitrate_spin.value(),
                "preferred_encoder": encoder_val,
                "capture_audio": self.sys_audio_chk.isChecked(),
                "desktop_audio_device": loopback_dev,
                "capture_microphone": self.mic_chk.isChecked(),
                "audio_input_device": mic_device,
            }
        )
        self._controller.save_settings(updated)
        self._refresh_capability_status()

    def _current_source(self) -> CaptureSource | None:
        idx = self.display_combo.currentIndex()
        if 0 <= idx < len(self._sources):
            return self._sources[idx]
        return None

    def _refresh_capability_status(self) -> None:
        src = self._current_source()
        if src is None:
            self.cap_badge.setText("No Source")
            self.cap_badge.set_tone("danger")
            self.encoder_info_lbl.setText("No capture display or window detected.")
            self.start_btn.setEnabled(False)
            return

        caps = self._controller.get_capture_capabilities(src)
        verdict = self._controller.validate_capture(src)

        enc_list = ", ".join(caps.available_encoders) if caps.available_encoders else "None"
        fps_list = ", ".join(f"{f}" for f in caps.supported_fps)
        audio_txt = "WASAPI Loopback Ready" if caps.has_wasapi_loopback else "No Loopback"

        if not verdict.valid:
            self.cap_badge.setText("Unsupported")
            self.cap_badge.set_tone("danger")
            self.encoder_info_lbl.setText(
                f"{' '.join(verdict.errors)}\n"
                f"Source supports: {fps_list} FPS · Runtime encoders: {enc_list} · {audio_txt}"
            )
            self.start_btn.setEnabled(False)
        elif verdict.warnings:
            self.cap_badge.setText("Ready (Fallback)")
            self.cap_badge.set_tone("warning")
            self.encoder_info_lbl.setText(
                f"{' '.join(verdict.warnings)}\n"
                f"Pipeline: {verdict.resolved_backend} · {verdict.resolved_encoder} · {audio_txt}"
            )
            self.start_btn.setEnabled(not self._controller.is_recording)
        else:
            self.cap_badge.setText(f"Ready · {verdict.resolved_encoder}")
            self.cap_badge.set_tone("success")
            self.encoder_info_lbl.setText(
                f"Pipeline: {verdict.resolved_backend} + {verdict.resolved_encoder} · "
                f"Verified encoders: {enc_list} · Supported FPS: {fps_list} · {audio_txt}"
            )
            self.start_btn.setEnabled(not self._controller.is_recording)

    def _refresh_library(self) -> None:
        while self.library_layout.count():
            item = self.library_layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()

        recordings = self._controller.list_recordings()
        if not recordings:
            self.library_layout.addWidget(
                EmptyStateWidget(
                    "No Local Recordings Yet",
                    "Click Start Recording above or Import Existing MP4 to add gameplay footage.",
                )
            )
            return

        for rec in recordings[:12]:
            row = QFrame()
            row.setProperty("cardSubtle", "true")
            rl = QHBoxLayout(row)
            rl.setContentsMargins(12, 9, 12, 9)
            rl.setSpacing(10)

            col = QVBoxLayout()
            col.setSpacing(2)
            t = QLabel(rec.title)
            t.setStyleSheet("font-weight: 600;")
            meta = (
                f"{rec.filename} · {AppController.format_duration(rec.duration_seconds)} · "
                f"{rec.width}×{rec.height} @ {rec.fps} FPS · "
                f"{AppController.format_bytes(rec.file_size_bytes)}"
            )
            if rec.notes:
                meta = f"{meta} · {rec.notes}"
            sub = QLabel(meta)
            sub.setProperty("role", "muted")
            sub.setWordWrap(True)
            col.addWidget(t)
            col.addWidget(sub)
            rl.addLayout(col, 1)

            tone = {
                "analyzed": "success",
                "recording": "danger",
                "failed": "danger",
                "recorded": "blue",
            }.get(rec.status, "neutral")
            rl.addWidget(StatusBadge(rec.status.upper(), tone))

            open_btn = QPushButton("Open")
            open_btn.clicked.connect(
                lambda _c=False, rid=rec.id: self._controller.navigation_requested.emit(
                    "match_analysis", rid
                )
            )
            rl.addWidget(open_btn)

            del_btn = QPushButton()
            del_btn.setProperty("variant", "danger")
            del_btn.setToolTip("Delete recording")
            del_btn.setIcon(make_icon("trash", "#FCA5A5", 13))
            del_btn.clicked.connect(
                lambda _c=False, rid=rec.id, title=rec.title: self._confirm_delete(rid, title)
            )
            rl.addWidget(del_btn)
            self.library_layout.addWidget(row)

    def _confirm_delete(self, recording_id: str, title: str) -> None:
        ans = QMessageBox.question(
            self,
            "Delete Recording",
            f"Delete '{title}' from your SENTINEL AI library and remove its local file?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if ans == QMessageBox.StandardButton.Yes:
            self._controller.delete_recording(recording_id, delete_file=True)

    def _on_import_clicked(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Import Existing MP4 Recording",
            str(self._controller.get_recordings_dir()),
            "Video Files (*.mp4 *.mkv *.mov *.avi);;All Files (*.*)",
        )
        if file_path:
            self._controller.import_recording_async(Path(file_path))

    def _on_browse_dest(self) -> None:
        chosen = QFileDialog.getExistingDirectory(
            self,
            "Select Recording Destination Folder",
            str(self._controller.get_recordings_dir()),
        )
        if not chosen:
            return
        current = self._controller.get_settings()
        updated = current.model_copy(update={"recordings_dir_override": chosen})
        self._controller.save_settings(updated)
        self._controller.toast_requested.emit(
            "success",
            "Destination Updated",
            f"Recordings will be saved to:\n{chosen}",
        )

    def _on_open_dest(self) -> None:
        target = self._controller.get_recordings_dir()
        target.mkdir(parents=True, exist_ok=True)
        os.startfile(str(target))  # noqa: S606 - Windows Explorer open folder

    def _on_start_clicked(self) -> None:
        if not self._sources:
            self._populate_devices()
        src = self._current_source()
        if src is None:
            self._controller.toast_requested.emit(
                "error",
                "No Capture Source",
                "Unable to detect an active monitor or window to capture.",
            )
            return
        verdict = self._controller.validate_capture(src)
        if not verdict.valid:
            self._controller.toast_requested.emit(
                "error",
                "Unsupported Capture Configuration",
                " ".join(verdict.errors),
            )
            return
        self._controller.start_recording_async(
            source=src,
            title=self.title_input.text(),
        )

    def _on_recording_state(self, is_recording: bool, status_text: str) -> None:
        self.stop_btn.setEnabled(is_recording)
        for widget in (
            self.display_combo,
            self.backend_combo,
            self.resolution_combo,
            self.fps_combo,
            self.quality_combo,
            self.encoder_combo,
            self.sys_audio_chk,
            self.mic_chk,
            self.browse_dest_btn,
            self.refresh_displays_btn,
            self.title_input,
        ):
            widget.setEnabled(not is_recording)
        self.bitrate_spin.setEnabled(
            (not is_recording) and self.quality_combo.currentData() == "custom"
        )
        self.loopback_combo.setEnabled((not is_recording) and self.sys_audio_chk.isChecked())
        self.mic_combo.setEnabled((not is_recording) and self.mic_chk.isChecked())

        if is_recording:
            self.start_btn.setEnabled(False)
            self._pulse_timer.start()
            self.live_dot.setStyleSheet("color: #EF4444; font-size: 18px;")
            self.status_title.setText(f"RECORDING IN PROGRESS · {status_text}")
            self.status_badge.setText("● LIVE REC")
            self.status_badge.set_tone("danger")
            self.status_banner.setStyleSheet(
                "QFrame#LiveStatusBanner { background-color: rgba(239, 68, 68, 0.10); "
                "border: 1px solid rgba(239, 68, 68, 0.50); border-radius: 14px; }"
            )
        else:
            self._pulse_timer.stop()
            self.live_dot.setStyleSheet("color: #64748B; font-size: 16px;")
            self.status_title.setText(f"Recorder Idle — {status_text}")
            self.status_badge.setText("IDLE")
            self.status_badge.set_tone("neutral")
            self.status_banner.setStyleSheet("")
            self.timer_readout.setText("00:00:00")
            self._refresh_capability_status()

    def _on_timer_tick(self, elapsed_sec: int) -> None:
        self.timer_readout.setText(AppController.format_timer_hms(elapsed_sec))

    def _toggle_pulse(self) -> None:
        if not self._controller.is_recording:
            self._pulse_timer.stop()
            return
        self._pulse_on = not self._pulse_on
        color = "#EF4444" if self._pulse_on else "#7F1D1D"
        self.live_dot.setStyleSheet(f"color: {color}; font-size: 18px;")
