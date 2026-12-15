"""Application settings schema and persistent JSON store."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

AnalysisModelId = Literal[
    "gemini-4-hydrogen",
    "gemini-4-neon",
    "gemini-3.5-flash-lite",
]
TtsModelId = Literal[
    "gemini-3.8-flash-tts",
    "gemini-3.8-flash-lite-tts",
]
QualityPresetName = Literal["performance", "balanced", "high"]
VideoProcessingMode = Literal["agentic", "static"]


class AppSettings(BaseModel):
    """User-configurable settings stored locally in JSON (never secrets)."""

    capture_fps: int = Field(default=30, ge=15, le=60)
    quality_preset: QualityPresetName = "balanced"
    preferred_encoder: Literal["auto", "h264_nvenc", "h264_amf", "h264_qsv", "libx264"] = "auto"
    capture_audio: bool = True
    analysis_model: AnalysisModelId = "gemini-4-hydrogen"
    video_processing_mode: VideoProcessingMode = "agentic"
    tts_model: TtsModelId = "gemini-3.8-flash-tts"
    tts_voice: str = Field(default="Orus", min_length=1, max_length=128)
    tts_style: str = Field(
        default="confident, analytical, encouraging esports coach",
        min_length=1,
        max_length=256,
    )
    ffmpeg_path: str | None = None
    recordings_dir_override: str | None = None
    delete_remote_file_after_analysis: bool = True
    max_upload_resolution: Literal["720p", "1080p"] = "720p"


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
