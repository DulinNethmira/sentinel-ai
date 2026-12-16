"""Runtime hardware, encoder, resolution, and FPS capability validation."""

from __future__ import annotations

import logging
import subprocess
import time
from dataclasses import dataclass

from sentinel_ai.capture.displays import enumerate_desktop_loopback_devices
from sentinel_ai.config.settings import CaptureBackendPreference, RecordingResolutionOption
from sentinel_ai.persistence.models import CaptureSource

logger = logging.getLogger("sentinel_ai.capture.capabilities")

_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_ENCODER_PRIORITY = ("h264_nvenc", "h264_qsv", "h264_amf", "libx264")
_RUNTIME_ENCODER_CACHE: dict[str, list[str]] = {}
_BACKEND_CACHE: dict[str, list[str]] = {}
_LOOPBACK_PROBE_CACHE: tuple[float, bool] | None = None
_LOOPBACK_CACHE_TTL_SEC = 4.0


@dataclass(frozen=True, slots=True)
class CaptureCapabilities:
    """Detected hardware and capture capabilities for a selected source."""

    ffmpeg_available: bool
    available_encoders: list[str]
    recommended_encoder: str
    supported_backends: list[str]
    supported_resolutions: list[RecordingResolutionOption]
    supported_fps: list[int]
    has_wasapi_loopback: bool


@dataclass(frozen=True, slots=True)
class CaptureValidationResult:
    """Validation verdict for a requested recording configuration."""

    valid: bool
    warnings: list[str]
    errors: list[str]
    resolved_backend: str
    resolved_encoder: str


def probe_runtime_encoders(
    ffmpeg_path: str | None, *, force_refresh: bool = False
) -> list[str]:
    """Probe H.264 encoders by verifying actual 1-frame runtime initialization."""
    if not ffmpeg_path:
        return []
    if not force_refresh and ffmpeg_path in _RUNTIME_ENCODER_CACHE:
        return list(_RUNTIME_ENCODER_CACHE[ffmpeg_path])

    candidates = list(_ENCODER_PRIORITY)
    try:
        listed = subprocess.run(
            [ffmpeg_path, "-hide_banner", "-encoders"],
            capture_output=True,
            text=True,
            timeout=5,
            creationflags=_NO_WINDOW,
        )
        if listed.returncode == 0:
            encoder_text = listed.stdout + listed.stderr
            filtered = [enc for enc in _ENCODER_PRIORITY if enc in encoder_text]
            if filtered:
                candidates = filtered
    except Exception as exc:
        logger.debug("FFmpeg encoder listing failed cleanly: %s", exc)

    verified: list[str] = []
    for enc in candidates:
        try:
            proc = subprocess.run(
                [
                    ffmpeg_path,
                    "-y",
                    "-hide_banner",
                    "-loglevel",
                    "error",
                    "-f",
                    "lavfi",
                    "-i",
                    "color=c=black:s=640x360:r=30",
                    "-frames:v",
                    "1",
                    "-c:v",
                    enc,
                    "-f",
                    "null",
                    "-",
                ],
                capture_output=True,
                text=True,
                timeout=6,
                creationflags=_NO_WINDOW,
            )
            if proc.returncode == 0:
                verified.append(enc)
            else:
                logger.debug("Encoder %s unavailable at runtime: %s", enc, proc.stderr.strip())
        except Exception as exc:
            logger.debug("Encoder probe failed for %s: %s", enc, exc)

    _RUNTIME_ENCODER_CACHE[ffmpeg_path] = verified
    return list(verified)


def probe_capture_backends(
    ffmpeg_path: str | None, *, force_refresh: bool = False
) -> list[str]:
    """Detect supported Windows capture inputs in the configured FFmpeg binary."""
    if not ffmpeg_path:
        return []
    if not force_refresh and ffmpeg_path in _BACKEND_CACHE:
        return list(_BACKEND_CACHE[ffmpeg_path])

    backends: list[str] = []
    try:
        flt = subprocess.run(
            [ffmpeg_path, "-hide_banner", "-filters"],
            capture_output=True,
            text=True,
            timeout=5,
            creationflags=_NO_WINDOW,
        )
        if "ddagrab" in (flt.stdout + flt.stderr):
            backends.append("ddagrab")
    except Exception as exc:
        logger.debug("Failed to probe FFmpeg filters: %s", exc)

    try:
        dev = subprocess.run(
            [ffmpeg_path, "-hide_banner", "-devices"],
            capture_output=True,
            text=True,
            timeout=5,
            creationflags=_NO_WINDOW,
        )
        if "gdigrab" in (dev.stdout + dev.stderr):
            backends.append("gdigrab")
    except Exception as exc:
        logger.debug("Failed to probe FFmpeg devices: %s", exc)

    _BACKEND_CACHE[ffmpeg_path] = backends
    return list(backends)


def select_best_runtime_encoder(preferred: str, available: list[str]) -> str:
    """Pick preferred verified encoder, prioritizing NVENC > QSV > AMF > x264."""
    if preferred != "auto" and preferred in available:
        return preferred
    for candidate in _ENCODER_PRIORITY:
        if candidate in available:
            return candidate
    return "libx264"


def parse_resolution_option(
    resolution: RecordingResolutionOption, source: CaptureSource
) -> tuple[int, int]:
    """Return even target width/height for a resolution option against a capture source."""
    if resolution == "native":
        w, h = source.width, source.height
    else:
        w_s, h_s = resolution.split("x", maxsplit=1)
        w, h = int(w_s), int(h_s)
    return max(2, w - (w % 2)), max(2, h - (h % 2))


def _has_cached_loopback(*, force_refresh: bool = False) -> bool:
    global _LOOPBACK_PROBE_CACHE
    now = time.monotonic()
    if (
        not force_refresh
        and _LOOPBACK_PROBE_CACHE is not None
        and (now - _LOOPBACK_PROBE_CACHE[0]) < _LOOPBACK_CACHE_TTL_SEC
    ):
        return _LOOPBACK_PROBE_CACHE[1]
    has_loopback = len(enumerate_desktop_loopback_devices()) > 0
    _LOOPBACK_PROBE_CACHE = (now, has_loopback)
    return has_loopback


def detect_capture_capabilities(
    source: CaptureSource, ffmpeg_path: str | None
) -> CaptureCapabilities:
    """Inspect real hardware encoders, capture APIs, resolutions, and FPS support."""
    encoders = probe_runtime_encoders(ffmpeg_path)
    backends = probe_capture_backends(ffmpeg_path)
    rec_encoder = select_best_runtime_encoder("auto", encoders)

    res_options: list[RecordingResolutionOption] = ["native"]
    for opt, (rw, rh) in (
        ("1920x1080", (1920, 1080)),
        ("1600x900", (1600, 900)),
        ("1280x720", (1280, 720)),
    ):
        if source.width >= rw and source.height >= rh:
            res_options.append(opt)  # type: ignore[arg-type]

    fps_options: list[int] = [30]
    if source.refresh_hz >= 58.0 or source.source_type == "window":
        fps_options.append(60)
    if source.refresh_hz >= 118.0:
        fps_options.append(120)

    has_loopback = _has_cached_loopback()
    return CaptureCapabilities(
        ffmpeg_available=bool(ffmpeg_path),
        available_encoders=encoders,
        recommended_encoder=rec_encoder,
        supported_backends=backends,
        supported_resolutions=res_options,
        supported_fps=fps_options,
        has_wasapi_loopback=has_loopback,
    )


def validate_capture_configuration(
    *,
    source: CaptureSource,
    resolution: RecordingResolutionOption,
    fps: int,
    backend_pref: CaptureBackendPreference,
    encoder_pref: str,
    ffmpeg_path: str | None,
) -> CaptureValidationResult:
    """Validate that the requested resolution, FPS, backend, and encoder are supported."""
    errors: list[str] = []
    warnings: list[str] = []

    if not ffmpeg_path:
        errors.append("FFmpeg executable not found. Configure FFmpeg path in AI Settings.")
        return CaptureValidationResult(
            valid=False,
            warnings=warnings,
            errors=errors,
            resolved_backend="gdigrab",
            resolved_encoder="libx264",
        )

    caps = detect_capture_capabilities(source, ffmpeg_path)
    if not caps.supported_backends:
        errors.append("No supported Windows capture backend (ddagrab/gdigrab) found in FFmpeg.")

    # Resolve backend compatibility with source type
    if source.source_type == "window":
        if "gdigrab" in caps.supported_backends:
            resolved_backend = "gdigrab"
            if backend_pref == "ddagrab":
                warnings.append(
                    "Window sources use Windows GDI (gdigrab); switched from ddagrab."
                )
        else:
            errors.append("Window capture requires gdigrab support in FFmpeg.")
            resolved_backend = "gdigrab"
    else:
        if backend_pref != "auto":
            if backend_pref in caps.supported_backends:
                resolved_backend = backend_pref
            else:
                errors.append(f"Selected capture backend '{backend_pref}' is not available.")
                resolved_backend = (
                    caps.supported_backends[0] if caps.supported_backends else "gdigrab"
                )
        else:
            resolved_backend = (
                "ddagrab"
                if "ddagrab" in caps.supported_backends
                else (caps.supported_backends[0] if caps.supported_backends else "gdigrab")
            )

    # Validate resolution against source native dimensions
    target_w, target_h = parse_resolution_option(resolution, source)
    if resolution != "native" and (target_w > source.width or target_h > source.height):
        errors.append(
            f"Resolution {target_w}×{target_h} exceeds source native bounds "
            f"({source.width}×{source.height}). Select Native or a smaller resolution."
        )

    # Validate FPS against monitor refresh rate (with 2 Hz tolerance for 59.94/119.88 Hz)
    if source.source_type == "display" and fps > (source.refresh_hz + 2.0):
        errors.append(
            f"{fps} FPS exceeds the selected monitor's refresh rate "
            f"({source.refresh_hz:.0f} Hz). Select 30 or 60 FPS, or use a 120Hz+ monitor."
        )

    # Validate encoder availability
    if not caps.available_encoders:
        errors.append("No working H.264 encoder detected in FFmpeg.")
        resolved_encoder = "libx264"
    else:
        resolved_encoder = select_best_runtime_encoder(encoder_pref, caps.available_encoders)
        if encoder_pref != "auto" and encoder_pref not in caps.available_encoders:
            warnings.append(
                f"Preferred encoder '{encoder_pref}' is unavailable on this hardware; "
                f"using '{resolved_encoder}'."
            )
        if resolved_encoder == "libx264" and fps >= 60 and target_w >= 1920:
            warnings.append(
                "Software encoding (libx264) at 1080p60+ increases CPU load; NVENC/QSV is "
                "recommended for minimal gaming impact."
            )

    return CaptureValidationResult(
        valid=len(errors) == 0,
        warnings=warnings,
        errors=errors,
        resolved_backend=resolved_backend,
        resolved_encoder=resolved_encoder,
    )
