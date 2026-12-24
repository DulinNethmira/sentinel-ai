"""Local FFmpeg desktop video recording, capability validation, and crash recovery."""

from __future__ import annotations

import json
import logging
import shutil
import subprocess
import sys
import threading
import time
from collections import deque
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from sentinel_ai.capture.capabilities import (
    parse_resolution_option,
    probe_runtime_encoders,
    select_best_runtime_encoder,
    validate_capture_configuration,
)
from sentinel_ai.config.settings import (
    CaptureBackendPreference,
    QualityPresetName,
    RecordingResolutionOption,
)
from sentinel_ai.persistence.models import CaptureSource
from sentinel_ai.recording.audio import WasapiLoopbackRecorder

logger = logging.getLogger("sentinel_ai.recording.recorder")

_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_BELOW_NORMAL_PRIORITY = getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0)
_CAPTURE_FLAGS = _NO_WINDOW | _BELOW_NORMAL_PRIORITY
_INPUT_THREAD_QUEUE_CACHE: dict[str, bool] = {}

QUALITY_PRESET_SPECS: dict[QualityPresetName, dict[str, object]] = {
    "performance": {
        "label": "Performance (1080p · 30 FPS · Lowest Overhead)",
        "bitrate_kbps": 6000,
        "recommended_fps": 30,
        "x264_preset": "veryfast",
        "hw_preset": "p1",
        "thread_queue_size": 16,
    },
    "balanced": {
        "label": "Balanced (1080p · 60 FPS · Recommended)",
        "bitrate_kbps": 10000,
        "recommended_fps": 60,
        "x264_preset": "fast",
        "hw_preset": "p3",
        "thread_queue_size": 24,
    },
    "high": {
        "label": "High Quality (1080p · 60 FPS · Sharp HUD)",
        "bitrate_kbps": 18000,
        "recommended_fps": 60,
        "x264_preset": "medium",
        "hw_preset": "p5",
        "thread_queue_size": 32,
    },
    "custom": {
        "label": "Custom Bitrate",
        "bitrate_kbps": 12000,
        "recommended_fps": 60,
        "x264_preset": "fast",
        "hw_preset": "p3",
        "thread_queue_size": 24,
    },
}


class RecordingError(RuntimeError):
    """Raised when FFmpeg recording cannot start or finalize."""


class CorruptedMediaError(RuntimeError):
    """Raised when a recording or imported video is unreadable or corrupted."""


@dataclass(frozen=True, slots=True)
class VideoMetadata:
    """Extracted video container and stream properties."""

    duration_seconds: float
    width: int
    height: int
    fps: int
    file_size_bytes: int


@dataclass(frozen=True, slots=True)
class ActiveCaptureInfo:
    """Metadata describing a currently active recording process."""

    session_id: str
    title: str
    output_path: Path
    video_part_path: Path
    audio_part_path: Path | None
    source: CaptureSource
    fps: int
    target_width: int
    target_height: int
    encoder: str
    capture_backend: str
    bitrate_kbps: int
    started_at: datetime
    started_monotonic: float
    desktop_audio_active: bool
    audio_warning: str | None = None


def _bundled_tool_candidates(exe_name: str) -> list[Path]:
    """Return candidate paths next to a frozen executable or inside PyInstaller _MEIPASS."""
    candidates: list[Path] = []
    if getattr(sys, "frozen", False):
        exe_dir = Path(sys.executable).resolve().parent
        candidates.extend([exe_dir / "ffmpeg" / exe_name, exe_dir / exe_name])
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            mp = Path(str(meipass))
            candidates.extend([mp / "ffmpeg" / exe_name, mp / exe_name])
    return candidates


def resolve_ffmpeg_executable(preferred_path: str | None = None) -> str | None:
    """Locate ffmpeg executable from user override, sidecar bundle, or system PATH."""
    if preferred_path:
        candidate = Path(preferred_path)
        if candidate.is_file():
            return str(candidate)
    for exe_name in ("ffmpeg.exe", "ffmpeg"):
        for cand in _bundled_tool_candidates(exe_name):
            if cand.is_file():
                return str(cand)
    return shutil.which("ffmpeg")


def resolve_ffprobe_executable(ffmpeg_path: str | None = None) -> str | None:
    """Locate ffprobe beside ffmpeg, in sidecar bundle, or on system PATH."""
    if ffmpeg_path:
        sibling = Path(ffmpeg_path).with_name("ffprobe.exe")
        if sibling.is_file():
            return str(sibling)
        sibling_unix = Path(ffmpeg_path).with_name("ffprobe")
        if sibling_unix.is_file():
            return str(sibling_unix)
    for exe_name in ("ffprobe.exe", "ffprobe"):
        for cand in _bundled_tool_candidates(exe_name):
            if cand.is_file():
                return str(cand)
    return shutil.which("ffprobe")


def probe_available_encoders(ffmpeg_path: str | None) -> list[str]:
    """Return runtime-verified H.264 encoders supported on this hardware."""
    return probe_runtime_encoders(ffmpeg_path)


def select_best_encoder(preferred: str, available: list[str]) -> str:
    """Select the best available H.264 encoder respecting user preference."""
    return select_best_runtime_encoder(preferred, available)


def resolve_target_dimensions(
    source: CaptureSource,
    resolution: RecordingResolutionOption,
) -> tuple[int, int]:
    """Compute even target output width and height from source and user option."""
    return parse_resolution_option(resolution, source)


def probe_video_metadata(file_path: Path, ffprobe_path: str | None = None) -> VideoMetadata:
    """Probe duration, resolution, FPS, and byte size, raising CorruptedMediaError if invalid."""
    if not file_path.is_file():
        raise FileNotFoundError(f"Video file not found: {file_path}")

    file_size = file_path.stat().st_size
    if file_size == 0:
        raise CorruptedMediaError(f"Video file is empty (0 bytes): {file_path.name}")

    probe_bin = ffprobe_path or resolve_ffprobe_executable()

    if probe_bin:
        try:
            proc = subprocess.run(
                [
                    probe_bin,
                    "-v",
                    "error",
                    "-print_format",
                    "json",
                    "-show_format",
                    "-show_streams",
                    str(file_path),
                ],
                capture_output=True,
                text=True,
                timeout=12,
                creationflags=_NO_WINDOW,
            )
            if proc.returncode == 0 and proc.stdout.strip():
                payload = json.loads(proc.stdout)
                video_stream = next(
                    (s for s in payload.get("streams", []) if s.get("codec_type") == "video"),
                    None,
                )
                fmt = payload.get("format", {})
                duration = float(fmt.get("duration") or 0.0)
                if video_stream:
                    width = int(video_stream.get("width") or 0)
                    height = int(video_stream.get("height") or 0)
                    fps_raw = str(video_stream.get("avg_frame_rate") or "30/1")
                    fps = _parse_frame_rate(fps_raw)
                    if duration <= 0.0:
                        duration = float(video_stream.get("duration") or 0.0)
                    if width > 0 and height > 0:
                        return VideoMetadata(
                            duration_seconds=max(0.0, duration),
                            width=width,
                            height=height,
                            fps=max(1, fps),
                            file_size_bytes=file_size,
                        )
        except Exception as exc:
            logger.debug("ffprobe metadata lookup failed, trying OpenCV: %s", exc)

    return _probe_with_opencv(file_path, file_size)


def _parse_frame_rate(rate_str: str) -> int:
    if "/" in rate_str:
        num_s, den_s = rate_str.split("/", maxsplit=1)
        try:
            num = float(num_s)
            den = float(den_s)
            if den > 0:
                return max(1, int(round(num / den)))
        except ValueError:
            return 30
    try:
        return max(1, int(round(float(rate_str))))
    except ValueError:
        return 30


def _probe_with_opencv(file_path: Path, file_size: int) -> VideoMetadata:
    try:
        import cv2

        cap = cv2.VideoCapture(str(file_path))
        if not cap.isOpened():
            raise CorruptedMediaError(
                f"Video file could not be opened or is corrupted: {file_path.name}"
            )
        try:
            width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
            height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
            fps_val = float(cap.get(cv2.CAP_PROP_FPS) or 30.0)
            frame_count = float(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0.0)
            ok, _frame = cap.read()
            if width <= 0 or height <= 0 or not ok:
                raise CorruptedMediaError(
                    f"Video file contains no decodable frames: {file_path.name}"
                )
            fps = max(1, int(round(fps_val))) if fps_val > 0 else 30
            duration = frame_count / fps if frame_count > 0 else 0.0
            return VideoMetadata(
                duration_seconds=max(0.0, duration),
                width=width,
                height=height,
                fps=fps,
                file_size_bytes=file_size,
            )
        finally:
            cap.release()
    except CorruptedMediaError:
        raise
    except Exception as exc:
        raise CorruptedMediaError(
            f"Unable to decode video file '{file_path.name}': {exc}"
        ) from exc


def recover_partial_mp4(
    partial_path: Path,
    final_path: Path,
    *,
    audio_path: Path | None = None,
    ffmpeg_path: str | None = None,
) -> VideoMetadata:
    """Attempt to salvage a fragmented or interrupted MP4 into a clean faststart MP4."""
    if not partial_path.is_file() or partial_path.stat().st_size == 0:
        raise CorruptedMediaError("Partial recording file is missing or empty.")

    ffmpeg_bin = resolve_ffmpeg_executable(ffmpeg_path)
    ffprobe_bin = resolve_ffprobe_executable(ffmpeg_bin)
    if not ffmpeg_bin:
        shutil.move(str(partial_path), str(final_path))
        return probe_video_metadata(final_path, ffprobe_path=ffprobe_bin)

    cmd: list[str] = [
        ffmpeg_bin,
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-err_detect",
        "ignore_err",
        "-i",
        str(partial_path),
    ]
    has_audio = bool(audio_path and audio_path.is_file() and audio_path.stat().st_size > 44)
    if has_audio and audio_path is not None:
        cmd.extend(
            ["-i", str(audio_path), "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest"]
        )
    else:
        cmd.extend(["-c", "copy"])

    cmd.extend(["-movflags", "+faststart", str(final_path)])
    proc = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        timeout=30,
        creationflags=_NO_WINDOW,
    )
    if proc.returncode != 0 or not final_path.is_file() or final_path.stat().st_size == 0:
        # Fallback: move raw fragmented mp4 if playable directly
        if partial_path.is_file():
            shutil.move(str(partial_path), str(final_path))
        return probe_video_metadata(final_path, ffprobe_path=ffprobe_bin)

    partial_path.unlink(missing_ok=True)
    if has_audio and audio_path is not None:
        audio_path.unlink(missing_ok=True)
    return probe_video_metadata(final_path, ffprobe_path=ffprobe_bin)


def _supports_input_thread_queue(ffmpeg_bin: str) -> bool:
    """Return True only if this FFmpeg build supports -thread_queue_size as an input option.

    Newer FFmpeg builds report ``thread_queue_size`` as a muxer/output-only option
    ("queued packets per stream on the muxer") and abort when passed before ``-i``.
    """
    cached = _INPUT_THREAD_QUEUE_CACHE.get(ffmpeg_bin)
    if cached is not None:
        return cached
    supported = False
    try:
        proc = subprocess.run(
            [ffmpeg_bin, "-hide_banner", "-h", "long"],
            capture_output=True,
            text=True,
            timeout=5,
            creationflags=_NO_WINDOW,
        )
        out = (proc.stdout or "") + "\n" + (proc.stderr or "")
        for line in out.splitlines():
            low = line.lower()
            if "-thread_queue_size" in low:
                if "demuxer" in low:
                    supported = True
                    break
                if "muxer" in low:
                    supported = False
                    break
    except Exception as exc:
        logger.debug("Could not probe FFmpeg -thread_queue_size mode: %s", exc)
        supported = False
    _INPUT_THREAD_QUEUE_CACHE[ffmpeg_bin] = supported
    return supported


class LocalRecorder:
    """Manages local FFmpeg + WASAPI desktop recording with crash recovery."""

    def __init__(self) -> None:
        self._process: subprocess.Popen[bytes] | None = None
        self._active_info: ActiveCaptureInfo | None = None
        self._ffmpeg_bin: str | None = None
        self._loopback = WasapiLoopbackRecorder()
        self._progress_lock = threading.Lock()
        self._progress_fields: dict[str, str] = {}
        self._stderr_tail: deque[str] = deque(maxlen=32)
        self._capture_error_count = 0

    @property
    def is_recording(self) -> bool:
        return self._process is not None and self._process.poll() is None

    @property
    def active_info(self) -> ActiveCaptureInfo | None:
        return self._active_info

    @property
    def ffmpeg_pid(self) -> int | None:
        proc = self._process
        if proc is not None and proc.poll() is None:
            return proc.pid
        return None

    @property
    def capture_error_count(self) -> int:
        return self._capture_error_count

    def get_live_progress(self) -> dict[str, str]:
        """Return a shallow copy of the latest FFmpeg `-progress` telemetry counters."""
        with self._progress_lock:
            return dict(self._progress_fields)

    def _start_pipe_drainers(self, proc: subprocess.Popen[bytes]) -> None:
        def _drain_progress() -> None:
            if proc.stdout is None:
                return
            try:
                for raw in iter(proc.stdout.readline, b""):
                    line = raw.decode("utf-8", errors="replace").strip()
                    if "=" in line:
                        k, v = line.split("=", maxsplit=1)
                        with self._progress_lock:
                            self._progress_fields[k.strip()] = v.strip()
            except Exception:
                pass

        def _drain_stderr() -> None:
            if proc.stderr is None:
                return
            try:
                for raw in iter(proc.stderr.readline, b""):
                    msg = raw.decode("utf-8", errors="replace").strip()
                    if msg:
                        with self._progress_lock:
                            self._stderr_tail.append(msg)
                            self._capture_error_count += 1
            except Exception:
                pass

        threading.Thread(target=_drain_progress, name="ffmpeg-progress", daemon=True).start()
        threading.Thread(target=_drain_stderr, name="ffmpeg-stderr", daemon=True).start()

    def has_crashed_unexpectedly(self) -> bool:
        """Return True if an active FFmpeg process exited on its own before stop()."""
        return self._process is not None and self._process.poll() is not None

    def start(
        self,
        *,
        session_id: str,
        title: str,
        output_path: Path,
        source: CaptureSource,
        fps: int,
        resolution: RecordingResolutionOption,
        quality_preset: QualityPresetName,
        preferred_encoder: str,
        capture_backend: CaptureBackendPreference = "auto",
        bitrate_kbps: int | None = None,
        capture_desktop_audio: bool = True,
        desktop_audio_device: str | None = None,
        capture_microphone: bool = False,
        audio_input_device: str | None = None,
        ffmpeg_path: str | None = None,
    ) -> ActiveCaptureInfo:
        """Validate capabilities and start an isolated local capture session."""
        if self.is_recording or self._process is not None:
            raise RecordingError("A recording session is already active or pending cleanup.")

        ffmpeg_bin = resolve_ffmpeg_executable(ffmpeg_path)
        validation = validate_capture_configuration(
            source=source,
            resolution=resolution,
            fps=fps,
            backend_pref=capture_backend,
            encoder_pref=preferred_encoder,
            ffmpeg_path=ffmpeg_bin,
        )
        if not validation.valid or not ffmpeg_bin:
            raise RecordingError(" ".join(validation.errors))

        output_path.parent.mkdir(parents=True, exist_ok=True)
        video_part_path = output_path.with_name(f".{output_path.stem}.part.mp4")
        audio_part_path = output_path.with_name(f".{output_path.stem}.loopback.wav")

        spec = QUALITY_PRESET_SPECS[quality_preset]
        effective_bitrate = (
            bitrate_kbps
            if quality_preset == "custom" and bitrate_kbps is not None
            else int(spec["bitrate_kbps"])
        )
        target_w, target_h = parse_resolution_option(resolution, source)
        encoder = validation.resolved_encoder

        # Candidate backends + zero-copy preference in fallback order
        if source.source_type == "window":
            candidate_attempts: list[tuple[str, bool]] = [("gdigrab", False)]
        elif capture_backend != "auto":
            if capture_backend == "ddagrab" and encoder == "h264_nvenc":
                candidate_attempts = [("ddagrab", True), ("ddagrab", False)]
            else:
                candidate_attempts = [(capture_backend, False)]
        else:
            if encoder == "h264_nvenc":
                candidate_attempts = [("ddagrab", True), ("ddagrab", False), ("gdigrab", False)]
            else:
                candidate_attempts = [("ddagrab", False), ("gdigrab", False)]

        audio_active = False
        audio_warning: str | None = None
        if capture_desktop_audio:
            audio_active = self._loopback.start(
                audio_part_path, preferred_device_name=desktop_audio_device
            )
            if not audio_active:
                audio_warning = self._loopback.last_error or "Desktop audio unavailable."
                logger.warning("Proceeding with video-only capture: %s", audio_warning)

        with self._progress_lock:
            self._progress_fields.clear()
            self._stderr_tail.clear()
            self._capture_error_count = 0

        use_tqs = _supports_input_thread_queue(ffmpeg_bin)
        attempt_errors: list[str] = []
        for backend, zero_copy in candidate_attempts:
            tqs_variants = [True, False] if use_tqs else [False]
            for with_tqs in tqs_variants:
                cmd = self._build_ffmpeg_command(
                    ffmpeg_bin=ffmpeg_bin,
                    backend=backend,
                    source=source,
                    fps=fps,
                    target_w=target_w,
                    target_h=target_h,
                    quality_preset=quality_preset,
                    bitrate_kbps=effective_bitrate,
                    encoder=encoder,
                    capture_microphone=capture_microphone,
                    audio_input_device=audio_input_device,
                    output_path=video_part_path,
                    zero_copy=zero_copy,
                    use_input_thread_queue=with_tqs,
                )
                logger.info(
                    "Starting FFmpeg capture (%s zero_copy=%s tqs=%s / %s @ %skbps): %s",
                    backend,
                    zero_copy,
                    with_tqs,
                    encoder,
                    effective_bitrate,
                    output_path.name,
                )
                proc = subprocess.Popen(
                    cmd,
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    creationflags=_CAPTURE_FLAGS,
                )
                time.sleep(0.45)
                if proc.poll() is None:
                    info = ActiveCaptureInfo(
                        session_id=session_id,
                        title=title,
                        output_path=output_path,
                        video_part_path=video_part_path,
                        audio_part_path=audio_part_path if audio_active else None,
                        source=source,
                        fps=fps,
                        target_width=target_w,
                        target_height=target_h,
                        encoder=encoder,
                        capture_backend=backend,
                        bitrate_kbps=effective_bitrate,
                        started_at=datetime.now(UTC),
                        started_monotonic=time.monotonic(),
                        desktop_audio_active=audio_active,
                        audio_warning=audio_warning,
                    )
                    self._process = proc
                    self._active_info = info
                    self._ffmpeg_bin = ffmpeg_bin
                    self._start_pipe_drainers(proc)
                    return info

                stderr_bytes = proc.stderr.read() if proc.stderr else b""
                err_text = stderr_bytes.decode("utf-8", errors="replace").strip()[-350:]
                label = f"{backend}(zc)" if zero_copy else backend
                logger.warning(
                    "Capture backend %s (tqs=%s) exited early: %s", label, with_tqs, err_text
                )
                if with_tqs and "thread_queue_size" in err_text.lower():
                    _INPUT_THREAD_QUEUE_CACHE[ffmpeg_bin] = False
                    use_tqs = False
                    continue
                if err_text:
                    attempt_errors.append(f"{label}: {err_text}")
                break

        if audio_active:
            self._loopback.stop()
            audio_part_path.unlink(missing_ok=True)
        video_part_path.unlink(missing_ok=True)
        summary = " | ".join(attempt_errors[-2:]) if attempt_errors else "backend startup failed"
        raise RecordingError(
            f"Unable to start screen capture ({summary}). "
            "Ensure VALORANT is in Windowed Fullscreen and the selected source is visible."
        )

    def stop(self) -> tuple[ActiveCaptureInfo, VideoMetadata]:
        """Gracefully finalize the active recording, mux desktop audio, and probe metadata."""
        if self._process is None or self._active_info is None:
            raise RecordingError("No active recording session to stop.")

        proc = self._process
        info = self._active_info
        ffmpeg_bin = self._ffmpeg_bin
        self._process = None
        self._active_info = None
        self._ffmpeg_bin = None

        if proc.poll() is None:
            try:
                if proc.stdin is not None:
                    proc.stdin.write(b"q\n")
                    proc.stdin.flush()
                proc.wait(timeout=8.0)
            except Exception:
                logger.warning("FFmpeg did not exit cleanly on 'q'; terminating process.")
                proc.terminate()
                try:
                    proc.wait(timeout=4.0)
                except Exception:
                    proc.kill()

        wav_path: Path | None = None
        if info.desktop_audio_active:
            wav_path = self._loopback.stop()

        if not info.video_part_path.is_file() or info.video_part_path.stat().st_size == 0:
            with self._progress_lock:
                stderr_tail = "\n".join(self._stderr_tail)[-300:]
            if not stderr_tail and proc.stderr is not None:
                try:
                    stderr_tail = proc.stderr.read().decode("utf-8", errors="replace")[-300:]
                except Exception:
                    pass
            if wav_path:
                wav_path.unlink(missing_ok=True)
            raise RecordingError(
                f"Recording file was not finalized cleanly: {stderr_tail or 'empty output'}"
            )

        meta = self._mux_or_finalize(
            video_part=info.video_part_path,
            audio_part=wav_path,
            final_path=info.output_path,
            ffmpeg_bin=ffmpeg_bin,
        )
        return info, meta

    def recover_after_crash(self) -> tuple[ActiveCaptureInfo, VideoMetadata | None, str]:
        """Recover partial fragmented MP4 data if FFmpeg terminated unexpectedly."""
        if self._process is None or self._active_info is None:
            raise RecordingError("No crashed recording session to recover.")

        proc = self._process
        info = self._active_info
        ffmpeg_bin = self._ffmpeg_bin
        self._process = None
        self._active_info = None
        self._ffmpeg_bin = None

        with self._progress_lock:
            stderr_tail = "\n".join(self._stderr_tail).strip()[-300:]
        if not stderr_tail and proc.stderr is not None:
            try:
                stderr_tail = proc.stderr.read().decode("utf-8", errors="replace").strip()[-300:]
            except Exception:
                pass

        wav_path: Path | None = None
        if info.desktop_audio_active:
            wav_path = self._loopback.stop()

        if info.video_part_path.is_file() and info.video_part_path.stat().st_size > 0:
            try:
                meta = recover_partial_mp4(
                    info.video_part_path,
                    info.output_path,
                    audio_path=wav_path,
                    ffmpeg_path=ffmpeg_bin,
                )
                return info, meta, stderr_tail
            except Exception as exc:
                logger.warning("Partial MP4 recovery failed: %s", exc)

        if wav_path:
            wav_path.unlink(missing_ok=True)
        info.video_part_path.unlink(missing_ok=True)
        return info, None, stderr_tail

    @staticmethod
    def _mux_or_finalize(
        *,
        video_part: Path,
        audio_part: Path | None,
        final_path: Path,
        ffmpeg_bin: str | None,
    ) -> VideoMetadata:
        ffprobe_bin = resolve_ffprobe_executable(ffmpeg_bin)
        has_audio = bool(audio_part and audio_part.is_file() and audio_part.stat().st_size > 44)

        if ffmpeg_bin:
            cmd = [ffmpeg_bin, "-y", "-hide_banner", "-loglevel", "error", "-i", str(video_part)]
            if has_audio and audio_part is not None:
                cmd.extend(
                    [
                        "-i",
                        str(audio_part),
                        "-c:v",
                        "copy",
                        "-c:a",
                        "aac",
                        "-b:a",
                        "192k",
                        "-shortest",
                    ]
                )
            else:
                cmd.extend(["-c", "copy"])
            cmd.extend(["-movflags", "+faststart", str(final_path)])

            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=45,
                creationflags=_NO_WINDOW,
            )
            if proc.returncode == 0 and final_path.is_file() and final_path.stat().st_size > 0:
                video_part.unlink(missing_ok=True)
                if audio_part is not None:
                    audio_part.unlink(missing_ok=True)
                return probe_video_metadata(final_path, ffprobe_path=ffprobe_bin)
            logger.warning("Final MP4 remux failed (%s); keeping raw video.", proc.stderr.strip())

        shutil.move(str(video_part), str(final_path))
        if audio_part is not None:
            audio_part.unlink(missing_ok=True)
        return probe_video_metadata(final_path, ffprobe_path=ffprobe_bin)

    @staticmethod
    def _build_ffmpeg_command(
        *,
        ffmpeg_bin: str,
        backend: str,
        source: CaptureSource,
        fps: int,
        target_w: int,
        target_h: int,
        quality_preset: QualityPresetName,
        bitrate_kbps: int,
        encoder: str,
        capture_microphone: bool,
        audio_input_device: str | None,
        output_path: Path,
        zero_copy: bool = True,
        use_input_thread_queue: bool = True,
    ) -> list[str]:
        spec = QUALITY_PRESET_SPECS[quality_preset]
        queue_size = str(spec.get("thread_queue_size", 24))
        tqs_args = ["-thread_queue_size", queue_size] if use_input_thread_queue else []
        needs_scale = target_w != source.width or target_h != source.height
        use_zero_copy_d3d11 = (
            zero_copy
            and backend == "ddagrab"
            and encoder == "h264_nvenc"
            and not needs_scale
        )
        cmd: list[str] = [
            ffmpeg_bin,
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-progress",
            "pipe:1",
            "-stats_period",
            "2",
        ]

        vf_chain: str | None = None
        if backend == "ddagrab":
            cmd.extend(
                [
                    *tqs_args,
                    "-f",
                    "lavfi",
                    "-i",
                    f"ddagrab=output_idx={source.adapter_index}:framerate={fps}:draw_mouse=1",
                ]
            )
            if use_zero_copy_d3d11:
                # Zero-copy GPU path: D3D11 textures pass directly into h264_nvenc.
                vf_chain = None
            else:
                target_fmt = "yuv420p" if encoder == "libx264" else "nv12"
                if needs_scale:
                    vf_chain = (
                        f"hwdownload,format=bgra,scale={target_w}:{target_h},format={target_fmt}"
                    )
                else:
                    vf_chain = f"hwdownload,format=bgra,format={target_fmt}"
        elif source.source_type == "window" and source.id.startswith("window:"):
            win_title = source.id.removeprefix("window:")
            cmd.extend(
                [
                    *tqs_args,
                    "-f",
                    "gdigrab",
                    "-framerate",
                    str(fps),
                    "-draw_mouse",
                    "1",
                    "-i",
                    f"title={win_title}",
                ]
            )
            target_fmt = "yuv420p" if encoder == "libx264" else "nv12"
            vf_chain = (
                f"scale={target_w}:{target_h},format={target_fmt}"
                if needs_scale
                else f"format={target_fmt}"
            )
        else:
            cmd.extend(
                [
                    *tqs_args,
                    "-f",
                    "gdigrab",
                    "-framerate",
                    str(fps),
                    "-offset_x",
                    str(source.x),
                    "-offset_y",
                    str(source.y),
                    "-video_size",
                    f"{source.width}x{source.height}",
                    "-draw_mouse",
                    "1",
                    "-i",
                    "desktop",
                ]
            )
            target_fmt = "yuv420p" if encoder == "libx264" else "nv12"
            vf_chain = (
                f"scale={target_w}:{target_h},format={target_fmt}"
                if needs_scale
                else f"format={target_fmt}"
            )

        has_mic = False
        if capture_microphone and audio_input_device:
            cmd.extend(
                [
                    *tqs_args,
                    "-f",
                    "dshow",
                    "-i",
                    f"audio={audio_input_device}",
                ]
            )
            has_mic = True

        if vf_chain:
            cmd.extend(["-vf", vf_chain])
        cmd.extend(["-c:v", encoder])
        if encoder == "libx264":
            cmd.extend(
                ["-preset", str(spec["x264_preset"]), "-pix_fmt", "yuv420p", "-threads", "2"]
            )
        elif encoder == "h264_nvenc":
            nvenc_tune = "ull" if quality_preset == "performance" else "ll"
            cmd.extend(
                [
                    "-preset",
                    str(spec["hw_preset"]),
                    "-tune",
                    nvenc_tune,
                    "-rc",
                    "vbr",
                    "-cq",
                    "23" if quality_preset == "performance" else "21",
                    "-rc-lookahead",
                    "0",
                    "-no-scenecut",
                    "1",
                    "-spatial-aq",
                    "0",
                    "-b_adapt",
                    "0",
                    "-surfaces",
                    "4",
                    "-threads",
                    "1",
                ]
            )
        else:
            cmd.extend(["-threads", "2"])

        bitrate_str = f"{bitrate_kbps}k"
        maxrate_str = f"{int(bitrate_kbps * 1.25)}k"
        bufsize_str = f"{bitrate_kbps * 2}k"
        cmd.extend(
            [
                "-b:v",
                bitrate_str,
                "-maxrate",
                maxrate_str,
                "-bufsize",
                bufsize_str,
                "-g",
                str(max(15, fps)),
                "-r",
                str(fps),
            ]
        )

        if has_mic:
            cmd.extend(["-c:a", "aac", "-b:a", "160k"])
        else:
            cmd.append("-an")

        # Write fragmented MP4 during capture so partial recordings survive unexpected exits.
        cmd.extend(
            [
                "-movflags",
                "frag_keyframe+empty_moov+default_base_moof",
                str(output_path),
            ]
        )
        return cmd
