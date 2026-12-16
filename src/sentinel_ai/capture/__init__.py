"""Windows display, window, audio device, and capture capability discovery."""

from __future__ import annotations

from sentinel_ai.capture.capabilities import (
    CaptureCapabilities,
    CaptureValidationResult,
    detect_capture_capabilities,
    parse_resolution_option,
    probe_capture_backends,
    probe_runtime_encoders,
    select_best_runtime_encoder,
    validate_capture_configuration,
)
from sentinel_ai.capture.displays import (
    LoopbackDeviceInfo,
    enumerate_audio_inputs,
    enumerate_desktop_loopback_devices,
    enumerate_displays,
    enumerate_window_sources,
)

__all__ = [
    "CaptureCapabilities",
    "CaptureValidationResult",
    "LoopbackDeviceInfo",
    "detect_capture_capabilities",
    "enumerate_audio_inputs",
    "enumerate_desktop_loopback_devices",
    "enumerate_displays",
    "enumerate_window_sources",
    "parse_resolution_option",
    "probe_capture_backends",
    "probe_runtime_encoders",
    "select_best_runtime_encoder",
    "validate_capture_configuration",
]
