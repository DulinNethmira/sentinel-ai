"""Application settings schema and persistent JSON store."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

AnalysisModelId = Literal[
    "gemini-3.8-flash",
    "gemini-4-hydrogen",
    "gemini-4-neon",
    "gemini-3.5-flash-lite",
]
TtsModelId = Literal[
    "gemini-3.8-flash-tts",
    "gemini-3.8-flash-lite-tts",
]
QualityPresetName = Literal["performance", "balanced", "high", "custom"]
VideoProcessingMode = Literal["agentic", "static"]
RecordingResolutionOption = Literal["native", "1920x1080", "1600x900", "1280x720"]
CaptureBackendPreference = Literal["auto", "ddagrab", "gdigrab"]
ThinkingLevel = Literal["low", "medium", "high"]

DEFAULT_ANALYSIS_MODEL: AnalysisModelId = "gemini-3.8-flash"
DEFAULT_TTS_MODEL: TtsModelId = "gemini-3.8-flash-tts"
DEFAULT_TRANSCRIPTION_MODEL: str = "gemini-3.5-transcribe"

ANALYSIS_MODEL_CHOICES: tuple[tuple[AnalysisModelId, str], ...] = (
    ("gemini-3.8-flash", "Gemini 3.8 Flash (Recommended · Multimodal Video)"),
    ("gemini-4-hydrogen", "Gemini 4 Hydrogen (Balanced Frontier)"),
    ("gemini-4-neon", "Gemini 4 Neon (Deep Tactical Reasoning)"),
    ("gemini-3.5-flash-lite", "Gemini 3.5 Flash-Lite (Fast / Low Cost)"),
)

TTS_MODEL_CHOICES: tuple[tuple[TtsModelId, str], ...] = (
    ("gemini-3.8-flash-tts", "Gemini 3.8 Flash TTS (Studio Quality)"),
    ("gemini-3.8-flash-lite-tts", "Gemini 3.8 Flash-Lite TTS (Low Latency)"),
)


class AppSettings(BaseModel):
    """User-configurable settings stored locally in JSON (never secrets)."""

    capture_fps: int = Field(default=30, ge=15, le=120)
    recording_resolution: RecordingResolutionOption = "native"
    preferred_display_id: str | None = None
    capture_backend: CaptureBackendPreference = "auto"
    quality_preset: QualityPresetName = "performance"
    video_bitrate_kbps: int = Field(default=6000, ge=2000, le=50000)
    preferred_encoder: Literal["auto", "h264_nvenc", "h264_amf", "h264_qsv", "libx264"] = "auto"
    capture_audio: bool = True
    desktop_audio_device: str | None = None
    capture_microphone: bool = False
    audio_input_device: str | None = None
    analysis_model: AnalysisModelId = DEFAULT_ANALYSIS_MODEL
    video_processing_mode: VideoProcessingMode = "agentic"
    analysis_thinking_level: ThinkingLevel = "medium"
    tts_model: TtsModelId = DEFAULT_TTS_MODEL
    tts_voice: str = Field(default="Orus", min_length=1, max_length=128)
    tts_style: str = Field(
        default="confident, analytical, encouraging esports coach",
        min_length=1,
        max_length=256,
    )
    speaking_speed: float = Field(default=1.0, ge=0.5, le=2.0)
    audio_volume: int = Field(default=85, ge=0, le=100)
    ffmpeg_path: str | None = None
    recordings_dir_override: str | None = None
    delete_remote_file_after_analysis: bool = True
    confirm_before_upload: bool = True
    auto_generate_voice: bool = False
    auto_play_voice: bool = False
    transcription_model: str = DEFAULT_TRANSCRIPTION_MODEL
    voice_cache_max_mb: int = Field(default=150, ge=20, le=2000)
    voice_cache_max_age_days: int = Field(default=30, ge=1, le=365)
    local_only_mode: bool = False
    monthly_token_budget: int = Field(default=2_000_000, ge=0)
    max_upload_resolution: Literal["720p", "1080p"] = "720p"
    riot_auth_backend_url: str | None = None
    riot_region: Literal["na", "eu", "ap", "kr", "br", "latam"] = "ap"
    sync_riot_after_recording: bool = False
    reduced_motion: bool = False


class SettingsStore:
    """Loads and atomically persists AppSettings to disk."""

    def __init__(self, settings_path: Path) -> None:
        self._path = settings_path

    @property
    def path(self) -> Path:
        return self._path

    def load(self) -> AppSettings:
        """Load settings from JSON, returning defaults if the file is missing."""
        if not self._path.exists():
            return AppSettings()
        raw_text = self._path.read_text(encoding="utf-8")
        data = json.loads(raw_text)
        return AppSettings.model_validate(data)

    def save(self, settings: AppSettings) -> None:
        """Persist settings atomically using a temporary file."""
        self._path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = self._path.with_suffix(".tmp")
        payload = settings.model_dump_json(indent=2)
        tmp_path.write_text(payload, encoding="utf-8")
        tmp_path.replace(self._path)
