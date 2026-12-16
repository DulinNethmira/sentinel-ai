"""Tests for the 20-pillar coaching curriculum, 6-part evaluation, routines, and development."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

from sentinel_ai.coaching import CoachingEngine
from sentinel_ai.knowledge import (
    COACHING_KNOWLEDGE_PILLARS,
    get_knowledge_pillar,
    search_knowledge_pillars,
)
from sentinel_ai.persistence import (
    AnalysisRepository,
    CoachingWorkspaceRepository,
    DatabaseManager,
    KnowledgeEntry,
    KnowledgeRepository,
    MatchAnalysisReport,
    MistakeEvidence,
    PlayerProfile,
    PlayerSkillSnapshot,
    ProfileRepository,
    RecordingRepository,
    RecordingSession,
    SkillScores,
    StructuredFinding,
    TrainingPlanItem,
)
from sentinel_ai.profile import ProfileUpdater


def test_twenty_coaching_pillars_and_custom_knowledge_repo(tmp_path: Path) -> None:
    assert len(COACHING_KNOWLEDGE_PILLARS) == 20
    for pillar in COACHING_KNOWLEDGE_PILLARS:
        assert pillar.source
        assert pillar.updated_at
        assert len(pillar.key_principles) >= 2

    assert get_knowledge_pillar("counter_strafing") is not None
    assert get_knowledge_pillar("mental_discipline") is not None
    matches = search_knowledge_pillars("crosshair head placement")
    assert matches[0].topic_key == "crosshair_placement"

    db = DatabaseManager(tmp_path / "kb.db")
    db.initialize()
    repo = KnowledgeRepository(db)

    note = repo.add_entry(
        KnowledgeEntry(
            topic_key="rotations",
            title="Ascent Market Smoke Timing",
            content="Smoke Market before teammates cross Mid Top.",
            source="Personal Coaching Note",
            entry_type="personal_note",
        )
    )
    entries = repo.list_entries(topic_key="rotations")
    assert len(entries) == 1 and entries[0].id == note.id
    assert repo.delete_entry(note.id) is True


def test_coaching_engine_prioritizes_top_three_six_part_findings_and_routines() -> None:
    mistakes = [
        MistakeEvidence(
            timestamp_seconds=120.0,
            category="utility",
            mistake_code="TAC_DRY_PEEK",
            title="Dry-peeked Mid Link with Paranoia",
            severity="critical",
            confidence=0.9,
            evidence_source="hud_readout",
            visual_evidence="Paranoia charge visible on bottom HUD during swing.",
            impact_explanation="Lost opening pick in 5v5.",
            corrective_action="Flash Mid Link before swinging.",
        ),
        MistakeEvidence(
            timestamp_seconds=240.0,
            category="mechanical",
            mistake_code="MECH_CROSSHAIR_LOW",
            title="Low crosshair clearing A Main",
            severity="high",
            confidence=0.85,
            evidence_source="screen_visual",
            visual_evidence="Crosshair aimed at waist level near A Main box.",
            impact_explanation="Forced vertical flick during duel.",
            corrective_action="Pre-aim box head marker before peeking.",
        ),
        MistakeEvidence(
            timestamp_seconds=360.0,
            category="economy",
            mistake_code="ECON_DESYNC_BUY",
            title="Solo force-buy on eco round",
            severity="medium",
            confidence=0.88,
            evidence_source="hud_readout",
            visual_evidence="Bought Sheriff while 4 teammates saved at 1900.",
            impact_explanation="Delayed team rifle buy.",
            corrective_action="Save with team to hit 3,900+.",
        ),
        MistakeEvidence(
            timestamp_seconds=480.0,
            category="mechanical",
            mistake_code="MECH_CROUCH_SPRAY",
            title="Crouch spray at 25m",
            severity="low",
            confidence=0.55,
            evidence_source="uncertain",
            visual_evidence="Quick crouch animation at range.",
            impact_explanation="Reduced mobility during duel.",
            corrective_action="Burst-strafe at range.",
        ),
    ]
    report = MatchAnalysisReport(
        recording_id="rec_1",
        model_used="gemini-3.8-flash",
        map_name="Ascent",
        agent_name="Omen",
        agent_role="Controller",
        scoreline="10-13",
        executive_summary="Solid map control, held back by dry peeks and crosshair drift.",
        mechanical_summary="Crosshair drifted low on clears.",
        tactical_summary="Saved Paranoia too often.",
        economy_summary="One desynced buy on Round 4.",
        mistakes=mistakes,
        positive_decisions=[
            StructuredFinding(
                timestamp_seconds=65.0,
                category="utility",
                observation="Timely one-way smoke A Main",
                evidence="Dark Cover landed flush as barrier dropped.",
                why_it_matters="Stalled fast attacker hit.",
                confidence=0.92,
                suggested_improvement="Keep pairing with early sound watch.",
            )
        ],
    )
    profile = PlayerProfile()
    engine = CoachingEngine()
    summary = engine.evaluate_match(report, profile)

    # Prioritizes strictly top 3 most impactful weaknesses
    assert len(summary.top_weaknesses) == 3
    assert summary.top_weaknesses[0].what_happened != ""
    assert summary.top_weaknesses[0].mistake_or_good_decision != ""
    assert summary.top_weaknesses[0].why_it_mattered != ""
    assert summary.top_weaknesses[0].stronger_player_consideration != ""
    assert summary.top_weaknesses[0].what_to_practice != ""
    assert summary.top_weaknesses[0].timestamp_seconds == 120.0

    # Generates specific 7-field routines tailored to observed weaknesses
    assert len(summary.personalized_routines) == 3
    first_routine = summary.personalized_routines[0]
    assert first_routine.skill_being_trained
    assert "Dry-peeked Mid Link" in first_routine.reason_for_training
    assert first_routine.drill_description
    assert first_routine.time_allocation
    assert first_routine.difficulty in {"Beginner", "Intermediate", "Advanced"}
    assert first_routine.expected_learning_objective
    assert first_routine.progress_evaluation


def test_development_system_requires_multi_match_evidence_before_claiming_improvement(
    tmp_path: Path,
) -> None:
    db = DatabaseManager(tmp_path / "dev.db")
    db.initialize()
    rec_repo = RecordingRepository(db)
    analysis_repo = AnalysisRepository(db)
    profile_repo = ProfileRepository(db)
    ws_repo = CoachingWorkspaceRepository(db)

    updater = ProfileUpdater(profile_repo, analysis_repo, ws_repo)
    base_time = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)

    # Single match must NOT claim sustained improvement or repeated habit
    rec0 = rec_repo.create(
        RecordingSession(title="M1", file_path=str(tmp_path / "m1.mp4"), source_name="Display")
    )
    rep0 = analysis_repo.save_report(
        MatchAnalysisReport(
            recording_id=rec0.id,
            model_used="gemini-3.8-flash",
            map_name="Ascent",
            agent_name="Omen",
            agent_role="Controller",
            executive_summary="Match 1",
            mechanical_summary="Mech",
            tactical_summary="Tac",
            economy_summary="Econ",
            skill_scores=SkillScores(
                crosshair_placement=60.0,
                duel_mechanics=62.0,
                positioning=64.0,
                utility_usage=60.0,
                economy_management=65.0,
                map_awareness=60.0,
            ),
            mistakes=[
                MistakeEvidence(
                    timestamp_seconds=90.0,
                    category="utility",
                    mistake_code="TAC_DRY_PEEK",
                    title="Dry peek",
                    severity="high",
                    visual_evidence="HUD charge unused.",
                    impact_explanation="Opening death.",
                    corrective_action="Use flash.",
                )
            ],
            created_at=base_time,
        )
    )
    profile_repo.add_skill_snapshot(
        PlayerSkillSnapshot(report_id=rep0.id, recorded_at=base_time, scores=rep0.skill_scores)
    )
    updater.apply_report(rep0)

    dev_single = updater.build_development_report()
    assert dev_single.total_matches == 1
    assert dev_single.repeated_mistakes == []
    assert "at least 3 analyzed matches" in dev_single.confirmed_improvements[0]

    # Add 3 more matches showing sustained +14 crosshair improvement and repeated TAC_DRY_PEEK
    for idx, ch_score in enumerate((62.0, 74.0, 78.0), start=2):
        t = base_time + timedelta(days=idx)
        rec = rec_repo.create(
            RecordingSession(
                title=f"M{idx}", file_path=str(tmp_path / f"m{idx}.mp4"), source_name="Display"
            )
        )
        rep = analysis_repo.save_report(
            MatchAnalysisReport(
                recording_id=rec.id,
                model_used="gemini-3.8-flash",
                map_name="Ascent" if idx < 4 else "Bind",
                agent_name="Omen",
                agent_role="Controller",
                executive_summary=f"Match {idx}",
                mechanical_summary="Mech",
                tactical_summary="Tac",
                economy_summary="Econ",
                skill_scores=SkillScores(
                    crosshair_placement=ch_score,
                    duel_mechanics=68.0,
                    positioning=72.0,
                    utility_usage=74.0,
                    economy_management=75.0,
                    map_awareness=72.0,
                ),
                mistakes=[
                    MistakeEvidence(
                        timestamp_seconds=100.0,
                        category="utility",
                        mistake_code="TAC_DRY_PEEK",
                        title="Dry peek",
                        severity="high",
                        visual_evidence="HUD charge unused.",
                        impact_explanation="Opening death.",
                        corrective_action="Use flash.",
                    )
                ],
                created_at=t,
            )
        )
        profile_repo.add_skill_snapshot(
            PlayerSkillSnapshot(report_id=rep.id, recorded_at=t, scores=rep.skill_scores)
        )
        updater.apply_report(rep)

    drill = ws_repo.add_training_item(
        TrainingPlanItem(
            title="Sheriff DM",
            category="mechanical",
            drill_description="2 Sheriff DMs",
            completed=True,
        )
    )
    assert drill.completed is True

    dev_multi = updater.build_development_report()
    assert dev_multi.total_matches >= 4
    assert len(dev_multi.repeated_mistakes) == 1
    assert dev_multi.repeated_mistakes[0].occurrences >= 2
    assert any("Crosshair Placement improved" in msg for msg in dev_multi.confirmed_improvements)
    assert any(row.scope_name == "Ascent" for row in dev_multi.weaknesses_by_map)
    assert any(row.scope_name == "Omen" for row in dev_multi.weaknesses_by_agent)
    assert dev_multi.training_completed == 1
