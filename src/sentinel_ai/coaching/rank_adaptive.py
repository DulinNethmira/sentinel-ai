"""Configurable rank-adaptive coaching calibration layer (never overrides match evidence)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from sentinel_ai.persistence.models import CompetitiveRankTier, RankGroupKey


@dataclass(frozen=True, slots=True)
class RankGroupProfile:
    """Rank-bracket coaching emphasis, terminology framing, and drill calibration."""

    group_key: RankGroupKey
    display_name: str
    rank_tiers: tuple[str, ...]
    coaching_priorities: tuple[str, ...]
    explanation_style: str
    default_drill_difficulty: Literal["Beginner", "Intermediate", "Advanced"]
    practice_expectation: str


RANK_GROUP_PROFILES: dict[RankGroupKey, RankGroupProfile] = {
    "iron_bronze": RankGroupProfile(
        group_key="iron_bronze",
        display_name="Iron & Bronze",
        rank_tiers=("Unranked", "Iron", "Bronze"),
        coaching_priorities=(
            "Basic head-level crosshair placement",
            "Stopping movement before firing",
            "Avoiding unnecessary open-angle exposure",
            "Basic one-angle-at-a-time clearing & hard cover discipline",
            "Simple, deliberate utility usage before dry swinging",
            "Developing repeatable core shooting fundamentals",
        ),
        explanation_style=(
            "Use clear, practical, jargon-free language focused on immediate survival, "
            "clean shooting stops, and one repeatable habit at a time."
        ),
        default_drill_difficulty="Beginner",
        practice_expectation="Focus on clean stops, head height, and playing near hard cover.",
    ),
    "silver_gold": RankGroupProfile(
        group_key="silver_gold",
        display_name="Silver & Gold",
        rank_tiers=("Silver", "Gold"),
        coaching_priorities=(
            "Consistent crosshair placement across elevation changes",
            "First-bullet accuracy & burst-strafe habits",
            "Isolating 1v1 angles instead of swinging multiple defenders",
            "Trading teammates promptly on entry or defense",
            "Better engagement selection & basic minimap awareness",
            "Team economy discipline & purposeful utility",
        ),
        explanation_style=(
            "Keep explanations crisp and actionable, connecting individual mechanics directly to "
            "angle isolation, teammate trades, and round economy."
        ),
        default_drill_difficulty="Intermediate",
        practice_expectation="Convert 50/50 duels into isolated 1v1s and stay within trade range.",
    ),
    "platinum_diamond": RankGroupProfile(
        group_key="platinum_diamond",
        display_name="Platinum & Diamond",
        rank_tiers=("Platinum", "Diamond"),
        coaching_priorities=(
            "Sound mid-round macro decisions after initial picks",
            "Consistent trade spacing & dual-swing timing",
            "Positioning relative to teammates & crossfires",
            "Agent utility combinations & coordinated executes",
            "Proactive map control & early/late rotation discipline",
            "Retake patience, spacing, and role accountability",
        ),
        explanation_style=(
            "Acknowledge sound base mechanics while diagnosing exposure margins, trade geometry, "
            "utility layering, and mid-round win-condition choices."
        ),
        default_drill_difficulty="Intermediate",
        practice_expectation="Tighten exposure slices and align positioning with teammate utility.",
    ),
    "ascendant": RankGroupProfile(
        group_key="ascendant",
        display_name="Ascendant",
        rank_tiers=("Ascendant",),
        coaching_priorities=(
            "Decision consistency across shifting round states",
            "Proactive map-control trades & denying free space",
            "Timing, noise discipline, and space management",
            "Conditional aggression only when info/numbers justify it",
            "Layered utility sequencing & counter-utility reading",
            "Eliminating unforced man-advantage throws under pressure",
        ),
        explanation_style=(
            "Deliver concise high-Elo analysis focusing on space traded, conditional risk, "
            "and why small mistakes forfeit round control."
        ),
        default_drill_difficulty="Advanced",
        practice_expectation=(
            "Reduce unforced throws in advantage and sharpen space-control timing."
        ),
    ),
    "immortal": RankGroupProfile(
        group_key="immortal",
        display_name="Immortal",
        rank_tiers=("Immortal",),
        coaching_priorities=(
            "High-level off-angle and retake positioning",
            "Micro-timing variations to avoid predictable peeks",
            "Sharp risk/reward management with man advantage",
            "Refined first-contact mechanical consistency",
            "Advanced utility conservation and counter-timing",
            "Adapting to repeated opponent tendencies seen in the match",
        ),
        explanation_style=(
            "Treat base mechanics as assumed unless footage clearly shows a fundamental slip; "
            "focus on peek predictability, opponent adaptation, and role precision."
        ),
        default_drill_difficulty="Advanced",
        practice_expectation="Eliminate readable timing patterns and optimize adaptation mid-half.",
    ),
    "radiant": RankGroupProfile(
        group_key="radiant",
        display_name="Radiant",
        rank_tiers=("Radiant",),
        coaching_priorities=(
            "Precision and frame-tight execution consistency",
            "Minimalist positioning optimizing tradeability & escape routes",
            "Sub-second timing synchronization with team utility",
            "High-level utility efficiency under pressure",
            "Coordinated multi-lane pressure and conditioning",
            "Repeatability across high-stakes rounds",
        ),
        explanation_style=(
            "Provide surgical, peer-level VOD review on timing edges, conditioning, team sync, "
            "and repeatability unless an explicit mechanical error appeared on screen."
        ),
        default_drill_difficulty="Advanced",
        practice_expectation="Optimize micro-timing margins and execution repeatability.",
    ),
}


def resolve_rank_group(rank_tier: CompetitiveRankTier | str) -> RankGroupKey:
    """Map a VALORANT competitive tier name to its coaching bracket."""
    normalized = rank_tier.strip().lower()
    if normalized in ("unranked", "iron", "bronze", ""):
        return "iron_bronze"
    if normalized in ("silver", "gold"):
        return "silver_gold"
    if normalized in ("platinum", "diamond"):
        return "platinum_diamond"
    if normalized == "ascendant":
        return "ascendant"
    if normalized == "immortal":
        return "immortal"
    if normalized == "radiant":
        return "radiant"
    return "iron_bronze"


def get_rank_group_profile(rank_tier: CompetitiveRankTier | str) -> RankGroupProfile:
    """Return the calibrated RankGroupProfile for ``rank_tier``."""
    return RANK_GROUP_PROFILES[resolve_rank_group(rank_tier)]


# Adaptive framing templates keyed by (mistake_code, rank_group) — concrete coach guidance
# grounded in observable evidence while respecting player competitive experience.
_ADAPTIVE_FRAMING: dict[tuple[str, RankGroupKey], tuple[str, str]] = {
    (
        "MECH_WIDE_EXPOSE",
        "iron_bronze",
    ): (
        "You are stepping far past cover and exposing yourself to multiple angles at once. "
        "Clear one corner at a time while keeping your crosshair at head level.",
        "Slice one common angle at a time from behind hard cover before committing further.",
    ),
    (
        "MECH_WIDE_EXPOSE",
        "silver_gold",
    ): (
        "Wide swinging past the first angle left you exposed to a second crossfire before your "
        "first duel resolved.",
        "Isolate the first defender cleanly with a shorter jiggle or shoulder peek first.",
    ),
    (
        "MECH_WIDE_EXPOSE",
        "platinum_diamond",
    ): (
        "Your initial crosshair height is reasonable, but the wide exposure gives defenders "
        "too much space to punish or double-swing your peek.",
        "Tighten your angle isolation and step closer to cover so you only fight one line "
        "at a time.",
    ),
    (
        "MECH_WIDE_EXPOSE",
        "ascendant",
    ): (
        "Over-stepping the cover line surrendered angle isolation and gave the defending crossfire "
        "a low-risk trade window.",
        "Re-anchor your peek geometry so you contest space sequentially or pair it with utility.",
    ),
    (
        "MECH_WIDE_EXPOSE",
        "immortal",
    ): (
        "Your angle isolation concept is sound, but stepping out at predictable rhythm gave the "
        "holder an easy pre-aim timing.",
        "Vary engagement timing, force utility first, or snap-jiggle for info before committing.",
    ),
    (
        "MECH_WIDE_EXPOSE",
        "radiant",
    ): (
        "Predictable wide clearance without a teammate flash or late lurk timing let the anchor "
        "convert an unfavorable crossfire.",
        "Synchronize swing timing with teammate utility or delay contact to break defender rhythm.",
    ),
    (
        "MECH_CROSSHAIR_LOW",
        "iron_bronze",
    ): (
        "Your crosshair drifted below head level, adding extra vertical mouse travel before "
        "your first shot.",
        "Use wall trim, crate tops, and teammate head height as constant visual anchors.",
    ),
    (
        "MECH_CROSSHAIR_LOW",
        "immortal",
    ): (
        "Even at Immortal pace, pre-aim dipped beneath head line on this elevation transition — "
        "actual footage shows a genuine fundamental slip rather than a macro issue.",
        "Reset vertical pre-aim specifically on ramp/box elevation transitions during warmups.",
    ),
    (
        "TAC_DRY_PEEK",
        "iron_bronze",
    ): (
        "You swung into an active sightline with abilities still available in your HUD.",
        "Pause for half a second before swinging contested lanes and use a flash, smoke, or recon.",
    ),
    (
        "TAC_DRY_PEEK",
        "platinum_diamond",
    ): (
        "Dry-peeking while holding utility converted a utility-advantaged duel into a coin-flip "
        "engagement.",
        "Trigger utility or ask for a teammate flash so defenders cannot hold a comfortable angle.",
    ),
    (
        "TAC_DRY_PEEK",
        "immortal",
    ): (
        "Solo dry-swinging with full utility sacrificed both your survival and team utility value "
        "for that phase of the round.",
        "Conserve timing until teammate utility layers cleanly, or spend a charge to displace.",
    ),
}


def adapt_coaching_framing(
    *,
    mistake_code: str,
    group_key: RankGroupKey,
    default_interpretation: str,
    default_stronger_consideration: str,
) -> tuple[str, str]:
    """Adapt coaching explanation and consideration to rank bracket without replacing evidence."""
    hit = _ADAPTIVE_FRAMING.get((mistake_code, group_key))
    if hit is not None:
        return hit
    # General rank-tier adaptation when a code uses the Platinum/Diamond/Ascendant/Immortal group
    if group_key in ("ascendant", "immortal", "radiant") and (
        mistake_code in _ADAPTIVE_FRAMING and False
    ):
        return default_interpretation, default_stronger_consideration
    if group_key == "radiant" and (mistake_code, "immortal") in _ADAPTIVE_FRAMING:
        return _ADAPTIVE_FRAMING[(mistake_code, "immortal")]
    if group_key == "ascendant" and (mistake_code, "platinum_diamond") in _ADAPTIVE_FRAMING:
        return _ADAPTIVE_FRAMING[(mistake_code, "platinum_diamond")]
    return default_interpretation, default_stronger_consideration
