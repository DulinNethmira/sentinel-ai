"""Local FFmpeg + WASAPI recording, audio loopback, metadata probing, and recovery."""

from __future__ import annotations

from sentinel_ai.recording.audio import WasapiLoopbackRecorder
from sentinel_ai.recording.recorder import (
    QUALITY_PRESET_SPECS,
    ActiveCaptureInfo,
    CorruptedMediaError,
    LocalRecorder,
    RecordingError,
    VideoMetadata,
    probe_available_encoders,
    probe_video_metadata,
    recover_partial_mp4,
    resolve_ffmpeg_executable,
    resolve_ffprobe_executable,
    resolve_target_dimensions,
    select_best_encoder,
)

__all__ = [
    "QUALITY_PRESET_SPECS",
    "ActiveCaptureInfo",
    "CorruptedMediaError",
    "LocalRecorder",
    "RecordingError",
    "VideoMetadata",
    "WasapiLoopbackRecorder",
    "probe_available_encoders",
    "probe_video_metadata",
    "recover_partial_mp4",
    "resolve_ffmpeg_executable",
    "resolve_ffprobe_executable",
    "resolve_target_dimensions",
    "select_best_encoder",
]
