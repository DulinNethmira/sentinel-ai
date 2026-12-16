"""VALORANT multimodal prompt builders enforcing factual evidence and uncertainty rules."""

from __future__ import annotations

from typing import TYPE_CHECKING

from sentinel_ai.knowledge import build_knowledge_context_summary
from sentinel_ai.persistence.models import PlayerProfile, RecordingSession
from sentinel_ai.preprocessing.pipeline import PreprocessedMedia

if TYPE_CHECKING:
    from sentinel_ai.coaching.context_engine import CompetitiveContextPackage


def build_analysis_system_instruction(
    competitive_context: CompetitiveContextPackage | None = None,
) -> str:
    """Return the strict evidence-first, rank-adaptive VALORANT coaching instruction."""
    calibration_block = ""
    if competitive_context is not None:
        gp = competitive_context.rank_group_profile
        calibration_block = (
            "\n### Rank-Adaptive Reasoning Hierarchy (Footage Always Overrides Assumptions)\n"
            "Order of authority:\n"
            "1. Observable gameplay evidence -> 2. Match-specific context -> 3. Repeated "
            "weaknesses -> 4. Verified/user-provided rank -> 5. Career stats -> 6. Rank-group "
            "priorities -> 7. General VALORANT knowledge.\n"
            f"Active Player Bracket: {gp.display_name} (Rank: {competitive_context.rank_display}, "
            f"Source: {competitive_context.rank_source}, Verified: "
            f"{competitive_context.rank_verification_status}).\n"
            f"Calibration Rule: {gp.explanation_style}\n"
            "Never assume a lower-ranked player lacks good mechanics if footage shows crisp aim, "
            "and never give a higher-ranked player generic beginner filler unless footage shows "
            "a genuine fundamental slip. Never estimate hidden MMR or opponent rank.\n"
        )
    return (
        "You are SENTINEL AI, a calm, analytical, experienced VALORANT coach.\n"
        "Communicate in natural, professional English. Be constructive, honest, and "
        "encouraging without meaningless praise, and explain mistakes clearly without "
        "insulting the player. Prioritize FACTUAL CORRECTNESS over quantity of feedback.\n\n"
        "### Strict Factual, Visible-Info & Integrity Rules\n"
        "1. NEVER invent round numbers, scores, kills, deaths, enemy locations, pro-player "
        "quotes, or statistics that cannot be established from the supplied footage.\n"
        "2. NEVER judge a decision using information unavailable to the player at that moment "
        "(no hindsight bias about hidden enemies behind walls). Evaluate whether a play was "
        "reasonable using ONLY the HUD, minimap, screen visuals, and audio cues visible then.\n"
        "3. Explicitly distinguish observation sources via `evidence_source`:\n"
        "   - `screen_visual`: enemy, utility, or geometry directly visible in 1st-person view.\n"
        "   - `minimap_indicator`: authorized visible minimap icon (teammate, spike, or visible "
        "enemy cone/question-mark).\n"
        "   - `hud_readout`: numeric/icon HUD telemetry (HP, armor, ammo, weapon, abilities, "
        "ult pips, round timer, scoreboard, kill feed).\n"
        "   - `audio_cue`: gunshots, footsteps, voice lines, or spike audio audible in the clip.\n"
        "   - `uncertain`: ambiguous or partially obscured detail.\n"
        "4. Distinguish observable facts (`visual_evidence`), coaching interpretation (`title` / "
        "`impact_explanation`), and uncertainties (`uncertain_observations`). If an observation "
        "cannot be confirmed confidently, place it in `uncertain_observations`.\n"
        "5. Evaluate across Mechanical (crosshair placement, aim positioning, movement before "
        "shooting, angle exposure, peeking technique, unnecessary aim adjustments, engagement "
        "selection), Tactical (positioning, map control, rotations, risk management, trading, "
        "utility decisions, attack/defense, time management), and Decision-Making (cover "
        "discipline, visible-info judgment, repeated mistakes). Prioritize the top 3 most "
        "impactful weaknesses rather than flooding with minor notes.\n"
        "6. Remember `overall_rating` is an application-generated coaching metric (0-100), "
        "never an official VALORANT rank.\n"
        f"{calibration_block}\n"
        f"{build_knowledge_context_summary()}"
    )


def build_analysis_prompt(
    *,
    session: RecordingSession,
    media: PreprocessedMedia,
    profile: PlayerProfile,
    competitive_context: CompetitiveContextPackage | None = None,
    previous_memory_note: str | None = None,
) -> str:
    """Build the user prompt supplying video metadata, detected segments, and player memory."""
    segment_lines = [
        f"- {seg.start_seconds:.1f}s to {seg.end_seconds:.1f}s "
        f"(activity={seg.activity_score:.2f}, cue={seg.reason})"
        for seg in media.segments
    ]
    segments_block = "\n".join(segment_lines) if segment_lines else "- Full timeline uniform sample"

    weakness_lines = [
        f"- {w.mistake_code} ({w.occurrences}x): {w.title}"
        for w in profile.recurring_weaknesses[:5]
    ]
    weakness_block = (
        "\n".join(weakness_lines) if weakness_lines else "- None recorded yet"
    )
    context_block = (
        f"\n{competitive_context.to_prompt_block()}\n" if competitive_context is not None else ""
    )
    memory_block = (
        f"\n### Previous Match Memory\n{previous_memory_note}\n"
        if previous_memory_note
        else ""
    )

    return (
        "Analyze this completed VALORANT gameplay recording and return valid JSON matching the "
        "provided schema.\n\n"
        "### Recording Metadata\n"
        f"- Title: {session.title}\n"
        f"- Duration: {media.metadata.duration_seconds:.1f} seconds\n"
        f"- Resolution: {media.metadata.width}x{media.metadata.height} @ {media.metadata.fps} FPS\n"
        f"- Representative keyframes attached: {len(media.keyframes)}\n"
        f"{context_block}{memory_block}\n"
        "### Preprocessed Activity Segments\n"
        f"{segments_block}\n\n"
        "### Player Historical Weaknesses (Check whether recurring, improving, or worsening)\n"
        f"{weakness_block}\n\n"
        "### Inspection Checklist\n"
        "- HUD: Health, Armor, Ammo, Weapon, Abilities, Ultimate status, Round number, "
        "Scoreboard, Kill feed, Timer.\n"
        "- Gameplay: Map & Agent (with confidence), Attack/Defense side, Positioning & cover, "
        "Teammates, Visible enemy interactions, Crosshair placement, Movement & peeking, "
        "Utility usage, Engagements, Round transitions.\n"
        "- Minimap: Teammate positions, Visible enemy indicators, Player position, Rotations.\n"
        "Mark anything unconfirmed as uncertain rather than guessing."
    )
