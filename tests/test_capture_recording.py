"""Tests for display discovery, capability validation, live FFmpeg capture, audio, and recovery."""

from __future__ import annotations

import time
from pathlib import Path

import cv2
import numpy as np
import pytest

from sentinel_ai.capture import (
    enumerate_desktop_loopback_devices,
    enumerate_displays,
    validate_capture_configuration,
)
from sentinel_ai.persistence import CaptureSource
from sentinel_ai.recording import (
    CorruptedMediaError,
    LocalRecorder,
    probe_video_metadata,
    resolve_ffmpeg_executable,
    resolve_target_dimensions,
    select_best_encoder,
)


def test_enumerate_displays_returns_at_least_one_source() -> None:
    displays = enumerate_displays()
    assert len(displays) >= 1
    assert displays[0].width >= 1
    assert displays[0].height >= 1
    assert displays[0].refresh_hz >= 1.0


def test_resolve_target_dimensions_and_nvenc_priority() -> None:
    src = CaptureSource(
        id="d0", name="Primary", width=2561, height=1441, is_primary=True, refresh_hz=144.0
    )
    w, h = resolve_target_dimensions(src, "native")
    assert w % 2 == 0 and h % 2 == 0
    assert resolve_target_dimensions(src, "1920x1080") == (1920, 1080)
    assert resolve_target_dimensions(src, "1280x720") == (1280, 720)

    assert select_best_encoder("auto", ["libx264", "h264_qsv", "h264_nvenc"]) == "h264_nvenc"
    assert select_best_encoder("h264_amf", ["libx264", "h264_amf"]) == "h264_amf"
    assert select_best_encoder("h264_nvenc", ["libx264"]) == "libx264"


def test_capability_validation_for_monitor_switching_resolutions_and_fps() -> None:
    ffmpeg_bin = resolve_ffmpeg_executable()
    if not ffmpeg_bin:
        pytest.skip("FFmpeg not installed on PATH")

    # 1366x768 @ 60Hz monitor should allow native/720p @ 30/60 FPS, reject 1080p & 120 FPS
    laptop_mon = CaptureSource(
        id="display_0",
        name="Laptop Display",
        source_type="display",
        width=1366,
        height=768,
        refresh_hz=60.0,
    )
    ok_60 = validate_capture_configuration(
        source=laptop_mon,
        resolution="native",
        fps=60,
        backend_pref="auto",
        encoder_pref="auto",
        ffmpeg_path=ffmpeg_bin,
    )
    assert ok_60.valid is True

    bad_1080 = validate_capture_configuration(
        source=laptop_mon,
        resolution="1920x1080",
        fps=60,
        backend_pref="auto",
        encoder_pref="auto",
        ffmpeg_path=ffmpeg_bin,
    )
    assert bad_1080.valid is False
    assert any("1920×1080" in err for err in bad_1080.errors)

    bad_120 = validate_capture_configuration(
        source=laptop_mon,
        resolution="native",
        fps=120,
        backend_pref="auto",
        encoder_pref="auto",
        ffmpeg_path=ffmpeg_bin,
    )
    assert bad_120.valid is False
    assert any("120 FPS" in err for err in bad_120.errors)

    # 1920x1080 @ 144Hz monitor should support 1920x1080 at 30, 60, and 120 FPS
    gaming_mon = CaptureSource(
        id="display_1",
        name="Gaming Monitor",
        source_type="display",
        width=1920,
        height=1080,
        refresh_hz=144.0,
    )
    for fps in (30, 60, 120):
        res = validate_capture_configuration(
            source=gaming_mon,
            resolution="1920x1080",
            fps=fps,
            backend_pref="auto",
            encoder_pref="auto",
            ffmpeg_path=ffmpeg_bin,
        )
        assert res.valid is True

    # Window sources automatically resolve to gdigrab
    win_src = CaptureSource(
        id="window:Notepad",
        name="Window · Notepad",
        source_type="window",
        width=1280,
        height=720,
        refresh_hz=60.0,
    )
    win_res = validate_capture_configuration(
        source=win_src,
        resolution="native",
        fps=30,
        backend_pref="ddagrab",
        encoder_pref="auto",
        ffmpeg_path=ffmpeg_bin,
    )
    assert win_res.valid is True
    assert win_res.resolved_backend == "gdigrab"


def test_probe_video_metadata_and_corrupted_file_handling(tmp_path: Path) -> None:
    video_path = tmp_path / "sample.mp4"
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(str(video_path), fourcc, 30.0, (320, 180))
    assert writer.isOpened()
    frame = np.zeros((180, 320, 3), dtype=np.uint8)
    for _ in range(15):
        writer.write(frame)
    writer.release()

    meta = probe_video_metadata(video_path)
    assert meta.width == 320
    assert meta.height == 180
    assert meta.fps >= 1
    assert meta.file_size_bytes > 0

    empty_file = tmp_path / "empty.mp4"
    empty_file.write_bytes(b"")
    with pytest.raises(CorruptedMediaError):
        probe_video_metadata(empty_file)

    corrupt_file = tmp_path / "corrupt.mp4"
    corrupt_file.write_bytes(b"not-a-valid-mp4-container-header")
    with pytest.raises(CorruptedMediaError):
        probe_video_metadata(corrupt_file)


def test_live_local_recorder_start_stop_and_crash_recovery(tmp_path: Path) -> None:
    ffmpeg_bin = resolve_ffmpeg_executable()
    if not ffmpeg_bin:
        pytest.skip("FFmpeg not installed on PATH")

    displays = enumerate_displays()
    primary = displays[0]
    recorder = LocalRecorder()

    # 1. Clean start + stop (with desktop audio if WASAPI loopback exists)
    has_loopback = len(enumerate_desktop_loopback_devices()) > 0
    out_mp4 = tmp_path / "live_capture.mp4"
    info = recorder.start(
        session_id="test_live_1",
        title="Live Test",
        output_path=out_mp4,
        source=primary,
        fps=30,
        resolution="1280x720" if primary.width >= 1280 and primary.height >= 720 else "native",
        quality_preset="performance",
        preferred_encoder="auto",
        capture_desktop_audio=has_loopback,
        ffmpeg_path=ffmpeg_bin,
    )
    assert recorder.is_recording is True
    assert info.output_path == out_mp4

    time.sleep(1.2)
    stopped_info, meta = recorder.stop()
    assert recorder.is_recording is False
    assert stopped_info.output_path.is_file()
    assert meta.width >= 320 and meta.height >= 200
    assert meta.duration_seconds > 0.3
    assert meta.file_size_bytes > 0
    assert not info.video_part_path.exists()

    # 2. Simulate unexpected FFmpeg crash and verify partial fragmented MP4 recovery
    crash_mp4 = tmp_path / "crash_recovery.mp4"
    crash_info = recorder.start(
        session_id="test_crash_1",
        title="Crash Recovery Test",
        output_path=crash_mp4,
        source=primary,
        fps=30,
        resolution="native",
        quality_preset="performance",
        preferred_encoder="auto",
        capture_desktop_audio=False,
        ffmpeg_path=ffmpeg_bin,
    )
    time.sleep(1.8)
    assert recorder._process is not None
    recorder._process.kill()
    recorder._process.wait(timeout=4.0)

    assert recorder.has_crashed_unexpectedly() is True
    _, recovered_meta, _ = recorder.recover_after_crash()
    assert recorder.is_recording is False
    if recovered_meta is not None:
        assert crash_info.output_path.is_file()
        assert recovered_meta.width > 0
        assert recovered_meta.file_size_bytes > 0
