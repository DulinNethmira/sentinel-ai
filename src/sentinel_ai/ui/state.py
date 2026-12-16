"""Centralized Qt application controller connecting UI views to services and SQLite."""

from __future__ import annotations

import logging
import re
import secrets
import shutil
import threading
import time
from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from PySide6.QtCore import QObject, QThreadPool, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer

from sentinel_ai.analysis import AnalysisRunOutput, PostMatchAnalysisService
from sentinel_ai.capture import (
    CaptureCapabilities,
    CaptureValidationResult,
    LoopbackDeviceInfo,
    detect_capture_capabilities,
    enumerate_audio_inputs,
    enumerate_desktop_loopback_devices,
    enumerate_displays,
    enumerate_window_sources,
    validate_capture_configuration,
)
from sentinel_ai.coaching import (
    CoachingEngine,
    CoachingFindingCard,
    CompetitiveContextEngine,
    CompetitiveContextPackage,
    MatchEvaluationSummary,
)
from sentinel_ai.config import (
    AppPaths,
    AppSettings,
    CredentialBackendError,
    CredentialManager,
    SettingsStore,
)
from sentinel_ai.gemini import GeminiClientAdapter
from sentinel_ai.knowledge import (
    get_agent,
    get_map,
    get_mistake_entry,
)
from sentinel_ai.performance import PerformanceMonitor, PerformanceSnapshot
from sentinel_ai.persistence import (
    AgentRole,
    AnalysisRepository,
    AudioRepository,
    CaptureSource,
    CoachingAudioAsset,
    CoachingQAEntry,
    CoachingWorkspaceRepository,
    CompetitiveProfileRepository,
    CompetitiveRankTier,
    DatabaseManager,
    DataProvenance,
    KnowledgeEntry,
    KnowledgeRepository,
    MatchAnalysisReport,
    MistakeCategory,
    PlayerCompetitiveProfile,
    PlayerProfile,
    PlayerSkillSnapshot,
    ProfileRepository,
    RankHistoryEntry,
    RecordingRepository,
    RecordingSession,
    RiotMatchRepository,
    RiotRegionCode,
    RiotSyncLogEntry,
    SkillScores,
    TrainingPlanItem,
    new_id,
)
from sentinel_ai.profile import (
    CareerQueueFilter,
    CareerStatisticsSummary,
    CareerStatsCalculator,
    DevelopmentReport,
    MatchComparisonSummary,
    ProfileUpdater,
)
from sentinel_ai.recording import (
    ActiveCaptureInfo,
    CorruptedMediaError,
    LocalRecorder,
    VideoMetadata,
    probe_available_encoders,
    probe_video_metadata,
    recover_partial_mp4,
    resolve_ffmpeg_executable,
    resolve_ffprobe_executable,
)
from sentinel_ai.riot import (
    BackendBrokerRiotProvider,
    RiotDataProvider,
    RiotProviderError,
    RiotSyncService,
    SyncSummary,
)
from sentinel_ai.ui.workers import FunctionWorker
from sentinel_ai.voice import (
    GeminiTtsService,
    MicrophoneRecorder,
    VoiceCoachConversationService,
    VoiceConversationTurn,
    VoiceInputError,
    check_coaching_scope,
    format_finding_speech,
    format_match_summary_speech,
)

logger = logging.getLogger("sentinel_ai.ui.state")


@dataclass(frozen=True, slots=True)
class MapPerformanceRow:
    """Aggregated match statistics for a single VALORANT map."""

    map_name: str
    matches: int
    wins: int
    losses: int
    avg_score: float


@dataclass(frozen=True, slots=True)
class AgentPerformanceRow:
    """Aggregated match statistics for a single VALORANT agent."""

    agent_name: str
    agent_role: str
    matches: int
    wins: int
    losses: int
    avg_score: float


@dataclass(frozen=True, slots=True)
class ProfileAggregates:
    """Strictly evidence-backed player performance aggregates (no fabricated values)."""

    total_matches: int
    average_coaching_score: float | None
    average_skill_scores: SkillScores | None
    map_performance: list[MapPerformanceRow]
    agent_performance: list[AgentPerformanceRow]
    strengths: list[tuple[str, float]]
    weakest_dimensions: list[tuple[str, float]]
    total_tokens_used: int


@dataclass(frozen=True, slots=True)
class StorageStats:
    """Disk usage summary across local SENTINEL AI storage directories."""

    recordings_bytes: int
    recordings_count: int
    cache_bytes: int
    database_bytes: int


class AppController(QObject):
    """Coordinates desktop UI state, workers, persistence, recording, and playback."""

    data_changed = Signal()
    settings_changed = Signal(object)
    credentials_changed = Signal(bool)
    recording_state_changed = Signal(bool, str)
    recording_tick = Signal(int)
    navigation_requested = Signal(str, str)
    toast_requested = Signal(str, str, str)
    loading_changed = Signal(bool, str)
    analysis_progress = Signal(bool, int, str)
    analysis_completed = Signal(str)
    audio_state_changed = Signal()
    mic_state_changed = Signal(bool, str)
    voice_synthesis_changed = Signal(bool, str)
    performance_snapshot_updated = Signal(object)

    def __init__(
        self,
        *,
        paths: AppPaths,
        settings_store: SettingsStore,
        credentials: CredentialManager,
        database: DatabaseManager,
        analysis_service: PostMatchAnalysisService | None = None,
        riot_provider: RiotDataProvider | None = None,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self.paths = paths
        self.settings_store = settings_store
        self.credentials = credentials
        self.database = database

        self.recordings_repo = RecordingRepository(database)
        self.analyses_repo = AnalysisRepository(database)
        self.audio_repo = AudioRepository(database)
        self.profile_repo = ProfileRepository(database)
        self.workspace_repo = CoachingWorkspaceRepository(database)
        self.knowledge_repo = KnowledgeRepository(database)
        self.comp_repo = CompetitiveProfileRepository(database)
        self.riot_match_repo = RiotMatchRepository(database)

        self.coaching_engine = CoachingEngine()
        self.profile_updater = ProfileUpdater(
            self.profile_repo, self.analyses_repo, self.workspace_repo
        )
        self.career_stats_calc = CareerStatsCalculator()
        self.context_engine = CompetitiveContextEngine(
            comp_repo=self.comp_repo,
            riot_match_repo=self.riot_match_repo,
            profile_repo=self.profile_repo,
            analysis_repo=self.analyses_repo,
            workspace_repo=self.workspace_repo,
        )
        self._riot_provider_override = riot_provider
        self._pending_oauth_state: str | None = None

        self.tts_service = GeminiTtsService(
            audio_dir=paths.audio_dir,
            audio_repo=self.audio_repo,
        )
        self.voice_conversation = VoiceCoachConversationService(tts_service=self.tts_service)
        self.mic_recorder = MicrophoneRecorder()
        self._voice_cancel_event: threading.Event | None = None
        self._is_synthesizing_voice = False
        self._active_mic_report_id: str | None = None

        self.analysis_service = analysis_service or PostMatchAnalysisService(
            paths=paths,
            recordings_repo=self.recordings_repo,
            analyses_repo=self.analyses_repo,
            profile_repo=self.profile_repo,
            context_engine=self.context_engine,
        )

        self._settings: AppSettings = settings_store.load()
        self._recorder = LocalRecorder()
        self._thread_pool = QThreadPool.globalInstance()
        self._active_workers: set[FunctionWorker] = set()
        self._analysis_cancel_event: threading.Event | None = None
        self._is_analyzing = False
        self._analyzing_recording_ids: set[str] = set()

        self._recording_elapsed_sec = 0
        self._recording_timer = QTimer(self)
        self._recording_timer.setInterval(1000)
        self._recording_timer.timeout.connect(self._on_recording_timer_tick)

        self.performance_monitor = PerformanceMonitor()
        self._latest_performance: PerformanceSnapshot | None = None
        self._last_perf_warning_mono = 0.0
        self._perf_timer = QTimer(self)
        self._perf_timer.setInterval(2500)
        self._perf_timer.timeout.connect(self.sample_performance_now)

        self._audio_output = QAudioOutput(self)
        self._media_player = QMediaPlayer(self)
        self._media_player.setAudioOutput(self._audio_output)
        self._current_audio_asset: CoachingAudioAsset | None = None
        self._apply_audio_settings(self._settings)

        self._media_player.positionChanged.connect(lambda _: self.audio_state_changed.emit())
        self._media_player.durationChanged.connect(lambda _: self.audio_state_changed.emit())
        self._media_player.playbackStateChanged.connect(lambda _: self.audio_state_changed.emit())
        self._media_player.errorOccurred.connect(self._on_media_error)

        self.recover_interrupted_sessions()

    # ------------------------------------------------------------------
    # Settings & credentials
    # ------------------------------------------------------------------
    def get_settings(self) -> AppSettings:
        return self._settings

    def save_settings(self, updated: AppSettings) -> AppSettings:
        self.settings_store.save(updated)
        self._settings = updated
        self._apply_audio_settings(updated)
        self.settings_changed.emit(updated)
        return updated

    def reset_settings_to_defaults(self) -> AppSettings:
        defaults = AppSettings()
        return self.save_settings(defaults)

    def _apply_audio_settings(self, settings: AppSettings) -> None:
        self._audio_output.setVolume(max(0.0, min(1.0, settings.audio_volume / 100.0)))
        self._media_player.setPlaybackRate(settings.speaking_speed)

    def has_api_key(self) -> bool:
        try:
            return self.credentials.has_gemini_api_key()
        except CredentialBackendError:
            return False

    def get_masked_api_key_hint(self) -> str:
        try:
            key = self.credentials.get_gemini_api_key()
        except CredentialBackendError:
            return "Credential backend unavailable"
        if not key:
            return "Not configured"
        if len(key) <= 8:
            return "Configured (••••)"
        return f"Configured ({key[:4]}••••{key[-4:]})"

    def save_api_key(self, raw_key: str) -> None:
        self.credentials.set_gemini_api_key(raw_key)
        self.credentials_changed.emit(True)
        self.toast_requested.emit(
            "success",
            "API Key Saved",
            "Gemini API key stored securely in Windows Credential Manager.",
        )

    def clear_api_key(self) -> bool:
        removed = self.credentials.delete_gemini_api_key()
        self.credentials_changed.emit(False)
        if removed:
            self.toast_requested.emit(
                "info",
                "API Key Removed",
                "Gemini API key removed from Windows Credential Manager.",
            )
        return removed

    def verify_api_key_async(self) -> None:
        try:
            key = self.credentials.get_gemini_api_key()
        except CredentialBackendError as exc:
            self.toast_requested.emit("error", "Credential Store Error", str(exc))
            return
        if not key:
            self.toast_requested.emit(
                "warning",
                "No API Key Configured",
                "Enter and save a Gemini API key before testing connectivity.",
            )
            return

        self.loading_changed.emit(True, "Verifying Gemini API credentials...")

        def _check() -> list[str]:
            adapter = GeminiClientAdapter(key)
            return adapter.verify_connectivity()

        def _on_ok(models: object) -> None:
            self.loading_changed.emit(False, "")
            count = len(models) if isinstance(models, list) else 0
            self.toast_requested.emit(
                "success",
                "Gemini Connection Verified",
                f"Credentials accepted by Google Gemini API ({count} accessible models checked).",
            )

        def _on_err(msg: str) -> None:
            self.loading_changed.emit(False, "")
            self.toast_requested.emit("error", "Gemini Verification Failed", msg)

        self._run_worker(_check, _on_ok, _on_err)

    # ------------------------------------------------------------------
    # Paths & system diagnostics
    # ------------------------------------------------------------------
    def get_recordings_dir(self) -> Path:
        override = (self._settings.recordings_dir_override or "").strip()
        if override:
            target = Path(override)
            target.mkdir(parents=True, exist_ok=True)
            return target
        self.paths.recordings_dir.mkdir(parents=True, exist_ok=True)
        return self.paths.recordings_dir

    def get_ffmpeg_executable(self) -> str | None:
        return resolve_ffmpeg_executable(self._settings.ffmpeg_path)

    def list_displays(self) -> list[CaptureSource]:
        return enumerate_displays()

    def list_capture_sources(self, *, include_windows: bool = True) -> list[CaptureSource]:
        sources = enumerate_displays()
        if include_windows:
            sources.extend(enumerate_window_sources(limit=20))
        return sources

    def list_audio_inputs(self) -> list[str]:
        return enumerate_audio_inputs()

    def list_desktop_audio_devices(self) -> list[LoopbackDeviceInfo]:
        return enumerate_desktop_loopback_devices()

    def list_available_encoders(self) -> list[str]:
        return probe_available_encoders(self.get_ffmpeg_executable())

    def get_capture_capabilities(self, source: CaptureSource) -> CaptureCapabilities:
        return detect_capture_capabilities(source, self.get_ffmpeg_executable())

    def validate_capture(self, source: CaptureSource) -> CaptureValidationResult:
        s = self._settings
        return validate_capture_configuration(
            source=source,
            resolution=s.recording_resolution,
            fps=s.capture_fps,
            backend_pref=s.capture_backend,
            encoder_pref=s.preferred_encoder,
            ffmpeg_path=self.get_ffmpeg_executable(),
        )

    def recover_interrupted_sessions(self) -> int:
        """Inspect and recover/fail any orphaned 'recording' sessions left by prior crashes."""
        recovered_count = 0
        ffmpeg_bin = self.get_ffmpeg_executable()
        ffprobe_bin = resolve_ffprobe_executable(ffmpeg_bin)
        for rec in self.recordings_repo.list_all(limit=100):
            if rec.status != "recording":
                continue
            final_path = Path(rec.file_path)
            part_path = final_path.with_name(f".{final_path.stem}.part.mp4")
            audio_part = final_path.with_name(f".{final_path.stem}.loopback.wav")
            meta: VideoMetadata | None = None

            if part_path.is_file() and part_path.stat().st_size > 0:
                try:
                    meta = recover_partial_mp4(
                        part_path,
                        final_path,
                        audio_path=audio_part if audio_part.is_file() else None,
                        ffmpeg_path=ffmpeg_bin,
                    )
                except Exception as exc:
                    logger.warning("Failed to salvage partial recording %s: %s", rec.id, exc)
            elif final_path.is_file() and final_path.stat().st_size > 0:
                try:
                    meta = probe_video_metadata(final_path, ffprobe_path=ffprobe_bin)
                except CorruptedMediaError:
                    meta = None

            now = datetime.now(UTC)
            if meta is not None:
                self.recordings_repo.update_metadata(
                    rec.id,
                    duration_seconds=meta.duration_seconds,
                    width=meta.width or rec.width,
                    height=meta.height or rec.height,
                    fps=meta.fps or rec.fps,
                    file_size_bytes=meta.file_size_bytes,
                    status="recorded",
                    ended_at=now,
                    notes="Recovered from interrupted recording session.",
                )
                recovered_count += 1
            else:
                self.recordings_repo.update_metadata(
                    rec.id,
                    duration_seconds=rec.duration_seconds,
                    width=rec.width,
                    height=rec.height,
                    fps=rec.fps,
                    file_size_bytes=0,
                    status="failed",
                    ended_at=now,
                    notes="Interrupted recording file was missing or unreadable.",
                )
        return recovered_count

    # ------------------------------------------------------------------
    # Recording lifecycle (strictly no gameplay analysis during capture)
    # ------------------------------------------------------------------
    @property
    def is_recording(self) -> bool:
        return self._recorder.is_recording

    @property
    def active_capture_info(self) -> ActiveCaptureInfo | None:
        return self._recorder.active_info

    @property
    def recording_elapsed_seconds(self) -> int:
        return self._recording_elapsed_sec

    def start_recording_async(
        self,
        *,
        source: CaptureSource,
        title: str = "",
    ) -> None:
        if self.is_recording:
            self.toast_requested.emit(
                "warning",
                "Recording Already Active",
                "Stop the current recording before starting a new session.",
            )
            return

        ffmpeg_bin = self.get_ffmpeg_executable()
        if not ffmpeg_bin:
            self.toast_requested.emit(
                "error",
                "FFmpeg Not Found",
                "Install FFmpeg or set its executable path in AI Settings before recording.",
            )
            return

        settings = self._settings
        session_id = new_id()
        stamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
        clean_title = (
            title.strip() or f"VALORANT Capture {datetime.now().strftime('%b %d · %H:%M')}"
        )
        safe_slug = re.sub(r"[^A-Za-z0-9_-]+", "_", clean_title).strip("_")[:48] or "match"
        output_path = self.get_recordings_dir() / f"{stamp}_{safe_slug}.mp4"

        self.loading_changed.emit(True, "Initializing local display capture...")
        self.recording_state_changed.emit(False, "Preparing capture pipeline...")

        def _start() -> ActiveCaptureInfo:
            return self._recorder.start(
                session_id=session_id,
                title=clean_title,
                output_path=output_path,
                source=source,
                fps=settings.capture_fps,
                resolution=settings.recording_resolution,
                quality_preset=settings.quality_preset,
                preferred_encoder=settings.preferred_encoder,
                capture_backend=settings.capture_backend,
                bitrate_kbps=settings.video_bitrate_kbps,
                capture_desktop_audio=settings.capture_audio,
                desktop_audio_device=settings.desktop_audio_device,
                capture_microphone=settings.capture_microphone,
                audio_input_device=settings.audio_input_device,
                ffmpeg_path=ffmpeg_bin,
            )

        def _on_ok(result: object) -> None:
            self.loading_changed.emit(False, "")
            assert isinstance(result, ActiveCaptureInfo)
            self._recording_elapsed_sec = 0
            self.performance_monitor.reset_session()
            self._recording_timer.start()
            self._perf_timer.start()
            self.recordings_repo.create(
                RecordingSession(
                    id=result.session_id,
                    title=result.title,
                    file_path=str(result.output_path),
                    source_name=result.source.name,
                    quality_preset=settings.quality_preset,
                    width=result.target_width,
                    height=result.target_height,
                    fps=result.fps,
                    status="recording",
                    started_at=result.started_at,
                )
            )
            audio_tag = "Desktop Audio" if result.desktop_audio_active else "Video Only"
            self.recording_state_changed.emit(
                True,
                f"Recording ({result.capture_backend} · {result.encoder} · {audio_tag})",
            )
            self.recording_tick.emit(0)
            self.data_changed.emit()
            self.toast_requested.emit(
                "info",
                "Recording Started",
                f"Capturing {result.source.name} at {result.target_width}×{result.target_height} "
                f"@ {result.fps} FPS ({result.encoder}). Analysis disabled until capture stops.",
            )
            if result.audio_warning:
                self.toast_requested.emit(
                    "warning",
                    "Desktop Audio Fallback",
                    f"{result.audio_warning} Recording continues with video.",
                )

        def _on_err(msg: str) -> None:
            self.loading_changed.emit(False, "")
            self.recording_state_changed.emit(False, "Capture failed")
            self.toast_requested.emit("error", "Recording Failed to Start", msg)

        self._run_worker(_start, _on_ok, _on_err)

    def stop_recording_async(self) -> None:
        if not self.is_recording:
            return

        self._recording_timer.stop()
        self._perf_timer.stop()
        self.loading_changed.emit(True, "Finalizing MP4 recording...")
        self.recording_state_changed.emit(False, "Finalizing recording...")

        def _stop() -> tuple[ActiveCaptureInfo, VideoMetadata]:
            return self._recorder.stop()

        def _on_ok(result: object) -> None:
            self.loading_changed.emit(False, "")
            info, meta = result  # type: ignore[misc]
            self.recordings_repo.update_metadata(
                info.session_id,
                duration_seconds=meta.duration_seconds,
                width=meta.width or info.target_width,
                height=meta.height or info.target_height,
                fps=meta.fps or info.fps,
                file_size_bytes=meta.file_size_bytes,
                status="recorded",
                ended_at=datetime.now(UTC),
            )
            self._recording_elapsed_sec = 0
            self.recording_state_changed.emit(False, "Saved locally")
            self.data_changed.emit()
            self.toast_requested.emit(
                "success",
                "Recording Saved",
                f"Saved {info.output_path.name} ({self.format_duration(meta.duration_seconds)}).",
            )
            comp = self.comp_repo.get_or_create()
            if self._settings.sync_riot_after_recording and comp.connection_state == "connected":
                self.sync_riot_account_async()

        def _on_err(msg: str) -> None:
            self.loading_changed.emit(False, "")
            self.recording_state_changed.emit(False, "Error finalizing")
            self.toast_requested.emit("error", "Stop Recording Error", msg)

        self._run_worker(_stop, _on_ok, _on_err)

    def _on_recording_timer_tick(self) -> None:
        if self._recorder.has_crashed_unexpectedly():
            self._recording_timer.stop()
            self._handle_recorder_crash_async()
            return
        if not self.is_recording:
            self._recording_timer.stop()
            return
        self._recording_elapsed_sec += 1
        self.recording_tick.emit(self._recording_elapsed_sec)

    def _handle_recorder_crash_async(self) -> None:
        self.loading_changed.emit(True, "FFmpeg exited unexpectedly — attempting recovery...")
        self.recording_state_changed.emit(False, "Recovering interrupted recording...")

        def _recover() -> tuple[ActiveCaptureInfo, VideoMetadata | None, str]:
            return self._recorder.recover_after_crash()

        def _on_ok(res: object) -> None:
            self.loading_changed.emit(False, "")
            info, meta, stderr_tail = res  # type: ignore[misc]
            now = datetime.now(UTC)
            self._recording_elapsed_sec = 0
            if meta is not None:
                self.recordings_repo.update_metadata(
                    info.session_id,
                    duration_seconds=meta.duration_seconds,
                    width=meta.width or info.target_width,
                    height=meta.height or info.target_height,
                    fps=meta.fps or info.fps,
                    file_size_bytes=meta.file_size_bytes,
                    status="recorded",
                    ended_at=now,
                    notes="Recovered partial recording after unexpected FFmpeg interruption.",
                )
                self.recording_state_changed.emit(False, "Recovered partial recording")
                self.data_changed.emit()
                self.toast_requested.emit(
                    "warning",
                    "Recording Interrupted — Partial File Recovered",
                    f"FFmpeg stopped unexpectedly, but {info.output_path.name} was salvaged "
                    f"({self.format_duration(meta.duration_seconds)}).",
                )
            else:
                self.recordings_repo.update_metadata(
                    info.session_id,
                    duration_seconds=0.0,
                    width=info.target_width,
                    height=info.target_height,
                    fps=info.fps,
                    file_size_bytes=0,
                    status="failed",
                    ended_at=now,
                    notes=f"FFmpeg terminated unexpectedly: {stderr_tail or 'unknown error'}",
                )
                self.recording_state_changed.emit(False, "Capture interrupted")
                self.data_changed.emit()
                self.toast_requested.emit(
                    "error",
                    "Recording Interrupted",
                    f"FFmpeg exited unexpectedly and no playable video could be recovered. "
                    f"{stderr_tail}",
                )

        def _on_err(msg: str) -> None:
            self.loading_changed.emit(False, "")
            self.recording_state_changed.emit(False, "Capture error")
            self.toast_requested.emit("error", "Recovery Failed", msg)

        self._run_worker(_recover, _on_ok, _on_err)

    # ------------------------------------------------------------------
    # Recordings & Match Analysis
    # ------------------------------------------------------------------
    def import_recording_async(self, source_path: Path, *, copy_to_library: bool = True) -> None:
        if not source_path.is_file():
            self.toast_requested.emit(
                "error",
                "Import Failed",
                f"Selected file does not exist: {source_path}",
            )
            return

        self.loading_changed.emit(True, f"Importing {source_path.name}...")
        dest_dir = self.get_recordings_dir()
        ffprobe_bin = resolve_ffprobe_executable(self.get_ffmpeg_executable())

        def _import() -> RecordingSession:
            target_path = source_path
            copied = False
            if copy_to_library:
                dest_dir.mkdir(parents=True, exist_ok=True)
                candidate = dest_dir / source_path.name
                if candidate.resolve() != source_path.resolve():
                    if candidate.exists():
                        stem = source_path.stem
                        suffix = source_path.suffix
                        candidate = dest_dir / f"{stem}_{datetime.now().strftime('%H%M%S')}{suffix}"
                    shutil.copy2(source_path, candidate)
                    target_path = candidate
                    copied = True

            try:
                meta = probe_video_metadata(target_path, ffprobe_path=ffprobe_bin)
            except Exception:
                if copied and target_path.is_file():
                    target_path.unlink(missing_ok=True)
                raise

            title = source_path.stem.replace("_", " ").replace("-", " ").strip() or "Imported Match"
            session = RecordingSession(
                title=title[:180],
                file_path=str(target_path),
                source_name="Imported Video File",
                quality_preset=self._settings.quality_preset,
                duration_seconds=meta.duration_seconds,
                width=meta.width,
                height=meta.height,
                fps=meta.fps,
                file_size_bytes=meta.file_size_bytes,
                status="recorded",
            )
            return self.recordings_repo.create(session)

        def _on_ok(session: object) -> None:
            self.loading_changed.emit(False, "")
            assert isinstance(session, RecordingSession)
            self.data_changed.emit()
            self.toast_requested.emit(
                "success",
                "Recording Imported",
                f"Added '{session.title}' ({session.width}x{session.height} @ {session.fps} FPS).",
            )
            self.navigation_requested.emit("match_analysis", session.id)

        def _on_err(msg: str) -> None:
            self.loading_changed.emit(False, "")
            self.toast_requested.emit("error", "Import Failed", msg)

        self._run_worker(_import, _on_ok, _on_err)

    def delete_recording(self, recording_id: str, *, delete_file: bool = False) -> bool:
        rec = self.recordings_repo.get(recording_id)
        if rec is None:
            return False
        if self.is_recording and self._recorder.active_info:
            if self._recorder.active_info.session_id == recording_id:
                self.toast_requested.emit(
                    "warning",
                    "Cannot Delete Active Recording",
                    "Stop the active recording before deleting it.",
                )
                return False

        deleted = self.recordings_repo.delete(recording_id)
        if deleted and delete_file:
            path = Path(rec.file_path)
            if path.is_file():
                try:
                    path.unlink()
                except OSError as exc:
                    logger.warning("Could not delete video file %s: %s", path, exc)

        if deleted:
            self.data_changed.emit()
            self.toast_requested.emit("info", "Recording Deleted", f"Removed '{rec.title}'.")
        return deleted

    def list_recordings(self) -> list[RecordingSession]:
        return self.recordings_repo.list_all(limit=250)

    def list_reports(self) -> list[MatchAnalysisReport]:
        return self.analyses_repo.list_reports(limit=250)

    def get_report_for_recording(self, recording_id: str) -> MatchAnalysisReport | None:
        return self.analyses_repo.get_latest_for_recording(recording_id)

    @property
    def is_analyzing(self) -> bool:
        return self._is_analyzing

    def cancel_post_match_analysis(self) -> None:
        if self._analysis_cancel_event is not None and self._is_analyzing:
            self._analysis_cancel_event.set()
            self.analysis_progress.emit(True, 0, "Cancelling analysis...")
            self.loading_changed.emit(True, "Cancelling analysis...")

    def request_post_match_analysis_async(
        self,
        recording_id: str,
        *,
        client_override: Any | None = None,
        force_reanalyze: bool = True,
    ) -> None:
        """Run the full post-match preprocessing, Gemini upload, and analysis pipeline."""
        if self.is_recording:
            self.toast_requested.emit(
                "warning",
                "Live Capture Active",
                "Post-match analysis and tactical advice are disabled while recording a match.",
            )
            return

        if self._is_analyzing or recording_id in self._analyzing_recording_ids:
            self.toast_requested.emit(
                "warning",
                "Analysis Already Running",
                "Wait for the current match review to complete or cancel it first.",
            )
            return

        if not force_reanalyze and self.get_report_for_recording(recording_id) is not None:
            self.toast_requested.emit(
                "info",
                "Already Analyzed",
                "A saved match report already exists for this recording. Open Match Analysis "
                "or confirm Re-Analyze to upload again.",
            )
            return

        rec = self.recordings_repo.get(recording_id)
        if rec is None:
            self.toast_requested.emit("error", "Recording Missing", "Recording was not found.")
            return

        if self._settings.local_only_mode:
            self.toast_requested.emit(
                "warning",
                "Local-Only Mode Enabled",
                "Cloud analysis is paused in AI Settings. Disable Local-Only Mode to submit VODs.",
            )
            return

        api_key = ""
        if client_override is None:
            try:
                api_key = self.credentials.get_gemini_api_key() or ""
            except CredentialBackendError as exc:
                self.toast_requested.emit("error", "Credential Store Error", str(exc))
                return
            if not api_key:
                self.toast_requested.emit(
                    "warning",
                    "Gemini API Key Required",
                    "Add your Gemini API key in AI Settings to run post-match video analysis.",
                )
                self.navigation_requested.emit("ai_settings", "")
                return

        video_path = Path(rec.file_path)
        if not video_path.is_file():
            self.toast_requested.emit(
                "error",
                "Video File Missing",
                f"Cannot locate recording file on disk:\n{video_path}",
            )
            return

        cancel_event = threading.Event()
        self._analysis_cancel_event = cancel_event
        self._is_analyzing = True
        self._analyzing_recording_ids.add(recording_id)
        settings_snapshot = self._settings

        self.loading_changed.emit(True, f"Analyzing '{rec.title}'...")
        self.analysis_progress.emit(True, 2, f"Starting review for '{rec.title}'...")

        worker = FunctionWorker(
            lambda: self.analysis_service.analyze_recording(
                recording_id=recording_id,
                api_key=api_key,
                settings=settings_snapshot,
                cancel_event=cancel_event,
                progress_cb=lambda pct, msg: worker.signals.progress.emit(f"{pct}|{msg}"),
                client_override=client_override,
            )
        )
        self._active_workers.add(worker)

        def _on_progress(encoded: str) -> None:
            pct_str, _, msg = encoded.partition("|")
            pct = int(pct_str) if pct_str.isdigit() else 0
            self.analysis_progress.emit(True, pct, msg)
            self.loading_changed.emit(True, msg)

        def _on_ok(result: object) -> None:
            self._active_workers.discard(worker)
            self._analyzing_recording_ids.discard(recording_id)
            self._is_analyzing = False
            self._analysis_cancel_event = None
            self.loading_changed.emit(False, "")
            self.analysis_progress.emit(False, 100, "")
            assert isinstance(result, AnalysisRunOutput)
            self.data_changed.emit()
            self.analysis_completed.emit(recording_id)
            self.toast_requested.emit(
                "success",
                "Match Analysis Complete",
                f"{result.report.map_name} · {result.report.agent_name} — "
                f"App Coaching Score {result.report.overall_rating:.1f}/100 "
                f"({len(result.report.mistakes)} mistake(s), "
                f"{result.report.token_usage.total_tokens:,} tokens).",
            )
            if (
                self._settings.auto_generate_voice
                and self.has_api_key()
                and not self._settings.local_only_mode
            ):
                self.request_voice_generation(
                    result.report.id,
                    autoplay_override=self._settings.auto_play_voice,
                )

        def _on_err(msg: str) -> None:
            self._active_workers.discard(worker)
            self._analyzing_recording_ids.discard(recording_id)
            self._is_analyzing = False
            self._analysis_cancel_event = None
            self.loading_changed.emit(False, "")
            self.analysis_progress.emit(False, 0, "")
            self.data_changed.emit()
            if "cancel" in msg.lower():
                self.toast_requested.emit(
                    "info", "Analysis Cancelled", "Post-match analysis was cancelled."
                )
            else:
                self.toast_requested.emit("error", "Analysis Failed", msg)

        worker.signals.progress.connect(_on_progress)
        worker.signals.finished.connect(_on_ok)
        worker.signals.error.connect(_on_err)
        self._thread_pool.start(worker)

    # ------------------------------------------------------------------
    # Player Profile & Honest Aggregations
    # ------------------------------------------------------------------
    def get_profile(self) -> PlayerProfile:
        return self.profile_repo.get_or_create_profile()

    def save_profile_identity(
        self,
        *,
        player_tag: str,
        primary_roles: list[AgentRole],
        favorite_agents: list[str],
    ) -> PlayerProfile:
        cleaned_tag = player_tag.strip() or "Player"
        current = self.get_profile()
        updated = current.model_copy(
            update={
                "player_tag": cleaned_tag[:64],
                "primary_roles": primary_roles,
                "favorite_agents": favorite_agents,
            }
        )
        saved = self.profile_repo.save_profile(updated)
        self.data_changed.emit()
        self.toast_requested.emit(
            "success", "Profile Updated", f"Saved profile for {saved.player_tag}."
        )
        return saved

    def list_skill_snapshots(self) -> list[PlayerSkillSnapshot]:
        return self.profile_repo.list_skill_snapshots(limit=100)

    def compute_profile_aggregates(self) -> ProfileAggregates:
        """Compute strictly data-backed aggregates from saved MatchAnalysisReport rows."""
        reports = self.analyses_repo.list_reports(limit=500)
        count = len(reports)
        if count == 0:
            return ProfileAggregates(
                total_matches=0,
                average_coaching_score=None,
                average_skill_scores=None,
                map_performance=[],
                agent_performance=[],
                strengths=[],
                weakest_dimensions=[],
                total_tokens_used=0,
            )

        avg_score = sum(r.overall_rating for r in reports) / count
        avg_skills = SkillScores(
            crosshair_placement=sum(r.skill_scores.crosshair_placement for r in reports) / count,
            duel_mechanics=sum(r.skill_scores.duel_mechanics for r in reports) / count,
            positioning=sum(r.skill_scores.positioning for r in reports) / count,
            utility_usage=sum(r.skill_scores.utility_usage for r in reports) / count,
            economy_management=sum(r.skill_scores.economy_management for r in reports) / count,
            map_awareness=sum(r.skill_scores.map_awareness for r in reports) / count,
        )

        map_buckets: dict[str, list[MatchAnalysisReport]] = defaultdict(list)
        agent_buckets: dict[str, list[MatchAnalysisReport]] = defaultdict(list)
        total_tokens = 0

        for report in reports:
            map_buckets[report.map_name].append(report)
            agent_buckets[report.agent_name].append(report)
            total_tokens += report.token_usage.total_tokens

        map_rows = [
            MapPerformanceRow(
                map_name=name,
                matches=len(items),
                wins=sum(1 for i in items if i.match_outcome == "win"),
                losses=sum(1 for i in items if i.match_outcome == "loss"),
                avg_score=sum(i.overall_rating for i in items) / len(items),
            )
            for name, items in sorted(
                map_buckets.items(), key=lambda kv: len(kv[1]), reverse=True
            )
        ]

        agent_rows = [
            AgentPerformanceRow(
                agent_name=name,
                agent_role=items[0].agent_role,
                matches=len(items),
                wins=sum(1 for i in items if i.match_outcome == "win"),
                losses=sum(1 for i in items if i.match_outcome == "loss"),
                avg_score=sum(i.overall_rating for i in items) / len(items),
            )
            for name, items in sorted(
                agent_buckets.items(), key=lambda kv: len(kv[1]), reverse=True
            )
        ]

        labeled_dims = [
            ("Crosshair Placement", avg_skills.crosshair_placement),
            ("Mechanical Duels", avg_skills.duel_mechanics),
            ("Positioning", avg_skills.positioning),
            ("Utility Usage", avg_skills.utility_usage),
            ("Economy Decisions", avg_skills.economy_management),
            ("Map Awareness", avg_skills.map_awareness),
        ]
        sorted_desc = sorted(labeled_dims, key=lambda pair: pair[1], reverse=True)
        sorted_asc = sorted(labeled_dims, key=lambda pair: pair[1])

        return ProfileAggregates(
            total_matches=count,
            average_coaching_score=avg_score,
            average_skill_scores=avg_skills,
            map_performance=map_rows,
            agent_performance=agent_rows,
            strengths=sorted_desc[:3],
            weakest_dimensions=sorted_asc[:3],
            total_tokens_used=total_tokens,
        )

    # ------------------------------------------------------------------
    # Coaching Centre (Audio Playback, Training Plan, Match Q&A)
    # ------------------------------------------------------------------
    def list_audio_for_report(self, report_id: str) -> list[CoachingAudioAsset]:
        return self.audio_repo.list_for_report(report_id)

    @property
    def current_audio_asset(self) -> CoachingAudioAsset | None:
        return self._current_audio_asset

    @property
    def media_player(self) -> QMediaPlayer:
        return self._media_player

    def load_audio_asset(self, asset: CoachingAudioAsset, *, autoplay: bool = False) -> None:
        file_path = Path(asset.file_path)
        if not file_path.is_file():
            self.toast_requested.emit(
                "error",
                "Audio File Missing",
                f"Synthesized coaching audio file was not found:\n{file_path}",
            )
            return
        self._current_audio_asset = asset
        self._apply_audio_settings(self._settings)
        self._media_player.setSource(QUrl.fromLocalFile(str(file_path)))
        if autoplay:
            self._media_player.play()
        self.audio_state_changed.emit()

    def toggle_audio_playback(self) -> None:
        if self._current_audio_asset is None:
            self.toast_requested.emit(
                "info",
                "No Voice Asset Selected",
                "Select a match report with generated coaching audio first.",
            )
            return
        if self._media_player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self._media_player.pause()
        else:
            self._media_player.play()

    def stop_audio_playback(self) -> None:
        if self._voice_cancel_event is not None and self._is_synthesizing_voice:
            self._voice_cancel_event.set()
            self.voice_synthesis_changed.emit(False, "Voice request cancelled")
        self._media_player.stop()
        self.audio_state_changed.emit()

    def replay_audio_playback(self) -> None:
        if self._current_audio_asset is None:
            self.toast_requested.emit(
                "info",
                "No Voice Asset Selected",
                "Generate or select a coaching voice clip first.",
            )
            return
        self._apply_audio_settings(self._settings)
        self._media_player.setPosition(0)
        self._media_player.play()
        self.audio_state_changed.emit()

    def set_audio_volume_live(self, volume_pct: int) -> None:
        clamped = max(0, min(100, int(volume_pct)))
        if clamped != self._settings.audio_volume:
            self.save_settings(self._settings.model_copy(update={"audio_volume": clamped}))

    def set_speaking_speed_live(self, speed: float) -> None:
        clamped = max(0.5, min(2.0, round(float(speed), 2)))
        if clamped != self._settings.speaking_speed:
            self.save_settings(self._settings.model_copy(update={"speaking_speed": clamped}))

    def set_auto_play_voice(self, enabled: bool) -> None:
        if enabled != self._settings.auto_play_voice:
            self.save_settings(self._settings.model_copy(update={"auto_play_voice": enabled}))

    def seek_audio_ms(self, position_ms: int) -> None:
        self._media_player.setPosition(max(0, position_ms))

    def speak_finding_async(
        self,
        report_id: str,
        card: CoachingFindingCard,
        *,
        client_factory_override: Any | None = None,
    ) -> None:
        script = format_finding_speech(card)
        self.request_voice_generation(
            report_id,
            script_override=script,
            label=f"Feedback: {card.title[:36]}",
            autoplay_override=True,
            client_factory_override=client_factory_override,
        )

    def cleanup_voice_cache(self) -> int:
        active = self._current_audio_asset.file_path if self._current_audio_asset else None
        stats = self.tts_service.cleanup_cache(
            max_age_days=self._settings.voice_cache_max_age_days,
            max_total_mb=self._settings.voice_cache_max_mb,
            active_file_path=active,
        )
        self.data_changed.emit()
        self.toast_requested.emit(
            "info",
            "Voice Audio Cache Cleaned",
            f"Removed {stats.files_removed} stale clip(s) "
            f"({self.format_bytes(stats.bytes_freed)} freed).",
        )
        return stats.files_removed

    def request_voice_generation(
        self,
        report_id: str,
        *,
        script_override: str | None = None,
        label: str = "Match Summary Debrief",
        autoplay_override: bool | None = None,
        client_factory_override: Any | None = None,
    ) -> None:
        if self.is_recording:
            self.toast_requested.emit(
                "warning",
                "Live Capture Active",
                "Voice coaching generation is paused while recording a match.",
            )
            return
        if self._settings.local_only_mode:
            self.toast_requested.emit(
                "warning",
                "Local-Only Mode Enabled",
                "Disable Local-Only Mode in AI Settings to synthesize Gemini TTS audio.",
            )
            return
        api_key = ""
        if client_factory_override is None:
            if not self.has_api_key():
                self.toast_requested.emit(
                    "warning",
                    "Gemini API Key Required",
                    "Configure your Gemini API key in AI Settings to synthesize coaching voice.",
                )
                self.navigation_requested.emit("ai_settings", "")
                return
            api_key = self.credentials.get_gemini_api_key() or ""

        report = self.analyses_repo.get_report(report_id)
        if report is None:
            return

        # Support interrupting an ongoing generation/playback cleanly
        if self._voice_cancel_event is not None and self._is_synthesizing_voice:
            self._voice_cancel_event.set()
        self._media_player.stop()

        settings_snap = self._settings
        should_autoplay = (
            settings_snap.auto_play_voice if autoplay_override is None else autoplay_override
        )
        cancel_ev = threading.Event()
        self._voice_cancel_event = cancel_ev
        self._is_synthesizing_voice = True
        self.loading_changed.emit(True, f"Synthesizing coach voice ({label})...")
        self.voice_synthesis_changed.emit(True, f"Generating {label}...")

        tts = (
            GeminiTtsService(
                audio_dir=self.paths.audio_dir,
                audio_repo=self.audio_repo,
                client_factory=client_factory_override,
            )
            if client_factory_override is not None
            else self.tts_service
        )

        def _synth() -> CoachingAudioAsset:
            if script_override is not None:
                spoken_text = script_override
            else:
                ctx = self.context_engine.build_context()
                profile = self.get_profile()
                eval_summary = self.coaching_engine.evaluate_match(
                    report, profile, competitive_context=ctx
                )
                spoken_text = format_match_summary_speech(
                    report=report,
                    evaluation=eval_summary,
                    profile=profile,
                    competitive_context=ctx,
                )

            asset = tts.synthesize_speech(
                report_id=report.id,
                script_text=spoken_text,
                api_key=api_key,
                model_id=settings_snap.tts_model,
                voice_name=settings_snap.tts_voice,
                style=settings_snap.tts_style,
                speaking_speed=settings_snap.speaking_speed,
                cancel_event=cancel_ev,
            )
            tts.cleanup_cache(
                max_age_days=settings_snap.voice_cache_max_age_days,
                max_total_mb=settings_snap.voice_cache_max_mb,
                active_file_path=asset.file_path,
            )
            return asset

        def _on_ok(res: object) -> None:
            self._is_synthesizing_voice = False
            self._voice_cancel_event = None
            self.loading_changed.emit(False, "")
            self.voice_synthesis_changed.emit(False, "")
            assert isinstance(res, CoachingAudioAsset)
            self.load_audio_asset(res, autoplay=should_autoplay)
            self.data_changed.emit()
            self.toast_requested.emit(
                "success",
                "Coach Voice Ready",
                f"Prepared '{label}' ({res.voice_name}, {res.duration_seconds:.1f}s).",
            )

        def _on_err(msg: str) -> None:
            self._is_synthesizing_voice = False
            self._voice_cancel_event = None
            self.loading_changed.emit(False, "")
            self.voice_synthesis_changed.emit(False, "")
            if "cancel" in msg.lower():
                self.toast_requested.emit("info", "Voice Cancelled", "TTS generation cancelled.")
            elif "already in progress" in msg.lower():
                self.toast_requested.emit("info", "Already Generating", msg)
            else:
                self.toast_requested.emit(
                    "warning",
                    "Voice Synthesis Unavailable",
                    f"Could not generate voice audio; written coaching remains available. ({msg})",
                )

        self._run_worker(_synth, _on_ok, _on_err)

    def _on_media_error(self, _error: object, error_string: str) -> None:
        if error_string:
            self.toast_requested.emit("error", "Audio Playback Error", error_string)

    def evaluate_match_for_coaching(self, report: MatchAnalysisReport) -> MatchEvaluationSummary:
        ctx = self.context_engine.build_context()
        return self.coaching_engine.evaluate_match(
            report,
            self.get_profile(),
            competitive_context=ctx,
        )

    def get_competitive_profile(self) -> PlayerCompetitiveProfile:
        return self.comp_repo.get_or_create()

    def get_competitive_context(self) -> CompetitiveContextPackage:
        return self.context_engine.build_context()

    def get_career_statistics(
        self, queue_filter: CareerQueueFilter = "competitive"
    ) -> CareerStatisticsSummary:
        comp = self.comp_repo.get_or_create()
        riot_matches = self.riot_match_repo.list_matches(puuid=comp.puuid, limit=250)
        ai_reports = self.analyses_repo.list_reports(limit=250)
        return self.career_stats_calc.compute(
            riot_matches=riot_matches,
            ai_reports=ai_reports,
            queue_filter=queue_filter,
        )

    def list_riot_sync_logs(self) -> list[RiotSyncLogEntry]:
        return self.riot_match_repo.list_sync_logs(limit=20)

    def list_rank_history(self) -> list[RankHistoryEntry]:
        return self.comp_repo.list_rank_history(limit=30)

    def save_manual_competitive_profile(
        self,
        *,
        region: RiotRegionCode,
        current_rank: CompetitiveRankTier,
        rank_division: int | None,
        rr: int | None,
        peak_rank: CompetitiveRankTier | None,
        current_act: str,
        preferred_roles: list[AgentRole],
        primary_agents: list[str],
        experience_level: str,
        improvement_goals: str,
    ) -> PlayerCompetitiveProfile:
        comp = self.comp_repo.get_or_create()
        now = datetime.now(UTC)
        updated = comp.model_copy(
            update={
                "region": region,
                "current_rank": current_rank,
                "rank_division": rank_division,
                "rr": rr,
                "peak_rank": peak_rank,
                "current_act": current_act,
                "preferred_roles": preferred_roles,
                "primary_agents": primary_agents,
                "experience_level": experience_level,
                "improvement_goals": improvement_goals,
                "rank_source": "user_provided",
                "rank_verification_status": "unverified",
                "rank_updated_at": now,
                "rr_provenance": DataProvenance(
                    source="user_provided",
                    verification_status="unverified",
                    last_updated_at=now,
                    note=(
                        "Manually entered by player."
                        if rr is not None
                        else "Not provided manually or via official Riot leaderboard."
                    ),
                ),
            }
        )
        saved = self.comp_repo.save(updated)
        self.comp_repo.add_rank_history(
            RankHistoryEntry(
                rank_tier=current_rank,
                rank_division=rank_division,
                rr=rr,
                season_label=current_act,
                source="user_provided",
                verification_status="unverified",
                recorded_at=now,
                note="Manual competitive profile update",
            )
        )
        # Keep PlayerProfile roles/agents aligned when provided manually
        p = self.get_profile()
        self.profile_repo.save_profile(
            p.model_copy(
                update={
                    "primary_roles": preferred_roles or p.primary_roles,
                    "favorite_agents": primary_agents or p.favorite_agents,
                }
            )
        )
        self.data_changed.emit()
        self.toast_requested.emit(
            "success",
            "Competitive Profile Saved",
            f"Saved user-provided rank ({current_rank}) and coaching calibration.",
        )
        return saved

    def update_riot_integration_settings(
        self,
        *,
        backend_url: str | None,
        sync_after_recording: bool,
    ) -> AppSettings:
        updated = self._settings.model_copy(
            update={
                "riot_auth_backend_url": backend_url,
                "sync_riot_after_recording": sync_after_recording,
            }
        )
        return self.update_settings(updated)

    def _build_riot_sync_service(self) -> RiotSyncService:
        provider: RiotDataProvider = self._riot_provider_override or BackendBrokerRiotProvider(
            self._settings.riot_auth_backend_url
        )
        return RiotSyncService(
            comp_repo=self.comp_repo,
            match_repo=self.riot_match_repo,
            credentials=self.credentials,
            provider=provider,
        )

    def start_riot_oauth_connect(self) -> str | None:
        if self.is_recording:
            self.toast_requested.emit(
                "warning",
                "Live Capture Active",
                "Stop recording before initiating Riot account authorization.",
            )
            return None
        state_token = secrets.token_urlsafe(24)
        self._pending_oauth_state = state_token
        service = self._build_riot_sync_service()
        try:
            url = service.begin_oauth_connect(state_token=state_token)
            QDesktopServices.openUrl(QUrl(url))
            self.data_changed.emit()
            self.toast_requested.emit(
                "info",
                "Riot Sign On Opened in Browser",
                "Complete Riot authorization in your external browser.",
            )
            return url
        except RiotProviderError as exc:
            self.data_changed.emit()
            self.toast_requested.emit(
                "warning",
                "Riot Account Integration Unavailable",
                str(exc),
            )
            return None

    def complete_riot_oauth_code_async(
        self,
        *,
        code: str,
        received_state: str,
        redirect_uri: str = "http://127.0.0.1:48921/callback",
    ) -> None:
        if self.is_recording:
            self.toast_requested.emit(
                "warning",
                "Live Capture Active",
                "Cannot sync Riot data while recording is active.",
            )
            return
        expected_state = self._pending_oauth_state or ""
        service = self._build_riot_sync_service()
        self.loading_changed.emit(True, "Completing Riot Sign On & syncing matches...")

        def _work() -> SyncSummary:
            return service.complete_oauth_and_sync(
                code=code,
                expected_state=expected_state,
                received_state=received_state,
                redirect_uri=redirect_uri,
                is_recording_active=self.is_recording,
            )

        def _on_ok(res: object) -> None:
            self.loading_changed.emit(False, "")
            self._pending_oauth_state = None
            summary = res  # type: ignore[assignment]
            self.data_changed.emit()
            self.toast_requested.emit(
                "success",
                "Riot Account Connected",
                summary.message,  # type: ignore[attr-defined]
            )

        def _on_err(msg: str) -> None:
            self.loading_changed.emit(False, "")
            self.data_changed.emit()
            self.toast_requested.emit("error", "Riot Authorization Failed", msg)

        self._run_worker(_work, _on_ok, _on_err)

    def sync_riot_account_async(self) -> None:
        if self.is_recording:
            self.toast_requested.emit(
                "warning",
                "Live Capture Active",
                "Account synchronization is blocked during an active recording.",
            )
            return
        service = self._build_riot_sync_service()
        self.loading_changed.emit(True, "Synchronizing Riot match history...")

        def _sync() -> SyncSummary:
            return service.sync_account_data(is_recording_active=self.is_recording)

        def _on_ok(res: object) -> None:
            self.loading_changed.emit(False, "")
            summary = res  # type: ignore[assignment]
            self.data_changed.emit()
            self.toast_requested.emit(
                "success",
                "Riot Sync Complete",
                summary.message,  # type: ignore[attr-defined]
            )

        def _on_err(msg: str) -> None:
            self.loading_changed.emit(False, "")
            self.data_changed.emit()
            self.toast_requested.emit("warning", "Riot Sync Notice", msg)

        self._run_worker(_sync, _on_ok, _on_err)

    def disconnect_riot_account(self, *, purge_imported_data: bool = True) -> None:
        service = self._build_riot_sync_service()
        service.disconnect_account(purge_imported_data=purge_imported_data)
        self.data_changed.emit()
        self.toast_requested.emit(
            "info",
            "Riot Account Disconnected",
            "Cleared Riot OAuth tokens and purged imported account data.",
        )

    def get_development_report(self) -> DevelopmentReport:
        return self.profile_updater.build_development_report()

    def compare_report_with_previous(
        self, report: MatchAnalysisReport
    ) -> MatchComparisonSummary:
        return self.profile_updater.compare_with_previous_match(report)

    def delete_all_player_history(self, *, delete_recordings: bool = False) -> dict[str, int]:
        """Clear stored AI reports, profile history, training plans, and generated audio."""
        if self.is_recording:
            self.toast_requested.emit(
                "warning",
                "Live Capture Active",
                "Stop recording before deleting stored player history.",
            )
            return {"reports_deleted": 0, "audio_deleted": 0, "recordings_deleted": 0}

        if self._voice_cancel_event is not None:
            self._voice_cancel_event.set()
        self._media_player.stop()
        self._media_player.setSource(QUrl())
        self._current_audio_asset = None

        reports_deleted = self.analyses_repo.delete_all_reports()
        self.workspace_repo.clear_training_items()
        self.profile_repo.reset_profile()

        audio_deleted = 0
        for d in (self.paths.audio_dir, self.paths.processed_dir, self.paths.thumbnails_dir):
            if d.is_dir():
                for p in d.rglob("*"):
                    if p.is_file():
                        try:
                            p.unlink()
                            if d == self.paths.audio_dir:
                                audio_deleted += 1
                        except OSError:
                            pass

        recordings_deleted = 0
        if delete_recordings:
            for rec in self.recordings_repo.list_all(limit=1000):
                p = Path(rec.file_path)
                if p.is_file():
                    try:
                        p.unlink()
                    except OSError:
                        pass
            recordings_deleted = self.recordings_repo.delete_all()

        self.audio_state_changed.emit()
        self.data_changed.emit()
        msg = (
            f"Deleted {reports_deleted} match report(s) and {audio_deleted} audio file(s)."
            + (
                f" Deleted {recordings_deleted} raw recording(s)."
                if delete_recordings
                else " Raw video recordings were kept locally."
            )
        )
        self.toast_requested.emit("info", "Player History Cleared", msg)
        return {
            "reports_deleted": reports_deleted,
            "audio_deleted": audio_deleted,
            "recordings_deleted": recordings_deleted,
        }

    def list_knowledge_entries(self, topic_key: str | None = None) -> list[KnowledgeEntry]:
        return self.knowledge_repo.list_entries(topic_key=topic_key)

    def add_knowledge_note(
        self,
        *,
        topic_key: str,
        title: str,
        content: str,
        source: str = "Personal Coaching Note",
        entry_type: str = "personal_note",
    ) -> KnowledgeEntry:
        entry = self.knowledge_repo.add_entry(
            KnowledgeEntry(
                topic_key=topic_key,
                title=title.strip(),
                content=content.strip(),
                source=source.strip() or "Personal Coaching Note",
                entry_type="reference_doc" if entry_type == "reference_doc" else "personal_note",
            )
        )
        self.data_changed.emit()
        self.toast_requested.emit("success", "Knowledge Entry Saved", f"Added '{entry.title}'.")
        return entry

    def import_knowledge_document(self, file_path: Path, topic_key: str) -> KnowledgeEntry | None:
        if not file_path.is_file():
            self.toast_requested.emit("error", "Import Failed", f"File not found: {file_path}")
            return None
        try:
            text = file_path.read_text(encoding="utf-8", errors="replace").strip()
        except OSError as exc:
            self.toast_requested.emit("error", "Read Error", str(exc))
            return None
        if not text:
            self.toast_requested.emit("warning", "Empty Document", "Selected file has no text.")
            return None
        return self.add_knowledge_note(
            topic_key=topic_key,
            title=file_path.stem.replace("_", " ").replace("-", " ").strip() or file_path.name,
            content=text[:12000],
            source=f"Imported Reference: {file_path.name}",
            entry_type="reference_doc",
        )

    def delete_knowledge_entry(self, entry_id: str) -> None:
        if self.knowledge_repo.delete_entry(entry_id):
            self.data_changed.emit()

    def list_training_items(self) -> list[TrainingPlanItem]:
        return self.workspace_repo.list_training_items()

    def add_training_item(
        self,
        *,
        title: str,
        category: MistakeCategory,
        drill_description: str,
        target_frequency: str,
        report_id: str | None = None,
        skill_being_trained: str | None = None,
        reason_for_training: str = "",
        time_allocation: str = "15 minutes",
        difficulty: str = "Intermediate",
        expected_learning_objective: str = "",
        progress_evaluation: str = "",
    ) -> TrainingPlanItem:
        item = self.workspace_repo.add_training_item(
            TrainingPlanItem(
                report_id=report_id,
                title=title.strip(),
                category=category,
                skill_being_trained=(skill_being_trained or f"{category.title()} Fundamentals"),
                reason_for_training=reason_for_training.strip(),
                drill_description=drill_description.strip(),
                time_allocation=time_allocation.strip() or "15 minutes",
                difficulty=(
                    difficulty
                    if difficulty in {"Beginner", "Intermediate", "Advanced"}
                    else "Intermediate"
                ),
                expected_learning_objective=expected_learning_objective.strip(),
                progress_evaluation=progress_evaluation.strip(),
                target_frequency=target_frequency.strip() or "15 min before queue",
            )
        )
        self.data_changed.emit()
        self.toast_requested.emit("success", "Training Routine Added", f"Added '{item.title}'.")
        return item

    def import_recommendations_to_training_plan(self, report_id: str) -> int:
        report = self.analyses_repo.get_report(report_id)
        if report is None:
            return 0
        ctx = self.context_engine.build_context()
        routines = self.coaching_engine.generate_personalized_routines(
            report=report,
            difficulty_override=ctx.rank_group_profile.default_drill_difficulty,
        )
        existing_titles = {item.title.lower() for item in self.workspace_repo.list_training_items()}
        added = 0
        for routine in routines:
            if routine.title.lower() in existing_titles:
                continue
            self.workspace_repo.add_training_item(routine)
            added += 1
        if added:
            self.data_changed.emit()
            self.toast_requested.emit(
                "success",
                "Personalized Routines Added",
                f"Generated {added} targeted routine(s) for "
                f"{report.map_name} ({report.agent_name}).",
            )
        else:
            self.toast_requested.emit(
                "info",
                "Already in Training Plan",
                "Targeted routines from this match are already in your training plan.",
            )
        return added

    def toggle_training_item(self, item_id: str, completed: bool) -> None:
        self.workspace_repo.set_training_item_completed(item_id, completed)
        self.data_changed.emit()

    def delete_training_item(self, item_id: str) -> None:
        if self.workspace_repo.delete_training_item(item_id):
            self.data_changed.emit()

    def list_qa_for_report(self, report_id: str) -> list[CoachingQAEntry]:
        return self.workspace_repo.list_qa_for_report(report_id)

    def ask_coaching_question_async(
        self,
        report_id: str,
        question: str,
        *,
        speak_reply: bool = False,
        qa_client_override: Any | None = None,
        tts_client_factory_override: Any | None = None,
    ) -> None:
        cleaned_q = question.strip()
        if not cleaned_q:
            return
        if self.is_recording:
            self.toast_requested.emit(
                "warning",
                "Live Capture Active",
                "Coaching Q&A is disabled while recording an active match.",
            )
            return

        allowed, refusal_msg = check_coaching_scope(cleaned_q)
        if not allowed and refusal_msg:
            self.toast_requested.emit("info", "Coaching Scope Boundary", refusal_msg)
            return

        report = self.analyses_repo.get_report(report_id)
        if report is None:
            self.toast_requested.emit(
                "warning",
                "No Match Report Selected",
                "Select an analyzed match report before asking a coaching question.",
            )
            return

        # Interrupt previous voice reply when a new question arrives
        self._media_player.stop()
        if self._voice_cancel_event is not None and self._is_synthesizing_voice:
            self._voice_cancel_event.set()

        use_gemini = (
            qa_client_override is not None
            or (self.has_api_key() and not self._settings.local_only_mode)
        )
        api_key = (
            (self.credentials.get_gemini_api_key() if self.has_api_key() else "")
            if use_gemini
            else None
        )
        settings_snap = self._settings

        self.loading_changed.emit(True, "Preparing evidence-based coaching answer...")

        def _answer() -> VoiceConversationTurn:
            custom_notes = self.knowledge_repo.list_entries()
            comp_ctx = self.context_engine.build_context()
            previous_report = self._find_previous_report(report)
            answer_text = ""
            source_mode: str = "report_context"

            if use_gemini and (api_key or qa_client_override is not None):
                try:
                    sys_prompt, prompt = self.voice_conversation.build_coaching_prompt(
                        question=cleaned_q,
                        report=report,
                        previous_report=previous_report,
                        competitive_context=comp_ctx,
                        custom_notes=custom_notes,
                        report_summary_text=self._serialize_report_for_qa(report),
                    )
                    adapter = (
                        qa_client_override
                        if qa_client_override is not None
                        else GeminiClientAdapter(api_key or "")
                    )
                    answer_text = self.voice_conversation.answer_with_gemini_sdk(
                        api_key=api_key or "mock",
                        model=settings_snap.analysis_model,
                        system_instruction=sys_prompt,
                        prompt=prompt,
                        adapter=adapter,
                    )
                    source_mode = "gemini"
                except Exception as exc:
                    logger.warning("Falling back to local report Q&A after Gemini error: %s", exc)

            if not answer_text:
                answer_text = self._build_local_report_answer(
                    report,
                    cleaned_q,
                    previous_report=previous_report,
                )

            qa_entry = self.workspace_repo.add_qa_entry(
                CoachingQAEntry(
                    report_id=report.id,
                    question=cleaned_q,
                    answer=answer_text,
                    source_mode=source_mode,  # type: ignore[arg-type]
                )
            )
            audio_asset = None
            tts_err = None
            if speak_reply and (api_key or tts_client_factory_override is not None):
                conv = (
                    VoiceCoachConversationService(
                        tts_service=GeminiTtsService(
                            audio_dir=self.paths.audio_dir,
                            audio_repo=self.audio_repo,
                            client_factory=tts_client_factory_override,
                        )
                    )
                    if tts_client_factory_override is not None
                    else self.voice_conversation
                )
                audio_asset, tts_err = conv.synthesize_reply_audio(
                    report_id=report.id,
                    answer_text=answer_text,
                    api_key=api_key or "mock",
                    tts_model=settings_snap.tts_model,
                    voice_name=settings_snap.tts_voice,
                    style=settings_snap.tts_style,
                    speaking_speed=settings_snap.speaking_speed,
                )
            return VoiceConversationTurn(
                question=cleaned_q,
                answer_text=answer_text,
                qa_entry=qa_entry,
                audio_asset=audio_asset,
                tts_error=tts_err,
            )

        def _on_ok(res: object) -> None:
            self.loading_changed.emit(False, "")
            assert isinstance(res, VoiceConversationTurn)
            if res.audio_asset is not None:
                self.load_audio_asset(res.audio_asset, autoplay=True)
            elif res.tts_error:
                self.toast_requested.emit(
                    "warning",
                    "Voice Reply Unavailable",
                    f"Written coaching reply saved, but TTS failed: {res.tts_error}",
                )
            self.data_changed.emit()

        def _on_err(msg: str) -> None:
            self.loading_changed.emit(False, "")
            self.toast_requested.emit("error", "Coaching Q&A Error", msg)

        self._run_worker(_answer, _on_ok, _on_err)

    def toggle_mic_voice_question(
        self,
        report_id: str,
        *,
        speak_reply: bool = True,
    ) -> bool:
        """Start or stop microphone capture for spoken coach Q&A."""
        if self.is_recording:
            self.toast_requested.emit(
                "warning",
                "Live Capture Active",
                "Voice coach conversation is disabled while recording a match.",
            )
            return False

        if self.mic_recorder.is_recording:
            target_report = self._active_mic_report_id or report_id
            self._active_mic_report_id = None
            try:
                wav_path = self.mic_recorder.stop()
            except VoiceInputError as exc:
                self.mic_state_changed.emit(False, str(exc))
                self.toast_requested.emit("warning", "Microphone Error", str(exc))
                return False
            self.mic_state_changed.emit(False, "Transcribing...")
            self.ask_voice_audio_async(target_report, wav_path, speak_reply=speak_reply)
            return False

        # Starting mic capture interrupts active coach speech
        self._media_player.stop()
        if not self.analyses_repo.get_report(report_id):
            self.toast_requested.emit(
                "warning",
                "No Match Report Selected",
                "Select an analyzed match report first.",
            )
            return False
        if self._settings.local_only_mode or not self.has_api_key():
            self.toast_requested.emit(
                "warning",
                "Gemini API Required for Mic Speech-to-Text",
                "Configure your Gemini API key (with Local-Only Mode off) to speak questions, "
                "or type your question directly below.",
            )
            return False

        temp_wav = self.paths.audio_dir / f"mic_query_{new_id()[:8]}.wav"
        try:
            self.mic_recorder.start(
                temp_wav,
                preferred_device_name=self._settings.audio_input_device,
            )
            self._active_mic_report_id = report_id
            self.mic_state_changed.emit(True, "Listening... Click again to send")
            return True
        except VoiceInputError as exc:
            self.mic_state_changed.emit(False, "Mic unavailable")
            self.toast_requested.emit("warning", "Microphone Unavailable", str(exc))
            return False

    def ask_voice_audio_async(
        self,
        report_id: str,
        audio_path: Path,
        *,
        speak_reply: bool = True,
        stt_client_factory_override: Any | None = None,
        qa_client_override: Any | None = None,
        tts_client_factory_override: Any | None = None,
    ) -> None:
        """Transcribe spoken WAV audio and execute a spoken + written coach reply."""
        api_key = (
            self.credentials.get_gemini_api_key()
            if (self.has_api_key() and stt_client_factory_override is None)
            else "mock"
        )
        stt_model = self._settings.transcription_model
        self.loading_changed.emit(True, "Transcribing your coaching question...")

        def _transcribe() -> str:
            conv = (
                VoiceCoachConversationService(
                    tts_service=self.tts_service,
                    client_factory=stt_client_factory_override,
                )
                if stt_client_factory_override is not None
                else self.voice_conversation
            )
            try:
                return conv.transcribe_question_audio(
                    audio_path=audio_path,
                    api_key=api_key or "",
                    transcription_model=stt_model,
                )
            finally:
                audio_path.unlink(missing_ok=True)

        def _on_transcribed(res: object) -> None:
            self.loading_changed.emit(False, "")
            transcript = str(res)
            self.ask_coaching_question_async(
                report_id,
                transcript,
                speak_reply=speak_reply,
                qa_client_override=qa_client_override,
                tts_client_factory_override=tts_client_factory_override,
            )

        def _on_err(msg: str) -> None:
            self.loading_changed.emit(False, "")
            self.mic_state_changed.emit(False, "Idle")
            self.toast_requested.emit("warning", "Voice Transcription Error", msg)

        self._run_worker(_transcribe, _on_transcribed, _on_err)

    def _find_previous_report(self, current: MatchAnalysisReport) -> MatchAnalysisReport | None:
        reports = self.analyses_repo.list_reports(limit=50)
        for idx, rep in enumerate(reports):
            if rep.id == current.id and idx + 1 < len(reports):
                return reports[idx + 1]
        return None

    @staticmethod
    def _serialize_report_for_qa(report: MatchAnalysisReport) -> str:
        lines = [
            f"Map: {report.map_name} | Agent: {report.agent_name} ({report.agent_role}) | "
            f"Outcome: {report.match_outcome} ({report.scoreline}) | "
            f"App Coaching Score: {report.overall_rating:.1f}/100",
            f"Executive Summary: {report.executive_summary}",
            f"Mechanical: {report.mechanical_summary}",
            f"Tactical: {report.tactical_summary}",
            f"Economy: {report.economy_summary}",
            "Key Mistakes:",
        ]
        for m in report.mistakes[:10]:
            rnd = f"Round {m.round_number}" if m.round_number is not None else "Match"
            lines.append(
                f"- [{rnd} @ {AppController.format_duration(m.timestamp_seconds)}] "
                f"({m.severity}) {m.title}: {m.visual_evidence} -> Fix: {m.corrective_action}"
            )
        lines.append("Recommendations:")
        for rec in report.recommendations[:5]:
            lines.append(f"- P{rec.priority}: {rec.title} — {rec.drill_or_habit}")
        return "\n".join(lines)

    @staticmethod
    def _build_local_report_answer(
        report: MatchAnalysisReport,
        question: str,
        *,
        previous_report: MatchAnalysisReport | None = None,
    ) -> str:
        lowered_q = question.lower()
        if ("previous" in lowered_q or "compare" in lowered_q) and previous_report is not None:
            ch_delta = (
                report.skill_scores.crosshair_placement
                - previous_report.skill_scores.crosshair_placement
            )
            pos_delta = report.skill_scores.positioning - previous_report.skill_scores.positioning
            util_delta = (
                report.skill_scores.utility_usage - previous_report.skill_scores.utility_usage
            )
            return (
                f"Match Comparison ({previous_report.map_name}/{previous_report.agent_name} vs "
                f"{report.map_name}/{report.agent_name}): Crosshair {ch_delta:+.0f}, "
                f"Positioning {pos_delta:+.0f}, Utility {util_delta:+.0f}. "
                f"Current focus: {report.executive_summary}"
            )

        tokens = {w.lower() for w in re.findall(r"[a-zA-Z0-9_]+", question) if len(w) > 2}
        matched_mistakes = []
        for mistake in report.mistakes:
            rnd_str = f"round {mistake.round_number}" if mistake.round_number is not None else ""
            haystack = (
                f"{rnd_str} {mistake.title} {mistake.category} {mistake.visual_evidence} "
                f"{mistake.impact_explanation} {mistake.corrective_action}"
            ).lower()
            overlap = sum(1 for tok in tokens if tok in haystack)
            if overlap > 0:
                matched_mistakes.append((overlap, mistake))
        matched_mistakes.sort(key=lambda item: item[0], reverse=True)

        parts: list[str] = [
            f"Report-Grounded Answer ({report.map_name} · {report.agent_name}, "
            f"Scoreline {report.scoreline}):"
        ]

        if matched_mistakes:
            parts.append("\nRelevant Evidence Observed:")
            for _, m in matched_mistakes[:3]:
                ts = AppController.format_duration(m.timestamp_seconds)
                rnd = f"Round {m.round_number}" if m.round_number is not None else "Match"
                parts.append(
                    f"• {rnd} ({ts}) — {m.title}: {m.visual_evidence} "
                    f"Recommended adjustment: {m.corrective_action}"
                )
        else:
            parts.append(f"\nExecutive Summary: {report.executive_summary}")
            parts.append(f"Tactical Notes: {report.tactical_summary}")
            parts.append(f"Mechanical Notes: {report.mechanical_summary}")

        if report.recommendations:
            top = report.recommendations[0]
            parts.append(f"\nTop Priority Drill: {top.title} — {top.drill_or_habit}")

        map_info = get_map(report.map_name)
        agent_info = get_agent(report.agent_name)
        if map_info or agent_info:
            kb_notes = []
            if agent_info and agent_info.primary_responsibilities:
                kb_notes.append(
                    f"{agent_info.name} ({agent_info.role}): "
                    f"{agent_info.primary_responsibilities[0]}"
                )
            if map_info:
                kb_notes.append(f"{map_info.name}: {map_info.tactical_notes}")
            if kb_notes:
                parts.append("\nReference Context: " + " | ".join(kb_notes))

        if report.mistakes:
            sample_entry = get_mistake_entry(report.mistakes[0].mistake_code)
            if sample_entry:
                parts.append(f"Focus Principle ({sample_entry.code}): {sample_entry.prescription}")

        parts.append(
            "\n(Answered locally from your saved report. Add a Gemini API key in AI Settings "
            "with Local-Only Mode disabled for conversational AI follow-ups.)"
        )
        return "\n".join(parts)

    # ------------------------------------------------------------------
    # Local storage stats & cache cleanup
    # ------------------------------------------------------------------
    def get_storage_stats(self) -> StorageStats:
        rec_dir = self.get_recordings_dir()
        rec_bytes = 0
        rec_count = 0
        if rec_dir.is_dir():
            for p in rec_dir.rglob("*"):
                if p.is_file():
                    rec_count += 1
                    rec_bytes += p.stat().st_size

        cache_bytes = 0
        for d in (self.paths.processed_dir, self.paths.audio_dir, self.paths.thumbnails_dir):
            if d.is_dir():
                for p in d.rglob("*"):
                    if p.is_file():
                        cache_bytes += p.stat().st_size

        db_path = self.paths.database_path
        db_bytes = db_path.stat().st_size if db_path.is_file() else 0
        return StorageStats(
            recordings_bytes=rec_bytes,
            recordings_count=rec_count,
            cache_bytes=cache_bytes,
            database_bytes=db_bytes,
        )

    def clear_cached_media(self) -> int:
        removed = 0
        for d in (self.paths.processed_dir, self.paths.thumbnails_dir):
            if d.is_dir():
                for p in d.rglob("*"):
                    if p.is_file():
                        try:
                            p.unlink()
                            removed += 1
                        except OSError:
                            pass
        self.toast_requested.emit(
            "success",
            "Cache Cleared",
            f"Removed {removed} cached preprocessing/thumbnail file(s).",
        )
        return removed

    # ------------------------------------------------------------------
    # Shutdown & utilities
    # ------------------------------------------------------------------
    def sample_performance_now(self) -> PerformanceSnapshot:
        """Collect an isolated Win32/NVML/FFmpeg telemetry snapshot for owned processes."""
        active = self._recorder.active_info
        snap = self.performance_monitor.sample(
            is_recording=self.is_recording,
            ffmpeg_pid=self._recorder.ffmpeg_pid,
            progress_fields=self._recorder.get_live_progress() if self.is_recording else None,
            capture_errors=self._recorder.capture_error_count,
            target_fps=active.fps if active else self._settings.capture_fps,
            quality_preset=self._settings.quality_preset,
        )
        self._latest_performance = snap
        self.performance_snapshot_updated.emit(snap)
        if snap.health == "overloaded" and snap.advisory_message:
            now = time.monotonic()
            if (now - self._last_perf_warning_mono) >= 30.0:
                self._last_perf_warning_mono = now
                self.toast_requested.emit("warning", "Performance Advisory", snap.advisory_message)
        return snap

    def shutdown(self) -> None:
        self._recording_timer.stop()
        self._perf_timer.stop()
        self.performance_monitor.shutdown()
        if self._voice_cancel_event is not None:
            self._voice_cancel_event.set()
        self.mic_recorder.cancel()
        self._media_player.stop()
        self._media_player.setSource(QUrl())
        if self.is_recording:
            try:
                info, meta = self._recorder.stop()
                self.recordings_repo.update_metadata(
                    info.session_id,
                    duration_seconds=meta.duration_seconds,
                    width=meta.width or info.target_width,
                    height=meta.height or info.target_height,
                    fps=meta.fps or info.fps,
                    file_size_bytes=meta.file_size_bytes,
                    status="recorded",
                )
            except Exception as exc:
                logger.warning("Error stopping recording during shutdown: %s", exc)

    def _run_worker(self, fn: Any, on_ok: Any, on_err: Any) -> None:
        worker = FunctionWorker(fn)
        self._active_workers.add(worker)

        def _cleanup_ok(res: Any) -> None:
            self._active_workers.discard(worker)
            on_ok(res)

        def _cleanup_err(msg: str) -> None:
            self._active_workers.discard(worker)
            on_err(msg)

        worker.signals.finished.connect(_cleanup_ok)
        worker.signals.error.connect(_cleanup_err)
        self._thread_pool.start(worker)

    @staticmethod
    def format_duration(seconds: float) -> str:
        total = max(0, int(round(seconds)))
        hrs = total // 3600
        mins = (total % 3600) // 60
        secs = total % 60
        if hrs > 0:
            return f"{hrs:02d}:{mins:02d}:{secs:02d}"
        return f"{mins:02d}:{secs:02d}"

    @staticmethod
    def format_timer_hms(seconds: int) -> str:
        total = max(0, int(seconds))
        hrs = total // 3600
        mins = (total % 3600) // 60
        secs = total % 60
        return f"{hrs:02d}:{mins:02d}:{secs:02d}"

    @staticmethod
    def format_bytes(size_bytes: int) -> str:
        if size_bytes <= 0:
            return "0 B"
        units = ("B", "KB", "MB", "GB", "TB")
        val = float(size_bytes)
        idx = 0
        while val >= 1024.0 and idx < len(units) - 1:
            val /= 1024.0
            idx += 1
        return f"{val:.1f} {units[idx]}" if idx > 0 else f"{int(val)} B"
