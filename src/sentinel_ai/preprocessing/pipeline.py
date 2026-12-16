"""OpenCV scene/HUD sampling and FFmpeg upload-proxy video preprocessing."""

from __future__ import annotations

import logging
import subprocess
import threading
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import cv2
import numpy as np

from sentinel_ai.config.settings import ThinkingLevel
from sentinel_ai.recording.recorder import (
    VideoMetadata,
    probe_video_metadata,
    resolve_ffmpeg_executable,
    resolve_ffprobe_executable,
)

logger = logging.getLogger("sentinel_ai.preprocessing.pipeline")

_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_BELOW_NORMAL_PRIORITY = getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0)
_PREPROC_FLAGS = _NO_WINDOW | _BELOW_NORMAL_PRIORITY


class AnalysisCancelledError(RuntimeError):
    """Raised when a preprocessing or Gemini analysis task is cancelled by the user."""


@dataclass(frozen=True, slots=True)
class GameplaySegment:
    """Detected timestamp window containing elevated scene/HUD activity."""

    start_seconds: float
    end_seconds: float
    activity_score: float
    reason: str


@dataclass(frozen=True, slots=True)
class ExtractedKeyframe:
    """Representative JPEG frame extracted at a salient timestamp."""

    timestamp_seconds: float
    image_path: Path
    reason: str
    activity_score: float


@dataclass(frozen=True, slots=True)
class ExtractedClip:
    """Short representative MP4 clip trimmed around a high-activity gameplay segment."""

    start_seconds: float
    end_seconds: float
    clip_path: Path
    reason: str
    activity_score: float


@dataclass(frozen=True, slots=True)
class PreprocessedMedia:
    """Output bundle produced by post-match preprocessing for Gemini multimodal review."""

    recording_id: str
    source_path: Path
    upload_video_path: Path
    created_proxy: bool
    metadata: VideoMetadata
    segments: list[GameplaySegment]
    keyframes: list[ExtractedKeyframe]
    clips: list[ExtractedClip]


def _check_cancelled(cancel_event: threading.Event | None) -> None:
    if cancel_event is not None and cancel_event.is_set():
        raise AnalysisCancelledError("Analysis cancelled by user.")


def preprocess_recording(
    *,
    recording_id: str,
    video_path: Path,
    processed_dir: Path,
    thumbnails_dir: Path,
    max_upload_resolution: Literal["720p", "1080p"] = "720p",
    thinking_level: ThinkingLevel = "medium",
    ffmpeg_path: str | None = None,
    cancel_event: threading.Event | None = None,
    progress_cb: Callable[[int, str], None] | None = None,
) -> PreprocessedMedia:
    """Validate, sample scenes/HUD transitions, extract keyframes, and prepare upload media."""
    _check_cancelled(cancel_event)
    if progress_cb:
        progress_cb(5, "Validating video container and metadata...")

    ffmpeg_bin = resolve_ffmpeg_executable(ffmpeg_path)
    ffprobe_bin = resolve_ffprobe_executable(ffmpeg_bin)
    metadata = probe_video_metadata(video_path, ffprobe_path=ffprobe_bin)

    _check_cancelled(cancel_event)
    if progress_cb:
        progress_cb(15, "Scanning timeline for scene changes and HUD activity...")

    max_keyframes = {"low": 6, "medium": 8, "high": 12}.get(thinking_level, 8)
    thumb_folder = thumbnails_dir / recording_id
    thumb_folder.mkdir(parents=True, exist_ok=True)

    segments, keyframes = _analyze_timeline_opencv(
        video_path=video_path,
        metadata=metadata,
        thumb_folder=thumb_folder,
        max_keyframes=max_keyframes,
        cancel_event=cancel_event,
    )

    _check_cancelled(cancel_event)
    target_height = 720 if max_upload_resolution == "720p" else 1080
    needs_proxy = (
        metadata.height > target_height or metadata.file_size_bytes > 220 * 1024 * 1024
    )

    upload_path = video_path
    created_proxy = False
    if needs_proxy and ffmpeg_bin:
        if progress_cb:
            progress_cb(32, f"Normalizing upload proxy ({max_upload_resolution})...")
        processed_dir.mkdir(parents=True, exist_ok=True)
        proxy_path = processed_dir / f"{recording_id}_proxy_{max_upload_resolution}.mp4"
        upload_path = _build_upload_proxy(
            ffmpeg_bin=ffmpeg_bin,
            source_path=video_path,
            output_path=proxy_path,
            target_height=target_height,
            source_fps=metadata.fps,
            cancel_event=cancel_event,
        )
        created_proxy = upload_path != video_path

    clips: list[ExtractedClip] = []
    if ffmpeg_bin and segments and metadata.duration_seconds >= 6.0:
        if progress_cb:
            progress_cb(38, "Extracting representative high-activity video clips...")
        clips = _extract_representative_clips(
            ffmpeg_bin=ffmpeg_bin,
            source_path=upload_path,
            clips_dir=processed_dir / f"{recording_id}_clips",
            segments=segments,
            max_clips=3,
            cancel_event=cancel_event,
        )

    if progress_cb:
        progress_cb(
            42,
            f"Prepared {len(keyframes)} keyframe(s), {len(clips)} clip(s), "
            f"and {len(segments)} activity segment(s).",
        )

    return PreprocessedMedia(
        recording_id=recording_id,
        source_path=video_path,
        upload_video_path=upload_path,
        created_proxy=created_proxy,
        metadata=metadata,
        segments=segments,
        keyframes=keyframes,
        clips=clips,
    )


def _analyze_timeline_opencv(
    *,
    video_path: Path,
    metadata: VideoMetadata,
    thumb_folder: Path,
    max_keyframes: int,
    cancel_event: threading.Event | None,
) -> tuple[list[GameplaySegment], list[ExtractedKeyframe]]:
    """Sample video uniformly at low CPU cost to detect transitions and high-activity frames."""
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        return [], []

    try:
        fps = float(cap.get(cv2.CAP_PROP_FPS) or metadata.fps or 30.0)
        if fps <= 0:
            fps = 30.0
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        duration = metadata.duration_seconds or (total_frames / fps if total_frames > 0 else 0.0)

        # Target at most ~360 sampled frames so even 40-min VODs finish in ~2 seconds.
        sample_interval_sec = max(0.5, duration / 360.0) if duration > 0 else 0.5
        frame_step = max(1, int(round(fps * sample_interval_sec)))

        scored_samples: list[tuple[float, float, str, int]] = []
        prev_small: np.ndarray | None = None
        prev_hud: np.ndarray | None = None

        frame_idx = 0
        while True:
            _check_cancelled(cancel_event)
            if total_frames > 0 and frame_idx >= total_frames:
                break

            cap.set(cv2.CAP_PROP_POS_FRAMES, frame_idx)
            ok, frame = cap.read()
            if not ok or frame is None:
                break

            ts = frame_idx / fps
            small = cv2.resize(frame, (320, 180), interpolation=cv2.INTER_AREA)
            gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)

            # Monitor top/bottom HUD bands (timer, killfeed, HP/abilities) + minimap region
            hud_band = np.concatenate([gray[:36, :].ravel(), gray[144:, :].ravel()])

            if prev_small is None or prev_hud is None:
                score = 0.5
                reason = "Opening frame"
            else:
                scene_diff = float(np.mean(cv2.absdiff(gray, prev_small))) / 255.0
                hud_diff = float(np.mean(cv2.absdiff(hud_band, prev_hud))) / 255.0
                score = scene_diff * 0.65 + hud_diff * 0.35
                if scene_diff > 0.14:
                    reason = "Scene / round transition"
                elif hud_diff > 0.08:
                    reason = "HUD / combat state shift"
                else:
                    reason = "Gameplay snapshot"

            scored_samples.append((ts, score, reason, frame_idx))
            prev_small = gray
            prev_hud = hud_band
            frame_idx += frame_step

            # Safety bound if container reports 0 frame count
            if len(scored_samples) >= 420:
                break

        if not scored_samples:
            return [], []

        # Build salient segments from elevated activity windows
        scores_only = [s[1] for s in scored_samples]
        median_score = float(np.median(scores_only))
        threshold = max(0.03, median_score * 1.35)

        segments: list[GameplaySegment] = []
        for ts, sc, reason, _fidx in scored_samples:
            if sc >= threshold:
                seg_start = max(0.0, ts - 3.0)
                seg_end = min(metadata.duration_seconds or (ts + 4.0), ts + 4.0)
                if segments and seg_start <= segments[-1].end_seconds + 2.0:
                    prev = segments[-1]
                    segments[-1] = GameplaySegment(
                        start_seconds=prev.start_seconds,
                        end_seconds=max(prev.end_seconds, seg_end),
                        activity_score=max(prev.activity_score, sc),
                        reason=prev.reason if prev.activity_score >= sc else reason,
                    )
                else:
                    segments.append(
                        GameplaySegment(
                            start_seconds=round(seg_start, 2),
                            end_seconds=round(seg_end, 2),
                            activity_score=round(sc, 4),
                            reason=reason,
                        )
                    )
        segments.sort(key=lambda s: s.activity_score, reverse=True)
        segments = segments[:16]
        segments.sort(key=lambda s: s.start_seconds)

        # Select well-spaced representative keyframes without retaining raw arrays in RAM
        min_spacing = max(1.0, (metadata.duration_seconds or 10.0) / max(2, max_keyframes * 1.35))
        selected: list[tuple[float, float, str, int]] = [scored_samples[0]]

        ranked = sorted(scored_samples[1:], key=lambda item: item[1], reverse=True)
        for cand in ranked:
            if len(selected) >= max_keyframes:
                break
            if all(abs(cand[0] - picked[0]) >= min_spacing for picked in selected):
                selected.append(cand)

        if len(selected) < min(max_keyframes, len(scored_samples)):
            step = max(1, len(scored_samples) // max(1, max_keyframes))
            for cand in scored_samples[::step]:
                if len(selected) >= max_keyframes:
                    break
                if all(abs(cand[0] - picked[0]) >= min_spacing * 0.4 for picked in selected):
                    selected.append(cand)

        selected.sort(key=lambda item: item[0])

        keyframes: list[ExtractedKeyframe] = []
        for idx, (ts, sc, reason, target_fidx) in enumerate(selected):
            _check_cancelled(cancel_event)
            cap.set(cv2.CAP_PROP_POS_FRAMES, target_fidx)
            ok, frame = cap.read()
            if not ok or frame is None:
                continue
            h, w = frame.shape[:2]
            out_frame = frame
            if w > 1280:
                new_h = max(2, int(round(h * (1280.0 / w))))
                out_frame = cv2.resize(frame, (1280, new_h), interpolation=cv2.INTER_AREA)

            out_path = thumb_folder / f"kf_{idx:02d}_{int(round(ts * 10)):06d}.jpg"
            cv2.imwrite(str(out_path), out_frame, [int(cv2.IMWRITE_JPEG_QUALITY), 88])
            keyframes.append(
                ExtractedKeyframe(
                    timestamp_seconds=round(ts, 2),
                    image_path=out_path,
                    reason=reason,
                    activity_score=round(sc, 4),
                )
            )
    finally:
        cap.release()

    return segments, keyframes


def _build_upload_proxy(
    *,
    ffmpeg_bin: str,
    source_path: Path,
    output_path: Path,
    target_height: int,
    source_fps: int,
    cancel_event: threading.Event | None,
) -> Path:
    """Create a compact upload proxy MP4 keeping audio and smooth motion."""
    proxy_fps = min(max(10, source_fps), 24)
    cmd = [
        ffmpeg_bin,
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-i",
        str(source_path),
        "-vf",
        f"scale=-2:'min({target_height},ih)'",
        "-r",
        str(proxy_fps),
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "27",
        "-threads",
        "2",
        "-c:a",
        "aac",
        "-b:a",
        "96k",
        "-movflags",
        "+faststart",
        str(output_path),
    ]
    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        creationflags=_PREPROC_FLAGS,
    )
    while proc.poll() is None:
        if cancel_event is not None and cancel_event.is_set():
            proc.terminate()
            try:
                proc.wait(timeout=3.0)
            except Exception:
                proc.kill()
            output_path.unlink(missing_ok=True)
            raise AnalysisCancelledError("Analysis cancelled during proxy transcoding.")
        threading.Event().wait(0.2)

    if proc.returncode == 0 and output_path.is_file() and output_path.stat().st_size > 0:
        return output_path

    stderr_txt = proc.stderr.read().decode("utf-8", errors="replace").strip() if proc.stderr else ""
    logger.warning("Upload proxy build failed (%s); falling back to original file.", stderr_txt)
    output_path.unlink(missing_ok=True)
    return source_path


def _extract_representative_clips(
    *,
    ffmpeg_bin: str,
    source_path: Path,
    clips_dir: Path,
    segments: list[GameplaySegment],
    max_clips: int = 3,
    cancel_event: threading.Event | None = None,
) -> list[ExtractedClip]:
    """Trim short MP4 clips around top-activity segments using stream copy."""
    clips_dir.mkdir(parents=True, exist_ok=True)
    ranked = sorted(segments, key=lambda s: s.activity_score, reverse=True)[:max_clips]
    ranked.sort(key=lambda s: s.start_seconds)

    extracted: list[ExtractedClip] = []
    for idx, seg in enumerate(ranked):
        _check_cancelled(cancel_event)
        duration = max(2.0, min(20.0, seg.end_seconds - seg.start_seconds))
        clip_path = clips_dir / f"clip_{idx:02d}_{int(seg.start_seconds)}s.mp4"
        cmd = [
            ffmpeg_bin,
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-ss",
            f"{seg.start_seconds:.2f}",
            "-t",
            f"{duration:.2f}",
            "-i",
            str(source_path),
            "-c",
            "copy",
            "-movflags",
            "+faststart",
            str(clip_path),
        ]
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=15,
            creationflags=_NO_WINDOW,
        )
        if proc.returncode == 0 and clip_path.is_file() and clip_path.stat().st_size > 0:
            extracted.append(
                ExtractedClip(
                    start_seconds=seg.start_seconds,
                    end_seconds=round(seg.start_seconds + duration, 2),
                    clip_path=clip_path,
                    reason=seg.reason,
                    activity_score=seg.activity_score,
                )
            )
        else:
            clip_path.unlink(missing_ok=True)
    return extracted
