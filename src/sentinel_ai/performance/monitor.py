"""Low-overhead Win32, optional NVML, and FFmpeg performance monitoring."""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wintypes
import os
import sys
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

AdaptiveHealthState = Literal["optimal", "elevated", "overloaded"]


@dataclass(frozen=True, slots=True)
class ProcessUsageSample:
    """Point-in-time CPU and RAM sample for a single owned process."""

    pid: int
    cpu_percent: float
    ram_mb: float


@dataclass(frozen=True, slots=True)
class GpuTelemetrySample:
    """Optional NVIDIA GPU and NVENC telemetry read via NVML when available."""

    nvml_available: bool
    gpu_name: str | None = None
    gpu_utilization_pct: float | None = None
    encoder_utilization_pct: float | None = None
    vram_used_mb: float | None = None
    vram_total_mb: float | None = None


@dataclass(frozen=True, slots=True)
class CapturePipelineTelemetry:
    """Bounded live telemetry reported by SENTINEL AI's own FFmpeg process."""

    encode_fps: float = 0.0
    encode_speed: float = 0.0
    dropped_frames: int = 0
    dup_frames: int = 0
    total_size_bytes: int = 0
    disk_write_mb_per_sec: float = 0.0
    queue_pressure: str = "idle"
    capture_errors: int = 0


@dataclass(frozen=True, slots=True)
class PerformanceSnapshot:
    """Low-frequency holistic resource snapshot for SENTINEL AI."""

    sampled_at: datetime
    is_recording: bool
    sentinel_cpu_pct: float
    sentinel_ram_mb: float
    ffmpeg_cpu_pct: float
    ffmpeg_ram_mb: float
    total_cpu_pct: float
    total_ram_mb: float
    gpu: GpuTelemetrySample
    capture: CapturePipelineTelemetry
    health: AdaptiveHealthState
    advisory_message: str | None = None
    target_idle_ram_mb: int = 350
    target_recording_ram_mb: int = 700


class _PROCESS_MEMORY_COUNTERS_EX(ctypes.Structure):
    _fields_ = [
        ("cb", wintypes.DWORD),
        ("PageFaultCount", wintypes.DWORD),
        ("PeakWorkingSetSize", ctypes.c_size_t),
        ("WorkingSetSize", ctypes.c_size_t),
        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
        ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
        ("PagefileUsage", ctypes.c_size_t),
        ("PeakPagefileUsage", ctypes.c_size_t),
        ("PrivateUsage", ctypes.c_size_t),
    ]


class _FILETIME(ctypes.Structure):
    _fields_ = [
        ("dwLowDateTime", wintypes.DWORD),
        ("dwHighDateTime", wintypes.DWORD),
    ]


def _filetime_to_seconds(ft: _FILETIME) -> float:
    ticks = (int(ft.dwHighDateTime) << 32) | int(ft.dwLowDateTime)
    return ticks / 10_000_000.0


class _Win32ProcessReader:
    """Reads CPU time and Working Set memory for owned PIDs via Win32 API."""

    def __init__(self) -> None:
        self._last_samples: dict[int, tuple[float, float]] = {}
        self._cpu_count = max(1, os.cpu_count() or 1)
        if sys.platform == "win32":
            self._kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            self._psapi = ctypes.WinDLL("psapi", use_last_error=True)
        else:  # pragma: no cover - non-Windows fallback
            self._kernel32 = None
            self._psapi = None

    def read_process(self, pid: int | None) -> ProcessUsageSample:
        if pid is None or pid <= 0 or sys.platform != "win32" or self._kernel32 is None:
            return ProcessUsageSample(pid=pid or 0, cpu_percent=0.0, ram_mb=0.0)

        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        handle = self._kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid))
        if not handle:
            self._last_samples.pop(pid, None)
            return ProcessUsageSample(pid=pid, cpu_percent=0.0, ram_mb=0.0)

        try:
            pmc = _PROCESS_MEMORY_COUNTERS_EX()
            pmc.cb = ctypes.sizeof(_PROCESS_MEMORY_COUNTERS_EX)
            ram_mb = 0.0
            if self._psapi.GetProcessMemoryInfo(handle, ctypes.byref(pmc), pmc.cb):
                ram_mb = round(float(pmc.WorkingSetSize) / (1024.0 * 1024.0), 1)

            c_time, e_time, k_time, u_time = _FILETIME(), _FILETIME(), _FILETIME(), _FILETIME()
            cpu_pct = 0.0
            now = time.monotonic()
            if self._kernel32.GetProcessTimes(
                handle,
                ctypes.byref(c_time),
                ctypes.byref(e_time),
                ctypes.byref(k_time),
                ctypes.byref(u_time),
            ):
                proc_sec = _filetime_to_seconds(k_time) + _filetime_to_seconds(u_time)
                prev = self._last_samples.get(pid)
                self._last_samples[pid] = (now, proc_sec)
                if prev is not None:
                    dt_wall = max(0.001, now - prev[0])
                    dt_proc = max(0.0, proc_sec - prev[1])
                    cpu_pct = round(min(100.0, (dt_proc / (dt_wall * self._cpu_count)) * 100.0), 1)
            return ProcessUsageSample(pid=pid, cpu_percent=cpu_pct, ram_mb=ram_mb)
        finally:
            self._kernel32.CloseHandle(handle)

    def forget_other_pids(self, active_pids: set[int]) -> None:
        stale = [p for p in self._last_samples if p not in active_pids]
        for p in stale:
            del self._last_samples[p]


class _NvmlUtilization(ctypes.Structure):
    _fields_ = [("gpu", ctypes.c_uint), ("memory", ctypes.c_uint)]


class _NvmlMemory(ctypes.Structure):
    _fields_ = [
        ("total", ctypes.c_ulonglong),
        ("free", ctypes.c_ulonglong),
        ("used", ctypes.c_ulonglong),
    ]


class _NvmlReader:
    """Lazy, zero-overhead ctypes wrapper around NVML when NVIDIA drivers are present."""

    def __init__(self) -> None:
        self._lib: ctypes.CDLL | None = None
        self._initialized = False
        self._probe_attempted = False
        self._device_handle: ctypes.c_void_p | None = None
        self._gpu_name: str | None = None

    def _ensure_init(self) -> bool:
        if self._initialized:
            return self._device_handle is not None
        if self._probe_attempted:
            return False
        self._probe_attempted = True
        if sys.platform != "win32":
            return False

        candidates = [
            Path("nvml.dll"),
            Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "nvml.dll",
            Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
            / "NVIDIA Corporation"
            / "NVSMI"
            / "nvml.dll",
        ]
        for cand in candidates:
            try:
                lib = ctypes.WinDLL(str(cand))
            except OSError:
                continue
            try:
                if lib.nvmlInit_v2() != 0:
                    continue
                handle = ctypes.c_void_p()
                if lib.nvmlDeviceGetHandleByIndex_v2(0, ctypes.byref(handle)) != 0:
                    lib.nvmlShutdown()
                    continue
                name_buf = ctypes.create_string_buffer(96)
                if lib.nvmlDeviceGetName(handle, name_buf, 96) == 0:
                    self._gpu_name = name_buf.value.decode("utf-8", errors="ignore")
                self._lib = lib
                self._device_handle = handle
                self._initialized = True
                return True
            except Exception:
                continue
        return False

    def sample(self) -> GpuTelemetrySample:
        if not self._ensure_init() or self._lib is None or self._device_handle is None:
            return GpuTelemetrySample(nvml_available=False)

        gpu_util: float | None = None
        enc_util: float | None = None
        vram_used: float | None = None
        vram_total: float | None = None

        util = _NvmlUtilization()
        if self._lib.nvmlDeviceGetUtilizationRates(self._device_handle, ctypes.byref(util)) == 0:
            gpu_util = float(util.gpu)

        enc_val = ctypes.c_uint(0)
        sample_period = ctypes.c_uint(0)
        if (
            self._lib.nvmlDeviceGetEncoderUtilization(
                self._device_handle, ctypes.byref(enc_val), ctypes.byref(sample_period)
            )
            == 0
        ):
            enc_util = float(enc_val.value)

        mem = _NvmlMemory()
        if self._lib.nvmlDeviceGetMemoryInfo(self._device_handle, ctypes.byref(mem)) == 0:
            vram_used = round(mem.used / (1024.0 * 1024.0), 1)
            vram_total = round(mem.total / (1024.0 * 1024.0), 1)

        return GpuTelemetrySample(
            nvml_available=True,
            gpu_name=self._gpu_name,
            gpu_utilization_pct=gpu_util,
            encoder_utilization_pct=enc_util,
            vram_used_mb=vram_used,
            vram_total_mb=vram_total,
        )

    def shutdown(self) -> None:
        if self._initialized and self._lib is not None:
            try:
                self._lib.nvmlShutdown()
            except Exception:
                pass
            self._initialized = False


@dataclass(slots=True)
class AdaptivePerformanceAdvisor:
    """Evaluates bounded SENTINEL AI performance snapshots without touching game settings."""

    consecutive_slow_ticks: int = 0
    last_dropped_frames: int = 0
    warning_cooldown_until: float = 0.0
    _recent_warnings: list[str] = field(default_factory=list)

    def reset(self) -> None:
        self.consecutive_slow_ticks = 0
        self.last_dropped_frames = 0
        self.warning_cooldown_until = 0.0
        self._recent_warnings.clear()

    def evaluate(
        self,
        *,
        is_recording: bool,
        total_ram_mb: float,
        total_cpu_pct: float,
        capture: CapturePipelineTelemetry,
        target_fps: int,
        quality_preset: str,
    ) -> tuple[AdaptiveHealthState, str | None]:
        """Classify capture pipeline health and emit actionable user advisories."""
        now = time.monotonic()

        if not is_recording:
            self.consecutive_slow_ticks = 0
            self.last_dropped_frames = 0
            if total_ram_mb > 700.0:
                return (
                    "elevated",
                    f"Application memory ({total_ram_mb:.0f} MB) is above idle target (350 MB); "
                    "clearing cached media or closing idle players is recommended.",
                )
            return "optimal", None

        drop_delta = max(0, capture.dropped_frames - self.last_dropped_frames)
        self.last_dropped_frames = capture.dropped_frames

        slow_encode = capture.encode_speed > 0.0 and capture.encode_speed < 0.90
        fps_lagging = (
            target_fps >= 45
            and capture.encode_fps > 0.0
            and capture.encode_fps < (target_fps * 0.80)
        )
        heavy_cpu = total_cpu_pct >= 45.0
        high_ram = total_ram_mb >= 750.0

        if slow_encode or fps_lagging or drop_delta >= 5 or capture.capture_errors > 0:
            self.consecutive_slow_ticks += 1
        else:
            self.consecutive_slow_ticks = max(0, self.consecutive_slow_ticks - 1)

        if self.consecutive_slow_ticks >= 2 or capture.capture_errors > 0:
            suggestion = (
                "Switch Recording Studio to Performance Mode (1080p @ 30 FPS NVENC)."
                if quality_preset != "performance" or target_fps > 30
                else "Check background disk writes or close unused overlays."
            )
            msg = (
                f"Capture overload detected (speed={capture.encode_speed:.2f}x, "
                f"drops=+{drop_delta}, CPU={total_cpu_pct:.0f}%). {suggestion}"
            )
            return "overloaded", msg

        if high_ram or heavy_cpu or drop_delta > 0:
            if high_ram:
                return (
                    "elevated",
                    f"Recording memory ({total_ram_mb:.0f} MB) exceeded 700 MB target.",
                )
            if heavy_cpu:
                return (
                    "elevated",
                    f"SENTINEL AI capture CPU ({total_cpu_pct:.0f}%) is elevated; ensure NVENC "
                    "hardware encoding is selected instead of libx264.",
                )
            return (
                "elevated",
                f"Minor frame drop detected (+{drop_delta}) while keeping game priority first.",
            )

        _ = now  # reserved for caller cooldown tracking
        return "optimal", None


def parse_ffmpeg_progress_fields(
    lines: dict[str, str],
    *,
    prev_bytes: int,
    dt_sec: float,
    capture_errors: int = 0,
) -> CapturePipelineTelemetry:
    """Convert raw FFmpeg `-progress` key=value lines into structured capture telemetry."""
    try:
        fps = float(lines.get("fps", "0") or "0")
    except ValueError:
        fps = 0.0
    try:
        dropped = int(lines.get("drop_frames", "0") or "0")
    except ValueError:
        dropped = 0
    try:
        dup = int(lines.get("dup_frames", "0") or "0")
    except ValueError:
        dup = 0
    try:
        total_bytes = int(lines.get("total_size", "0") or "0")
    except ValueError:
        total_bytes = 0

    speed_raw = (lines.get("speed", "0x") or "0x").strip().rstrip("x").strip()
    try:
        speed = float(speed_raw) if speed_raw and speed_raw != "N/A" else 0.0
    except ValueError:
        speed = 0.0

    delta_bytes = max(0, total_bytes - max(0, prev_bytes))
    mb_per_sec = round((delta_bytes / (1024.0 * 1024.0)) / max(0.25, dt_sec), 2)

    pressure = "normal"
    if speed > 0.0 and speed < 0.90:
        pressure = "backpressure"
    elif fps <= 0.0 and total_bytes == 0:
        pressure = "warming"

    return CapturePipelineTelemetry(
        encode_fps=round(fps, 1),
        encode_speed=round(speed, 2),
        dropped_frames=dropped,
        dup_frames=dup,
        total_size_bytes=total_bytes,
        disk_write_mb_per_sec=mb_per_sec,
        queue_pressure=pressure,
        capture_errors=capture_errors,
    )


class PerformanceMonitor:
    """Low-frequency resource monitor scoped strictly to SENTINEL AI + its own FFmpeg child."""

    def __init__(self) -> None:
        self._proc_reader = _Win32ProcessReader()
        self._nvml = _NvmlReader()
        self._advisor = AdaptivePerformanceAdvisor()
        self._last_capture_bytes = 0
        self._last_sample_mono = time.monotonic()

    def reset_session(self) -> None:
        self._advisor.reset()
        self._last_capture_bytes = 0
        self._last_sample_mono = time.monotonic()

    def sample(
        self,
        *,
        is_recording: bool = False,
        ffmpeg_pid: int | None = None,
        progress_fields: dict[str, str] | None = None,
        capture_errors: int = 0,
        target_fps: int = 30,
        quality_preset: str = "performance",
    ) -> PerformanceSnapshot:
        """Collect bounded telemetry without interfering with game processes."""
        now = time.monotonic()
        dt = max(0.25, now - self._last_sample_mono)
        self._last_sample_mono = now

        self_pid = os.getpid()
        active_pids = {self_pid}
        if ffmpeg_pid:
            active_pids.add(ffmpeg_pid)
        self._proc_reader.forget_other_pids(active_pids)

        self_usage = self._proc_reader.read_process(self_pid)
        ffmpeg_usage = (
            self._proc_reader.read_process(ffmpeg_pid)
            if (is_recording and ffmpeg_pid)
            else ProcessUsageSample(pid=0, cpu_percent=0.0, ram_mb=0.0)
        )

        if is_recording and progress_fields:
            cap_telemetry = parse_ffmpeg_progress_fields(
                progress_fields,
                prev_bytes=self._last_capture_bytes,
                dt_sec=dt,
                capture_errors=capture_errors,
            )
            self._last_capture_bytes = max(self._last_capture_bytes, cap_telemetry.total_size_bytes)
        else:
            self._last_capture_bytes = 0
            cap_telemetry = CapturePipelineTelemetry(capture_errors=capture_errors)

        total_cpu = round(self_usage.cpu_percent + ffmpeg_usage.cpu_percent, 1)
        total_ram = round(self_usage.ram_mb + ffmpeg_usage.ram_mb, 1)

        health, advisory = self._advisor.evaluate(
            is_recording=is_recording,
            total_ram_mb=total_ram,
            total_cpu_pct=total_cpu,
            capture=cap_telemetry,
            target_fps=target_fps,
            quality_preset=quality_preset,
        )

        return PerformanceSnapshot(
            sampled_at=datetime.now(UTC),
            is_recording=is_recording,
            sentinel_cpu_pct=self_usage.cpu_percent,
            sentinel_ram_mb=self_usage.ram_mb,
            ffmpeg_cpu_pct=ffmpeg_usage.cpu_percent,
            ffmpeg_ram_mb=ffmpeg_usage.ram_mb,
            total_cpu_pct=total_cpu,
            total_ram_mb=total_ram,
            gpu=self._nvml.sample(),
            capture=cap_telemetry,
            health=health,
            advisory_message=advisory,
        )

    def shutdown(self) -> None:
        self._nvml.shutdown()
