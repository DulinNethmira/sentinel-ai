"""Longitudinal player profile and evidence-gated development system."""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass

from sentinel_ai.persistence.models import (
    AgentRole,
    MatchAnalysisReport,
    MistakeEvidence,
    PlayerProfile,
    PlayerSkillSnapshot,
    RecurringWeakness,
    SkillScores,
    TrainingPlanItem,
)
from sentinel_ai.persistence.repositories import (
    AnalysisRepository,
    CoachingWorkspaceRepository,
    ProfileRepository,
)


@dataclass(frozen=True, slots=True)
class ScopedWeaknessRow:
    """Weakness frequency scoped to a specific map or agent."""

    scope_name: str
    mistake_code: str
    title: str
    occurrences: int
    latest_prescription: str


@dataclass(frozen=True, slots=True)
class DevelopmentReport:
    """Multi-match personal development report (never infers growth from 1 isolated event)."""

    total_matches: int
    repeated_mistakes: list[RecurringWeakness]
    single_match_observations: list[RecurringWeakness]
    consistent_strengths: list[tuple[str, float]]
    confirmed_improvements: list[str]
    weaknesses_by_map: list[ScopedWeaknessRow]
    weaknesses_by_agent: list[ScopedWeaknessRow]
    mechanical_score: float | None
    mechanical_delta: float | None
    mechanical_note: str
    tactical_score: float | None
    tactical_delta: float | None
    tactical_note: str
    training_completed: int
    training_pending: int
    recent_completed_drills: list[TrainingPlanItem]


class ProfileUpdater:
    """Recomputes longitudinal skill trends and multi-match development from SQLite."""

    def __init__(
        self,
        profile_repo: ProfileRepository,
        analysis_repo: AnalysisRepository,
        workspace_repo: CoachingWorkspaceRepository | None = None,
    ) -> None:
        self._profile_repo = profile_repo
        self._analysis_repo = analysis_repo
        self._workspace_repo = workspace_repo

    def apply_report(self, report: MatchAnalysisReport) -> PlayerProfile:
        """Record a snapshot for ``report`` and recompute profile aggregates from SQLite."""
        existing_ids = {s.report_id for s in self._profile_repo.list_skill_snapshots(limit=1000)}
        if report.id not in existing_ids:
            self._profile_repo.add_skill_snapshot(
                PlayerSkillSnapshot(
                    report_id=report.id,
                    recorded_at=report.created_at,
                    scores=report.skill_scores,
                )
            )

        reports = self._analysis_repo.list_reports(limit=500)
        profile = self._profile_repo.get_or_create_profile()
        count = len(reports)
        if count == 0:
            return profile

        avg_scores = SkillScores(
            crosshair_placement=round(
                sum(r.skill_scores.crosshair_placement for r in reports) / count, 2
            ),
            duel_mechanics=round(sum(r.skill_scores.duel_mechanics for r in reports) / count, 2),
            positioning=round(sum(r.skill_scores.positioning for r in reports) / count, 2),
            utility_usage=round(sum(r.skill_scores.utility_usage for r in reports) / count, 2),
            economy_management=round(
                sum(r.skill_scores.economy_management for r in reports) / count, 2
            ),
            map_awareness=round(sum(r.skill_scores.map_awareness for r in reports) / count, 2),
        )

        by_code: dict[str, list[tuple[MatchAnalysisReport, MistakeEvidence]]] = defaultdict(list)
        agent_counts: Counter[str] = Counter()
        role_counts: Counter[AgentRole] = Counter()

        for rep in reports:
            if rep.agent_name != "Unknown":
                agent_counts[rep.agent_name] += 1
            if rep.agent_role != "Unknown":
                role_counts[rep.agent_role] += 1
            for mistake in rep.mistakes:
                by_code[mistake.mistake_code].append((rep, mistake))

        weaknesses: list[RecurringWeakness] = []
        for code, items in by_code.items():
            latest_rep, latest_mistake = max(items, key=lambda pair: pair[0].created_at)
            distinct_matches = len({rep.id for rep, _ in items})
            weaknesses.append(
                RecurringWeakness(
                    mistake_code=code,
                    title=latest_mistake.title,
                    category=latest_mistake.category,
                    occurrences=distinct_matches,
                    last_seen_at=latest_rep.created_at,
                    latest_prescription=latest_mistake.corrective_action,
                )
            )
        weaknesses.sort(key=lambda w: (-w.occurrences, -w.last_seen_at.timestamp()))

        fav_agents = (
            [name for name, _ in agent_counts.most_common(5)]
            if agent_counts
            else profile.favorite_agents
        )
        prim_roles = (
            [role for role, _ in role_counts.most_common(2)]
            if role_counts
            else profile.primary_roles
        )

        updated = profile.model_copy(
            update={
                "current_skill_scores": avg_scores,
                "recurring_weaknesses": weaknesses[:12],
                "favorite_agents": fav_agents,
                "primary_roles": prim_roles,
                "total_matches_analyzed": count,
            }
        )
        return self._profile_repo.save_profile(updated)

    def build_development_report(self) -> DevelopmentReport:
        """Compute multi-match development metrics without fabricating trends from 1 match."""
        profile = self._profile_repo.get_or_create_profile()
        reports = self._analysis_repo.list_reports(limit=500)
        snapshots = self._profile_repo.list_skill_snapshots(limit=500)
        training_items = (
            self._workspace_repo.list_training_items() if self._workspace_repo else []
        )
        completed_drills = [item for item in training_items if item.completed]
        pending_drills = [item for item in training_items if not item.completed]

        count = len(reports)
        repeated = [w for w in profile.recurring_weaknesses if w.occurrences >= 2]
        single_obs = [w for w in profile.recurring_weaknesses if w.occurrences < 2]

        # Weaknesses grouped by Map and Agent
        map_buckets: dict[tuple[str, str], list[MistakeEvidence]] = defaultdict(list)
        agent_buckets: dict[tuple[str, str], list[MistakeEvidence]] = defaultdict(list)
        for rep in reports:
            for m in rep.mistakes:
                if rep.map_name != "Unknown":
                    map_buckets[(rep.map_name, m.mistake_code)].append(m)
                if rep.agent_name != "Unknown":
                    agent_buckets[(rep.agent_name, m.mistake_code)].append(m)

        map_rows = [
            ScopedWeaknessRow(
                scope_name=map_name,
                mistake_code=code,
                title=items[-1].title,
                occurrences=len(items),
                latest_prescription=items[-1].corrective_action,
            )
            for (map_name, code), items in sorted(
                map_buckets.items(), key=lambda kv: (-len(kv[1]), kv[0][0])
            )
        ]
        agent_rows = [
            ScopedWeaknessRow(
                scope_name=agent_name,
                mistake_code=code,
                title=items[-1].title,
                occurrences=len(items),
                latest_prescription=items[-1].corrective_action,
            )
            for (agent_name, code), items in sorted(
                agent_buckets.items(), key=lambda kv: (-len(kv[1]), kv[0][0])
            )
        ]

        if count == 0:
            return DevelopmentReport(
                total_matches=0,
                repeated_mistakes=[],
                single_match_observations=[],
                consistent_strengths=[],
                confirmed_improvements=[
                    "No analyzed matches yet. Analyze at least 3 matches to verify sustained "
                    "improvements across multiple games."
                ],
                weaknesses_by_map=[],
                weaknesses_by_agent=[],
                mechanical_score=None,
                mechanical_delta=None,
                mechanical_note="No supporting data yet.",
                tactical_score=None,
                tactical_delta=None,
                tactical_note="No supporting data yet.",
                training_completed=len(completed_drills),
                training_pending=len(pending_drills),
                recent_completed_drills=completed_drills[:6],
            )

        # Dimension averages & consistent strengths (require >= 2 matches)
        dims = [
            (
                "Crosshair Placement",
                sum(r.skill_scores.crosshair_placement for r in reports) / count,
            ),
            ("Duel Mechanics", sum(r.skill_scores.duel_mechanics for r in reports) / count),
            ("Positioning", sum(r.skill_scores.positioning for r in reports) / count),
            ("Utility Usage", sum(r.skill_scores.utility_usage for r in reports) / count),
            (
                "Economy Management",
                sum(r.skill_scores.economy_management for r in reports) / count,
            ),
            ("Map Awareness", sum(r.skill_scores.map_awareness for r in reports) / count),
        ]
        consistent_strengths = (
            [(name, round(val, 1)) for name, val in dims if val >= 70.0]
            if count >= 2
            else []
        )
        consistent_strengths.sort(key=lambda pair: -pair[1])

        mech_series = [
            (s.scores.crosshair_placement + s.scores.duel_mechanics) / 2.0 for s in snapshots
        ]
        tac_series = [
            (
                s.scores.positioning
                + s.scores.utility_usage
                + s.scores.economy_management
                + s.scores.map_awareness
            )
            / 4.0
            for s in snapshots
        ]

        mech_avg = round(sum(mech_series) / len(mech_series), 1) if mech_series else None
        tac_avg = round(sum(tac_series) / len(tac_series), 1) if tac_series else None

        # Multi-match improvement rule: NEVER conclude improvement from < 3 matches!
        confirmed_improvements: list[str] = []
        mech_delta: float | None = None
        tac_delta: float | None = None

        if len(snapshots) < 3:
            confirmed_improvements.append(
                f"Need at least 3 analyzed matches ({len(snapshots)}/3 recorded) before confirming "
                "improvement. Isolated single-match fluctuations are not treated as development."
            )
            mech_note = "Baseline forming — need 3+ matches for trend delta."
            tac_note = "Baseline forming — need 3+ matches for trend delta."
        else:
            mid = len(snapshots) // 2
            earlier_mech = sum(mech_series[:mid]) / mid
            recent_mech = sum(mech_series[mid:]) / (len(mech_series) - mid)
            mech_delta = round(recent_mech - earlier_mech, 1)

            earlier_tac = sum(tac_series[:mid]) / mid
            recent_tac = sum(tac_series[mid:]) / (len(tac_series) - mid)
            tac_delta = round(recent_tac - earlier_tac, 1)

            mech_note = (
                f"{mech_delta:+.1f} vs earlier matches"
                if abs(mech_delta) >= 2.0
                else "Stable across analyzed matches"
            )
            tac_note = (
                f"{tac_delta:+.1f} vs earlier matches"
                if abs(tac_delta) >= 2.0
                else "Stable across analyzed matches"
            )

            # Check per-dimension sustained improvements (delta >= +4.0 across multi-match split)
            dim_extractors = [
                ("Crosshair Placement", lambda s: s.scores.crosshair_placement),
                ("Duel Mechanics", lambda s: s.scores.duel_mechanics),
                ("Positioning", lambda s: s.scores.positioning),
                ("Utility Usage", lambda s: s.scores.utility_usage),
                ("Economy Management", lambda s: s.scores.economy_management),
                ("Map Awareness", lambda s: s.scores.map_awareness),
            ]
            for label, getter in dim_extractors:
                early_v = sum(getter(s) for s in snapshots[:mid]) / mid
                recent_v = sum(getter(s) for s in snapshots[mid:]) / (len(snapshots) - mid)
                diff = recent_v - early_v
                if diff >= 4.0:
                    confirmed_improvements.append(
                        f"{label} improved by +{diff:.1f} pts across recent matches "
                        f"({early_v:.1f} -> {recent_v:.1f})."
                    )
            if not confirmed_improvements:
                confirmed_improvements.append(
                    "Metrics are steady across recent matches; continue targeted drills for "
                    "measurable gains."
                )

        return DevelopmentReport(
            total_matches=count,
            repeated_mistakes=repeated,
            single_match_observations=single_obs,
            consistent_strengths=consistent_strengths,
            confirmed_improvements=confirmed_improvements,
            weaknesses_by_map=map_rows,
            weaknesses_by_agent=agent_rows,
            mechanical_score=mech_avg,
            mechanical_delta=mech_delta,
            mechanical_note=mech_note,
            tactical_score=tac_avg,
            tactical_delta=tac_delta,
            tactical_note=tac_note,
            training_completed=len(completed_drills),
            training_pending=len(pending_drills),
            recent_completed_drills=completed_drills[:6],
        )
