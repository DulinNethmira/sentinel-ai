"""End-to-end post-match gameplay analysis orchestrator."""

from __future__ import annotations

import hashlib
import logging
import shutil
import threading
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from sentinel_ai.analysis.prompts import (
    build_analysis_prompt,
    build_analysis_system_instruction,
)
from sentinel_ai.coaching import CoachingEngine, CompetitiveContextEngine
from sentinel_ai.config import AppPaths, AppSettings
from sentinel_ai.gemini import GeminiClientAdapter, GeminiVideoAnalysisResult
from sentinel_ai.persistence import (
    AnalysisRepository,
    MatchAnalysisReport,
    MistakeEvidence,
    PlayerProfile,
    ProfileRepository,
    RecordingRepository,
    RecordingSession,
)
from sentinel_ai.preprocessing import (
    AnalysisCancelledError,
    ExtractedKeyframe,
    PreprocessedMedia,
    preprocess_recording,
)
from sentinel_ai.profile import ProfileUpdater

logger = logging.getLogger("sentinel_ai.analysis.pipeline")


class PostMatchAnalysisError(RuntimeError):
    """Raised when post-match validation or Gemini analysis fails."""


@dataclass(frozen=True, slots=True)
class AnalysisRunOutput:
    """Complete result bundle returned after a successful post-match analysis."""

    recording: RecordingSession
    report: MatchAnalysisReport
    profile: PlayerProfile
    preprocessed: PreprocessedMedia


class PostMatchAnalysisService:
    """Orchestrates validation, preprocessing, Gemini review, persistence, and coaching."""

    def __init__(
        self,
        *,
        paths: AppPaths,
        recordings_repo: RecordingRepository,
        analyses_repo: AnalysisRepository,
        profile_repo: ProfileRepository,
        gemini_factory: Callable[[str], GeminiClientAdapter] | None = None,
        context_engine: CompetitiveContextEngine | None = None,
    ) -> None:
        self._paths = paths
        self._recordings_repo = recordings_repo
        self._analyses_repo = analyses_repo
        self._profile_repo = profile_repo
        self._coaching = CoachingEngine()
        self._profile_updater = ProfileUpdater(profile_repo, analyses_repo)
        self._gemini_factory = gemini_factory or (lambda key: GeminiClientAdapter(key))
        self._context_engine = context_engine

    def analyze_recording(
        self,
        *,
        recording_id: str,
        api_key: str,
        settings: AppSettings,
        cancel_event: threading.Event | None = None,
        progress_cb: Callable[[int, str], None] | None = None,
        client_override: Any | None = None,
    ) -> AnalysisRunOutput:
        """Execute the 10-step post-match analysis pipeline for a completed recording."""
        session = self._recordings_repo.get(recording_id)
        if session is None:
            raise PostMatchAnalysisError(f"Recording '{recording_id}' not found.")
        if session.status == "recording":
            raise PostMatchAnalysisError(
                "Cannot analyze an active recording. Stop recording first."
            )
        if settings.local_only_mode:
            raise PostMatchAnalysisError(
                "Local-Only Mode is enabled in AI Settings. Disable it to run Gemini analysis."
            )

        video_path = Path(session.file_path)
        if not video_path.is_file():
            raise PostMatchAnalysisError(f"Recording video file missing on disk: {video_path}")

        prior_status = session.status
        preprocessed: PreprocessedMedia | None = None

        try:
            self._recordings_repo.update_status(recording_id, "preprocessing")
            preprocessed = preprocess_recording(
                recording_id=recording_id,
                video_path=video_path,
                processed_dir=self._paths.processed_dir,
                thumbnails_dir=self._paths.thumbnails_dir,
                max_upload_resolution=settings.max_upload_resolution,
                thinking_level=settings.analysis_thinking_level,
                ffmpeg_path=settings.ffmpeg_path,
                cancel_event=cancel_event,
                progress_cb=progress_cb,
            )

            # Sync exact probed metadata back to recordings table
            self._recordings_repo.update_metadata(
                recording_id,
                duration_seconds=preprocessed.metadata.duration_seconds,
                width=preprocessed.metadata.width or session.width,
                height=preprocessed.metadata.height or session.height,
                fps=preprocessed.metadata.fps or session.fps,
                file_size_bytes=preprocessed.metadata.file_size_bytes,
                status="analyzing",
            )

            profile = self._profile_repo.get_or_create_profile()
            competitive_context = (
                self._context_engine.build_context() if self._context_engine is not None else None
            )
            prior_reports = self._analyses_repo.list_reports(limit=5)
            prev_memory_note = None
            if prior_reports:
                latest_prev = prior_reports[0]
                trends = self._profile_updater.compute_weakness_trends(reports=prior_reports)
                trend_summary = "; ".join(f"{t.title}: {t.status}" for t in trends[:3])
                prev_memory_note = (
                    f"Latest prior match: {latest_prev.map_name} · {latest_prev.agent_name} "
                    f"({latest_prev.scoreline}, App Score {latest_prev.overall_rating:.1f}/100). "
                    + (f"Weakness trajectories: {trend_summary}" if trend_summary else "")
                )
            system_instruction = build_analysis_system_instruction(
                competitive_context=competitive_context,
            )
            prompt = build_analysis_prompt(
                session=session,
                media=preprocessed,
                profile=profile,
                competitive_context=competitive_context,
                previous_memory_note=prev_memory_note,
            )

            adapter = (
                GeminiClientAdapter(api_key, client=client_override)
                if client_override is not None
                else self._gemini_factory(api_key)
            )

            gemini_result: GeminiVideoAnalysisResult = adapter.analyze_gameplay_video(
                model=settings.analysis_model,
                video_path=preprocessed.upload_video_path,
                system_instruction=system_instruction,
                prompt=prompt,
                keyframes=preprocessed.keyframes,
                processing_mode=settings.video_processing_mode,
                thinking_level=settings.analysis_thinking_level,
                delete_remote_after=settings.delete_remote_file_after_analysis,
                cancel_event=cancel_event,
                progress_cb=progress_cb,
            )

            if progress_cb:
                progress_cb(90, "Building coaching insights and storing match report...")

            raw_report = self._payload_to_report(
                recording_id=recording_id,
                result=gemini_result,
                keyframes=preprocessed.keyframes,
            )
            enriched_report = self._coaching.enrich_report(raw_report, profile)
            stored_report = self._analyses_repo.save_report(enriched_report)

            if progress_cb:
                progress_cb(96, "Updating longitudinal player profile...")

            updated_profile = self._profile_updater.apply_report(stored_report)
            self._recordings_repo.update_status(recording_id, "analyzed")
            updated_session = self._recordings_repo.get(recording_id) or session
            _prune_stale_cache_dirs(self._paths.thumbnails_dir, keep_latest=40)

            if progress_cb:
                progress_cb(100, "Post-match analysis complete.")

            return AnalysisRunOutput(
                recording=updated_session,
                report=stored_report,
                profile=updated_profile,
                preprocessed=preprocessed,
            )

        except AnalysisCancelledError:
            restore = prior_status if prior_status in {"recorded", "analyzed"} else "recorded"
            self._recordings_repo.update_status(recording_id, restore)  # type: ignore[arg-type]
            raise
        except Exception as exc:
            logger.exception("Post-match analysis failed for %s: %s", recording_id, exc)
            self._recordings_repo.update_status(recording_id, "failed")
            raise PostMatchAnalysisError(str(exc)) from exc
        finally:
            if preprocessed is not None and preprocessed.created_proxy:
                preprocessed.upload_video_path.unlink(missing_ok=True)

    @staticmethod
    def _payload_to_report(
        *,
        recording_id: str,
        result: GeminiVideoAnalysisResult,
        keyframes: list[ExtractedKeyframe],
    ) -> MatchAnalysisReport:
        payload = result.payload
        mistakes = [
            MistakeEvidence(
                round_number=m.round_number,
                timestamp_seconds=m.timestamp_seconds,
                category=m.category,
                mistake_code=m.mistake_code,
                title=m.title,
                severity=m.severity,
                visual_evidence=m.visual_evidence,
                impact_explanation=m.impact_explanation,
                corrective_action=m.corrective_action,
                confidence=m.confidence,
                evidence_source=m.evidence_source,
                thumbnail_path=_nearest_thumbnail(m.timestamp_seconds, keyframes),
            )
            for m in payload.mistakes
        ]

        return MatchAnalysisReport(
            recording_id=recording_id,
            model_used=result.model,
            map_name=payload.map_name,
            map_confidence=payload.map_confidence,
            agent_name=payload.agent_name,
            agent_role=payload.agent_role,
            agent_confidence=payload.agent_confidence,
            match_outcome=payload.match_outcome,
            scoreline=payload.scoreline,
            overall_rating=payload.overall_rating,
            executive_summary=payload.executive_summary,
            mechanical_summary=payload.mechanical_summary,
            tactical_summary=payload.tactical_summary,
            economy_summary=payload.economy_summary,
            skill_scores=payload.skill_scores,
            round_summaries=payload.round_summaries,
            important_timestamps=payload.important_timestamps,
            observable_events=payload.observable_events,
            positive_decisions=payload.positive_decisions,
            mistakes=mistakes,
            uncertain_observations=payload.uncertain_observations,
            areas_for_review=payload.areas_for_review,
            recommendations=payload.recommendations,
            spoken_script=payload.spoken_script,
            token_usage=result.token_usage,
        )


def compute_file_sha256(file_path: Path, *, chunk_bytes: int = 1024 * 1024) -> str:
    """Stream a video file in fixed 1 MiB chunks to compute SHA-256 without RAM spikes."""
    digest = hashlib.sha256()
    with file_path.open("rb") as fh:
        while True:
            chunk = fh.read(chunk_bytes)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def _prune_stale_cache_dirs(root_dir: Path, *, keep_latest: int = 40) -> None:
    """Bound local thumbnail cache growth automatically by evicting oldest subfolders."""
    if not root_dir.is_dir():
        return
    dirs = [p for p in root_dir.iterdir() if p.is_dir()]
    if len(dirs) <= keep_latest:
        return
    dirs.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    for stale in dirs[keep_latest:]:
        shutil.rmtree(stale, ignore_errors=True)


def _nearest_thumbnail(
    timestamp_seconds: float, keyframes: list[ExtractedKeyframe]
) -> str | None:
    if not keyframes:
        return None
    best = min(keyframes, key=lambda kf: abs(kf.timestamp_seconds - timestamp_seconds))
    if abs(best.timestamp_seconds - timestamp_seconds) <= 15.0 and best.image_path.is_file():
        return str(best.image_path)
    return None
