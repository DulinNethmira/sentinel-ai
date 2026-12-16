"""Strict Pydantic v2 JSON schema for Gemini structured post-match analysis."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from sentinel_ai.persistence.models import (
    AgentRole,
    CoachingRecommendation,
    EvidenceSource,
    ImportantTimestamp,
    MistakeCategory,
    ObservableEvent,
    ReviewArea,
    RoundSummary,
    SeverityLevel,
    SkillScores,
    StructuredFinding,
)


class GeminiMistakeItem(BaseModel):
    """Structured mechanical or tactical mistake returned by Gemini."""

    round_number: int | None = Field(
        default=None, ge=0, le=50, description="Round number if readable on the HUD, else null."
    )
    timestamp_seconds: float = Field(ge=0.0, description="Exact video timestamp in seconds.")
    category: MistakeCategory
    mistake_code: str = Field(
        min_length=1,
        max_length=64,
        description=(
            "Canonical code from VALORANT taxonomy (e.g. MECH_CROSSHAIR_LOW, TAC_DRY_PEEK)."
        ),
    )
    title: str = Field(min_length=1, max_length=160)
    severity: SeverityLevel
    evidence_source: EvidenceSource = Field(
        default="screen_visual",
        description=(
            "Distinguish visible on-screen view, authorized minimap indicator, HUD readout, "
            "audio cue, or uncertain."
        ),
    )
    confidence: float = Field(ge=0.0, le=1.0, description="0.0 to 1.0 factual confidence.")
    visual_evidence: str = Field(
        min_length=1,
        description="Concrete observable evidence (HUD values, crosshair position, minimap icons).",
    )
    impact_explanation: str = Field(
        min_length=1, description="Why this mistake mattered for the duel or round outcome."
    )
    corrective_action: str = Field(
        min_length=1, description="Specific, actionable mechanical or tactical adjustment."
    )


class GeminiMatchAnalysisPayload(BaseModel):
    """Complete structured output schema enforced on Gemini gameplay analysis."""

    map_name: str = Field(
        default="Unknown",
        min_length=1,
        description="VALORANT map name only if visually confirmed, otherwise 'Unknown'.",
    )
    map_confidence: float = Field(
        default=0.0, ge=0.0, le=1.0, description="Confidence (0-1) in map identification."
    )
    agent_name: str = Field(
        default="Unknown",
        min_length=1,
        description=(
            "Played VALORANT agent only if visually confirmed via HUD/abilities, else 'Unknown'."
        ),
    )
    agent_role: AgentRole = "Unknown"
    agent_confidence: float = Field(
        default=0.0, ge=0.0, le=1.0, description="Confidence (0-1) in agent identification."
    )
    match_outcome: Literal["win", "loss", "draw", "unknown"] = "unknown"
    scoreline: str = Field(
        default="Unknown",
        description="Visible scoreboard scoreline (e.g. '11-13') or 'Unknown' if not visible.",
    )
    overall_rating: float = Field(
        default=50.0,
        ge=0.0,
        le=100.0,
        description="Application-generated coaching score (0-100), not an official VALORANT rank.",
    )
    executive_summary: str = Field(min_length=1)
    mechanical_summary: str = Field(min_length=1)
    tactical_summary: str = Field(min_length=1)
    economy_summary: str = Field(min_length=1)
    skill_scores: SkillScores = Field(default_factory=SkillScores)
    round_summaries: list[RoundSummary] = Field(default_factory=list)
    important_timestamps: list[ImportantTimestamp] = Field(default_factory=list)
    observable_events: list[ObservableEvent] = Field(default_factory=list)
    positive_decisions: list[StructuredFinding] = Field(default_factory=list)
    mistakes: list[GeminiMistakeItem] = Field(default_factory=list)
    uncertain_observations: list[StructuredFinding] = Field(default_factory=list)
    areas_for_review: list[ReviewArea] = Field(default_factory=list)
    recommendations: list[CoachingRecommendation] = Field(default_factory=list)
    spoken_script: str = Field(
        default="",
        description="Concise, natural English coaching debrief summarizing key priorities.",
    )
