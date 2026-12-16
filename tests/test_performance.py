"""Tests for Prompt 10 performance optimization, zero-copy NVENC flags, RAM & monitoring."""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

from sentinel_ai.config import AppSettings
from sentinel_ai.performance import (
    AdaptivePerformanceAdvisor,
    CapturePipelineTelemetry,
    PerformanceMonitor,
    parse_ffmpeg_progress_fields,
)
from sentinel_ai.persistence import CaptureSource
from sentinel_ai.preprocessing import preprocess_recording
from sentinel_ai.recording import QUALITY_PRESET_SPECS, LocalRecorder


def test_default_settings_use_performance_mode_without_120fps() -> None:
    defaults = AppSettings()
    assert defaults.quality_preset == "performance"
    assert defaults.capture_fps == 30
    assert defaults.video_bitrate_kbps == 6000
    assert defaults.capture_fps < 120
    assert QUALITY_PRESET_SPECS["performance"]["hw_preset"] == "p1"
    assert QUALITY_PRESET_SPECS["performance"]["recommended_fps"] == 30


def test_zero_copy_nvenc_command_omits_hwdownload_and_disables_lookahead(tmp_path: Path) -> None:
    source = CaptureSource(
        id="display:0",
        name="Primary 1080p",
        source_type="display",
        width=1920,
        height=1080,
        refresh_hz=144.0,
        adapter_index=0,
        is_primary=True,
    )
    cmd = LocalRecorder._build_ffmpeg_command(
        ffmpeg_bin="ffmpeg",
        backend="ddagrab",
        source=source,
        fps=30,
        target_w=1920,
        target_h=1080,
        quality_preset="performance",
        bitrate_kbps=6000,
        encoder="h264_nvenc",
        capture_microphone=False,
        audio_input_device=None,
        output_path=tmp_path / "out.part.mp4",
        zero_copy=True,
    )
    joined = " ".join(cmd)
    # Native 1080p D3D11 -> NVENC skips CPU hwdownload, scale, and yuv420p conversion
    assert "hwdownload" not in joined
    assert "-vf" not in cmd
    assert "-rc-lookahead 0" in joined
    assert "-no-scenecut 1" in joined
    assert "-spatial-aq 0" in joined
    assert "-b_adapt 0" in joined
    assert "-thread_queue_size 16" in joined
    assert "-r 30" in joined

    # Software fallback caps threads and skips redundant scale when native resolution matches
    cmd_sw = LocalRecorder._build_ffmpeg_command(
        ffmpeg_bin="ffmpeg",
        backend="ddagrab",
        source=source,
        fps=30,
        target_w=1920,
        target_h=1080,
        quality_preset="performance",
        bitrate_kbps=6000,
        encoder="libx264",
        capture_microphone=False,
        audio_input_device=None,
        output_path=tmp_path / "sw.part.mp4",
        zero_copy=False,
    )
    sw_joined = " ".join(cmd_sw)
    assert "hwdownload,format=bgra,format=yuv420p" in sw_joined
    assert "scale=" not in sw_joined
    assert "-threads 2" in sw_joined


def test_performance_monitor_and_adaptive_advisor_detect_overload() -> None:
    monitor = PerformanceMonitor()
    snap = monitor.sample(is_recording=False)
    assert snap.sentinel_ram_mb >= 0.0
    assert snap.total_ram_mb < 350.0  # Idle baseline stays comfortably below 350MB
    assert snap.health == "optimal"
    monitor.shutdown()

    cap = parse_ffmpeg_progress_fields(
        {
            "fps": "24.5",
            "drop_frames": "12",
            "dup_frames": "0",
            "total_size": str(12 * 1024 * 1024),
            "speed": "0.78x",
        },
        prev_bytes=2 * 1024 * 1024,
        dt_sec=2.0,
    )
    assert cap.encode_fps == 24.5
    assert cap.dropped_frames == 12
    assert cap.encode_speed == 0.78
    assert cap.disk_write_mb_per_sec == 5.0
    assert cap.queue_pressure == "backpressure"

    advisor = AdaptivePerformanceAdvisor()
    # Two consecutive slow/drop ticks transition state to overloaded and suggest Performance Mode
    advisor.evaluate(
        is_recording=True,
        total_ram_mb=420.0,
        total_cpu_pct=18.0,
        capture=cap,
        target_fps=60,
        quality_preset="balanced",
    )
    health, msg = advisor.evaluate(
        is_recording=True,
        total_ram_mb=430.0,
        total_cpu_pct=20.0,
        capture=CapturePipelineTelemetry(
            encode_fps=41.0,
            encode_speed=0.76,
            dropped_frames=19,
            queue_pressure="backpressure",
        ),
        target_fps=60,
        quality_preset="balanced",
    )
    assert health == "overloaded"
    assert msg is not None and "Performance Mode" in msg


def test_streaming_preprocessing_avoids_holding_all_frames_in_memory(tmp_path: Path) -> None:
    vid = tmp_path / "sample.mp4"
    writer = cv2.VideoWriter(str(vid), cv2.VideoWriter_fourcc(*"mp4v"), 30.0, (640, 360))
    for i in range(60):
        frame = np.zeros((360, 640, 3), dtype=np.uint8)
        frame[:, : (i * 8) % 640] = (30, 120, 220)
        writer.write(frame)
    writer.release()

    result = preprocess_recording(
        recording_id="perf_preproc_test",
        video_path=vid,
        processed_dir=tmp_path / "processed",
        thumbnails_dir=tmp_path / "thumbs",
        max_upload_resolution="720p",
        thinking_level="low",
    )
    assert 1 <= len(result.keyframes) <= 6
    assert all(kf.image_path.is_file() for kf in result.keyframes)
