"""Persistence layer exports: domain schemas, SQLite manager, and repositories."""

from __future__ import annotations

from sentinel_ai.persistence.database import DatabaseManager
from sentinel_ai.persistence.models import (
    AgentRole,
    CaptureSource,
    CaptureSourceType,
    CoachingAudioAsset,
    CoachingRecommendation,
    MatchAnalysisReport,
    MistakeCategory,
    MistakeEvidence,
    PlayerProfile,
    PlayerSkillSnapshot,
    QualityPreset,
    RecordingQualityConfig,
    RecordingSession,
    RecordingStatus,
    RecurringWeakness,
    RoundSummary,
    SeverityLevel,
    SkillScores,
    TokenUsageSummary,
)
from sentinel_ai.persistence.repositories import (
    AnalysisRepository,
    AudioRepository,
    ProfileRepository,
    RecordingRepository,
)

__all__ = [
    "AgentRole",
    "AnalysisRepository",
    "AudioRepository",
    "CaptureSource",
    "CaptureSourceType",
    "CoachingAudioAsset",
    "CoachingRecommendation",
    "DatabaseManager",
    "MatchAnalysisReport",
    "MistakeCategory",
    "MistakeEvidence",
    "PlayerProfile",
    "PlayerSkillSnapshot",
    "ProfileRepository",
    "QualityPreset",
    "RecordingQualityConfig",
    "RecordingRepository",
    "RecordingSession",
    "RecordingStatus",
    "RecurringWeakness",
    "RoundSummary",
    "SeverityLevel",
    "SkillScores",
    "TokenUsageSummary",
]
