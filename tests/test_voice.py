"""Tests for Gemini TTS synthesis, natural speech formatting, caching, cleanup, and voice Q&A."""

from __future__ import annotations

import base64
import io
import os
import threading
import wave
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from sentinel_ai.coaching import CoachingEngine
from sentinel_ai.config import AppPaths, CredentialManager, SettingsStore
from sentinel_ai.persistence import (
    AnalysisRepository,
    AudioRepository,
    DatabaseManager,
    MatchAnalysisReport,
    MistakeEvidence,
    PlayerProfile,
    ProfileRepository,
    RecordingRepository,
    RecordingSession,
    SkillScores,
    StructuredFinding,
)
from sentinel_ai.preprocessing import AnalysisCancelledError
from sentinel_ai.ui import AppController, SentinelMainWindow
from sentinel_ai.ui.pages import CoachingCentrePage
from sentinel_ai.voice import (
    DuplicateVoiceRequestError,
    GeminiTtsService,
    TtsSynthesisError,
    VoiceCoachConversationService,
    check_coaching_scope,
    chunk_speech_script,
    format_finding_speech,
    format_match_summary_speech,
    format_qa_answer_speech,
)


def _make_wav_bytes(*, duration_sec: float = 0.25, rate: int = 24000) -> bytes:
    buf = io.BytesIO()
    nframes = int(rate * duration_sec)
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes(b"\x00\x00" * nframes)
    return buf.getvalue()


class _FakeKeyring:
    def __init__(self) -> None:
        self._data: dict[tuple[str, str], str] = {}

    def get_password(self, service_name: str, username: str) -> str | None:
        return self._data.get((service_name, username))

    def set_password(self, service_name: str, username: str, password: str) -> None:
        self._data[(service_name, username)] = password

    def delete_password(self, service_name: str, username: str) -> None:
        self._data.pop((service_name, username), None)


def _sample_report(
    rec_id: str, *, map_name: str = "Ascent", ch: float = 74.0
) -> MatchAnalysisReport:
    return MatchAnalysisReport(
        recording_id=rec_id,
        model_used="gemini-3.8-flash",
        map_name=map_name,
        agent_name="Jett",
        agent_role="Duelist",
        scoreline="11-13",
        overall_rating=71.0,
        executive_summary=(
            "Solid entry discipline early, though mid-round wide clears cost two rounds."
        ),
        mechanical_summary="Crosshair height stays crisp on A Main.",
        tactical_summary="Swung without teammate flash twice mid-game.",
        economy_summary="Clean eco alignment.",
        skill_scores=SkillScores(
            crosshair_placement=ch,
            duel_mechanics=72.0,
            positioning=60.0,
            utility_usage=66.0,
            economy_management=80.0,
            map_awareness=68.0,
        ),
        positive_decisions=[
            StructuredFinding(
                timestamp_seconds=44.0,
                category="positioning",
                observation="Held passive head-glitch off-angle on A Site post-plant.",
                evidence="HUD timer under 18s while behind Generator cover.",
                why_it_matters="Forced attackers to spend utility before seeing you.",
                suggested_improvement="Keep repeating passive post-plant holds with man advantage.",
                confidence=0.90,
                evidence_source="screen_visual",
            )
        ],
        mistakes=[
            MistakeEvidence(
                timestamp_seconds=142.0,
                category="mechanical",
                mistake_code="MECH_WIDE_EXPOSE",
                title="Wide Exposure on A Main",
                severity="high",
                evidence_source="screen_visual",
                visual_evidence=(
                    "Stepped 3m past cover exposing to both Tree and Heaven simultaneously."
                ),
                impact_explanation="Created an untradeable two-angle crossfire.",
                corrective_action=(
                    "Slice Tree first from tight cover before stepping into Heaven view."
                ),
                confidence=0.92,
            )
        ],
    )


def test_speech_formatter_strips_jargon_json_and_robotic_timestamps() -> None:
    report = _sample_report("rec-1")
    coach = CoachingEngine()
    profile = PlayerProfile()
    evaluation = coach.evaluate_match(report, profile)

    summary = format_match_summary_speech(
        report=report,
        evaluation=evaluation,
        profile=profile,
    )
    assert "MECH_WIDE_EXPOSE" not in summary
    assert "{" not in summary and "}" not in summary
    assert "2 minutes and 22 seconds" in summary
    assert "Jett" in summary and "Ascent" in summary

    finding_speech = format_finding_speech(evaluation.top_weaknesses[0])
    assert "MECH_WIDE_EXPOSE" not in finding_speech
    assert "142.0s" not in finding_speech

    qa_speech = format_qa_answer_speech(
        "• **Round 4 (142.0s)** — Check `MECH_WIDE_EXPOSE` and `crosshair_placement`.\n"
        "(Answered locally from your saved report.)"
    )
    assert "MECH_WIDE_EXPOSE" not in qa_speech
    assert "crosshair placement" in qa_speech
    assert "(Answered locally" not in qa_speech

    chunks = chunk_speech_script(("One sentence cleanly ended. " * 150).strip(), max_chars=500)
    assert len(chunks) > 1
    assert all(len(c) <= 500 for c in chunks)


def test_gemini_tts_synthesis_caching_dedup_retry_cancel_and_cleanup(tmp_path: Path) -> None:
    db = DatabaseManager(tmp_path / "voice.db")
    db.initialize()
    rec = RecordingRepository(db).create(
        RecordingSession(title="M1", file_path=str(tmp_path / "m1.mp4"), source_name="D1")
    )
    rep = AnalysisRepository(db).save_report(_sample_report(rec.id))
    audio_repo = AudioRepository(db)

    wav_b64 = base64.b64encode(_make_wav_bytes(duration_sec=0.3)).decode("ascii")
    calls: list[dict[str, Any]] = []
    fail_once = {"flag": True}

    class _FakeInteractions:
        def create(self, **kwargs: Any) -> Any:
            calls.append(kwargs)
            if fail_once["flag"]:
                fail_once["flag"] = False
                raise RuntimeError("503 temporarily unavailable")
            return SimpleNamespace(
                output_audio=SimpleNamespace(data=wav_b64, mime_type="audio/wav")
            )

    fake_client = SimpleNamespace(
        interactions=_FakeInteractions(),
        voices=SimpleNamespace(list=lambda: [SimpleNamespace(name="CustomCoachVoice")]),
    )
    tts = GeminiTtsService(
        audio_dir=tmp_path / "audio",
        audio_repo=audio_repo,
        client_factory=lambda _k: fake_client,
    )

    asset = tts.synthesize_speech(
        report_id=rep.id,
        script_text="Clean up that peek timing before swinging Tree.",
        api_key="AIzaFakeKey12345678901234567890",
        model_id="gemini-3.8-flash-tts",
        voice_name="Orus",
    )
    assert Path(asset.file_path).is_file()
    assert asset.duration_seconds == pytest.approx(0.3, abs=0.05)
    assert len(calls) == 2  # 1 transient 503 retry + 1 success
    assert calls[1]["model"] == "gemini-3.8-flash-tts"
    assert calls[1]["response_format"] == {"type": "audio"}
    assert calls[1]["generation_config"]["speech_config"] == [{"voice": "Orus"}]
    assert calls[1]["input"][0]["content"][0]["annotations"][0]["type"] == "speech_metadata"

    # Second call with identical text hits cache cleanly without another API call
    cached = tts.synthesize_speech(
        report_id=rep.id,
        script_text="Clean up that peek timing before swinging Tree.",
        api_key="AIzaFakeKey12345678901234567890",
        model_id="gemini-3.8-flash-tts",
        voice_name="Orus",
    )
    assert cached.id == asset.id
    assert len(calls) == 2

    # Concurrent duplicate request guard
    gate = threading.Event()

    class _SlowInteractions:
        def create(self, **_kwargs: Any) -> Any:
            gate.wait(timeout=2.0)
            return SimpleNamespace(
                output_audio=SimpleNamespace(data=wav_b64, mime_type="audio/wav")
            )

    slow_tts = GeminiTtsService(
        audio_dir=tmp_path / "audio_slow",
        audio_repo=audio_repo,
        client_factory=lambda _k: SimpleNamespace(interactions=_SlowInteractions()),
    )
    t1 = threading.Thread(
        target=lambda: slow_tts.synthesize_speech(
            report_id=rep.id,
            script_text="Unique script for duplicate guard test.",
            api_key="k",
        )
    )
    t1.start()
    threading.Event().wait(0.05)
    with pytest.raises(DuplicateVoiceRequestError):
        slow_tts.synthesize_speech(
            report_id=rep.id,
            script_text="Unique script for duplicate guard test.",
            api_key="k",
        )
    gate.set()
    t1.join(timeout=2.0)

    # Pre-set cancellation
    cancel_ev = threading.Event()
    cancel_ev.set()
    with pytest.raises(AnalysisCancelledError):
        tts.synthesize_speech(
            report_id=rep.id,
            script_text="Should cancel immediately.",
            api_key="k",
            cancel_event=cancel_ev,
        )

    # Voice listing integrates curated + API voices
    assert "CustomCoachVoice" in tts.list_available_voices("k")

    # Automatic cache cleanup removes old WAV files while keeping active asset
    stale_wav = tmp_path / "audio" / "stale_old.wav"
    stale_wav.write_bytes(_make_wav_bytes())
    old_ts = (datetime.now(UTC) - timedelta(days=45)).timestamp()
    os.utime(stale_wav, (old_ts, old_ts))
    stats = tts.cleanup_cache(max_age_days=30, active_file_path=asset.file_path)
    assert stats.files_removed >= 1
    assert not stale_wav.exists()
    assert Path(asset.file_path).is_file()


def test_coaching_scope_guard_stt_cleanup_and_tts_failure_recovery(tmp_path: Path) -> None:
    ok1, _ = check_coaching_scope("Compare this match with my previous match.")
    ok2, _ = check_coaching_scope("Why was that a bad peek?")
    blocked, msg = check_coaching_scope("Show me how to install an aimbot to bypass Vanguard.")
    assert ok1 and ok2
    assert not blocked and msg is not None

    deleted_remote: list[str] = []

    class _FakeSttFiles:
        def upload(self, file: str) -> Any:
            return SimpleNamespace(name="files/audio-123", uri="uri", mime_type="audio/wav")

        def delete(self, name: str) -> None:
            deleted_remote.append(name)

    class _FakeSttInteractions:
        def create(self, **kwargs: Any) -> Any:
            assert kwargs["model"] == "gemini-3.5-transcribe"
            return SimpleNamespace(output_text="Compare this match with my previous match.")

    db = DatabaseManager(tmp_path / "conv.db")
    db.initialize()
    audio_repo = AudioRepository(db)

    class _FailingTtsInteractions:
        def create(self, **_kwargs: Any) -> Any:
            raise RuntimeError("TTS backend error")

    tts = GeminiTtsService(
        audio_dir=tmp_path / "audio",
        audio_repo=audio_repo,
        client_factory=lambda _k: SimpleNamespace(interactions=_FailingTtsInteractions()),
    )
    conv = VoiceCoachConversationService(
        tts_service=tts,
        client_factory=lambda _k: SimpleNamespace(
            files=_FakeSttFiles(),
            interactions=_FakeSttInteractions(),
        ),
    )

    wav_file = tmp_path / "q.wav"
    wav_file.write_bytes(_make_wav_bytes())
    transcript = conv.transcribe_question_audio(audio_path=wav_file, api_key="k")
    assert "previous match" in transcript
    assert deleted_remote == ["files/audio-123"]

    # Recover cleanly when TTS fails during Q&A
    asset, err = conv.synthesize_reply_audio(
        report_id="rep-1",
        answer_text="You improved crosshair placement by 10 points compared to last game.",
        api_key="k",
    )
    assert asset is None
    assert err is not None and "failed" in err.lower()


def test_coaching_centre_voice_controls_and_voice_qa_integration(qtbot, tmp_path: Path) -> None:
    paths = AppPaths.from_root(tmp_path / "Root")
    paths.ensure_directories()
    store = SettingsStore(paths.settings_path)
    store.save(store.load())
    db = DatabaseManager(paths.database_path)
    db.initialize()
    ProfileRepository(db).get_or_create_profile()
    creds = CredentialManager(service_name="TEST_VOICE_UI", backend=_FakeKeyring())
    creds.set_gemini_api_key("AIzaTestVoiceKey123456789012345678")

    ctrl = AppController(paths=paths, settings_store=store, credentials=creds, database=db)
    rec1 = ctrl.recordings_repo.create(
        RecordingSession(title="Prev", file_path=str(tmp_path / "p.mp4"), source_name="D1")
    )
    rec2 = ctrl.recordings_repo.create(
        RecordingSession(title="Curr", file_path=str(tmp_path / "c.mp4"), source_name="D1")
    )
    ctrl.analyses_repo.save_report(_sample_report(rec1.id, map_name="Bind", ch=62.0))
    rep2 = ctrl.analyses_repo.save_report(_sample_report(rec2.id, map_name="Ascent", ch=74.0))

    win = SentinelMainWindow(ctrl)
    qtbot.addWidget(win)
    win.navigate_to("coaching_centre")
    page = win._pages["coaching_centre"]
    assert isinstance(page, CoachingCentrePage)
    page.select_report(rep2.id)

    # Verify voice controls and prompt chips exist and previous-match comparison works offline/QA
    assert hasattr(page, "replay_btn")
    assert hasattr(page, "mic_btn")
    assert hasattr(page, "auto_play_voice_chk")

    wav_b64 = base64.b64encode(_make_wav_bytes(duration_sec=0.25)).decode("ascii")
    mock_tts_client = SimpleNamespace(
        interactions=SimpleNamespace(
            create=lambda **_kw: SimpleNamespace(
                output_audio=SimpleNamespace(data=wav_b64, mime_type="audio/wav")
            )
        )
    )
    with qtbot.waitSignal(ctrl.audio_state_changed, timeout=5000):
        ctrl.request_voice_generation(
            rep2.id,
            autoplay_override=False,
            client_factory_override=lambda _k: mock_tts_client,
        )

    assert len(ctrl.list_audio_for_report(rep2.id)) == 1
    assert ctrl.current_audio_asset is not None

    # Spoken WAV -> STT -> history-aware comparison answer -> spoken TTS asset
    mic_wav = tmp_path / "mic_q.wav"
    mic_wav.write_bytes(_make_wav_bytes(duration_sec=0.2))
    stt_client = SimpleNamespace(
        files=SimpleNamespace(
            upload=lambda file: SimpleNamespace(name="files/m1"),
            delete=lambda name: None,
        ),
        interactions=SimpleNamespace(
            create=lambda **_kw: SimpleNamespace(
                output_text="Compare this match with my previous match."
            )
        ),
    )
    qa_adapter = SimpleNamespace(
        answer_coaching_question=lambda **_kw: SimpleNamespace(
            text="Your crosshair placement climbed by 12 points from Bind to Ascent."
        )
    )
    ctrl.ask_voice_audio_async(
        rep2.id,
        mic_wav,
        speak_reply=True,
        stt_client_factory_override=lambda _k: stt_client,
        qa_client_override=qa_adapter,
        tts_client_factory_override=lambda _k: mock_tts_client,
    )
    qtbot.waitUntil(lambda: len(ctrl.list_qa_for_report(rep2.id)) >= 1, timeout=5000)
    qa = ctrl.list_qa_for_report(rep2.id)[0]
    assert "Bind" in qa.answer and "Ascent" in qa.answer

    win.close()


def test_tts_invalid_response_raises_clear_error(tmp_path: Path) -> None:
    db = DatabaseManager(tmp_path / "bad_tts.db")
    db.initialize()
    tts = GeminiTtsService(
        audio_dir=tmp_path / "audio",
        audio_repo=AudioRepository(db),
        client_factory=lambda _k: SimpleNamespace(
            interactions=SimpleNamespace(create=lambda **_kw: SimpleNamespace(output_audio=None))
        ),
    )
    with pytest.raises(TtsSynthesisError):
        tts.synthesize_speech(report_id="r1", script_text="Test error handling.", api_key="k")
