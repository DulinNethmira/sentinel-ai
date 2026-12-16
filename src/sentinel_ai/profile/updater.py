"""Longitudinal player profile and evidence-gated development system."""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from typing import Literal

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


WeaknessTrendStatus = Literal["improving", "unchanged", "worsening", "inconclusive"]


@dataclass(frozen=True, slots=True)
class WeaknessTrendEntry:
    """Longitudinal comparison showing whether an observed weakness is improving or worsening."""

    mistake_code: str
    title: str
    category: str
    status: WeaknessTrendStatus
    earlier_count: int
    recent_count: int
    occurrences: int
    summary: str


@dataclass(frozen=True, slots=True)
class MatchComparisonSummary:
    """Structured comparison between a match report and previously recorded matches."""

    has_previous: bool
    previous_report_id: str | None
    previous_label: str
    overall_delta: float | None
    mechanical_delta: float | None
    tactical_delta: float | None
    crosshair_delta: float | None
    positioning_delta: float | None
    utility_delta: float | None
    summary_text: str
    weakness_trends: list[WeaknessTrendEntry] = field(default_factory=list)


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
    weakness_trends: list[WeaknessTrendEntry] = field(default_factory=list)
    series_mechanical_tactical: list[tuple[str, float, float]] = field(default_factory=list)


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
                weakness_trends=[],
                series_mechanical_tactical=[],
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
            weakness_trends=self.compute_weakness_trends(reports=reports),
            series_mechanical_tactical=[
                (
                    f"M{idx} · {snap.recorded_at.strftime('%b %d')}",
                    round(m_val, 1),
                    round(t_val, 1),
                )
                for idx, (snap, m_val, t_val) in enumerate(
                    zip(snapshots, mech_series, tac_series, strict=False), start=1
                )
            ],
        )

    def compute_weakness_trends(
        self,
        *,
        reports: list[MatchAnalysisReport] | None = None,
    ) -> list[WeaknessTrendEntry]:
        """Classify repeated weaknesses as improving, unchanged, worsening, or inconclusive."""
        source_reports = (
            reports if reports is not None else self._analysis_repo.list_reports(limit=500)
        )
        if not source_reports:
            return []

        chronological = sorted(source_reports, key=lambda r: r.created_at)
        n = len(chronological)
        mid = n // 2
        earlier = chronological[:mid]
        recent = chronological[mid:]

        earlier_counts: Counter[str] = Counter()
        recent_counts: Counter[str] = Counter()
        total_counts: Counter[str] = Counter()
        meta_map: dict[str, tuple[str, str]] = {}

        for rep in chronological:
            codes_in_match = {m.mistake_code for m in rep.mistakes}
            for m in rep.mistakes:
                meta_map[m.mistake_code] = (m.title, m.category)
            for code in codes_in_match:
                total_counts[code] += 1
                if rep in earlier:
                    earlier_counts[code] += 1
                else:
                    recent_counts[code] += 1

        trends: list[WeaknessTrendEntry] = []
        for code, occ in sorted(total_counts.items(), key=lambda kv: (-kv[1], kv[0])):
            title, cat = meta_map[code]
            e_cnt = earlier_counts[code]
            r_cnt = recent_counts[code]

            if n < 3 or occ < 2:
                status: WeaknessTrendStatus = "inconclusive"
                summary = (
                    f"Inconclusive due to insufficient evidence ({occ} match out of {n}; "
                    "need 3+ analyzed matches and repeated sightings)."
                )
            else:
                e_rate = e_cnt / max(1, len(earlier))
                r_rate = r_cnt / max(1, len(recent))
                if r_cnt == 0 and e_cnt >= 2:
                    status = "improving"
                    summary = (
                        f"Improving: seen in {e_cnt}/{len(earlier)} earlier matches, "
                        f"0/{len(recent)} recent."
                    )
                elif e_rate > 0 and r_rate <= e_rate * 0.6:
                    status = "improving"
                    summary = (
                        f"Improving: dropped from {e_cnt}/{len(earlier)} earlier matches to "
                        f"{r_cnt}/{len(recent)} recent."
                    )
                elif r_rate >= max(0.5, e_rate * 1.4) and r_cnt > e_cnt:
                    status = "worsening"
                    summary = (
                        f"Getting worse: climbed from {e_cnt}/{len(earlier)} earlier matches to "
                        f"{r_cnt}/{len(recent)} recent."
                    )
                else:
                    status = "unchanged"
                    summary = (
                        f"Unchanged: persistent in {e_cnt}/{len(earlier)} earlier vs "
                        f"{r_cnt}/{len(recent)} recent matches."
                    )
            trends.append(
                WeaknessTrendEntry(
                    mistake_code=code,
                    title=title,
                    category=cat,
                    status=status,
                    earlier_count=e_cnt,
                    recent_count=r_cnt,
                    occurrences=occ,
                    summary=summary,
                )
            )
        return trends

    def compare_with_previous_match(
        self, report: MatchAnalysisReport
    ) -> MatchComparisonSummary:
        """Compare ``report`` against immediately preceding match report and trends."""
        reports = self._analysis_repo.list_reports(limit=100)
        chronological = sorted(reports, key=lambda r: r.created_at)
        trends = self.compute_weakness_trends(reports=chronological)

        prev: MatchAnalysisReport | None = None
        for idx, candidate in enumerate(chronological):
            if candidate.id == report.id:
                if idx > 0:
                    prev = chronological[idx - 1]
                break
        if prev is None:
            earlier = [
                r
                for r in chronological
                if r.id != report.id and r.created_at < report.created_at
            ]
            if earlier:
                prev = earlier[-1]

        if prev is None:
            return MatchComparisonSummary(
                has_previous=False,
                previous_report_id=None,
                previous_label="No previous match analyzed",
                overall_delta=None,
                mechanical_delta=None,
                tactical_delta=None,
                crosshair_delta=None,
                positioning_delta=None,
                utility_delta=None,
                summary_text=(
                    "First analyzed match on record. Future reviews will compare against this "
                    "baseline."
                ),
                weakness_trends=trends,
            )

        curr_mech = (
            report.skill_scores.crosshair_placement + report.skill_scores.duel_mechanics
        ) / 2.0
        prev_mech = (prev.skill_scores.crosshair_placement + prev.skill_scores.duel_mechanics) / 2.0
        curr_tac = (
            report.skill_scores.positioning
            + report.skill_scores.utility_usage
            + report.skill_scores.economy_management
            + report.skill_scores.map_awareness
        ) / 4.0
        prev_tac = (
            prev.skill_scores.positioning
            + prev.skill_scores.utility_usage
            + prev.skill_scores.economy_management
            + prev.skill_scores.map_awareness
        ) / 4.0

        ov_d = round(report.overall_rating - prev.overall_rating, 1)
        m_d = round(curr_mech - prev_mech, 1)
        t_d = round(curr_tac - prev_tac, 1)
        ch_d = round(
            report.skill_scores.crosshair_placement - prev.skill_scores.crosshair_placement, 1
        )
        pos_d = round(report.skill_scores.positioning - prev.skill_scores.positioning, 1)
        util_d = round(report.skill_scores.utility_usage - prev.skill_scores.utility_usage, 1)

        prev_label = f"{prev.map_name} · {prev.agent_name} ({prev.scoreline})"
        summary_text = (
            f"Vs previous match ({prev_label}): App Score {ov_d:+.1f}, "
            f"Mechanical {m_d:+.1f}, Tactical {t_d:+.1f}, Crosshair {ch_d:+.1f}, "
            f"Positioning {pos_d:+.1f}, Utility {util_d:+.1f}."
        )
        return MatchComparisonSummary(
            has_previous=True,
            previous_report_id=prev.id,
            previous_label=prev_label,
            overall_delta=ov_d,
            mechanical_delta=m_d,
            tactical_delta=t_d,
            crosshair_delta=ch_d,
            positioning_delta=pos_d,
            utility_delta=util_d,
            summary_text=summary_text,
            weakness_trends=trends,
        )
