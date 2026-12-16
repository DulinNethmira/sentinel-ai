"""Tests for preprocessing, Gemini Files/Interactions adapter, analysis pipeline, and profile."""

from __future__ import annotations

import threading
import time
from pathlib import Path
from types import SimpleNamespace

import cv2
import numpy as np
import pytest

from sentinel_ai.analysis import PostMatchAnalysisError, PostMatchAnalysisService
from sentinel_ai.capture import enumerate_displays
from sentinel_ai.config import AppPaths, AppSettings
from sentinel_ai.gemini import (
    GeminiClientAdapter,
    GeminiClientError,
    GeminiFileProcessingError,
    GeminiMatchAnalysisPayload,
    GeminiMistakeItem,
)
from sentinel_ai.persistence import (
    AnalysisRepository,
    CoachingRecommendation,
    DatabaseManager,
    ImportantTimestamp,
    ObservableEvent,
    ProfileRepository,
    RecordingRepository,
    RecordingSession,
    ReviewArea,
    RoundSummary,
    SkillScores,
    StructuredFinding,
)
from sentinel_ai.preprocessing import AnalysisCancelledError, preprocess_recording
from sentinel_ai.recording import LocalRecorder, resolve_ffmpeg_executable


def _make_sample_video(
    path: Path, *, frames: int = 90, width: int = 640, height: int = 360
) -> None:
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), 30.0, (width, height))
    assert writer.isOpened()
    for idx in range(frames):
        frame = np.zeros((height, width, 3), dtype=np.uint8)
        # Create two distinct scene transitions so OpenCV detects activity spikes
        if idx < 30:
            frame[:, :] = (25, 35, 50)
        elif idx < 60:
            frame[:, :] = (60, 140, 210)
            cv2.rectangle(frame, (20, 20), (120, 120), (255, 255, 255), -1)
        else:
            frame[:, :] = (180, 70, 90)
            cv2.circle(frame, (320, 180), 50, (255, 255, 255), -1)
        writer.write(frame)
    writer.release()


def _sample_payload() -> GeminiMatchAnalysisPayload:
    return GeminiMatchAnalysisPayload(
        map_name="Ascent",
        map_confidence=0.92,
        agent_name="Omen",
        agent_role="Controller",
        agent_confidence=0.95,
        match_outcome="loss",
        scoreline="11-13",
        overall_rating=71.0,
        executive_summary="Strong A-site smoke timings, but mid-round peeks lacked utility.",
        mechanical_summary="Head-level crosshair placement on A Main; minor spray drift at range.",
        tactical_summary="Saved Paranoia too conservatively on defense retakes.",
        economy_summary="One Round 4 force-buy delayed team rifle buy.",
        skill_scores=SkillScores(
            crosshair_placement=76.0,
            duel_mechanics=70.0,
            positioning=68.0,
            utility_usage=64.0,
            economy_management=66.0,
            map_awareness=74.0,
        ),
        round_summaries=[
            RoundSummary(
                round_number=4,
                side="defense",
                buy_type="half_buy",
                outcome="lost",
                key_events="Forced Sheriff while teammates saved.",
                notable_mistake_codes=["ECON_DESYNC_BUY"],
            )
        ],
        important_timestamps=[
            ImportantTimestamp(
                timestamp_seconds=1.2,
                label="Mid Link Dry Peek",
                event_type="engagement",
                summary="Swung Mid Link with Paranoia available.",
            )
        ],
        observable_events=[
            ObservableEvent(
                timestamp_seconds=1.0,
                observation="Enemy Jett spotted crossing Mid Catwalk on minimap.",
                evidence="Authorized minimap enemy icon visible at top-left.",
                evidence_source="minimap_indicator",
                confidence=0.88,
            ),
            ObservableEvent(
                timestamp_seconds=1.2,
                observation="Defender swung Mid Link on screen.",
                evidence="Player silhouette visible near Mid Market arch.",
                evidence_source="screen_visual",
                confidence=0.91,
            ),
        ],
        positive_decisions=[
            StructuredFinding(
                timestamp_seconds=0.4,
                category="utility",
                observation="Placed early one-way smoke on A Main choke.",
                evidence="HUD Dark Cover charge consumed and smoke visible at A Main.",
                why_it_matters="Delayed attacker default by 12 seconds.",
                confidence=0.9,
                suggested_improvement="Keep pairing early A Main smoke with Market angle.",
                evidence_source="screen_visual",
            )
        ],
        mistakes=[
            GeminiMistakeItem(
                round_number=4,
                timestamp_seconds=1.2,
                category="utility",
                mistake_code="TAC_DRY_PEEK",
                title="Dry-peeked Mid Link with unused Paranoia",
                severity="high",
                evidence_source="hud_readout",
                confidence=0.89,
                visual_evidence="Bottom HUD shows Paranoia ready during Mid Link swing.",
                impact_explanation="Conceded untraded opening pick.",
                corrective_action="Flash Mid Link before swinging or hold passive crossfire.",
            )
        ],
        uncertain_observations=[
            StructuredFinding(
                timestamp_seconds=2.4,
                category="awareness",
                observation="Possible flank audio cue near B Lobby.",
                evidence="Faint step audio obscured by gunfire; no minimap icon visible.",
                why_it_matters="Flank timing affects post-plant anchor positioning.",
                confidence=0.42,
                suggested_improvement="Review raw audio at 0:02 with headphones.",
                evidence_source="uncertain",
            )
        ],
        areas_for_review=[
            ReviewArea(
                start_seconds=1.0,
                end_seconds=2.6,
                topic="Mid-round defensive rotations",
                reason="Verify minimap timing before B retake commitment.",
            )
        ],
        recommendations=[
            CoachingRecommendation(
                priority=1,
                title="Use Paranoia before contesting Mid Link",
                category="utility",
                drill_or_habit="Check ability bar prior to every mid-round solo swing.",
                expected_impact="Higher opening duel survival rate.",
                related_timestamps=[1.2],
            )
        ],
        spoken_script="",
    )


class _FakeGeminiSDK:
    """Mock google-genai Client covering Files API polling, retries, cleanup, and Interactions."""

    def __init__(
        self,
        *,
        file_states: list[str] | None = None,
        transient_failures: int = 0,
        output_text: str | None = None,
        interaction_statuses: list[str] | None = None,
    ) -> None:
        self._states = list(file_states or ["PROCESSING", "ACTIVE"])
        self._transient_failures = transient_failures
        self._output_text = (
            output_text
            if output_text is not None
            else _sample_payload().model_dump_json()
        )
        self._int_statuses = list(interaction_statuses or ["completed"])
        self.uploaded_files: list[str] = []
        self.deleted_files: list[str] = []
        self.last_create_kwargs: dict[str, object] = {}

        outer = self

        class _Files:
            def upload(self, *, file: str, config: dict | None = None):
                del file, config
                name = "files/mock_vod_123"
                outer.uploaded_files.append(name)
                st = outer._states.pop(0) if outer._states else "ACTIVE"
                return SimpleNamespace(
                    name=name,
                    uri="https://generativelanguage.googleapis.com/v1beta/files/mock_vod_123",
                    mime_type="video/mp4",
                    state=SimpleNamespace(name=st),
                )

            def get(self, *, name: str):
                st = outer._states.pop(0) if outer._states else "ACTIVE"
                return SimpleNamespace(
                    name=name,
                    uri=f"https://generativelanguage.googleapis.com/v1beta/{name}",
                    mime_type="video/mp4",
                    state=SimpleNamespace(name=st),
                )

            def delete(self, *, name: str):
                outer.deleted_files.append(name)
                return SimpleNamespace(name=name)

        class _Interactions:
            def create(self, **kwargs):
                outer.last_create_kwargs = kwargs
                if outer._transient_failures > 0:
                    outer._transient_failures -= 1
                    raise RuntimeError("429 rate limit exceeded")
                st = outer._int_statuses.pop(0) if outer._int_statuses else "completed"
                return SimpleNamespace(
                    id="int_mock_1",
                    status=st,
                    output_text=outer._output_text if st == "completed" else "",
                    usage=SimpleNamespace(
                        total_input_tokens=12000,
                        total_output_tokens=850,
                        total_thought_tokens=300,
                        total_tokens=13150,
                    ),
                )

            def get(self, interaction_id: str):
                st = outer._int_statuses.pop(0) if outer._int_statuses else "completed"
                return SimpleNamespace(
                    id=interaction_id,
                    status=st,
                    output_text=outer._output_text if st == "completed" else "",
                    usage=SimpleNamespace(
                        total_input_tokens=12000,
                        total_output_tokens=850,
                        total_thought_tokens=300,
                        total_tokens=13150,
                    ),
                )

            def cancel(self, interaction_id: str):
                return SimpleNamespace(id=interaction_id, status="cancelled")

        self.files = _Files()
        self.interactions = _Interactions()


def test_preprocess_recording_extracts_bounded_keyframes_and_segments(tmp_path: Path) -> None:
    video = tmp_path / "sample.mp4"
    # 7 seconds (210 frames @ 30fps) so representative clip extraction also runs when FFmpeg exists
    _make_sample_video(video, frames=210)

    media = preprocess_recording(
        recording_id="rec_01",
        video_path=video,
        processed_dir=tmp_path / "processed",
        thumbnails_dir=tmp_path / "thumbs",
        max_upload_resolution="720p",
        thinking_level="low",
    )
    assert media.metadata.width == 640
    assert media.metadata.height == 360
    assert 1 <= len(media.keyframes) <= 6
    assert all(kf.image_path.is_file() for kf in media.keyframes)
    assert len(media.segments) >= 1
    if resolve_ffmpeg_executable():
        assert len(media.clips) >= 1
        assert all(c.clip_path.is_file() for c in media.clips)


def test_preprocess_recording_supports_cancellation(tmp_path: Path) -> None:
    video = tmp_path / "sample.mp4"
    _make_sample_video(video, frames=30)

    cancel_ev = threading.Event()
    cancel_ev.set()
    with pytest.raises(AnalysisCancelledError):
        preprocess_recording(
            recording_id="rec_cancel",
            video_path=video,
            processed_dir=tmp_path / "processed",
            thumbnails_dir=tmp_path / "thumbs",
            cancel_event=cancel_ev,
        )


def test_gemini_adapter_files_api_polling_retries_and_cleanup(tmp_path: Path) -> None:
    video = tmp_path / "vod.mp4"
    _make_sample_video(video, frames=30)

    sdk = _FakeGeminiSDK(
        file_states=["PROCESSING", "ACTIVE"],
        transient_failures=1,
        interaction_statuses=["in_progress", "completed"],
    )
    adapter = GeminiClientAdapter("AIzaFakeKey1234567890", client=sdk)

    res = adapter.analyze_gameplay_video(
        model="gemini-3.8-flash",
        video_path=video,
        system_instruction="test",
        prompt="analyze",
        processing_mode="agentic",
        thinking_level="medium",
        delete_remote_after=True,
        force_files_api=True,
        poll_interval_sec=0.01,
    )
    assert res.model == "gemini-3.8-flash"
    assert res.payload.map_name == "Ascent"
    assert res.payload.map_confidence == 0.92
    assert res.token_usage.total_tokens == 13150
    assert sdk.uploaded_files == ["files/mock_vod_123"]
    assert sdk.deleted_files == ["files/mock_vod_123"]
    assert sdk.last_create_kwargs["model"] == "gemini-3.8-flash"

    # FAILED Files API processing cleans up remote file and raises explicit error
    failed_sdk = _FakeGeminiSDK(file_states=["FAILED"])
    failed_adapter = GeminiClientAdapter("AIzaFakeKey1234567890", client=failed_sdk)
    with pytest.raises(GeminiFileProcessingError):
        failed_adapter.upload_video_file(video, poll_interval_sec=0.01)
    assert failed_sdk.deleted_files == ["files/mock_vod_123"]

    # Invalid JSON payload raises GeminiClientError and cleans up remote file
    bad_json_sdk = _FakeGeminiSDK(output_text="{not valid json")
    bad_adapter = GeminiClientAdapter("AIzaFakeKey1234567890", client=bad_json_sdk)
    with pytest.raises(GeminiClientError):
        bad_adapter.analyze_gameplay_video(
            model="gemini-3.8-flash",
            video_path=video,
            system_instruction="test",
            prompt="analyze",
            delete_remote_after=True,
            force_files_api=True,
            poll_interval_sec=0.01,
        )
    assert bad_json_sdk.deleted_files == ["files/mock_vod_123"]


def test_real_recorded_video_end_to_end_analysis_pipeline(tmp_path: Path) -> None:
    ffmpeg_bin = resolve_ffmpeg_executable()
    if not ffmpeg_bin:
        pytest.skip("FFmpeg not installed on PATH")

    paths = AppPaths.from_root(tmp_path / "AppData")
    paths.ensure_directories()
    db = DatabaseManager(paths.database_path)
    db.initialize()

    rec_repo = RecordingRepository(db)
    analysis_repo = AnalysisRepository(db)
    profile_repo = ProfileRepository(db)

    # Record a real local MP4 via LocalRecorder
    recorder = LocalRecorder()
    display = enumerate_displays()[0]
    mp4_path = paths.recordings_dir / "real_match_clip.mp4"
    info = recorder.start(
        session_id="e2e_rec_01",
        title="Real E2E Desktop Clip",
        output_path=mp4_path,
        source=display,
        fps=30,
        resolution="native",
        quality_preset="performance",
        preferred_encoder="auto",
        capture_desktop_audio=False,
        ffmpeg_path=ffmpeg_bin,
    )
    time.sleep(1.1)
    _, meta = recorder.stop()

    rec_repo.create(
        RecordingSession(
            id=info.session_id,
            title=info.title,
            file_path=str(mp4_path),
            source_name=display.name,
            quality_preset="performance",
            duration_seconds=meta.duration_seconds,
            width=meta.width,
            height=meta.height,
            fps=meta.fps,
            file_size_bytes=meta.file_size_bytes,
            status="recorded",
        )
    )

    service = PostMatchAnalysisService(
        paths=paths,
        recordings_repo=rec_repo,
        analyses_repo=analysis_repo,
        profile_repo=profile_repo,
    )
    sdk = _FakeGeminiSDK()
    settings = AppSettings(
        analysis_model="gemini-3.8-flash", delete_remote_file_after_analysis=True
    )

    output = service.analyze_recording(
        recording_id=info.session_id,
        api_key="AIzaFakeKey1234567890",
        settings=settings,
        client_override=sdk,
    )

    assert output.recording.status == "analyzed"
    assert output.report.map_name == "Ascent"
    assert output.report.agent_name == "Omen"
    assert output.report.spoken_script != ""
    assert len(output.report.positive_decisions) == 1
    assert len(output.report.uncertain_observations) == 1
    assert len(output.report.observable_events) == 2
    assert output.report.mistakes[0].thumbnail_path is not None
    assert Path(output.report.mistakes[0].thumbnail_path).is_file()
    assert output.profile.total_matches_analyzed == 1
    assert output.profile.recurring_weaknesses[0].mistake_code == "TAC_DRY_PEEK"
    assert len(profile_repo.list_skill_snapshots()) == 1

    # Invalid/missing recording raises PostMatchAnalysisError
    with pytest.raises(PostMatchAnalysisError):
        service.analyze_recording(
            recording_id="nonexistent_id",
            api_key="AIzaFakeKey1234567890",
            settings=settings,
            client_override=sdk,
        )
