"""Synchronized local match video player and coaching observation timeline."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtMultimediaWidgets import QVideoWidget
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from sentinel_ai.persistence import MatchAnalysisReport, RecordingSession
from sentinel_ai.ui.icons import make_icon
from sentinel_ai.ui.widgets.common import CardFrame, EmptyStateWidget, StatusBadge
from sentinel_ai.voice import format_timestamp_natural, sanitize_for_speech


@dataclass(frozen=True, slots=True)
class TimelineEventItem:
    """Single clickable coaching moment mapped to a video timestamp."""

    timestamp_seconds: float
    kind: str  # "mistake" | "positive" | "highlight"
    title: str
    observation: str
    coaching_note: str
    evidence_source: str
    confidence: float
    spoken_explanation: str


class VideoTimelineWidget(QWidget):
    """Plays local match recordings and synchronizes seek/highlight with coaching events."""

    speak_observation_requested = Signal(str, str)  # (spoken_script, label)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._events: list[TimelineEventItem] = []
        self._current_event: TimelineEventItem | None = None
        self._seeking = False
        self._duration_sec = 0.0
        self._loaded_path: str = ""

        self._audio = QAudioOutput(self)
        self._audio.setVolume(0.5)
        self._player = QMediaPlayer(self)
        self._player.setAudioOutput(self._audio)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)

        split = QGridLayout()
        split.setSpacing(14)

        # Left column: Video Player + Transport Controls
        player_card = CardFrame(subtle=True, padding=14)
        self.video_widget = QVideoWidget()
        self.video_widget.setMinimumHeight(260)
        self.video_widget.setStyleSheet("background-color: #090B12; border-radius: 10px;")
        self._player.setVideoOutput(self.video_widget)
        player_card.body_layout().addWidget(self.video_widget)

        self.video_status_lbl = QLabel("Load a completed recording to inspect timeline playback.")
        self.video_status_lbl.setProperty("role", "muted")
        self.video_status_lbl.setWordWrap(True)
        player_card.body_layout().addWidget(self.video_status_lbl)

        seek_row = QHBoxLayout()
        seek_row.setSpacing(8)
        self.time_lbl = QLabel("00:00 / 00:00")
        self.time_lbl.setProperty("role", "muted")
        self.seek_slider = QSlider(Qt.Orientation.Horizontal)
        self.seek_slider.setAccessibleName("Video timeline seek bar")
        self.seek_slider.setToolTip("Scrub through the recorded match timeline")
        self.seek_slider.setRange(0, 0)
        self.seek_slider.sliderPressed.connect(lambda: setattr(self, "_seeking", True))
        self.seek_slider.sliderReleased.connect(self._on_slider_released)
        seek_row.addWidget(self.seek_slider, 1)
        seek_row.addWidget(self.time_lbl)
        player_card.body_layout().addLayout(seek_row)

        ctrl_row = QHBoxLayout()
        ctrl_row.setSpacing(8)
        self.play_btn = QPushButton("  Play")
        self.play_btn.setAccessibleName("Play or pause match video")
        self.play_btn.setToolTip("Play or pause the recorded gameplay clip")
        self.play_btn.setProperty("variant", "primary")
        self.play_btn.setIcon(make_icon("play", "#FFFFFF", 13))
        self.play_btn.clicked.connect(self.toggle_playback)

        self.mute_btn = QPushButton("Mute Game Audio")
        self.mute_btn.setAccessibleName("Mute game video audio")
        self.mute_btn.setToolTip("Mute or unmute desktop game audio during review")
        self.mute_btn.setCheckable(True)
        self.mute_btn.toggled.connect(self._on_mute_toggled)

        ctrl_row.addWidget(self.play_btn)
        ctrl_row.addWidget(self.mute_btn)
        ctrl_row.addStretch(1)
        player_card.body_layout().addLayout(ctrl_row)

        # Right column: Synchronized Events + Observation Inspector
        obs_card = CardFrame(subtle=True, padding=14)
        obs_hdr = QHBoxLayout()
        oh = QLabel("Analyzed Timeline Markers")
        oh.setProperty("role", "sectionTitle")
        obs_hdr.addWidget(oh, 1)
        self.marker_count_badge = StatusBadge("0 markers", "blue")
        obs_hdr.addWidget(self.marker_count_badge)
        obs_card.body_layout().addLayout(obs_hdr)

        self.events_list = QListWidget()
        self.events_list.setAccessibleName("Analyzed timeline markers")
        self.events_list.setMinimumHeight(145)
        self.events_list.currentRowChanged.connect(self._on_event_row_selected)
        obs_card.body_layout().addWidget(self.events_list)

        self.inspector_box = QFrame()
        self.inspector_box.setProperty("cardSubtle", "true")
        insp_l = QVBoxLayout(self.inspector_box)
        insp_l.setContentsMargins(12, 10, 12, 10)
        insp_l.setSpacing(6)

        insp_head = QHBoxLayout()
        self.obs_title_lbl = QLabel("Select a marker to jump to that moment")
        self.obs_title_lbl.setStyleSheet("font-weight: 600; color: #B49AFF;")
        insp_head.addWidget(self.obs_title_lbl, 1)
        self.obs_badge = StatusBadge("—", "neutral")
        insp_head.addWidget(self.obs_badge)
        insp_l.addLayout(insp_head)

        self.obs_body_lbl = QLabel(
            "Click any analyzed timestamp marker above to seek the recording and inspect its "
            "coaching observation."
        )
        self.obs_body_lbl.setProperty("role", "subtitle")
        self.obs_body_lbl.setWordWrap(True)
        insp_l.addWidget(self.obs_body_lbl)

        self.play_obs_voice_btn = QPushButton("  Play Voice Explanation")
        self.play_obs_voice_btn.setAccessibleName("Play voice explanation for selected marker")
        self.play_obs_voice_btn.setToolTip(
            "Synthesize and play spoken coaching feedback for the selected timestamp"
        )
        self.play_obs_voice_btn.setProperty("variant", "primary")
        self.play_obs_voice_btn.setIcon(make_icon("play", "#FFFFFF", 13))
        self.play_obs_voice_btn.setEnabled(False)
        self.play_obs_voice_btn.clicked.connect(self._on_play_observation_voice)
        insp_l.addWidget(self.play_obs_voice_btn, alignment=Qt.AlignmentFlag.AlignLeft)
        obs_card.body_layout().addWidget(self.inspector_box)

        self.empty_markers = EmptyStateWidget(
            "No Timestamped Events",
            "Analyzed mistakes, positive decisions, and key moments will appear on this timeline.",
        )
        obs_card.body_layout().addWidget(self.empty_markers)

        split.addWidget(player_card, 0, 0)
        split.addWidget(obs_card, 0, 1)
        split.setColumnStretch(0, 5)
        split.setColumnStretch(1, 5)
        layout.addLayout(split)

        self._player.positionChanged.connect(self._on_position_changed)
        self._player.durationChanged.connect(self._on_duration_changed)
        self._player.playbackStateChanged.connect(self._sync_play_button)

    def release_media(self) -> None:
        """Stop playback and release any active Windows MP4 handle."""
        self._player.stop()
        self._player.setSource(QUrl())
        self._loaded_path = ""
        self._duration_sec = 0.0
        self.seek_slider.setRange(0, 0)
        self.time_lbl.setText("00:00 / 00:00")
        self.video_status_lbl.setText("Load a completed recording to inspect timeline playback.")

    def load_match(self, session: RecordingSession, report: MatchAnalysisReport) -> None:
        """Bind a local recording file and populate synchronized timeline markers."""
        self._duration_sec = max(0.0, session.duration_seconds)
        vid_path = Path(session.file_path)
        self._player.stop()

        if vid_path.is_file():
            resolved = str(vid_path.resolve())
            if resolved != self._loaded_path:
                self._loaded_path = resolved
                self._player.setSource(QUrl.fromLocalFile(resolved))
            self.video_status_lbl.setText(f"Loaded local MP4: {vid_path.name}")
            dur_ms = int(round(self._duration_sec * 1000))
            if self.seek_slider.maximum() == 0 and dur_ms > 0:
                self.seek_slider.setRange(0, dur_ms)
                self.time_lbl.setText(f"00:00 / {_fmt_mmss(self._duration_sec)}")
        else:
            self._loaded_path = ""
            self.seek_slider.setRange(0, int(round(self._duration_sec * 1000)))
            self.video_status_lbl.setText(
                f"Video file missing on disk ({vid_path.name}); timeline markers remain browsable."
            )

        items: list[TimelineEventItem] = []
        for m in report.mistakes:
            when = format_timestamp_natural(m.timestamp_seconds)
            spoken = sanitize_for_speech(
                f"At {when}: {m.visual_evidence} {m.impact_explanation} "
                f"To fix this: {m.corrective_action}"
            )
            items.append(
                TimelineEventItem(
                    timestamp_seconds=m.timestamp_seconds,
                    kind="mistake",
                    title=m.title,
                    observation=m.visual_evidence,
                    coaching_note=f"Impact: {m.impact_explanation}\nAction: {m.corrective_action}",
                    evidence_source=m.evidence_source,
                    confidence=m.confidence,
                    spoken_explanation=spoken,
                )
            )
        for p in report.positive_decisions:
            when = format_timestamp_natural(p.timestamp_seconds)
            spoken = sanitize_for_speech(
                f"Strong decision {when}: {p.evidence} {p.why_it_matters}"
            )
            items.append(
                TimelineEventItem(
                    timestamp_seconds=p.timestamp_seconds,
                    kind="positive",
                    title=p.observation[:72],
                    observation=p.evidence,
                    coaching_note=(
                        f"Why it worked: {p.why_it_matters}\nKeep doing: {p.suggested_improvement}"
                    ),
                    evidence_source=p.evidence_source,
                    confidence=p.confidence,
                    spoken_explanation=spoken,
                )
            )
        for ts in report.important_timestamps:
            when = format_timestamp_natural(ts.timestamp_seconds)
            items.append(
                TimelineEventItem(
                    timestamp_seconds=ts.timestamp_seconds,
                    kind="highlight",
                    title=ts.label,
                    observation=ts.summary,
                    coaching_note=f"Highlight type: {ts.event_type.title()}",
                    evidence_source="screen_visual",
                    confidence=0.85,
                    spoken_explanation=sanitize_for_speech(f"Highlight {when}: {ts.summary}"),
                )
            )

        items.sort(key=lambda e: e.timestamp_seconds)
        self._events = items
        self.events_list.blockSignals(True)
        self.events_list.clear()
        for item in items:
            tag = {"mistake": "FIX", "positive": "GOOD", "highlight": "CLIP"}.get(item.kind, "MARK")
            row_txt = f"[{_fmt_mmss(item.timestamp_seconds)}] [{tag}] {item.title}"
            self.events_list.addItem(QListWidgetItem(row_txt))
        self.events_list.blockSignals(False)

        self.marker_count_badge.setText(f"{len(items)} marker(s)")
        has_items = bool(items)
        self.events_list.setVisible(has_items)
        self.inspector_box.setVisible(has_items)
        self.empty_markers.setVisible(not has_items)
        if has_items:
            self.events_list.setCurrentRow(0)

    def seek_to_seconds(self, seconds: float) -> None:
        ms = max(0, int(round(seconds * 1000)))
        if self.seek_slider.maximum() < ms:
            self.seek_slider.setRange(0, ms)
        self.seek_slider.setValue(ms)
        self._player.setPosition(ms)
        total_sec = max(self._duration_sec, self._player.duration() / 1000.0)
        self.time_lbl.setText(f"{_fmt_mmss(seconds)} / {_fmt_mmss(total_sec)}")

    def toggle_playback(self) -> None:
        if not self._loaded_path:
            return
        if self._player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self._player.pause()
        else:
            self._player.play()

    def stop(self) -> None:
        self._player.stop()

    def _on_mute_toggled(self, muted: bool) -> None:
        self._audio.setMuted(muted)
        self.mute_btn.setText("Unmute Game Audio" if muted else "Mute Game Audio")

    def _on_event_row_selected(self, row: int) -> None:
        if row < 0 or row >= len(self._events):
            self._current_event = None
            self.play_obs_voice_btn.setEnabled(False)
            return
        ev = self._events[row]
        self._current_event = ev
        self.seek_to_seconds(ev.timestamp_seconds)
        self.obs_title_lbl.setText(f"[{_fmt_mmss(ev.timestamp_seconds)}] {ev.title}")
        tone = {"mistake": "warning", "positive": "success", "highlight": "blue"}.get(
            ev.kind, "neutral"
        )
        self.obs_badge.setText(f"{ev.kind.title()} · {int(round(ev.confidence * 100))}%")
        self.obs_badge.set_tone(tone)
        self.obs_body_lbl.setText(
            f"<b>Observed:</b> {ev.observation}<br><br>{ev.coaching_note.replace(chr(10), '<br>')}"
        )
        self.play_obs_voice_btn.setEnabled(bool(ev.spoken_explanation))

    def _on_play_observation_voice(self) -> None:
        if self._current_event is None:
            return
        self.speak_observation_requested.emit(
            self._current_event.spoken_explanation,
            self._current_event.title[:36],
        )

    def _on_slider_released(self) -> None:
        self._seeking = False
        self.seek_to_seconds(self.seek_slider.value() / 1000.0)

    def _on_position_changed(self, pos_ms: int) -> None:
        sec = pos_ms / 1000.0
        total_sec = max(self._duration_sec, self._player.duration() / 1000.0)
        if not self._seeking:
            self.seek_slider.setValue(pos_ms)
        self.time_lbl.setText(f"{_fmt_mmss(sec)} / {_fmt_mmss(total_sec)}")

        # Highlight nearest event within 3 seconds during playback
        if self._events and self._player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            best_idx = min(
                range(len(self._events)),
                key=lambda i: abs(self._events[i].timestamp_seconds - sec),
            )
            if (
                abs(self._events[best_idx].timestamp_seconds - sec) <= 3.0
                and self.events_list.currentRow() != best_idx
            ):
                self.events_list.blockSignals(True)
                self.events_list.setCurrentRow(best_idx)
                self.events_list.blockSignals(False)

    def _on_duration_changed(self, dur_ms: int) -> None:
        if dur_ms > 0:
            self._duration_sec = dur_ms / 1000.0
            self.seek_slider.setRange(0, dur_ms)

    def _sync_play_button(self) -> None:
        playing = self._player.playbackState() == QMediaPlayer.PlaybackState.PlayingState
        self.play_btn.setText("  Pause" if playing else "  Play")
        self.play_btn.setIcon(make_icon("pause" if playing else "play", "#FFFFFF", 13))


def _fmt_mmss(seconds: float) -> str:
    total = max(0, int(round(seconds)))
    m, s = divmod(total, 60)
    return f"{m:02d}:{s:02d}"
