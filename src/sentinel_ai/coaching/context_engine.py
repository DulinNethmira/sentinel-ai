"""CompetitiveContextEngine: prepares evidence-backed player context before coaching."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from sentinel_ai.coaching.rank_adaptive import RankGroupProfile, get_rank_group_profile
from sentinel_ai.persistence.models import (
    CompetitiveRankTier,
    DataSourceType,
    PlayerCompetitiveProfile,
    RankGroupKey,
    RiotConnectionState,
    VerificationStatus,
    utc_now,
)
from sentinel_ai.persistence.repositories import (
    AnalysisRepository,
    CoachingWorkspaceRepository,
    CompetitiveProfileRepository,
    ProfileRepository,
    RiotMatchRepository,
)
from sentinel_ai.profile.career_stats import CareerStatisticsSummary, CareerStatsCalculator
from sentinel_ai.profile.updater import DevelopmentReport, ProfileUpdater


@dataclass(frozen=True, slots=True)
class CompetitiveContextPackage:
    """Structured competitive player profile + data-quality package for coaching."""

    player_tag: str
    riot_id: str | None
    connection_state: RiotConnectionState
    rank_tier: CompetitiveRankTier
    rank_division: int | None
    rr: int | None
    peak_rank: CompetitiveRankTier | None
    rank_display: str
    rank_source: DataSourceType
    rank_verification_status: VerificationStatus
    rank_updated_at: datetime
    rank_group_key: RankGroupKey
    rank_group_profile: RankGroupProfile
    preferred_roles: list[str]
    primary_agents: list[str]
    most_played_agents: list[str]
    most_played_maps: list[str]
    persistent_mechanical_weaknesses: list[str]
    persistent_tactical_weaknesses: list[str]
    consistent_strengths: list[str]
    recent_coaching_objectives: list[str]
    current_training_priorities: list[str]
    career_stats: CareerStatisticsSummary | None
    development_report: DevelopmentReport
    rank_staleness_warning: str | None
    sample_reliability_note: str
    reasoning_hierarchy: tuple[str, ...] = (
        "1. Observable gameplay evidence",
        "2. Actual match-specific information",
        "3. Repeated weaknesses from historical reviews",
        "4. Verified or user-provided competitive rank",
        "5. Available career statistics",
        "6. Rank-specific coaching priorities",
        "7. General VALORANT competitive knowledge",
    )
    policy_guardrail: str = (
        "Hidden MMR, unofficial ELO, lobby rank estimates, and opponent scouting are strictly "
        "prohibited and never included."
    )
    notes: list[str] = field(default_factory=list)

    def to_prompt_block(self) -> str:
        """Render a concise, factual prompt block for Gemini post-match coaching."""
        mech_w = ", ".join(self.persistent_mechanical_weaknesses) or "None confirmed across matches"
        tac_w = ", ".join(self.persistent_tactical_weaknesses) or "None confirmed across matches"
        strengths = ", ".join(self.consistent_strengths) or "Still gathering multi-match baseline"
        priorities = "; ".join(self.current_training_priorities[:4])
        agents = ", ".join(self.most_played_agents or self.primary_agents) or "Not yet established"
        maps = ", ".join(self.most_played_maps) or "Not yet established"

        career_line = "No official Riot match stats synced."
        if self.career_stats and self.career_stats.sample_count > 0:
            wr = (
                f"{self.career_stats.win_rate:.1f}% WR"
                if self.career_stats.win_rate is not None
                else "WR n/a"
            )
            kd = (
                f"{self.career_stats.kd_ratio:.2f} K/D"
                if self.career_stats.kd_ratio is not None
                else "K/D n/a"
            )
            career_line = (
                f"{self.career_stats.sample_count} {self.career_stats.queue_filter} match(es) "
                f"({self.career_stats.source_label}): {wr}, {kd}."
            )

        stale_line = (
            f"Rank freshness warning: {self.rank_staleness_warning}"
            if self.rank_staleness_warning
            else "Rank freshness: recently updated."
        )

        return (
            "PLAYER COMPETITIVE CONTEXT (Respect Reasoning Hierarchy — Gameplay Footage Wins):\n"
            f"- Competitive Level: {self.rank_display} | Bracket: "
            f"{self.rank_group_profile.display_name} "
            f"(Source: {self.rank_source}, Verification: {self.rank_verification_status})\n"
            f"- {stale_line}\n"
            f"- Data Quality: {self.sample_reliability_note}\n"
            f"- Roles/Agents/Maps: Roles={', '.join(self.preferred_roles) or 'Not specified'} | "
            f"Agents={agents} | Maps={maps}\n"
            f"- Available Career Stats: {career_line}\n"
            f"- Persistent Mechanical Weaknesses: {mech_w}\n"
            f"- Persistent Tactical Weaknesses: {tac_w}\n"
            f"- Consistent Multi-Match Strengths: {strengths}\n"
            f"- Rank-Adaptive Priorities: {priorities}\n"
            f"- Guardrail: {self.policy_guardrail}"
        )


class CompetitiveContextEngine:
    """Assembles honest competitive context with staleness & sample-size checks."""

    def __init__(
        self,
        *,
        comp_repo: CompetitiveProfileRepository,
        riot_match_repo: RiotMatchRepository,
        profile_repo: ProfileRepository,
        analysis_repo: AnalysisRepository,
        workspace_repo: CoachingWorkspaceRepository | None = None,
    ) -> None:
        self._comp_repo = comp_repo
        self._riot_match_repo = riot_match_repo
        self._profile_repo = profile_repo
        self._analysis_repo = analysis_repo
        self._workspace_repo = workspace_repo
        self._updater = ProfileUpdater(profile_repo, analysis_repo, workspace_repo)
        self._career_calc = CareerStatsCalculator()

    def build_context(
        self,
        *,
        profile_override: PlayerCompetitiveProfile | None = None,
        now: datetime | None = None,
    ) -> CompetitiveContextPackage:
        """Assemble the structured player context without inventing unverified metrics."""
        ref_now = now or utc_now()
        comp = profile_override or self._comp_repo.get_or_create()
        player_profile = self._profile_repo.get_or_create_profile()
        dev = self._updater.build_development_report()
        riot_matches = self._riot_match_repo.list_matches(puuid=comp.puuid, limit=200)
        ai_reports = self._analysis_repo.list_reports(limit=200)

        preferred_queue = (
            comp.preferred_queue
            if any(m.queue_id == comp.preferred_queue for m in riot_matches)
            else ("competitive" if riot_matches else "ai_visual_matches")
        )
        career = self._career_calc.compute(
            riot_matches=riot_matches,
            ai_reports=ai_reports,
            queue_filter=preferred_queue,  # type: ignore[arg-type]
        )

        group_profile = get_rank_group_profile(comp.current_rank)
        rank_display = format_rank_display(comp.current_rank, comp.rank_division, comp.rr)

        # Staleness detection (e.g., manual rank untouched for 28+ days)
        updated_at = (
            comp.rank_updated_at
            if comp.rank_updated_at.tzinfo
            else comp.rank_updated_at.replace(tzinfo=UTC)
        )
        age = ref_now - updated_at
        staleness_warning: str | None = None
        if comp.current_rank == "Unranked":
            staleness_warning = (
                "No competitive rank is currently configured; defaulting to foundational "
                "coaching emphasis unless match footage shows advanced habits."
            )
        elif comp.rank_source == "user_provided" and age >= timedelta(days=28):
            weeks = max(4, int(age.days // 7))
            staleness_warning = (
                f"Manually entered rank ({rank_display}) was last updated {weeks} weeks ago "
                "and may be outdated."
            )

        # Sample-size reliability note
        analyzed_cnt = dev.total_matches
        riot_cnt = len(riot_matches)
        if analyzed_cnt < 5 and riot_cnt < 5:
            reliability = (
                f"Small sample ({analyzed_cnt} AI match(es), {riot_cnt} official match(es)): "
                "do not treat available metrics as a complete representation of career play."
            )
        else:
            reliability = (
                f"Grounded in {analyzed_cnt} analyzed match review(s) and {riot_cnt} cached "
                "official match record(s)."
            )

        mech_weaknesses = [
            f"{w.title} ({w.occurrences}x)"
            for w in dev.repeated_mistakes
            if w.category == "mechanical"
        ]
        tac_weaknesses = [
            f"{w.title} ({w.occurrences}x)"
            for w in dev.repeated_mistakes
            if w.category != "mechanical"
        ]
        strengths = [f"{name} ({score:.0f}/100)" for name, score in dev.consistent_strengths]

        agents = [a.agent_name for a in career.most_played_agents[:4]] or list(
            comp.primary_agents or player_profile.favorite_agents
        )
        maps = [m.map_name for m in career.map_performance[:5]]

        objectives: list[str] = []
        if self._workspace_repo is not None:
            for item in self._workspace_repo.list_training_items():
                if not item.completed:
                    objectives.append(item.title)
                if len(objectives) >= 4:
                    break

        priorities = list(group_profile.coaching_priorities)
        if comp.improvement_goals.strip():
            priorities.insert(0, f"Player goal: {comp.improvement_goals.strip()}")

        notes: list[str] = []
        if comp.experience_level.strip():
            notes.append(f"Player experience note: {comp.experience_level.strip()}")
        if staleness_warning:
            notes.append(staleness_warning)

        return CompetitiveContextPackage(
            player_tag=player_profile.player_tag,
            riot_id=comp.riot_id,
            connection_state=comp.connection_state,
            rank_tier=comp.current_rank,
            rank_division=comp.rank_division,
            rr=comp.rr,
            peak_rank=comp.peak_rank,
            rank_display=rank_display,
            rank_source=comp.rank_source,
            rank_verification_status=comp.rank_verification_status,
            rank_updated_at=comp.rank_updated_at,
            rank_group_key=group_profile.group_key,
            rank_group_profile=group_profile,
            preferred_roles=list(comp.preferred_roles or player_profile.primary_roles),
            primary_agents=list(comp.primary_agents),
            most_played_agents=agents,
            most_played_maps=maps,
            persistent_mechanical_weaknesses=mech_weaknesses,
            persistent_tactical_weaknesses=tac_weaknesses,
            consistent_strengths=strengths,
            recent_coaching_objectives=objectives,
            current_training_priorities=priorities,
            career_stats=career,
            development_report=dev,
            rank_staleness_warning=staleness_warning,
            sample_reliability_note=reliability,
            notes=notes,
        )


def format_rank_display(
    tier: CompetitiveRankTier,
    division: int | None,
    rr: int | None,
) -> str:
    """Format rank tier, division, and optional RR cleanly without fabricating RR."""
    if tier in ("Unranked", "Radiant"):
        base = tier
    elif division is not None:
        base = f"{tier} {division}"
    else:
        base = tier
    if rr is not None:
        return f"{base} ({rr} RR)"
    return base
