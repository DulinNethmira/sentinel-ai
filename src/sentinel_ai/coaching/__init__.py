"""Post-match coaching intelligence exports."""

from __future__ import annotations

from sentinel_ai.coaching.context_engine import (
    CompetitiveContextEngine,
    CompetitiveContextPackage,
    format_rank_display,
)
from sentinel_ai.coaching.engine import (
    CoachingEngine,
    CoachingFindingCard,
    MatchEvaluationSummary,
)
from sentinel_ai.coaching.rank_adaptive import (
    RANK_GROUP_PROFILES,
    RankGroupProfile,
    adapt_coaching_framing,
    get_rank_group_profile,
    resolve_rank_group,
)

__all__ = [
    "CoachingEngine",
    "CoachingFindingCard",
    "CompetitiveContextEngine",
    "CompetitiveContextPackage",
    "MatchEvaluationSummary",
    "RANK_GROUP_PROFILES",
    "RankGroupProfile",
    "adapt_coaching_framing",
    "format_rank_display",
    "get_rank_group_profile",
    "resolve_rank_group",
]
