"""Pydantic v2 domain models for SENTINEL AI."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, Field


def utc_now() -> datetime:
    """Return a timezone-aware UTC timestamp."""
    return datetime.now(UTC)


def new_id() -> str:
    """Return a globally unique identifier string."""
    return uuid4().hex


CaptureSourceType = Literal["display", "window"]
QualityPreset = Literal["performance", "balanced", "high"]
RecordingStatus = Literal[
    "recording",
    "recorded",
    "preprocessing",
    "analyzing",
    "analyzed",
    "failed",
]
MistakeCategory = Literal[
    "mechanical",
    "tactical",
    "economy",
    "utility",
    "positioning",
    "awareness",
]
SeverityLevel = Literal["critical", "high", "medium", "low"]
AgentRole = Literal["Duelist", "Initiator", "Controller", "Sentinel", "Unknown"]


class CaptureSource(BaseModel):
    """Represents a selectable Windows display or window capture source."""

    id: str
    name: str
    source_type: CaptureSourceType = "display"
    width: int = Field(ge=1)
    height: int = Field(ge=1)
    x: int = 0
    y: int = 0
    is_primary: bool = False
    adapter_index: int = 0


class RecordingQualityConfig(BaseModel):
    """Encoding parameters derived from a quality preset or custom override."""

    preset: QualityPreset = "balanced"
    fps: int = Field(default=30, ge=15, le=60)
    target_width: int = Field(default=1920, ge=640)
    target_height: int = Field(default=1080, ge=360)
    video_bitrate_kbps: int = Field(default=10000, ge=1000, le=50000)
    codec: str = "libx264"
    capture_audio: bool = True


class RecordingSession(BaseModel):
    """Metadata for a locally saved gameplay recording."""

    id: str = Field(default_factory=new_id)
    title: str = Field(min_length=1, max_length=200)
    file_path: str = Field(min_length=1)
    source_name: str = Field(min_length=1)
    quality_preset: QualityPreset = "balanced"
    duration_seconds: float = Field(default=0.0, ge=0.0)
    width: int = Field(default=0, ge=0)
    height: int = Field(default=0, ge=0)
    fps: int = Field(default=30, ge=1)
    file_size_bytes: int = Field(default=0, ge=0)
    status: RecordingStatus = "recorded"
    notes: str = ""
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)


class MistakeEvidence(BaseModel):
    """A single visual-evidence-backed mechanical or tactical mistake."""

    id: str = Field(default_factory=new_id)
    report_id: str = ""
    round_number: int | None = Field(default=None, ge=0, le=50)
    timestamp_seconds: float = Field(ge=0.0)
    category: MistakeCategory
    mistake_code: str = Field(min_length=1, max_length=64)
    title: str = Field(min_length=1, max_length=160)
    severity: SeverityLevel
    visual_evidence: str = Field(min_length=1)
    impact_explanation: str = Field(min_length=1)
    corrective_action: str = Field(min_length=1)
    thumbnail_path: str | None = None


class RoundSummary(BaseModel):
    """Round-by-round tactical and economic breakdown extracted from VOD."""

    round_number: int = Field(ge=1, le=50)
    side: Literal["attack", "defense", "unknown"] = "unknown"
    buy_type: Literal["pistol", "eco", "half_buy", "full_buy", "bonus", "unknown"] = "unknown"
    outcome: Literal["won", "lost", "unknown"] = "unknown"
    key_events: str = Field(min_length=1)
    notable_mistake_codes: list[str] = Field(default_factory=list)


class CoachingRecommendation(BaseModel):
    """Actionable post-match coaching recommendation prioritized by impact."""

    priority: int = Field(ge=1, le=10)
    title: str = Field(min_length=1, max_length=160)
    category: MistakeCategory
    drill_or_habit: str = Field(min_length=1)
    expected_impact: str = Field(min_length=1)
    related_timestamps: list[float] = Field(default_factory=list)


class SkillScores(BaseModel):
    """Normalized 0-100 player performance dimensions."""

    crosshair_placement: float = Field(default=50.0, ge=0.0, le=100.0)
    duel_mechanics: float = Field(default=50.0, ge=0.0, le=100.0)
    positioning: float = Field(default=50.0, ge=0.0, le=100.0)
    utility_usage: float = Field(default=50.0, ge=0.0, le=100.0)
    economy_management: float = Field(default=50.0, ge=0.0, le=100.0)
    map_awareness: float = Field(default=50.0, ge=0.0, le=100.0)


class TokenUsageSummary(BaseModel):
    """Tracks Gemini API token usage for transparency and budgeting."""

    input_tokens: int = Field(default=0, ge=0)
    output_tokens: int = Field(default=0, ge=0)
    thought_tokens: int = Field(default=0, ge=0)
    total_tokens: int = Field(default=0, ge=0)


class MatchAnalysisReport(BaseModel):
    """Complete post-match analysis report produced from a completed recording."""

    id: str = Field(default_factory=new_id)
    recording_id: str = Field(min_length=1)
    model_used: str = Field(min_length=1)
    map_name: str = Field(default="Unknown", min_length=1)
    agent_name: str = Field(default="Unknown", min_length=1)
    agent_role: AgentRole = "Unknown"
    match_outcome: Literal["win", "loss", "draw", "unknown"] = "unknown"
    scoreline: str = "Unknown"
    overall_rating: float = Field(default=50.0, ge=0.0, le=100.0)
    executive_summary: str = Field(min_length=1)
    mechanical_summary: str = Field(min_length=1)
    tactical_summary: str = Field(min_length=1)
    economy_summary: str = Field(min_length=1)
    skill_scores: SkillScores = Field(default_factory=SkillScores)
    round_summaries: list[RoundSummary] = Field(default_factory=list)
    mistakes: list[MistakeEvidence] = Field(default_factory=list)
    recommendations: list[CoachingRecommendation] = Field(default_factory=list)
    spoken_script: str = ""
    token_usage: TokenUsageSummary = Field(default_factory=TokenUsageSummary)
    created_at: datetime = Field(default_factory=utc_now)


class CoachingAudioAsset(BaseModel):
    """Synthesized Gemini TTS coaching audio linked to a match report."""

    id: str = Field(default_factory=new_id)
    report_id: str = Field(min_length=1)
    voice_name: str = Field(min_length=1)
    model_used: str = Field(min_length=1)
    file_path: str = Field(min_length=1)
    duration_seconds: float = Field(default=0.0, ge=0.0)
    script_text: str = Field(min_length=1)
    created_at: datetime = Field(default_factory=utc_now)


class PlayerSkillSnapshot(BaseModel):
    """Historical point-in-time skill assessment recorded after a match analysis."""

    id: str = Field(default_factory=new_id)
    report_id: str = Field(min_length=1)
    recorded_at: datetime = Field(default_factory=utc_now)
    scores: SkillScores


class RecurringWeakness(BaseModel):
    """Tracks a persistent mistake pattern across multiple matches."""

    mistake_code: str
    title: str
    category: MistakeCategory
    occurrences: int = Field(ge=1)
    last_seen_at: datetime = Field(default_factory=utc_now)
    latest_prescription: str


class PlayerProfile(BaseModel):
    """Persistent longitudinal profile of player strengths, weaknesses, and progress."""

    id: str = "default_player"
    player_tag: str = Field(default="Player", min_length=1, max_length=64)
    primary_roles: list[AgentRole] = Field(default_factory=list)
    favorite_agents: list[str] = Field(default_factory=list)
    current_skill_scores: SkillScores = Field(default_factory=SkillScores)
    recurring_weaknesses: list[RecurringWeakness] = Field(default_factory=list)
    total_matches_analyzed: int = Field(default=0, ge=0)
    updated_at: datetime = Field(default_factory=utc_now)
