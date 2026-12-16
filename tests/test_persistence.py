"""Tests for SQLite database migrations, foreign keys, and repository CRUD."""

from __future__ import annotations

from pathlib import Path

from sentinel_ai.persistence import (
    AnalysisRepository,
    AudioRepository,
    CoachingAudioAsset,
    CoachingQAEntry,
    CoachingRecommendation,
    CoachingWorkspaceRepository,
    DatabaseManager,
    MatchAnalysisReport,
    MistakeEvidence,
    PlayerSkillSnapshot,
    ProfileRepository,
    RecordingRepository,
    RecordingSession,
    RecurringWeakness,
    RoundSummary,
    SkillScores,
    TokenUsageSummary,
    TrainingPlanItem,
)


def _make_recording(tmp_path: Path, title: str = "Ascent Competitive") -> RecordingSession:
    return RecordingSession(
        title=title,
        file_path=str(tmp_path / "match_01.mp4"),
        source_name="Primary Display (1920x1080)",
        quality_preset="balanced",
        duration_seconds=1842.5,
        width=1920,
        height=1080,
        fps=30,
        file_size_bytes=512_000_000,
        status="recorded",
    )


def _make_report(recording_id: str) -> MatchAnalysisReport:
    return MatchAnalysisReport(
        recording_id=recording_id,
        model_used="gemini-4-hydrogen",
        map_name="Ascent",
        agent_name="Omen",
        agent_role="Controller",
        match_outcome="loss",
        scoreline="11-13",
        overall_rating=68.5,
        executive_summary=(
            "Solid smoke timings on A executes, but mid-round dry-peeks cost 3 key rounds."
        ),
        mechanical_summary=(
            "Crosshair placement stays head-level on A Main; slight crouch-spray habit past 20m."
        ),
        tactical_summary=(
            "Paranoia unused in two B Main retakes where teammate entry died untraded."
        ),
        economy_summary="Forced Sheriff on Round 4 broke team full-buy alignment for Round 5.",
        skill_scores=SkillScores(
            crosshair_placement=74.0,
            duel_mechanics=66.0,
            positioning=62.0,
            utility_usage=64.0,
            economy_management=58.0,
            map_awareness=72.0,
        ),
        round_summaries=[
            RoundSummary(
                round_number=4,
                side="defense",
                buy_type="half_buy",
                outcome="lost",
                key_events="Bought Sheriff+Light when team saved at 1800 credits.",
                notable_mistake_codes=["ECON_DESYNC_BUY"],
            )
        ],
        mistakes=[
            MistakeEvidence(
                round_number=7,
                timestamp_seconds=412.4,
                category="utility",
                mistake_code="TAC_DRY_PEEK",
                title="Dry-peeked Mid Market with Paranoia available",
                severity="high",
                visual_evidence=(
                    "Bottom HUD shows 1 Paranoia charge available at 06:52 while "
                    "player swings Mid Link without smoke/flash."
                ),
                impact_explanation=(
                    "Conceded first blood in a 5v5, forcing A anchor to rotate early."
                ),
                corrective_action=(
                    "Use Paranoia through Market wall or wait for teammate recon before swinging."
                ),
            )
        ],
        recommendations=[
            CoachingRecommendation(
                priority=1,
                title="Stop dry-peeking contested Mid angles with unused Paranoia",
                category="utility",
                drill_or_habit="Check bottom ability bar before every mid-round swing.",
                expected_impact="Higher first-duel survival rate on defense.",
                related_timestamps=[412.4],
            )
        ],
        spoken_script="Let's review your Ascent Omen match...",
        token_usage=TokenUsageSummary(input_tokens=45000, output_tokens=1800, total_tokens=46800),
    )


def test_database_migrations_are_idempotent(tmp_path: Path) -> None:
    db = DatabaseManager(tmp_path / "sentinel.db")
    v1 = db.initialize()
    v2 = db.initialize()
    assert v1 == 6
    assert v2 == 6

    with db.connect() as conn:
        fk = conn.execute("PRAGMA foreign_keys;").fetchone()[0]
        mode = conn.execute("PRAGMA journal_mode;").fetchone()[0]
    assert fk == 1
    assert mode.lower() == "wal"


def test_recording_and_report_cascade_persistence(tmp_path: Path) -> None:
    db = DatabaseManager(tmp_path / "sentinel.db")
    db.initialize()

    rec_repo = RecordingRepository(db)
    report_repo = AnalysisRepository(db)
    audio_repo = AudioRepository(db)

    rec = rec_repo.create(_make_recording(tmp_path))
    fetched = rec_repo.get(rec.id)
    assert fetched is not None
    assert fetched.title == "Ascent Competitive"

    rec_repo.update_status(rec.id, "analyzed")
    assert rec_repo.get(rec.id).status == "analyzed"

    report = report_repo.save_report(_make_report(rec.id))
    loaded_report = report_repo.get_report(report.id)
    assert loaded_report is not None
    assert loaded_report.map_name == "Ascent"
    assert len(loaded_report.mistakes) == 1
    assert loaded_report.mistakes[0].report_id == report.id
    assert loaded_report.token_usage.total_tokens == 46800

    latest = report_repo.get_latest_for_recording(rec.id)
    assert latest is not None and latest.id == report.id

    audio_repo.save(
        CoachingAudioAsset(
            report_id=report.id,
            voice_name="Orus",
            model_used="gemini-3.8-flash-tts",
            file_path=str(tmp_path / "coach.wav"),
            duration_seconds=42.0,
            script_text="Let's review your Ascent Omen match.",
        )
    )
    assert len(audio_repo.list_for_report(report.id)) == 1

    # Deleting the recording must cascade-delete its reports, mistakes, and audio rows.
    assert rec_repo.delete(rec.id) is True
    assert report_repo.get_report(report.id) is None
    assert audio_repo.list_for_report(report.id) == []


def test_player_profile_and_skill_snapshots(tmp_path: Path) -> None:
    db = DatabaseManager(tmp_path / "sentinel.db")
    db.initialize()

    rec_repo = RecordingRepository(db)
    report_repo = AnalysisRepository(db)
    profile_repo = ProfileRepository(db)

    profile = profile_repo.get_or_create_profile()
    assert profile.total_matches_analyzed == 0

    rec = rec_repo.create(_make_recording(tmp_path))
    report = report_repo.save_report(_make_report(rec.id))

    updated_profile = profile.model_copy(
        update={
            "player_tag": "AceSentinel#NA1",
            "primary_roles": ["Controller", "Sentinel"],
            "favorite_agents": ["Omen", "Cypher"],
            "current_skill_scores": report.skill_scores,
            "recurring_weaknesses": [
                RecurringWeakness(
                    mistake_code="TAC_DRY_PEEK",
                    title="Dry-Peeking With Unused Utility",
                    category="utility",
                    occurrences=3,
                    latest_prescription="Spend flash/smoke before swinging.",
                )
            ],
            "total_matches_analyzed": 1,
        }
    )
    profile_repo.save_profile(updated_profile)
    profile_repo.add_skill_snapshot(
        PlayerSkillSnapshot(report_id=report.id, scores=report.skill_scores)
    )

    reloaded = profile_repo.get_or_create_profile()
    assert reloaded.player_tag == "AceSentinel#NA1"
    assert reloaded.total_matches_analyzed == 1
    assert reloaded.recurring_weaknesses[0].occurrences == 3

    snapshots = profile_repo.list_skill_snapshots()
    assert len(snapshots) == 1
    assert snapshots[0].scores.crosshair_placement == 74.0


def test_coaching_workspace_training_plan_and_qa(tmp_path: Path) -> None:
    db = DatabaseManager(tmp_path / "sentinel.db")
    db.initialize()

    rec = RecordingRepository(db).create(_make_recording(tmp_path))
    report = AnalysisRepository(db).save_report(_make_report(rec.id))
    ws = CoachingWorkspaceRepository(db)

    drill = ws.add_training_item(
        TrainingPlanItem(
            report_id=report.id,
            title="Crosshair head-level check",
            category="mechanical",
            drill_description="10m Deathmatch Sheriff only",
            target_frequency="Before ranked queue",
        )
    )
    items = ws.list_training_items()
    assert len(items) == 1 and items[0].completed is False

    ws.set_training_item_completed(drill.id, True)
    assert ws.list_training_items()[0].completed is True

    qa = ws.add_qa_entry(
        CoachingQAEntry(
            report_id=report.id,
            question="Why did Round 7 go wrong?",
            answer="Paranoia was unused before swinging Mid Link.",
            source_mode="report_context",
        )
    )
    history = ws.list_qa_for_report(report.id)
    assert len(history) == 1 and history[0].id == qa.id

    assert ws.delete_training_item(drill.id) is True
    assert ws.list_training_items() == []
