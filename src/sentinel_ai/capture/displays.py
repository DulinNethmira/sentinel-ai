"""Windows display, window, and audio device discovery using documented OS APIs."""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wintypes
import logging
from dataclasses import dataclass

from sentinel_ai.persistence.models import CaptureSource

logger = logging.getLogger("sentinel_ai.capture.displays")

_DISPLAY_ENUM_CURRENT_SETTINGS = -1


class _RECT(ctypes.Structure):
    _fields_ = [
        ("left", wintypes.LONG),
        ("top", wintypes.LONG),
        ("right", wintypes.LONG),
        ("bottom", wintypes.LONG),
    ]


class _MONITORINFOEXW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("rcMonitor", _RECT),
        ("rcWork", _RECT),
        ("dwFlags", wintypes.DWORD),
        ("szDevice", wintypes.WCHAR * 32),
    ]


class _DEVMODEW(ctypes.Structure):
    _fields_ = [
        ("dmDeviceName", wintypes.WCHAR * 32),
        ("dmSpecVersion", wintypes.WORD),
        ("dmDriverVersion", wintypes.WORD),
        ("dmSize", wintypes.WORD),
        ("dmDriverExtra", wintypes.WORD),
        ("dmFields", wintypes.DWORD),
        ("dmPositionX", wintypes.LONG),
        ("dmPositionY", wintypes.LONG),
        ("dmDisplayOrientation", wintypes.DWORD),
        ("dmDisplayFixedOutput", wintypes.DWORD),
        ("dmColor", ctypes.c_short),
        ("dmDuplex", ctypes.c_short),
        ("dmYResolution", ctypes.c_short),
        ("dmTTOption", ctypes.c_short),
        ("dmCollate", ctypes.c_short),
        ("dmFormName", wintypes.WCHAR * 32),
        ("dmLogPixels", wintypes.WORD),
        ("dmBitsPerPel", wintypes.DWORD),
        ("dmPelsWidth", wintypes.DWORD),
        ("dmPelsHeight", wintypes.DWORD),
        ("dmDisplayFlags", wintypes.DWORD),
        ("dmDisplayFrequency", wintypes.DWORD),
    ]


@dataclass(frozen=True, slots=True)
class LoopbackDeviceInfo:
    """Represents a selectable Windows WASAPI desktop audio loopback device."""

    index: int
    name: str
    channels: int
    sample_rate: int
    is_default: bool = False


def enumerate_displays() -> list[CaptureSource]:
    """Enumerate available desktop monitors with physical dimensions and refresh rate."""
    win32_sources = _enumerate_win32_monitors()
    if win32_sources:
        return win32_sources

    try:
        from PySide6.QtGui import QGuiApplication

        screens = QGuiApplication.screens()
        if screens:
            primary = QGuiApplication.primaryScreen()
            sources: list[CaptureSource] = []
            for idx, screen in enumerate(screens):
                geo = screen.geometry()
                dpr = float(screen.devicePixelRatio() or 1.0)
                phys_w = max(1, int(round(geo.width() * dpr)))
                phys_h = max(1, int(round(geo.height() * dpr)))
                phys_x = int(round(geo.x() * dpr))
                phys_y = int(round(geo.y() * dpr))
                hz = float(screen.refreshRate() or 60.0)
                is_primary = screen == primary or idx == 0
                raw_name = (screen.name() or f"Display {idx + 1}").strip()
                prefix = "Primary · " if is_primary else ""
                label = f"{prefix}{raw_name} ({phys_w}×{phys_h} @ {int(round(hz))} Hz)"
                sources.append(
                    CaptureSource(
                        id=f"display_{idx}",
                        name=label,
                        source_type="display",
                        width=phys_w,
                        height=phys_h,
                        x=phys_x,
                        y=phys_y,
                        is_primary=is_primary,
                        adapter_index=idx,
                        refresh_hz=max(1.0, hz),
                    )
                )
            return sources
    except Exception as exc:  # pragma: no cover - defensive fallback
        logger.debug("Qt screen enumeration failed: %s", exc)

    return [
        CaptureSource(
            id="display_0",
            name="Primary · Display 1 (1920×1080 @ 60 Hz)",
            source_type="display",
            width=1920,
            height=1080,
            x=0,
            y=0,
            is_primary=True,
            adapter_index=0,
            refresh_hz=60.0,
        )
    ]


def _enumerate_win32_monitors() -> list[CaptureSource]:
    """Enumerate physical monitors via Win32 EnumDisplayMonitors and EnumDisplaySettingsW."""
    try:
        user32 = ctypes.windll.user32  # type: ignore[attr-defined]
    except AttributeError:
        return []

    collected: list[CaptureSource] = []
    monitor_enum_proc = ctypes.WINFUNCTYPE(
        wintypes.BOOL,
        wintypes.HMONITOR,
        wintypes.HDC,
        ctypes.POINTER(_RECT),
        wintypes.LPARAM,
    )

    def _callback(
        hmonitor: wintypes.HMONITOR,
        _hdc: wintypes.HDC,
        _lprc: object,
        _lparam: wintypes.LPARAM,
    ) -> bool:
        info = _MONITORINFOEXW()
        info.cbSize = ctypes.sizeof(_MONITORINFOEXW)
        if not user32.GetMonitorInfoW(hmonitor, ctypes.byref(info)):
            return True

        idx = len(collected)
        device_name = info.szDevice or f"Display {idx + 1}"
        devmode = _DEVMODEW()
        devmode.dmSize = ctypes.sizeof(_DEVMODEW)
        has_mode = bool(
            user32.EnumDisplaySettingsW(
                device_name, _DISPLAY_ENUM_CURRENT_SETTINGS, ctypes.byref(devmode)
            )
        )

        if has_mode and devmode.dmPelsWidth > 0 and devmode.dmPelsHeight > 0:
            width = int(devmode.dmPelsWidth)
            height = int(devmode.dmPelsHeight)
            x = int(devmode.dmPositionX)
            y = int(devmode.dmPositionY)
            hz = float(devmode.dmDisplayFrequency or 60)
        else:
            rect = info.rcMonitor
            width = max(1, int(rect.right - rect.left))
            height = max(1, int(rect.bottom - rect.top))
            x = int(rect.left)
            y = int(rect.top)
            hz = 60.0

        is_primary = bool(info.dwFlags & 1)
        prefix = "Primary · " if is_primary else ""
        label = f"{prefix}{device_name} ({width}×{height} @ {int(round(hz))} Hz)"
        collected.append(
            CaptureSource(
                id=f"display_{idx}",
                name=label,
                source_type="display",
                width=width,
                height=height,
                x=x,
                y=y,
                is_primary=is_primary,
                adapter_index=idx,
                refresh_hz=max(1.0, hz),
            )
        )
        return True

    cb = monitor_enum_proc(_callback)
    if not user32.EnumDisplayMonitors(None, None, cb, 0):
        return []
    # Put primary display first while preserving adapter_index for ddagrab.
    collected.sort(key=lambda s: (not s.is_primary, s.adapter_index))
    return collected


def enumerate_window_sources(limit: int = 25) -> list[CaptureSource]:
    """Enumerate visible top-level OS windows using public UI bounds (no memory inspection)."""
    try:
        user32 = ctypes.windll.user32  # type: ignore[attr-defined]
    except AttributeError:
        return []

    windows: list[CaptureSource] = []
    enum_proc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def _on_window(hwnd: wintypes.HWND, _lparam: wintypes.LPARAM) -> bool:
        if len(windows) >= limit:
            return False
        if not user32.IsWindowVisible(hwnd) or user32.IsIconic(hwnd):
            return True
        length = user32.GetWindowTextLengthW(hwnd)
        if length <= 0:
            return True
        buf = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buf, length + 1)
        title = buf.value.strip()
        if not title or title in {"Program Manager", "Settings", "Windows Input Experience"}:
            return True

        rect = _RECT()
        if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
            return True
        w = int(rect.right - rect.left)
        h = int(rect.bottom - rect.top)
        if w < 320 or h < 200:
            return True

        windows.append(
            CaptureSource(
                id=f"window:{title}",
                name=f"Window · {title[:56]} ({w}×{h})",
                source_type="window",
                width=w,
                height=h,
                x=int(rect.left),
                y=int(rect.top),
                is_primary=False,
                adapter_index=0,
                refresh_hz=60.0,
            )
        )
        return True

    user32.EnumWindows(enum_proc(_on_window), 0)
    return windows


def enumerate_audio_inputs() -> list[str]:
    """Return available microphone/input device names via QtMultimedia."""
    try:
        from PySide6.QtMultimedia import QMediaDevices

        return [device.description() for device in QMediaDevices.audioInputs()]
    except Exception as exc:  # pragma: no cover - headless fallback
        logger.debug("Audio input enumeration failed: %s", exc)
        return []


def enumerate_desktop_loopback_devices() -> list[LoopbackDeviceInfo]:
    """Enumerate Windows WASAPI loopback devices via PyAudioWPatch."""
    try:
        import pyaudiowpatch as pa
    except Exception as exc:  # pragma: no cover - optional fallback
        logger.debug("PyAudioWPatch unavailable: %s", exc)
        return []

    devices: list[LoopbackDeviceInfo] = []
    audio = None
    try:
        audio = pa.PyAudio()
        wasapi_info = audio.get_host_api_info_by_type(pa.paWASAPI)
        default_out_idx = wasapi_info.get("defaultOutputDevice", -1)
        default_out_name = ""
        if default_out_idx >= 0:
            default_out_name = str(
                audio.get_device_info_by_index(default_out_idx).get("name", "")
            )

        for info in audio.get_loopback_device_info_generator():
            name = str(info.get("name", "Loopback Device"))
            channels = max(1, min(2, int(info.get("maxInputChannels", 2) or 2)))
            rate = int(round(float(info.get("defaultSampleRate", 48000) or 48000)))
            is_default = bool(default_out_name and default_out_name in name)
            devices.append(
                LoopbackDeviceInfo(
                    index=int(info["index"]),
                    name=name,
                    channels=channels,
                    sample_rate=rate,
                    is_default=is_default,
                )
            )
    except Exception as exc:
        logger.warning("Failed to enumerate WASAPI loopback devices: %s", exc)
    finally:
        if audio is not None:
            try:
                audio.terminate()
            except Exception:
                pass

    devices.sort(key=lambda d: (not d.is_default, d.name))
    return devices
