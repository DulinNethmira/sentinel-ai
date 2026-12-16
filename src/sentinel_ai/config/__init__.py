"""Configuration, paths, logging, and Windows Credential Manager access."""

from __future__ import annotations

from sentinel_ai.config.credentials import CredentialBackendError, CredentialManager
from sentinel_ai.config.logging_setup import configure_logging
from sentinel_ai.config.paths import AppPaths, default_data_root
from sentinel_ai.config.settings import (
    ANALYSIS_MODEL_CHOICES,
    DEFAULT_ANALYSIS_MODEL,
    DEFAULT_TRANSCRIPTION_MODEL,
    DEFAULT_TTS_MODEL,
    TTS_MODEL_CHOICES,
    AnalysisModelId,
    AppSettings,
    CaptureBackendPreference,
    QualityPresetName,
    RecordingResolutionOption,
    SettingsStore,
    ThinkingLevel,
    TtsModelId,
    VideoProcessingMode,
)

__all__ = [
    "ANALYSIS_MODEL_CHOICES",
    "DEFAULT_ANALYSIS_MODEL",
    "DEFAULT_TRANSCRIPTION_MODEL",
    "DEFAULT_TTS_MODEL",
    "TTS_MODEL_CHOICES",
    "AnalysisModelId",
    "AppPaths",
    "AppSettings",
    "CaptureBackendPreference",
    "CredentialBackendError",
    "CredentialManager",
    "QualityPresetName",
    "RecordingResolutionOption",
    "SettingsStore",
    "ThinkingLevel",
    "TtsModelId",
    "VideoProcessingMode",
    "configure_logging",
    "default_data_root",
]
