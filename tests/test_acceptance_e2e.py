"""End-to-end 14-step acceptance workflow and error-handling verification tests."""

from __future__ import annotations

import base64
import io
import json
import wave
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from sentinel_ai.config import AppPaths, CredentialManager, SettingsStore
from sentinel_ai.gemini.client import format_friendly_gemini_error
from sentinel_ai.gemini.schemas import GeminiMatchAnalysisPayload
from sentinel_ai.persistence import DatabaseManager, ProfileRepository
from sentinel_ai.recording import resolve_ffmpeg_executable
from sentinel_ai.ui import AppController, SentinelMainWindow
from sentinel_ai.ui.pages import (
    AISettingsPage,
    CoachingCentrePage,
    MatchAnalysisPage,
    MatchHistoryPage,
    PlayerProfilePage,
    RecordingStudioPage,
)


class _IsolatedKeyring:
    def __init__(self) -> None:
        self._store: dict[tuple[str, str], str] = {}

    def get_password(self, service_name: str, username: str) -> str | None:
        return self._store.get((service_name, username))

    def set_password(self, service_name: str, username: str, password: str) -> None:
        self._store[(service_name, username)] = password

    def delete_password(self, service_name: str, username: str) -> None:
        self._store.pop((service_name, username), None)


def _mini_wav_b64() -> str:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(24000)
        wf.writeframes(b"\x00\x00" * 4800)
    return base64.b64encode(buf.getvalue()).decode("ascii")


def test_friendly_gemini_error_translations_and_duplicate_analysis_guard(
    qtbot, tmp_path: Path
) -> None:
    assert "invalid" in format_friendly_gemini_error(RuntimeError("401 API_KEY_INVALID")).lower()
    assert "quota" in format_friendly_gemini_error(RuntimeError("429 RESOURCE_EXHAUSTED")).lower()
    assert "network" in format_friendly_gemini_error(TimeoutError("connect timed out")).lower()
    assert "format" in format_friendly_gemini_error(RuntimeError("unsupported video codec")).lower()

    paths = AppPaths.from_root(tmp_path / "DupRoot")
    paths.ensure_directories()
    store = SettingsStore(paths.settings_path)
    store.save(store.load())
    db = DatabaseManager(paths.database_path)
    db.initialize()
    ProfileRepository(db).get_or_create_profile()
    creds = CredentialManager(service_name="TEST_DUP_GUARD", backend=_IsolatedKeyring())
    ctrl = AppController(paths=paths, settings_store=store, credentials=creds, database=db)

    from sentinel_ai.persistence import MatchAnalysisReport, RecordingSession

    mp4 = paths.recordings_dir / "s1.mp4"
    mp4.write_bytes(b"mock-mp4")
    rec = ctrl.recordings_repo.create(
        RecordingSession(title="Dup Check", file_path=str(mp4), source_name="Display 1")
    )
    ctrl.analyses_repo.save_report(
        MatchAnalysisReport(
            recording_id=rec.id,
            model_used="gemini-3.8-flash",
            map_name="Ascent",
            agent_name="Omen",
            executive_summary="Already analyzed.",
            mechanical_summary="Mech.",
            tactical_summary="Tac.",
            economy_summary="Econ.",
        )
    )

    toasts: list[tuple[str, str, str]] = []
    ctrl.toast_requested.connect(lambda lvl, t, m: toasts.append((lvl, t, m)))
    ctrl.request_post_match_analysis_async(rec.id, force_reanalyze=False)
    assert any(title == "Already Analyzed" for _, title, _ in toasts)


def test_complete_fourteen_step_acceptance_workflow_with_restart(
    qtbot, tmp_path: Path
) -> None:
    if resolve_ffmpeg_executable() is None:
        pytest.skip("FFmpeg not installed; acceptance recording requires FFmpeg.")

    root = tmp_path / "AcceptanceAppData"
    creds = CredentialManager(service_name="TEST_E2E_ACCEPTANCE", backend=_IsolatedKeyring())

    def _boot_window() -> tuple[AppController, SentinelMainWindow]:
        paths = AppPaths.from_root(root)
        paths.ensure_directories()
        store = SettingsStore(paths.settings_path)
        if not paths.settings_path.exists():
            store.save(store.load())
        db = DatabaseManager(paths.database_path)
        db.initialize()
        ProfileRepository(db).get_or_create_profile()
        ctrl = AppController(paths=paths, settings_store=store, credentials=creds, database=db)
        win = SentinelMainWindow(ctrl)
        qtbot.addWidget(win)
        return ctrl, win

    # 1. Launch SENTINEL AI
    ctrl1, win1 = _boot_window()
    win1.show()

    # 2. Configure Gemini API key via AI Settings
    win1.navigate_to("ai_settings")
    settings_page = win1._pages["ai_settings"]
    assert isinstance(settings_page, AISettingsPage)
    settings_page.api_key_input.setText("AIzaAcceptanceTestKey123456789012345")
    settings_page._on_save_api_key()
    assert ctrl1.has_api_key()

    # 3. Select a display in Recording Studio
    win1.navigate_to("recording_studio")
    studio = win1._pages["recording_studio"]
    assert isinstance(studio, RecordingStudioPage)
    assert studio.display_combo.count() >= 1
    src = studio._current_source()
    assert src is not None

    # Configure lightweight video capture without hardware audio requirement for deterministic CI
    s = ctrl1.get_settings().model_copy(
        update={
            "capture_audio": False,
            "capture_microphone": False,
            "confirm_before_upload": False,
            "quality_preset": "performance",
            "capture_fps": 30,
        }
    )
    ctrl1.save_settings(s)

    # 4. Start recording -> 5. Stop recording (real FFmpeg capture)
    ctrl1.start_recording_async(
        title="E2E Acceptance Match",
        source=src,
    )
    qtbot.waitUntil(lambda: ctrl1.is_recording, timeout=15000)
    qtbot.wait(1200)

    ctrl1.stop_recording_async()
    qtbot.waitUntil(
        lambda: (
            not ctrl1.is_recording
            and len(ctrl1.list_recordings()) >= 1
            and ctrl1.list_recordings()[0].status == "recorded"
        ),
        timeout=20000,
    )
    recorded_session = ctrl1.list_recordings()[0]
    assert Path(recorded_session.file_path).is_file()
    assert recorded_session.file_size_bytes > 0

    # 6. Open completed recording in Match Analysis
    win1.navigate_to("match_analysis", recorded_session.id)
    ma_page = win1._pages["match_analysis"]
    assert isinstance(ma_page, MatchAnalysisPage)

    # 7. Start AI analysis & 8. Receive completed analysis (mocked Gemini SDK on real MP4)
    sample_payload = GeminiMatchAnalysisPayload.model_validate(
        {
            "map_name": "Ascent",
            "map_confidence": 0.94,
            "agent_name": "Jett",
            "agent_role": "Duelist",
            "agent_confidence": 0.91,
            "match_outcome": "loss",
            "scoreline": "10-13",
            "overall_rating": 72.5,
            "executive_summary": (
                "Strong A Main entries, but mid-round dry swings hurt conversions."
            ),
            "mechanical_summary": "Clean first-bullet calibration; avoid wide swings into Heaven.",
            "tactical_summary": "Save Cloudburst/Updraft for crossfire resets.",
            "economy_summary": "Disciplined save alignment.",
            "skill_scores": {
                "crosshair_placement": 76.0,
                "duel_mechanics": 73.0,
                "positioning": 62.0,
                "utility_usage": 68.0,
                "economy_management": 80.0,
                "map_awareness": 69.0,
            },
            "round_summaries": [
                {
                    "round_number": 5,
                    "side": "attack",
                    "buy_type": "full_buy",
                    "outcome": "lost",
                    "key_events": "Swung A Main without flash.",
                    "notable_mistake_codes": ["TAC_DRY_PEEK"],
                }
            ],
            "important_timestamps": [
                {
                    "timestamp_seconds": 0.5,
                    "label": "A Main Swing",
                    "event_type": "mistake",
                    "summary": "Exposed to Tree while smoke was available.",
                }
            ],
            "observable_events": [
                {
                    "timestamp_seconds": 0.5,
                    "observation": "Entered A Main before flash.",
                    "evidence": "HUD smoke charge visible.",
                    "evidence_source": "hud_readout",
                    "confidence": 0.9,
                }
            ],
            "positive_decisions": [],
            "mistakes": [
                {
                    "round_number": 5,
                    "timestamp_seconds": 0.5,
                    "category": "utility",
                    "mistake_code": "TAC_DRY_PEEK",
                    "title": "Dry Peek with Utility Ready",
                    "severity": "high",
                    "visual_evidence": "HUD shows unused smoke charge on entry.",
                    "impact_explanation": "Allowed anchored defender an unobstructed hold.",
                    "corrective_action": "Deploy Cloudburst before crossing choke.",
                    "confidence": 0.9,
                    "evidence_source": "hud_readout",
                }
            ],
            "uncertain_observations": [],
            "areas_for_review": [],
            "recommendations": [
                {
                    "priority": 1,
                    "title": "Smoke Before Crossing Chokes",
                    "category": "utility",
                    "drill_or_habit": "Check bottom HUD ability bar prior to swinging lanes.",
                    "expected_impact": "Cuts opening dry-peek deaths.",
                    "related_timestamps": [0.5],
                }
            ],
        }
    )

    class _MockGeminiSDK:
        class files:
            @staticmethod
            def upload(file: str, config: dict[str, Any]) -> Any:
                return SimpleNamespace(
                    name="files/e2e_mock",
                    uri="https://generativelanguage.googleapis.com/v1beta/files/e2e_mock",
                    mime_type=config["mime_type"],
                    state=SimpleNamespace(name="ACTIVE"),
                )

            @staticmethod
            def get(name: str) -> Any:
                return SimpleNamespace(name=name, state=SimpleNamespace(name="ACTIVE"))

            @staticmethod
            def delete(name: str) -> None:
                return None

        class interactions:
            @staticmethod
            def create(**_kw: Any) -> Any:
                return SimpleNamespace(
                    id="inter-e2e-1",
                    status="completed",
                    output_text=json.dumps(sample_payload.model_dump()),
                    usage=SimpleNamespace(
                        total_input_tokens=1500,
                        total_output_tokens=400,
                        total_thought_tokens=100,
                        total_tokens=2000,
                    ),
                )

    with qtbot.waitSignal(ctrl1.analysis_completed, timeout=20000):
        ctrl1.request_post_match_analysis_async(
            recorded_session.id,
            client_override=_MockGeminiSDK(),
        )

    report = ctrl1.get_report_for_recording(recorded_session.id)
    assert report is not None
    assert "Ascent" in ma_page.rep_title_lbl.text()

    # 9. Generate coaching recommendations & open Coaching Centre
    win1.navigate_to("coaching_centre", report.id)
    coach_page = win1._pages["coaching_centre"]
    assert isinstance(coach_page, CoachingCentrePage)
    added_drills = ctrl1.import_recommendations_to_training_plan(report.id)
    assert added_drills >= 1

    # 10. Generate natural spoken coaching & 11. Play voice output
    wav_b64 = _mini_wav_b64()
    mock_tts = SimpleNamespace(
        interactions=SimpleNamespace(
            create=lambda **_kw: SimpleNamespace(
                output_audio=SimpleNamespace(data=wav_b64, mime_type="audio/wav")
            )
        )
    )
    with qtbot.waitSignal(ctrl1.audio_state_changed, timeout=10000):
        ctrl1.request_voice_generation(
            report.id,
            autoplay_override=True,
            client_factory_override=lambda _k: mock_tts,
        )
    assert ctrl1.current_audio_asset is not None
    assert Path(ctrl1.current_audio_asset.file_path).is_file()
    ctrl1.replay_audio_playback()
    ctrl1.stop_audio_playback()

    # 12. Open match report across views & 13. Close application
    win1.navigate_to("match_history")
    hist_page = win1._pages["match_history"]
    assert isinstance(hist_page, MatchHistoryPage)
    win1.navigate_to("player_profile")
    prof_page = win1._pages["player_profile"]
    assert isinstance(prof_page, PlayerProfilePage)
    assert prof_page.kpi_matches.value_label.text() == "1"
    win1.close()

    # 14. Restart application and verify player history, training plans, & report persist!
    ctrl2, win2 = _boot_window()
    try:
        persisted_reports = ctrl2.list_reports()
        assert len(persisted_reports) == 1
        assert persisted_reports[0].id == report.id
        assert persisted_reports[0].map_name == "Ascent"
        assert len(ctrl2.list_training_items()) >= 1
        assert len(ctrl2.list_audio_for_report(report.id)) == 1
        assert ctrl2.get_profile().total_matches_analyzed == 1

        win2.navigate_to("match_analysis", recorded_session.id)
        ma2 = win2._pages["match_analysis"]
        assert isinstance(ma2, MatchAnalysisPage)
        assert "Ascent" in ma2.rep_title_lbl.text()
    finally:
        win2.close()
