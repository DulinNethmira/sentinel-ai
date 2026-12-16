"""Pydantic v2 domain models for SENTINEL AI."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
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
QualityPreset = Literal["performance", "balanced", "high", "custom"]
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
EvidenceSource = Literal[
    "screen_visual",
    "minimap_indicator",
    "hud_readout",
    "audio_cue",
    "uncertain",
]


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
    refresh_hz: float = Field(default=60.0, ge=1.0)


class RecordingQualityConfig(BaseModel):
    """Encoding parameters derived from a quality preset or custom override."""

    preset: QualityPreset = "balanced"
    fps: int = Field(default=30, ge=15, le=120)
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
    started_at: datetime | None = None
    ended_at: datetime | None = None
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)

    @property
    def filename(self) -> str:
        """Return the base filename of the recording."""
        return Path(self.file_path).name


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
    confidence: float = Field(default=0.8, ge=0.0, le=1.0)
    evidence_source: EvidenceSource = "screen_visual"
    thumbnail_path: str | None = None


class ImportantTimestamp(BaseModel):
    """Salient match timestamp identified during video preprocessing or AI review."""

    timestamp_seconds: float = Field(ge=0.0)
    label: str = Field(min_length=1, max_length=120)
    event_type: str = Field(default="gameplay", max_length=48)
    summary: str = Field(min_length=1)


class ObservableEvent(BaseModel):
    """Factual event observed in HUD, gameplay screen, or authorized minimap."""

    timestamp_seconds: float = Field(ge=0.0)
    observation: str = Field(min_length=1)
    evidence: str = Field(min_length=1)
    evidence_source: EvidenceSource = "screen_visual"
    confidence: float = Field(default=0.8, ge=0.0, le=1.0)


class StructuredFinding(BaseModel):
    """Detailed finding for positive decisions or uncertain observations."""

    timestamp_seconds: float = Field(ge=0.0)
    category: MistakeCategory = "tactical"
    observation: str = Field(min_length=1)
    evidence: str = Field(min_length=1)
    why_it_matters: str = Field(min_length=1)
    confidence: float = Field(default=0.75, ge=0.0, le=1.0)
    suggested_improvement: str = Field(min_length=1)
    evidence_source: EvidenceSource = "screen_visual"


class ReviewArea(BaseModel):
    """Segment or skill area flagged for closer manual or clip-level review."""

    start_seconds: float = Field(default=0.0, ge=0.0)
    end_seconds: float = Field(default=0.0, ge=0.0)
    topic: str = Field(min_length=1, max_length=160)
    reason: str = Field(min_length=1)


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
    map_confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    agent_name: str = Field(default="Unknown", min_length=1)
    agent_role: AgentRole = "Unknown"
    agent_confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    match_outcome: Literal["win", "loss", "draw", "unknown"] = "unknown"
    scoreline: str = "Unknown"
    overall_rating: float = Field(default=50.0, ge=0.0, le=100.0)
    executive_summary: str = Field(min_length=1)
    mechanical_summary: str = Field(min_length=1)
    tactical_summary: str = Field(min_length=1)
    economy_summary: str = Field(min_length=1)
    skill_scores: SkillScores = Field(default_factory=SkillScores)
    round_summaries: list[RoundSummary] = Field(default_factory=list)
    important_timestamps: list[ImportantTimestamp] = Field(default_factory=list)
    observable_events: list[ObservableEvent] = Field(default_factory=list)
    positive_decisions: list[StructuredFinding] = Field(default_factory=list)
    mistakes: list[MistakeEvidence] = Field(default_factory=list)
    uncertain_observations: list[StructuredFinding] = Field(default_factory=list)
    areas_for_review: list[ReviewArea] = Field(default_factory=list)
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


class TrainingPlanItem(BaseModel):
    """Structured practice routine tracked in the Coaching Centre training plan."""

    id: str = Field(default_factory=new_id)
    report_id: str | None = None
    title: str = Field(min_length=1, max_length=160)
    category: MistakeCategory = "tactical"
    skill_being_trained: str = Field(default="Tactical Decision-Making", max_length=120)
    reason_for_training: str = Field(default="", max_length=400)
    drill_description: str = Field(min_length=1, max_length=600)
    time_allocation: str = Field(default="15 minutes", max_length=60)
    difficulty: Literal["Beginner", "Intermediate", "Advanced"] = "Intermediate"
    expected_learning_objective: str = Field(default="", max_length=400)
    progress_evaluation: str = Field(default="", max_length=400)
    target_frequency: str = Field(default="15 min before queue", max_length=80)
    completed: bool = False
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)


class KnowledgeEntry(BaseModel):
    """User-added personal coaching note or imported reference learning material."""

    id: str = Field(default_factory=new_id)
    topic_key: str = Field(default="competitive_decision_making", max_length=64)
    title: str = Field(min_length=1, max_length=160)
    content: str = Field(min_length=1)
    source: str = Field(default="Personal Coaching Note", min_length=1, max_length=240)
    entry_type: Literal["personal_note", "reference_doc"] = "personal_note"
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)


RiotConnectionState = Literal[
    "not_connected",
    "riot_approval_required",
    "credentials_not_configured",
    "connecting",
    "connected",
    "auth_expired",
    "disconnected",
    "sync_failed",
]

DataSourceType = Literal["official_riot", "user_provided", "derived", "ai_visual_analysis"]
VerificationStatus = Literal["verified", "unverified"]
RiotRegionCode = Literal["na", "eu", "ap", "kr", "br", "latam"]

CompetitiveRankTier = Literal[
    "Unranked",
    "Iron",
    "Bronze",
    "Silver",
    "Gold",
    "Platinum",
    "Diamond",
    "Ascendant",
    "Immortal",
    "Radiant",
]

RankGroupKey = Literal[
    "iron_bronze",
    "silver_gold",
    "platinum_diamond",
    "ascendant",
    "immortal",
    "radiant",
]


class DataProvenance(BaseModel):
    """Source, verification, and freshness metadata for a competitive profile field."""

    source: DataSourceType = "user_provided"
    verification_status: VerificationStatus = "unverified"
    last_updated_at: datetime = Field(default_factory=utc_now)
    note: str = Field(default="Manually configured by player.", max_length=240)


class PlayerCompetitiveProfile(BaseModel):
    """Persistent competitive profile spanning Riot account status and rank context."""

    id: str = "default_player"
    # Account identity (only populated via official RSO authorization)
    riot_id: str | None = Field(default=None, max_length=80)
    puuid: str | None = Field(default=None, max_length=128)
    region: RiotRegionCode = "ap"
    connection_state: RiotConnectionState = "not_connected"
    account_verification_status: VerificationStatus = "unverified"
    last_synced_at: datetime | None = None

    # Competitive identity (explicitly distinguishes verified vs user-provided)
    current_rank: CompetitiveRankTier = "Unranked"
    rank_division: int | None = Field(default=None, ge=1, le=3)
    rr: int | None = Field(default=None, ge=0, le=2000)
    peak_rank: CompetitiveRankTier | None = None
    current_act: str = Field(default="", max_length=80)
    preferred_queue: Literal["competitive", "unrated", "swiftplay", "deathmatch"] = "competitive"
    primary_agents: list[str] = Field(default_factory=list)
    secondary_agents: list[str] = Field(default_factory=list)
    preferred_roles: list[AgentRole] = Field(default_factory=list)
    experience_level: str = Field(default="", max_length=120)
    improvement_goals: str = Field(default="", max_length=600)

    # Provenance & update timestamps (never fabricates official verification)
    rank_source: DataSourceType = "user_provided"
    rank_verification_status: VerificationStatus = "unverified"
    rank_updated_at: datetime = Field(default_factory=utc_now)
    rr_provenance: DataProvenance = Field(
        default_factory=lambda: DataProvenance(
            source="user_provided",
            verification_status="unverified",
            note="Not available without manual input or official Act leaderboard verification.",
        )
    )
    profile_provenance: DataProvenance = Field(default_factory=DataProvenance)
    updated_at: datetime = Field(default_factory=utc_now)


class RiotMatchRecord(BaseModel):
    """Normalized match history record sourced from official VAL-MATCH-V1 responses."""

    match_id: str = Field(min_length=1)
    puuid: str = Field(min_length=1)
    queue_id: str = "competitive"
    is_ranked: bool = True
    season_id: str = ""
    map_id: str = ""
    map_name: str = "Unknown"
    game_start_at: datetime
    game_length_ms: int = Field(default=0, ge=0)
    rounds_played: int = Field(default=0, ge=0)
    team_won: bool | None = None
    agent_id: str = ""
    agent_name: str = "Unknown"
    kills: int = Field(default=0, ge=0)
    deaths: int = Field(default=0, ge=0)
    assists: int = Field(default=0, ge=0)
    score: int | None = Field(default=None, ge=0)
    headshots: int | None = Field(default=None, ge=0)
    bodyshots: int | None = Field(default=None, ge=0)
    legshots: int | None = Field(default=None, ge=0)
    damage_dealt: int | None = Field(default=None, ge=0)
    ability_casts: dict[str, int] = Field(default_factory=dict)
    competitive_tier: int | None = Field(default=None, ge=0)
    source: DataSourceType = "official_riot"
    raw_coverage_note: str = Field(
        default="Official VAL-MATCH-V1 match window",
        max_length=240,
    )
    round_stats_json: str = "[]"
    synced_at: datetime = Field(default_factory=utc_now)


class RiotSyncLogEntry(BaseModel):
    """Audit trail entry for explicit/post-session Riot account synchronization attempts."""

    id: str = Field(default_factory=new_id)
    started_at: datetime = Field(default_factory=utc_now)
    finished_at: datetime | None = None
    status: Literal["success", "failed", "blocked_recording", "auth_required"] = "success"
    matches_added: int = Field(default=0, ge=0)
    detail_message: str = ""
    error_code: str | None = None


class RankHistoryEntry(BaseModel):
    """Point-in-time rank progression snapshot with source and verification tracking."""

    id: str = Field(default_factory=new_id)
    rank_tier: CompetitiveRankTier = "Unranked"
    rank_division: int | None = Field(default=None, ge=1, le=3)
    rr: int | None = Field(default=None, ge=0, le=2000)
    season_label: str = ""
    source: DataSourceType = "user_provided"
    verification_status: VerificationStatus = "unverified"
    recorded_at: datetime = Field(default_factory=utc_now)
    note: str = ""


class ContentCacheEntry(BaseModel):
    """Versioned VAL-CONTENT-V1 cache entry (maps, agents, game modes, acts)."""

    cache_key: str = Field(min_length=1)
    version: str = ""
    payload_json: str = "{}"
    updated_at: datetime = Field(default_factory=utc_now)


class CoachingQAEntry(BaseModel):
    """Persisted question and grounded coaching answer for a completed match review."""

    id: str = Field(default_factory=new_id)
    report_id: str = Field(min_length=1)
    question: str = Field(min_length=1, max_length=1000)
    answer: str = Field(min_length=1)
    source_mode: Literal["report_context", "gemini"] = "report_context"
    created_at: datetime = Field(default_factory=utc_now)
