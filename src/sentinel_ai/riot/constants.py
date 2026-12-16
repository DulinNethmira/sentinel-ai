"""Official Riot API endpoints, routing maps, state labels, and policy notices."""

from __future__ import annotations

from sentinel_ai.persistence.models import CompetitiveRankTier, RiotConnectionState, RiotRegionCode

RIOT_PORTAL_DOCS: tuple[str, ...] = (
    "https://developer.riotgames.com/docs/valorant",
    "https://developer.riotgames.com/docs/portal",
    "https://developer.riotgames.com/docs/faqs",
    "https://support-developer.riotgames.com/hc/en-us/articles/22698769097107-VALORANT",
)

RSO_AUTHORIZE_URL = "https://auth.riotgames.com/authorize"
ACCOUNT_ME_PATH = "/riot/account/v1/accounts/me"
VAL_CONTENT_PATH = "/val/content/v1/contents"
VAL_MATCHLIST_BY_PUUID_PATH = "/val/match/v1/matchlists/by-puuid/{puuid}"
VAL_MATCH_BY_ID_PATH = "/val/match/v1/matches/{matchId}"
VAL_RECENT_MATCHES_BY_QUEUE_PATH = "/val/match/v1/recent-matches/by-queue/{queue}"
VAL_RANKED_LEADERBOARD_BY_ACT_PATH = "/val/ranked/v1/leaderboards/by-act/{actId}"

# Continental routing clusters used by ACCOUNT-V1 (/riot/account/v1/accounts/me)
RIOT_SHARD_TO_CONTINENTAL: dict[RiotRegionCode, str] = {
    "na": "americas",
    "br": "americas",
    "latam": "americas",
    "eu": "europe",
    "ap": "asia",
    "kr": "asia",
}

REGION_LABELS: dict[RiotRegionCode, str] = {
    "ap": "Asia-Pacific (AP)",
    "na": "North America (NA)",
    "eu": "Europe (EU)",
    "kr": "Korea (KR)",
    "br": "Brazil (BR)",
    "latam": "Latin America (LATAM)",
}

CONNECTION_STATE_LABELS: dict[RiotConnectionState, str] = {
    "not_connected": "Not Connected",
    "riot_approval_required": "Riot Approval Required",
    "credentials_not_configured": "API Credentials Not Configured",
    "connecting": "Connecting",
    "connected": "Connected",
    "auth_expired": "Authentication Expired",
    "disconnected": "Disconnected",
    "sync_failed": "Synchronization Failed",
}

RIOT_POLICY_NOTICE = (
    "Official VALORANT API access (VAL-MATCH-V1, VAL-RANKED-V1, VAL-CONTENT-V1) and Riot Sign On "
    "(RSO) require an approved Riot Production Application and authorized backend OAuth client. "
    "Personal/development keys do not grant VALORANT endpoints, private personal-only apps are "
    "not approved, and client secrets must never be shipped in the Windows executable. While "
    "awaiting production approval, configure your competitive rank manually below."
)

# Standard VALORANT competitiveTier integer mapping from MatchDto player records
COMPETITIVE_TIER_MAP: dict[int, tuple[CompetitiveRankTier, int | None]] = {
    0: ("Unranked", None),
    3: ("Iron", 1),
    4: ("Iron", 2),
    5: ("Iron", 3),
    6: ("Bronze", 1),
    7: ("Bronze", 2),
    8: ("Bronze", 3),
    9: ("Silver", 1),
    10: ("Silver", 2),
    11: ("Silver", 3),
    12: ("Gold", 1),
    13: ("Gold", 2),
    14: ("Gold", 3),
    15: ("Platinum", 1),
    16: ("Platinum", 2),
    17: ("Platinum", 3),
    18: ("Diamond", 1),
    19: ("Diamond", 2),
    20: ("Diamond", 3),
    21: ("Ascendant", 1),
    22: ("Ascendant", 2),
    23: ("Ascendant", 3),
    24: ("Immortal", 1),
    25: ("Immortal", 2),
    26: ("Immortal", 3),
    27: ("Radiant", None),
}


def decode_competitive_tier(tier_id: int | None) -> tuple[CompetitiveRankTier, int | None] | None:
    """Decode an official MatchDto ``competitiveTier`` integer if recognized and ranked."""
    if tier_id is None or tier_id not in COMPETITIVE_TIER_MAP or tier_id == 0:
        return None
    return COMPETITIVE_TIER_MAP[tier_id]
