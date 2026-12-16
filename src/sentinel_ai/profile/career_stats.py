"""Queue-separated career statistics calculator with explicit formula & source transparency."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal

from sentinel_ai.persistence.models import MatchAnalysisReport, RiotMatchRecord

CareerQueueFilter = Literal[
    "competitive",
    "unrated",
    "swiftplay",
    "deathmatch",
    "ai_visual_matches",
]


@dataclass(frozen=True, slots=True)
class AgentCareerStats:
    """Per-agent career metrics computed strictly from matches in the selected queue."""

    agent_name: str
    matches: int
    wins: int
    losses: int
    win_rate: float | None
    kills: int
    deaths: int
    assists: int
    kd_ratio: float
    acs: float | None
    hs_percent: float | None
    adr: float | None
    source: str


@dataclass(frozen=True, slots=True)
class MapCareerStats:
    """Per-map career metrics computed strictly from matches in the selected queue."""

    map_name: str
    matches: int
    wins: int
    losses: int
    win_rate: float | None
    kd_ratio: float
    acs: float | None
    source: str


@dataclass(frozen=True, slots=True)
class CareerStatisticsSummary:
    """Transparent VALORANT career statistics summary with documented formulas."""

    queue_filter: CareerQueueFilter
    source_label: str
    sample_count: int
    decided_matches: int
    wins: int
    losses: int
    win_rate: float | None
    kills: int | None
    deaths: int | None
    assists: int | None
    kd_ratio: float | None
    acs: float | None
    acs_sample_count: int
    hs_percent: float | None
    hs_sample_count: int
    adr: float | None
    adr_sample_count: int
    window_start: datetime | None
    window_end: datetime | None
    coverage_notice: str
    recent_trend_note: str
    most_played_agents: list[AgentCareerStats] = field(default_factory=list)
    map_performance: list[MapCareerStats] = field(default_factory=list)
    formula_notes: dict[str, str] = field(default_factory=dict)


FORMULA_DOCUMENTATION: dict[str, str] = {
    "Win Rate": "wins / decided_matches * 100 (excluding undecided/incomplete matches).",
    "K/D Ratio": "total_kills / max(1, total_deaths) across matches with combat stats.",
    "ACS": "sum(match_score) / sum(rounds_played) across matches exposing both score & rounds.",
    "HS%": (
        "sum(headshots) / sum(headshots + bodyshots + legshots) * 100 where shot telemetry exists."
    ),
    "ADR": "sum(damage_dealt) / sum(rounds_played) where round damage telemetry exists.",
    "Queue Policy": "Competitive, Unrated, and AI Visual matches are never mixed into one average.",
    "MMR/ELO Policy": "Hidden MMR and unofficial ELO are never estimated or displayed.",
}


class CareerStatsCalculator:
    """Computes queue-separated career metrics from official Riot or AI-analyzed matches."""

    def compute(
        self,
        *,
        riot_matches: list[RiotMatchRecord],
        ai_reports: list[MatchAnalysisReport],
        queue_filter: CareerQueueFilter = "competitive",
    ) -> CareerStatisticsSummary:
        if queue_filter == "ai_visual_matches":
            return self._compute_from_ai_reports(ai_reports)
        filtered = [m for m in riot_matches if m.queue_id.lower() == queue_filter]
        return self._compute_from_riot_matches(filtered, queue_filter)

    def _compute_from_riot_matches(
        self,
        matches: list[RiotMatchRecord],
        queue_filter: CareerQueueFilter,
    ) -> CareerStatisticsSummary:
        n = len(matches)
        if n == 0:
            return CareerStatisticsSummary(
                queue_filter=queue_filter,
                source_label="Official Riot VAL-MATCH-V1",
                sample_count=0,
                decided_matches=0,
                wins=0,
                losses=0,
                win_rate=None,
                kills=None,
                deaths=None,
                assists=None,
                kd_ratio=None,
                acs=None,
                acs_sample_count=0,
                hs_percent=None,
                hs_sample_count=0,
                adr=None,
                adr_sample_count=0,
                window_start=None,
                window_end=None,
                coverage_notice=(
                    f"No official Riot '{queue_filter}' matches synchronized yet. "
                    "Only documented VAL-MATCH-V1 data is counted here."
                ),
                recent_trend_note="Insufficient official matches to evaluate recent trend.",
                formula_notes=FORMULA_DOCUMENTATION,
            )

        ordered = sorted(matches, key=lambda m: m.game_start_at)
        wins = sum(1 for m in ordered if m.team_won is True)
        losses = sum(1 for m in ordered if m.team_won is False)
        decided = wins + losses
        win_rate = round((wins / decided) * 100.0, 1) if decided > 0 else None

        kills = sum(m.kills for m in ordered)
        deaths = sum(m.deaths for m in ordered)
        assists = sum(m.assists for m in ordered)
        kd_ratio = round(kills / max(1, deaths), 2)

        acs_matches = [m for m in ordered if m.score is not None and m.rounds_played > 0]
        acs = (
            round(
                sum(m.score or 0 for m in acs_matches)
                / sum(m.rounds_played for m in acs_matches),
                1,
            )
            if acs_matches
            else None
        )

        hs_matches = [
            m
            for m in ordered
            if m.headshots is not None
            and m.bodyshots is not None
            and m.legshots is not None
            and ((m.headshots or 0) + (m.bodyshots or 0) + (m.legshots or 0)) > 0
        ]
        if hs_matches:
            total_hs = sum(m.headshots or 0 for m in hs_matches)
            total_hits = sum(
                (m.headshots or 0) + (m.bodyshots or 0) + (m.legshots or 0) for m in hs_matches
            )
            hs_percent = round((total_hs / total_hits) * 100.0, 1) if total_hits > 0 else None
        else:
            hs_percent = None

        adr_matches = [m for m in ordered if m.damage_dealt is not None and m.rounds_played > 0]
        adr = (
            round(
                sum(m.damage_dealt or 0 for m in adr_matches)
                / sum(m.rounds_played for m in adr_matches),
                1,
            )
            if adr_matches
            else None
        )

        by_agent: dict[str, list[RiotMatchRecord]] = defaultdict(list)
        by_map: dict[str, list[RiotMatchRecord]] = defaultdict(list)
        for m in ordered:
            by_agent[m.agent_name].append(m)
            by_map[m.map_name].append(m)

        agent_rows = _aggregate_agent_rows(by_agent, source="Official Riot VAL-MATCH-V1")
        map_rows = _aggregate_map_rows(by_map, source="Official Riot VAL-MATCH-V1")

        trend_note = _build_riot_trend_note(ordered, queue_filter)
        coverage = (
            f"Based on {n} synchronized '{queue_filter}' match(es) from VAL-MATCH-V1 "
            f"({ordered[0].game_start_at.strftime('%Y-%m-%d')} to "
            f"{ordered[-1].game_start_at.strftime('%Y-%m-%d')}); this reflects the available "
            "API history window rather than complete lifetime history."
        )

        return CareerStatisticsSummary(
            queue_filter=queue_filter,
            source_label="Official Riot VAL-MATCH-V1",
            sample_count=n,
            decided_matches=decided,
            wins=wins,
            losses=losses,
            win_rate=win_rate,
            kills=kills,
            deaths=deaths,
            assists=assists,
            kd_ratio=kd_ratio,
            acs=acs,
            acs_sample_count=len(acs_matches),
            hs_percent=hs_percent,
            hs_sample_count=len(hs_matches),
            adr=adr,
            adr_sample_count=len(adr_matches),
            window_start=ordered[0].game_start_at,
            window_end=ordered[-1].game_start_at,
            coverage_notice=coverage,
            recent_trend_note=trend_note,
            most_played_agents=agent_rows,
            map_performance=map_rows,
            formula_notes=FORMULA_DOCUMENTATION,
        )

    def _compute_from_ai_reports(
        self,
        reports: list[MatchAnalysisReport],
    ) -> CareerStatisticsSummary:
        n = len(reports)
        if n == 0:
            return CareerStatisticsSummary(
                queue_filter="ai_visual_matches",
                source_label="Local AI Visual Match Analysis (Unverified)",
                sample_count=0,
                decided_matches=0,
                wins=0,
                losses=0,
                win_rate=None,
                kills=None,
                deaths=None,
                assists=None,
                kd_ratio=None,
                acs=None,
                acs_sample_count=0,
                hs_percent=None,
                hs_sample_count=0,
                adr=None,
                adr_sample_count=0,
                window_start=None,
                window_end=None,
                coverage_notice="No locally analyzed VOD matches recorded yet.",
                recent_trend_note="Analyze completed recordings to view visual review trends.",
                formula_notes=FORMULA_DOCUMENTATION,
            )

        ordered = sorted(reports, key=lambda r: r.created_at)
        wins = sum(1 for r in ordered if r.match_outcome == "win")
        losses = sum(1 for r in ordered if r.match_outcome == "loss")
        decided = wins + losses
        win_rate = round((wins / decided) * 100.0, 1) if decided > 0 else None

        by_agent: dict[str, list[MatchAnalysisReport]] = defaultdict(list)
        by_map: dict[str, list[MatchAnalysisReport]] = defaultdict(list)
        for rep in ordered:
            if rep.agent_name != "Unknown":
                by_agent[rep.agent_name].append(rep)
            if rep.map_name != "Unknown":
                by_map[rep.map_name].append(rep)

        agent_rows = [
            AgentCareerStats(
                agent_name=name,
                matches=len(rows),
                wins=sum(1 for r in rows if r.match_outcome == "win"),
                losses=sum(1 for r in rows if r.match_outcome == "loss"),
                win_rate=_safe_rate(
                    sum(1 for r in rows if r.match_outcome == "win"),
                    sum(1 for r in rows if r.match_outcome in ("win", "loss")),
                ),
                kills=0,
                deaths=0,
                assists=0,
                kd_ratio=0.0,
                acs=None,
                hs_percent=None,
                adr=None,
                source="AI Visual Analysis (K/D not claimed without scoreboard telemetry)",
            )
            for name, rows in sorted(by_agent.items(), key=lambda kv: -len(kv[1]))
        ]
        map_rows = [
            MapCareerStats(
                map_name=name,
                matches=len(rows),
                wins=sum(1 for r in rows if r.match_outcome == "win"),
                losses=sum(1 for r in rows if r.match_outcome == "loss"),
                win_rate=_safe_rate(
                    sum(1 for r in rows if r.match_outcome == "win"),
                    sum(1 for r in rows if r.match_outcome in ("win", "loss")),
                ),
                kd_ratio=0.0,
                acs=None,
                source="AI Visual Analysis",
            )
            for name, rows in sorted(by_map.items(), key=lambda kv: -len(kv[1]))
        ]

        return CareerStatisticsSummary(
            queue_filter="ai_visual_matches",
            source_label="Local AI Visual Match Analysis (Not Official Riot API Data)",
            sample_count=n,
            decided_matches=decided,
            wins=wins,
            losses=losses,
            win_rate=win_rate,
            kills=None,
            deaths=None,
            assists=None,
            kd_ratio=None,
            acs=None,
            acs_sample_count=0,
            hs_percent=None,
            hs_sample_count=0,
            adr=None,
            adr_sample_count=0,
            window_start=ordered[0].created_at,
            window_end=ordered[-1].created_at,
            coverage_notice=(
                f"Computed from {n} locally analyzed VOD report(s). Combat totals (K/D/ACS/HS%) "
                "are withheld here unless verified via Riot VAL-MATCH-V1 telemetry."
            ),
            recent_trend_note=(
                f"{wins}W-{losses}L identified visually across {n} reviewed recording(s)."
                if decided > 0
                else f"{n} analyzed recording(s); match outcome was not clearly visible in HUD."
            ),
            most_played_agents=agent_rows,
            map_performance=map_rows,
            formula_notes=FORMULA_DOCUMENTATION,
        )


def _safe_rate(wins: int, decided: int) -> float | None:
    if decided <= 0:
        return None
    return round((wins / decided) * 100.0, 1)


def _aggregate_agent_rows(
    by_agent: dict[str, list[RiotMatchRecord]],
    *,
    source: str,
) -> list[AgentCareerStats]:
    rows: list[AgentCareerStats] = []
    for agent, items in sorted(by_agent.items(), key=lambda kv: (-len(kv[1]), kv[0])):
        w = sum(1 for m in items if m.team_won is True)
        l_cnt = sum(1 for m in items if m.team_won is False)
        k = sum(m.kills for m in items)
        d = sum(m.deaths for m in items)
        a = sum(m.assists for m in items)
        acs_items = [m for m in items if m.score is not None and m.rounds_played > 0]
        acs = (
            round(
                sum(m.score or 0 for m in acs_items) / sum(m.rounds_played for m in acs_items),
                1,
            )
            if acs_items
            else None
        )
        hs_items = [
            m
            for m in items
            if m.headshots is not None and m.bodyshots is not None and m.legshots is not None
        ]
        hits = sum(
            (m.headshots or 0) + (m.bodyshots or 0) + (m.legshots or 0) for m in hs_items
        )
        hs = (
            round((sum(m.headshots or 0 for m in hs_items) / hits) * 100.0, 1)
            if hits > 0
            else None
        )
        adr_items = [m for m in items if m.damage_dealt is not None and m.rounds_played > 0]
        adr = (
            round(
                sum(m.damage_dealt or 0 for m in adr_items)
                / sum(m.rounds_played for m in adr_items),
                1,
            )
            if adr_items
            else None
        )
        rows.append(
            AgentCareerStats(
                agent_name=agent,
                matches=len(items),
                wins=w,
                losses=l_cnt,
                win_rate=_safe_rate(w, w + l_cnt),
                kills=k,
                deaths=d,
                assists=a,
                kd_ratio=round(k / max(1, d), 2),
                acs=acs,
                hs_percent=hs,
                adr=adr,
                source=source,
            )
        )
    return rows


def _aggregate_map_rows(
    by_map: dict[str, list[RiotMatchRecord]],
    *,
    source: str,
) -> list[MapCareerStats]:
    rows: list[MapCareerStats] = []
    for map_name, items in sorted(by_map.items(), key=lambda kv: (-len(kv[1]), kv[0])):
        w = sum(1 for m in items if m.team_won is True)
        l_cnt = sum(1 for m in items if m.team_won is False)
        k = sum(m.kills for m in items)
        d = sum(m.deaths for m in items)
        acs_items = [m for m in items if m.score is not None and m.rounds_played > 0]
        acs = (
            round(
                sum(m.score or 0 for m in acs_items) / sum(m.rounds_played for m in acs_items),
                1,
            )
            if acs_items
            else None
        )
        rows.append(
            MapCareerStats(
                map_name=map_name,
                matches=len(items),
                wins=w,
                losses=l_cnt,
                win_rate=_safe_rate(w, w + l_cnt),
                kd_ratio=round(k / max(1, d), 2),
                acs=acs,
                source=source,
            )
        )
    return rows


def _build_riot_trend_note(ordered: list[RiotMatchRecord], queue_filter: str) -> str:
    if len(ordered) < 4:
        return (
            f"Only {len(ordered)} official '{queue_filter}' match(es) available — need at least 4 "
            "matches before computing a reliable recent-vs-earlier trend."
        )
    mid = len(ordered) // 2
    early = ordered[:mid]
    recent = ordered[mid:]
    early_kd = sum(m.kills for m in early) / max(1, sum(m.deaths for m in early))
    recent_kd = sum(m.kills for m in recent) / max(1, sum(m.deaths for m in recent))
    early_wr = _safe_rate(
        sum(1 for m in early if m.team_won is True),
        sum(1 for m in early if m.team_won is not None),
    )
    recent_wr = _safe_rate(
        sum(1 for m in recent if m.team_won is True),
        sum(1 for m in recent if m.team_won is not None),
    )
    wr_part = (
        f"; Win rate {early_wr:.0f}% -> {recent_wr:.0f}%"
        if early_wr is not None and recent_wr is not None
        else ""
    )
    return (
        f"Recent {len(recent)} vs earlier {len(early)} {queue_filter}: "
        f"K/D {early_kd:.2f} -> {recent_kd:.2f}{wr_part}."
    )
