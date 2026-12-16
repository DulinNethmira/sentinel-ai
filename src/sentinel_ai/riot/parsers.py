"""Validated parsers for official Riot Games VALORANT and Account API payloads."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from sentinel_ai.persistence.models import RiotMatchRecord, utc_now


class RiotPayloadError(ValueError):
    """Raised when an API payload is missing mandatory documented Riot fields."""


@dataclass(frozen=True, slots=True)
class RiotAccountIdentity:
    """Parsed AccountDto from /riot/account/v1/accounts/me."""

    puuid: str
    game_name: str
    tag_line: str

    @property
    def riot_id(self) -> str:
        if self.game_name and self.tag_line:
            return f"{self.game_name}#{self.tag_line}"
        return self.game_name or self.puuid[:12]


@dataclass(frozen=True, slots=True)
class ContentCatalog:
    """Parsed VAL-CONTENT-V1 catalog mapping asset IDs/paths to display names."""

    version: str
    agents_by_id: dict[str, str] = field(default_factory=dict)
    maps_by_id: dict[str, str] = field(default_factory=dict)
    maps_by_asset_path: dict[str, str] = field(default_factory=dict)
    acts_by_id: dict[str, dict[str, Any]] = field(default_factory=dict)
    active_act_id: str | None = None
    active_act_name: str = ""

    def resolve_map_name(self, map_id: str) -> str:
        if not map_id:
            return "Unknown"
        if map_id in self.maps_by_id:
            return self.maps_by_id[map_id]
        lowered = map_id.lower()
        for path_key, name in self.maps_by_asset_path.items():
            if path_key.lower() == lowered or path_key.lower() in lowered:
                return name
        tail = map_id.rstrip("/").split("/")[-1]
        return tail if tail else "Unknown"

    def resolve_agent_name(self, character_id: str) -> str:
        if not character_id:
            return "Unknown"
        return self.agents_by_id.get(character_id.lower(), "Unknown")


@dataclass(frozen=True, slots=True)
class MatchlistEntry:
    """Entry returned in VAL-MATCH-V1 matchlists/by-puuid history."""

    match_id: str
    game_start_time_millis: int
    queue_id: str


@dataclass(frozen=True, slots=True)
class LeaderboardEntry:
    """Verified leaderboard row for a player returned by VAL-RANKED-V1."""

    puuid: str
    leaderboard_rank: int
    ranked_rating: int
    number_of_wins: int
    act_id: str
    game_name: str = ""
    tag_line: str = ""


def parse_account_me(payload: dict[str, Any]) -> RiotAccountIdentity:
    """Validate and parse AccountDto returned by /riot/account/v1/accounts/me."""
    if not isinstance(payload, dict):
        raise RiotPayloadError("Account payload must be a JSON object.")
    puuid = str(payload.get("puuid") or "").strip()
    if not puuid:
        raise RiotPayloadError("AccountDto missing required 'puuid'.")
    game_name = str(payload.get("gameName") or "").strip()
    tag_line = str(payload.get("tagLine") or "").strip()
    return RiotAccountIdentity(puuid=puuid, game_name=game_name, tag_line=tag_line)


def parse_content_catalog(payload: dict[str, Any]) -> ContentCatalog:
    """Parse VAL-CONTENT-V1 ContentDto into lookup dictionaries."""
    if not isinstance(payload, dict):
        raise RiotPayloadError("ContentDto payload must be a JSON object.")
    version = str(payload.get("version") or "unknown")
    agents_by_id: dict[str, str] = {}
    for item in payload.get("characters") or []:
        cid = str(item.get("id") or "").strip().lower()
        name = str(item.get("name") or "").strip()
        if cid and name and "null" not in name.lower():
            agents_by_id[cid] = name

    maps_by_id: dict[str, str] = {}
    maps_by_asset: dict[str, str] = {}
    for item in payload.get("maps") or []:
        mid = str(item.get("id") or "").strip()
        asset = str(item.get("assetPath") or "").strip()
        name = str(item.get("name") or "").strip()
        if name and mid:
            maps_by_id[mid] = name
        if name and asset:
            maps_by_asset[asset] = name

    acts_by_id: dict[str, dict[str, Any]] = {}
    active_id: str | None = None
    active_name = ""
    for act in payload.get("acts") or []:
        aid = str(act.get("id") or "").strip()
        if not aid:
            continue
        acts_by_id[aid] = dict(act)
        if act.get("isActive") and str(act.get("type", "")).lower() == "act":
            active_id = aid
            active_name = str(act.get("name") or "")

    return ContentCatalog(
        version=version,
        agents_by_id=agents_by_id,
        maps_by_id=maps_by_id,
        maps_by_asset_path=maps_by_asset,
        acts_by_id=acts_by_id,
        active_act_id=active_id,
        active_act_name=active_name,
    )


def parse_matchlist(payload: dict[str, Any]) -> list[MatchlistEntry]:
    """Parse VAL-MATCH-V1 MatchlistDto without assuming fields beyond documented schema."""
    if not isinstance(payload, dict):
        raise RiotPayloadError("MatchlistDto must be a JSON object.")
    history = payload.get("history")
    if history is None:
        return []
    if not isinstance(history, list):
        raise RiotPayloadError("MatchlistDto 'history' must be a list.")
    entries: list[MatchlistEntry] = []
    for row in history:
        if not isinstance(row, dict):
            continue
        mid = str(row.get("matchId") or "").strip()
        if not mid:
            continue
        entries.append(
            MatchlistEntry(
                match_id=mid,
                game_start_time_millis=int(row.get("gameStartTimeMillis") or 0),
                queue_id=str(row.get("queueId") or "unknown").lower(),
            )
        )
    return entries


def parse_match_dto(
    payload: dict[str, Any],
    player_puuid: str,
    catalog: ContentCatalog | None = None,
) -> RiotMatchRecord:
    """Parse VAL-MATCH-V1 MatchDto into RiotMatchRecord without fabricating missing fields."""
    if not isinstance(payload, dict):
        raise RiotPayloadError("MatchDto payload must be a JSON object.")
    info = payload.get("matchInfo")
    players = payload.get("players")
    if not isinstance(info, dict) or not isinstance(players, list):
        raise RiotPayloadError("MatchDto missing required 'matchInfo' or 'players'.")

    match_id = str(info.get("matchId") or "").strip()
    if not match_id:
        raise RiotPayloadError("MatchDto 'matchInfo' missing 'matchId'.")

    target_player: dict[str, Any] | None = None
    for p in players:
        if not isinstance(p, dict):
            continue
        if p.get("puuid") == player_puuid or p.get("subject") == player_puuid:
            target_player = p
            break
    if target_player is None:
        raise RiotPayloadError(
            f"Player PUUID '{player_puuid[:8]}...' not found inside MatchDto '{match_id}'."
        )

    map_id = str(info.get("mapId") or "")
    map_name = catalog.resolve_map_name(map_id) if catalog else _fallback_map_name(map_id)
    char_id = str(target_player.get("characterId") or "")
    agent_name = catalog.resolve_agent_name(char_id) if catalog else "Unknown"

    queue_id = str(info.get("queueId") or info.get("queueID") or "unknown").lower()
    is_ranked = bool(info.get("isRanked", queue_id == "competitive"))
    start_ms = int(info.get("gameStartMillis") or 0)
    game_start_at = (
        datetime.fromtimestamp(start_ms / 1000.0, tz=UTC) if start_ms > 0 else utc_now()
    )

    stats = target_player.get("stats") or {}
    rounds_played = _opt_int(stats.get("roundsPlayed")) or 0
    kills = _opt_int(stats.get("kills")) or 0
    deaths = _opt_int(stats.get("deaths")) or 0
    assists = _opt_int(stats.get("assists")) or 0
    score = _opt_int(stats.get("score"))

    casts_raw = stats.get("abilityCasts") or {}
    ability_casts: dict[str, int] = {}
    if isinstance(casts_raw, dict):
        for key in ("grenadeCasts", "ability1Casts", "ability2Casts", "ultimateCasts"):
            if key in casts_raw and casts_raw[key] is not None:
                ability_casts[key] = int(casts_raw[key])

    # Team outcome
    player_team_id = target_player.get("teamId")
    team_won: bool | None = None
    for team in payload.get("teams") or []:
        if isinstance(team, dict) and team.get("teamId") == player_team_id:
            if "won" in team and team["won"] is not None:
                team_won = bool(team["won"])
            break

    # Optional damage / shot breakdown ONLY if roundResults[].playerStats[].damage exists
    headshots, bodyshots, legshots, damage_dealt, compact_rounds = _extract_round_telemetry(
        payload.get("roundResults"),
        player_puuid,
    )
    if rounds_played == 0 and compact_rounds:
        rounds_played = len(compact_rounds)

    tier_val = _opt_int(target_player.get("competitiveTier"))
    coverage_parts = ["Official VAL-MATCH-V1 match payload"]
    if headshots is None:
        coverage_parts.append("HS% unavailable (no round shot breakdown)")
    if damage_dealt is None:
        coverage_parts.append("ADR unavailable (no round damage telemetry)")

    return RiotMatchRecord(
        match_id=match_id,
        puuid=player_puuid,
        queue_id=queue_id,
        is_ranked=is_ranked,
        season_id=str(info.get("seasonId") or ""),
        map_id=map_id,
        map_name=map_name,
        game_start_at=game_start_at,
        game_length_ms=max(0, int(info.get("gameLengthMillis") or 0)),
        rounds_played=max(0, rounds_played),
        team_won=team_won,
        agent_id=char_id,
        agent_name=agent_name,
        kills=max(0, kills),
        deaths=max(0, deaths),
        assists=max(0, assists),
        score=score,
        headshots=headshots,
        bodyshots=bodyshots,
        legshots=legshots,
        damage_dealt=damage_dealt,
        ability_casts=ability_casts,
        competitive_tier=tier_val,
        source="official_riot",
        raw_coverage_note="; ".join(coverage_parts),
        round_stats_json=json.dumps(compact_rounds),
    )


def parse_leaderboard_for_player(
    payload: dict[str, Any],
    player_puuid: str,
) -> LeaderboardEntry | None:
    """Inspect VAL-RANKED-V1 LeaderboardDto for an exact PUUID match."""
    if not isinstance(payload, dict):
        raise RiotPayloadError("LeaderboardDto payload must be a JSON object.")
    act_id = str(payload.get("actId") or "")
    for row in payload.get("players") or []:
        if not isinstance(row, dict):
            continue
        if row.get("puuid") == player_puuid:
            return LeaderboardEntry(
                puuid=player_puuid,
                leaderboard_rank=int(row.get("leaderboardRank") or 0),
                ranked_rating=int(row.get("rankedRating") or 0),
                number_of_wins=int(row.get("numberOfWins") or 0),
                act_id=act_id,
                game_name=str(row.get("gameName") or ""),
                tag_line=str(row.get("tagLine") or ""),
            )
    return None


def _opt_int(val: Any) -> int | None:
    if val is None:
        return None
    try:
        return int(val)
    except (TypeError, ValueError):
        return None


def _fallback_map_name(map_id: str) -> str:
    lowered = map_id.lower()
    known = {
        "ascent": "Ascent",
        "duality": "Bind",
        "triad": "Haven",
        "bonsai": "Split",
        "port": "Icebox",
        "foxtrot": "Breeze",
        "canyon": "Fracture",
        "pitt": "Pearl",
        "jam": "Lotus",
        "juliett": "Sunset",
        "hurm": "Abyss",
    }
    for token, label in known.items():
        if token in lowered:
            return label
    return "Unknown"


def _extract_round_telemetry(
    round_results: Any,
    player_puuid: str,
) -> tuple[int | None, int | None, int | None, int | None, list[dict[str, Any]]]:
    if not isinstance(round_results, list) or not round_results:
        return None, None, None, None, []

    hs_total = 0
    bs_total = 0
    ls_total = 0
    dmg_total = 0
    saw_shot_breakdown = False
    saw_damage_field = False
    compact: list[dict[str, Any]] = []

    for rnd in round_results:
        if not isinstance(rnd, dict):
            continue
        round_num = _opt_int(rnd.get("roundNum"))
        winner = rnd.get("winningTeam")
        p_entry = None
        for ps in rnd.get("playerStats") or []:
            if isinstance(ps, dict) and ps.get("puuid") == player_puuid:
                p_entry = ps
                break
        if p_entry is None:
            continue
        round_score = _opt_int(p_entry.get("score"))
        round_kills = len(p_entry.get("kills") or [])
        compact.append(
            {
                "round_num": round_num,
                "winning_team": winner,
                "score": round_score,
                "kills": round_kills,
            }
        )
        damage_rows = p_entry.get("damage")
        if isinstance(damage_rows, list) and damage_rows:
            for d in damage_rows:
                if not isinstance(d, dict):
                    continue
                if "damage" in d and d["damage"] is not None:
                    saw_damage_field = True
                    dmg_total += int(d["damage"])
                if any(k in d and d[k] is not None for k in ("headshots", "bodyshots", "legshots")):
                    saw_shot_breakdown = True
                    hs_total += int(d.get("headshots") or 0)
                    bs_total += int(d.get("bodyshots") or 0)
                    ls_total += int(d.get("legshots") or 0)

    return (
        hs_total if saw_shot_breakdown else None,
        bs_total if saw_shot_breakdown else None,
        ls_total if saw_shot_breakdown else None,
        dmg_total if saw_damage_field else None,
        compact,
    )
