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


def test_thread_queue_size_placement_and_ffmpeg_compat_fallback(
    tmp_path: Path, monkeypatch
) -> None:
    from sentinel_ai.recording import recorder as recorder_mod

    source = CaptureSource(
        id="display:0",
        name="Primary 1080p",
        source_type="display",
        width=1920,
        height=1080,
        refresh_hz=300.0,
        adapter_index=0,
        is_primary=True,
    )

    # When enabled, -thread_queue_size appears strictly before -f (canonical input option order)
    cmd_tqs = LocalRecorder._build_ffmpeg_command(
        ffmpeg_bin="ffmpeg",
        backend="gdigrab",
        source=source,
        fps=30,
        target_w=1920,
        target_h=1080,
        quality_preset="performance",
        bitrate_kbps=6000,
        encoder="h264_nvenc",
        capture_microphone=True,
        audio_input_device="Mic",
        output_path=tmp_path / "tqs.part.mp4",
        zero_copy=False,
        use_input_thread_queue=True,
    )
    assert cmd_tqs.index("-thread_queue_size") < cmd_tqs.index("-f")
    assert cmd_tqs.count("-thread_queue_size") == 2

    # When disabled (muxer-only FFmpeg builds), -thread_queue_size is omitted from all inputs
    for backend in ("ddagrab", "gdigrab"):
        cmd_no_tqs = LocalRecorder._build_ffmpeg_command(
            ffmpeg_bin="ffmpeg",
            backend=backend,
            source=source,
            fps=30,
            target_w=1920,
            target_h=1080,
            quality_preset="performance",
            bitrate_kbps=6000,
            encoder="h264_nvenc",
            capture_microphone=True,
            audio_input_device="Mic",
            output_path=tmp_path / f"{backend}.part.mp4",
            zero_copy=True,
            use_input_thread_queue=False,
        )
        assert "-thread_queue_size" not in cmd_no_tqs

    # Help probe classifies demuxer vs muxer accurately
    class _FakeCompleted:
        def __init__(self, stdout: str) -> None:
            self.stdout = stdout
            self.stderr = ""
            self.returncode = 0

    recorder_mod._INPUT_THREAD_QUEUE_CACHE.clear()
    monkeypatch.setattr(
        recorder_mod.subprocess,
        "run",
        lambda *a, **kw: _FakeCompleted(
            "-thread_queue_size  set the maximum number of queued packets per stream on the muxer"
        ),
    )
    assert recorder_mod._supports_input_thread_queue("fake-ffmpeg-muxer") is False

    monkeypatch.setattr(
        recorder_mod.subprocess,
        "run",
        lambda *a, **kw: _FakeCompleted(
            "-thread_queue_size  set the maximum number of queued packets from the demuxer"
        ),
    )
    assert recorder_mod._supports_input_thread_queue("fake-ffmpeg-demuxer") is True
    recorder_mod._INPUT_THREAD_QUEUE_CACHE.clear()

    # Runtime retry omits -thread_queue_size if FFmpeg rejects it despite help probe
    seen_cmds: list[list[str]] = []

    class _FakePopen:
        def __init__(self, cmd: list[str], **_kw) -> None:
            seen_cmds.append(cmd)
            self._failed = "-thread_queue_size" in cmd
            self.stdout = None
            self.stdin = None

            class _Err:
                def read(self_inner) -> bytes:
                    return (
                        b"Option thread_queue_size (set the maximum number of queued packets "
                        b"per stream on the muxer) cannot be applied to input url desktop"
                    )

            self.stderr = _Err()

        def poll(self):
            return 22 if self._failed else None

    monkeypatch.setattr(recorder_mod, "resolve_ffmpeg_executable", lambda _p=None: "mock-ff")
    monkeypatch.setattr(recorder_mod, "_supports_input_thread_queue", lambda _p: True)
    monkeypatch.setattr(
        recorder_mod,
        "validate_capture_configuration",
        lambda **_kw: type(
            "V",
            (),
            {
                "valid": True,
                "errors": [],
                "warnings": [],
                "resolved_encoder": "h264_nvenc",
                "resolved_backend": "ddagrab",
            },
        )(),
    )
    monkeypatch.setattr(recorder_mod.subprocess, "Popen", _FakePopen)
    monkeypatch.setattr(recorder_mod.time, "sleep", lambda _s: None)
    monkeypatch.setattr(recorder_mod.LocalRecorder, "_start_pipe_drainers", lambda self, _p: None)

    rec = LocalRecorder()
    info = rec.start(
        session_id="s1",
        title="Test",
        output_path=tmp_path / "rec.mp4",
        source=source,
        fps=30,
        resolution="native",
        quality_preset="performance",
        preferred_encoder="h264_nvenc",
        capture_backend="ddagrab",
        capture_desktop_audio=False,
    )
    assert info.capture_backend == "ddagrab"
    assert len(seen_cmds) == 2
    assert "-thread_queue_size" in seen_cmds[0]
    assert "-thread_queue_size" not in seen_cmds[1]
    assert recorder_mod._INPUT_THREAD_QUEUE_CACHE["mock-ff"] is False
    recorder_mod._INPUT_THREAD_QUEUE_CACHE.clear()
