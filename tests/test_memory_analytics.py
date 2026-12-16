"""Tests for Prompt 7: personal memory trends, match comparison, timeline sync, and wipe."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from sentinel_ai.analysis.prompts import build_analysis_prompt
from sentinel_ai.config import AppPaths, CredentialManager, SettingsStore
from sentinel_ai.persistence import (
    AnalysisRepository,
    CoachingAudioAsset,
    DatabaseManager,
    MatchAnalysisReport,
    MistakeEvidence,
    PlayerProfile,
    ProfileRepository,
    RecordingRepository,
    RecordingSession,
    RoundSummary,
    SkillScores,
    TrainingPlanItem,
)
from sentinel_ai.preprocessing.pipeline import GameplaySegment, PreprocessedMedia
from sentinel_ai.profile import ProfileUpdater
from sentinel_ai.recording import VideoMetadata
from sentinel_ai.ui import AppController, SentinelMainWindow
from sentinel_ai.ui.pages import MatchAnalysisPage, PlayerProfilePage


class _MemKeyring:
    def __init__(self) -> None:
        self._data: dict[tuple[str, str], str] = {}

    def get_password(self, service_name: str, username: str) -> str | None:
        return self._data.get((service_name, username))

    def set_password(self, service_name: str, username: str, password: str) -> None:
        self._data[(service_name, username)] = password

    def delete_password(self, service_name: str, username: str) -> None:
        self._data.pop((service_name, username), None)


def _add_match(
    *,
    rec_repo: RecordingRepository,
    analysis_repo: AnalysisRepository,
    profile_repo: ProfileRepository,
    updater: ProfileUpdater,
    tmp_path: Path,
    idx: int,
    when: datetime,
    codes: list[str],
    mech: float,
    tac: float,
    map_name: str = "Ascent",
) -> MatchAnalysisReport:
    vid = tmp_path / f"raw_{idx}.mp4"
    vid.write_bytes(b"mock-mp4-data")
    rec = rec_repo.create(
        RecordingSession(
            title=f"Match {idx}",
            file_path=str(vid),
            source_name="Primary Display",
            duration_seconds=180.0,
            status="analyzed",
            created_at=when,
        )
    )
    mistakes = [
        MistakeEvidence(
            round_number=i + 1,
            timestamp_seconds=45.0 + i * 30.0,
            category="mechanical" if c.startswith("MECH_") else "utility",
            mistake_code=c,
            title=f"Mistake {c}",
            severity="high",
            visual_evidence="Visible HUD/peek cue.",
            impact_explanation="Cost round control.",
            corrective_action="Adjust spacing and utility.",
            confidence=0.9,
        )
        for i, c in enumerate(codes)
    ]
    rep = analysis_repo.save_report(
        MatchAnalysisReport(
            recording_id=rec.id,
            model_used="gemini-3.8-flash",
            map_name=map_name,
            agent_name="Omen",
            agent_role="Controller",
            match_outcome="win" if mech >= 72 else "loss",
            scoreline="13-9" if mech >= 72 else "9-13",
            overall_rating=(mech + tac) / 2.0,
            executive_summary=f"Summary match {idx}",
            mechanical_summary="Mech note",
            tactical_summary="Tac note",
            economy_summary="Econ note",
            skill_scores=SkillScores(
                crosshair_placement=mech,
                duel_mechanics=mech,
                positioning=tac,
                utility_usage=tac,
                economy_management=tac,
                map_awareness=tac,
            ),
            round_summaries=[
                RoundSummary(
                    round_number=1,
                    side="attack",
                    buy_type="full_buy",
                    outcome="won",
                    key_events="Took A Main clean.",
                )
            ],
            mistakes=mistakes,
            created_at=when,
        )
    )
    updater.apply_report(rep)
    return rep


def test_personal_memory_weakness_trajectories_and_match_comparison(tmp_path: Path) -> None:
    db = DatabaseManager(tmp_path / "memory.db")
    db.initialize()
    rec_repo = RecordingRepository(db)
    analysis_repo = AnalysisRepository(db)
    profile_repo = ProfileRepository(db)
    updater = ProfileUpdater(profile_repo, analysis_repo)

    t0 = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)

    # Single match -> trend must be inconclusive
    r1 = _add_match(
        rec_repo=rec_repo,
        analysis_repo=analysis_repo,
        profile_repo=profile_repo,
        updater=updater,
        tmp_path=tmp_path,
        idx=1,
        when=t0,
        codes=["TAC_DRY_PEEK", "MECH_CROUCH_SPRAY"],
        mech=60.0,
        tac=58.0,
    )
    t_single = updater.compute_weakness_trends()
    assert all(t.status == "inconclusive" for t in t_single)
    cmp_single = updater.compare_with_previous_match(r1)
    assert not cmp_single.has_previous

    # Matches 2..4: TAC_DRY_PEEK disappears (improving), MECH_CROUCH_SPRAY worsens/persists
    _add_match(
        rec_repo=rec_repo,
        analysis_repo=analysis_repo,
        profile_repo=profile_repo,
        updater=updater,
        tmp_path=tmp_path,
        idx=2,
        when=t0 + timedelta(days=1),
        codes=["TAC_DRY_PEEK", "MECH_CROUCH_SPRAY"],
        mech=64.0,
        tac=62.0,
    )
    _add_match(
        rec_repo=rec_repo,
        analysis_repo=analysis_repo,
        profile_repo=profile_repo,
        updater=updater,
        tmp_path=tmp_path,
        idx=3,
        when=t0 + timedelta(days=2),
        codes=["MECH_CROUCH_SPRAY", "MECH_WIDE_EXPOSE"],
        mech=70.0,
        tac=72.0,
    )
    r4 = _add_match(
        rec_repo=rec_repo,
        analysis_repo=analysis_repo,
        profile_repo=profile_repo,
        updater=updater,
        tmp_path=tmp_path,
        idx=4,
        when=t0 + timedelta(days=3),
        codes=["MECH_WIDE_EXPOSE"],
        mech=76.0,
        tac=78.0,
    )

    trends = {t.mistake_code: t for t in updater.compute_weakness_trends()}
    assert trends["TAC_DRY_PEEK"].status == "improving"
    assert trends["MECH_WIDE_EXPOSE"].status in ("unchanged", "worsening")

    cmp4 = updater.compare_with_previous_match(r4)
    assert cmp4.has_previous
    assert cmp4.mechanical_delta == pytest.approx(6.0)
    assert cmp4.tactical_delta == pytest.approx(6.0)

    # Prompt includes previous memory note cleanly
    sess = rec_repo.get(r4.recording_id)
    assert sess is not None
    media = PreprocessedMedia(
        recording_id=sess.id,
        source_path=Path(sess.file_path),
        upload_video_path=Path(sess.file_path),
        created_proxy=False,
        metadata=VideoMetadata(
            duration_seconds=180.0, width=1920, height=1080, fps=30, file_size_bytes=12
        ),
        segments=[GameplaySegment(0.0, 20.0, 0.9, "motion")],
        keyframes=[],
        clips=[],
    )
    prompt_txt = build_analysis_prompt(
        session=sess,
        media=media,
        profile=PlayerProfile(),
        previous_memory_note="Previous game on Ascent scored 71.0; dry peek improving.",
    )
    assert "Previous Match Memory" in prompt_txt
    assert "dry peek improving" in prompt_txt


def test_timeline_analytics_charts_and_history_wipe_preserves_recordings(
    qtbot, tmp_path: Path
) -> None:
    paths = AppPaths.from_root(tmp_path / "Root")
    paths.ensure_directories()
    store = SettingsStore(paths.settings_path)
    store.save(store.load())
    db = DatabaseManager(paths.database_path)
    db.initialize()
    ProfileRepository(db).get_or_create_profile()
    creds = CredentialManager(service_name="TEST_MEMORY_UI", backend=_MemKeyring())

    ctrl = AppController(paths=paths, settings_store=store, credentials=creds, database=db)
    t0 = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)
    _add_match(
        rec_repo=ctrl.recordings_repo,
        analysis_repo=ctrl.analyses_repo,
        profile_repo=ctrl.profile_repo,
        updater=ctrl.profile_updater,
        tmp_path=paths.recordings_dir,
        idx=1,
        when=t0,
        codes=["MECH_WIDE_EXPOSE"],
        mech=62.0,
        tac=64.0,
        map_name="Ascent",
    )
    r2 = _add_match(
        rec_repo=ctrl.recordings_repo,
        analysis_repo=ctrl.analyses_repo,
        profile_repo=ctrl.profile_repo,
        updater=ctrl.profile_updater,
        tmp_path=paths.recordings_dir,
        idx=2,
        when=t0 + timedelta(days=1),
        codes=["MECH_WIDE_EXPOSE"],
        mech=74.0,
        tac=76.0,
        map_name="Bind",
    )
    ctrl.workspace_repo.add_training_item(
        TrainingPlanItem(
            report_id=r2.id,
            title="Angle Isolation Drill",
            category="mechanical",
            drill_description="Clear one angle at a time.",
            completed=True,
        )
    )
    wav_path = paths.audio_dir / "debrief.wav"
    wav_path.write_bytes(b"RIFF" + b"\x00" * 60)
    ctrl.audio_repo.save(
        CoachingAudioAsset(
            report_id=r2.id,
            voice_name="Orus",
            model_used="gemini-3.8-flash-tts",
            file_path=str(wav_path),
            duration_seconds=1.2,
            script_text="Clean drill work.",
        )
    )

    win = SentinelMainWindow(ctrl)
    qtbot.addWidget(win)
    win.navigate_to("match_analysis", r2.recording_id)

    ma_page = win._pages["match_analysis"]
    assert isinstance(ma_page, MatchAnalysisPage)
    tl = ma_page.timeline_widget
    assert tl.events_list.count() >= 1

    # Clicking marker jumps video timeline to its timestamp and emits voice explanation signal
    captured: list[tuple[str, str]] = []
    tl.speak_observation_requested.connect(lambda script, lbl: captured.append((script, lbl)))
    tl.events_list.setCurrentRow(0)
    assert tl.play_obs_voice_btn.isEnabled()
    tl.play_obs_voice_btn.click()
    assert len(captured) == 1

    # Check Profile Analytics charts populated
    win.navigate_to("player_profile")
    pp_page = win._pages["player_profile"]
    assert isinstance(pp_page, PlayerProfilePage)
    assert len(pp_page.dual_trend_chart._series) == 2
    assert len(pp_page.weakness_freq_chart._items) >= 1
    assert len(pp_page.map_perf_chart._items) == 2
    assert len(pp_page.training_agent_chart._items) >= 1

    # Delete all stored player history & generated audio while keeping raw MP4s intact!
    summary = ctrl.delete_all_player_history(delete_recordings=False)
    assert summary["reports_deleted"] == 2
    assert summary["audio_deleted"] >= 1
    assert not wav_path.exists()
    assert ctrl.list_reports() == []
    assert len(ctrl.list_recordings()) == 2
    assert (paths.recordings_dir / "raw_1.mp4").is_file()
    assert (paths.recordings_dir / "raw_2.mp4").is_file()
    assert pp_page.kpi_overall.value_label.text() == "No supporting data"

    win.close()
