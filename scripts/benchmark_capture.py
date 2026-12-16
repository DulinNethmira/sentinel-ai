"""Reproducible baseline vs SENTINEL AI recording performance benchmark."""

from __future__ import annotations

import json
import os
import statistics
import subprocess
import sys
import tempfile
import time
from dataclasses import asdict, dataclass
from pathlib import Path

from sentinel_ai.capture import enumerate_displays, probe_runtime_encoders
from sentinel_ai.config import AppPaths, CredentialManager, SettingsStore
from sentinel_ai.performance import PerformanceMonitor
from sentinel_ai.persistence import DatabaseManager
from sentinel_ai.recording import LocalRecorder, resolve_ffmpeg_executable


@dataclass(slots=True)
class TrialResult:
    """Measured frame-time, FPS, and SENTINEL AI resource consumption for one trial."""

    scenario: str
    avg_fps: float
    one_pct_low_fps: float
    mean_frame_ms: float
    p95_frame_ms: float
    p99_frame_ms: float
    sentinel_cpu_pct: float
    ffmpeg_cpu_pct: float
    total_cpu_pct: float
    sentinel_ram_mb: float
    ffmpeg_ram_mb: float
    total_ram_mb: float
    encode_fps: float
    encode_speed: float
    dropped_frames: int
    disk_write_mb_per_sec: float
    encoder_used: str
    backend_used: str
    gpu_name: str | None


_WORKLOAD_SCRIPT = """
import json, sys, time
import cv2, numpy as np

duration = float(sys.argv[1])
width, height = 1280, 720
frame = np.zeros((height, width, 3), dtype=np.uint8)
frame_times = []
t_end = time.perf_counter() + duration
step = 0
last = time.perf_counter()
while True:
    now = time.perf_counter()
    if now >= t_end:
        break
    # Deterministic lightweight frame synthesis simulating steady HUD/scene updates
    step = (step + 1) % 360
    x = (step * 3) % (width - 120)
    frame[200:260, x:x+100] = (40, 180, 240)
    cv2.putText(frame, f"FRAME {step}", (40, 80), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (255,255,255), 2)
    cur = time.perf_counter()
    dt = cur - last
    last = cur
    frame_times.append(dt)
    # Cap softly around ~120 FPS (~8.3ms) so scheduler jitter & capture drag show clearly
    rem = 0.0083 - dt
    if rem > 0.001:
        time.sleep(rem)
    frame[200:260, x:x+100] = 0

print(json.dumps(frame_times))
"""


def _summarize_frame_times(
    frame_times_sec: list[float],
) -> tuple[float, float, float, float, float]:
    if not frame_times_sec:
        return 0.0, 0.0, 0.0, 0.0, 0.0
    ms = sorted(t * 1000.0 for t in frame_times_sec)
    mean_ms = statistics.fmean(ms)
    avg_fps = 1000.0 / max(0.001, mean_ms)
    idx_99 = min(len(ms) - 1, max(0, int(len(ms) * 0.99)))
    idx_95 = min(len(ms) - 1, max(0, int(len(ms) * 0.95)))
    p99_ms = ms[idx_99]
    p95_ms = ms[idx_95]
    # 1% low FPS = average FPS of the slowest 1% of frames
    slowest_slice = ms[idx_99:] or [p99_ms]
    one_pct_low_fps = 1000.0 / max(0.001, statistics.fmean(slowest_slice))
    return (
        round(avg_fps, 2),
        round(one_pct_low_fps, 2),
        round(mean_ms, 2),
        round(p95_ms, 2),
        round(p99_ms, 2),
    )


def _run_workload_process(duration_sec: float, script_path: Path) -> subprocess.Popen[str]:
    clean_env = os.environ.copy()
    clean_env.pop("QT_QPA_PLATFORM", None)
    return subprocess.Popen(
        [sys.executable, str(script_path), str(duration_sec)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=clean_env,
    )


def run_benchmark(duration_sec: float = 5.0) -> list[TrialResult]:
    """Execute Baseline, UI Idle, and Active Recording benchmark trials."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from sentinel_ai.ui import AppController, SentinelMainWindow

    ffmpeg_bin = resolve_ffmpeg_executable()
    displays = enumerate_displays()
    if not displays:
        raise RuntimeError("No capture displays detected.")
    primary = displays[0]
    res_opt = "1920x1080" if primary.width >= 1920 and primary.height >= 1080 else "native"
    results: list[TrialResult] = []

    monitor = PerformanceMonitor()

    with tempfile.TemporaryDirectory() as tmp:
        wl_script = Path(tmp) / "workload.py"
        wl_script.write_text(_WORKLOAD_SCRIPT, encoding="utf-8")

        # 1. Baseline (SENTINEL AI disabled)
        print("Running trial 1/4: baseline_disabled...", flush=True)
        wl = _run_workload_process(duration_sec, wl_script)
        out, err = wl.communicate(timeout=int(duration_sec + 20))
        if wl.returncode != 0 or not out.strip():
            raise RuntimeError(f"Workload failed: rc={wl.returncode} err={err}")
        times = json.loads(out)
        avg_fps, low_fps, mean_ms, p95_ms, p99_ms = _summarize_frame_times(times)
        results.append(
            TrialResult(
                scenario="baseline_disabled",
                avg_fps=avg_fps,
                one_pct_low_fps=low_fps,
                mean_frame_ms=mean_ms,
                p95_frame_ms=p95_ms,
                p99_frame_ms=p99_ms,
                sentinel_cpu_pct=0.0,
                ffmpeg_cpu_pct=0.0,
                total_cpu_pct=0.0,
                sentinel_ram_mb=0.0,
                ffmpeg_ram_mb=0.0,
                total_ram_mb=0.0,
                encode_fps=0.0,
                encode_speed=0.0,
                dropped_frames=0,
                disk_write_mb_per_sec=0.0,
                encoder_used="none",
                backend_used="none",
                gpu_name=None,
            )
        )

        # 2. SENTINEL AI Idle (UI initialized, no recording or AI work)
        print("Running trial 2/4: sentinel_ui_idle...", flush=True)
        app = QApplication.instance() or QApplication([])
        paths = AppPaths.from_root(Path(tmp) / "SentinelRoot")
        paths.ensure_directories()
        db = DatabaseManager(paths.database_path)
        db.initialize()
        ctrl = AppController(
            paths=paths,
            settings_store=SettingsStore(paths.settings_path),
            credentials=CredentialManager(),
            database=db,
        )
        win = SentinelMainWindow(ctrl)
        win.show()
        app.processEvents()

        monitor.reset_session()
        monitor.sample(is_recording=False)  # prime baseline
        wl = _run_workload_process(duration_sec, wl_script)
        snaps = []
        deadline = time.monotonic() + duration_sec + 20.0
        while wl.poll() is None and time.monotonic() < deadline:
            app.processEvents()
            time.sleep(0.5)
            snaps.append(monitor.sample(is_recording=False))
        out, err = wl.communicate(timeout=10)
        if wl.returncode != 0 or not out.strip():
            raise RuntimeError(f"Idle workload failed: rc={wl.returncode} err={err}")
        times = json.loads(out)
        avg_fps, low_fps, mean_ms, p95_ms, p99_ms = _summarize_frame_times(times)
        avg_cpu = statistics.fmean([s.total_cpu_pct for s in snaps]) if snaps else 0.0
        avg_ram = statistics.fmean([s.total_ram_mb for s in snaps]) if snaps else 0.0
        gpu_name = snaps[-1].gpu.gpu_name if snaps else None

        results.append(
            TrialResult(
                scenario="sentinel_ui_idle",
                avg_fps=avg_fps,
                one_pct_low_fps=low_fps,
                mean_frame_ms=mean_ms,
                p95_frame_ms=p95_ms,
                p99_frame_ms=p99_ms,
                sentinel_cpu_pct=round(avg_cpu, 1),
                ffmpeg_cpu_pct=0.0,
                total_cpu_pct=round(avg_cpu, 1),
                sentinel_ram_mb=round(avg_ram, 1),
                ffmpeg_ram_mb=0.0,
                total_ram_mb=round(avg_ram, 1),
                encode_fps=0.0,
                encode_speed=0.0,
                dropped_frames=0,
                disk_write_mb_per_sec=0.0,
                encoder_used="none",
                backend_used="none",
                gpu_name=gpu_name,
            )
        )

        # 3 & 4. SENTINEL AI Recording (Performance Mode 30 FPS & Balanced Mode 60 FPS if supported)
        recorder = LocalRecorder()
        scenarios = [("recording_performance_30fps", "performance", 30)]
        if primary.refresh_hz >= 58.0:
            scenarios.append(("recording_balanced_60fps", "balanced", 60))

        for label, preset, fps in scenarios:
            if not ffmpeg_bin:
                break
            print(f"Running trial: {label}...", flush=True)
            out_mp4 = Path(tmp) / f"{label}.mp4"
            info = recorder.start(
                session_id=f"bench_{label}",
                title=label,
                output_path=out_mp4,
                source=primary,
                fps=fps,
                resolution=res_opt,  # type: ignore[arg-type]
                quality_preset=preset,  # type: ignore[arg-type]
                preferred_encoder="auto",
                capture_desktop_audio=False,
                ffmpeg_path=ffmpeg_bin,
            )
            monitor.reset_session()
            monitor.sample(is_recording=True, ffmpeg_pid=recorder.ffmpeg_pid)
            wl = _run_workload_process(duration_sec, wl_script)
            snaps = []
            deadline = time.monotonic() + duration_sec + 20.0
            while wl.poll() is None and time.monotonic() < deadline:
                app.processEvents()
                time.sleep(0.5)
                snaps.append(
                    monitor.sample(
                        is_recording=True,
                        ffmpeg_pid=recorder.ffmpeg_pid,
                        progress_fields=recorder.get_live_progress(),
                        capture_errors=recorder.capture_error_count,
                        target_fps=fps,
                        quality_preset=preset,
                    )
                )
            out, err = wl.communicate(timeout=10)
            recorder.stop()
            if wl.returncode != 0 or not out.strip():
                raise RuntimeError(f"Capture workload failed: rc={wl.returncode} err={err}")
            times = json.loads(out)
            avg_fps, low_fps, mean_ms, p95_ms, p99_ms = _summarize_frame_times(times)

            last_snap = snaps[-1] if snaps else None
            results.append(
                TrialResult(
                    scenario=label,
                    avg_fps=avg_fps,
                    one_pct_low_fps=low_fps,
                    mean_frame_ms=mean_ms,
                    p95_frame_ms=p95_ms,
                    p99_frame_ms=p99_ms,
                    sentinel_cpu_pct=round(statistics.fmean([s.sentinel_cpu_pct for s in snaps]), 1)
                    if snaps
                    else 0.0,
                    ffmpeg_cpu_pct=round(statistics.fmean([s.ffmpeg_cpu_pct for s in snaps]), 1)
                    if snaps
                    else 0.0,
                    total_cpu_pct=round(statistics.fmean([s.total_cpu_pct for s in snaps]), 1)
                    if snaps
                    else 0.0,
                    sentinel_ram_mb=round(statistics.fmean([s.sentinel_ram_mb for s in snaps]), 1)
                    if snaps
                    else 0.0,
                    ffmpeg_ram_mb=round(statistics.fmean([s.ffmpeg_ram_mb for s in snaps]), 1)
                    if snaps
                    else 0.0,
                    total_ram_mb=round(statistics.fmean([s.total_ram_mb for s in snaps]), 1)
                    if snaps
                    else 0.0,
                    encode_fps=last_snap.capture.encode_fps if last_snap else 0.0,
                    encode_speed=last_snap.capture.encode_speed if last_snap else 0.0,
                    dropped_frames=last_snap.capture.dropped_frames if last_snap else 0,
                    disk_write_mb_per_sec=last_snap.capture.disk_write_mb_per_sec
                    if last_snap
                    else 0.0,
                    encoder_used=info.encoder,
                    backend_used=info.capture_backend,
                    gpu_name=last_snap.gpu.gpu_name if last_snap else None,
                )
            )

        win.close()
        app.processEvents()
    monitor.shutdown()

    encoders = probe_runtime_encoders(ffmpeg_bin)
    print(
        f"VERIFIED_ENCODERS={encoders} "
        f"PRIMARY_SOURCE={primary.width}x{primary.height}@{primary.refresh_hz}Hz"
    )
    print(json.dumps([asdict(r) for r in results], indent=2))
    return results


if __name__ == "__main__":
    run_benchmark(duration_sec=5.0)
