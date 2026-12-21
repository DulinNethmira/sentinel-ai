"""Native Windows frameless window chrome, DWM integration, and CustomTitleBar."""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wintypes
import sys

from PySide6.QtCore import QPoint, QRect, Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QWidget,
)

from sentinel_ai import __app_name__, __version__
from sentinel_ai.ui.icons import make_brand_pixmap, make_icon

_WM_NCCALCSIZE = 0x0083
_WM_NCHITTEST = 0x0084
_WM_GETMINMAXINFO = 0x0024

_HTCLIENT = 1
_HTCAPTION = 2
_HTMAXBUTTON = 9
_HTLEFT = 10
_HTRIGHT = 11
_HTTOP = 12
_HTTOPLEFT = 13
_HTTOPRIGHT = 14
_HTBOTTOM = 15
_HTBOTTOMLEFT = 16
_HTBOTTOMRIGHT = 17

_GWL_STYLE = -16
_WS_CAPTION = 0x00C00000
_WS_THICKFRAME = 0x00040000
_WS_MINIMIZEBOX = 0x00020000
_WS_MAXIMIZEBOX = 0x00010000
_WS_SYSMENU = 0x00080000

_SM_CXSIZEFRAME = 32
_SM_CYSIZEFRAME = 33
_SM_CXPADDEDBORDER = 92

_DWMWA_USE_IMMERSIVE_DARK_MODE = 20
_DWMWA_WINDOW_CORNER_PREFERENCE = 33
_DWMWA_SYSTEMBACKDROP_TYPE = 38
_DWMWCP_ROUND = 2
_DWMSBT_MAINWINDOW = 2  # Windows 11 Mica


class _MARGINS(ctypes.Structure):
    _fields_ = [
        ("cxLeftWidth", ctypes.c_int),
        ("cxRightWidth", ctypes.c_int),
        ("cyTopHeight", ctypes.c_int),
        ("cyBottomHeight", ctypes.c_int),
    ]


class _NCCALCSIZE_PARAMS(ctypes.Structure):
    _fields_ = [
        ("rgrc", wintypes.RECT * 3),
        ("lppos", ctypes.c_void_p),
    ]


class _MINMAXINFO(ctypes.Structure):
    _fields_ = [
        ("ptReserved", wintypes.POINT),
        ("ptMaxSize", wintypes.POINT),
        ("ptMaxPosition", wintypes.POINT),
        ("ptMinTrackSize", wintypes.POINT),
        ("ptMaxTrackSize", wintypes.POINT),
    ]


class _MONITORINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("rcMonitor", wintypes.RECT),
        ("rcWork", wintypes.RECT),
        ("dwFlags", wintypes.DWORD),
    ]


def _win32_build_number() -> int:
    if sys.platform != "win32":
        return 0
    return int(sys.getwindowsversion().build)


def apply_native_window_effects(hwnd: int) -> dict[str, object]:
    """Configure Win32 frameless styles, DWM shadow, corners, and Win11 Mica when supported."""
    info: dict[str, object] = {
        "platform": sys.platform,
        "build": _win32_build_number(),
        "mica_enabled": False,
        "rounded_corners": False,
    }
    if sys.platform != "win32" or hwnd <= 0:
        return info

    user32 = ctypes.windll.user32
    dwmapi = ctypes.windll.dwmapi

    # Ensure native window styles remain active for Aero Snap, resize borders & taskbar behavior
    style = user32.GetWindowLongPtrW(hwnd, _GWL_STYLE)
    desired = _WS_THICKFRAME | _WS_CAPTION | _WS_MINIMIZEBOX | _WS_MAXIMIZEBOX | _WS_SYSMENU
    user32.SetWindowLongPtrW(hwnd, _GWL_STYLE, style | desired)

    # Native 1px DWM client frame extension creates crisp subtle OS drop shadow cleanly
    margins = _MARGINS(1, 1, 1, 1)
    dwmapi.DwmExtendFrameIntoClientArea(hwnd, ctypes.byref(margins))

    dark_val = ctypes.c_int(1)
    dwmapi.DwmSetWindowAttribute(
        hwnd, _DWMWA_USE_IMMERSIVE_DARK_MODE, ctypes.byref(dark_val), ctypes.sizeof(dark_val)
    )

    build = int(info["build"])
    if build >= 22000:
        corner = ctypes.c_int(_DWMWCP_ROUND)
        if (
            dwmapi.DwmSetWindowAttribute(
                hwnd, _DWMWA_WINDOW_CORNER_PREFERENCE, ctypes.byref(corner), ctypes.sizeof(corner)
            )
            == 0
        ):
            info["rounded_corners"] = True

    if build >= 22621:
        backdrop = ctypes.c_int(_DWMSBT_MAINWINDOW)
        if (
            dwmapi.DwmSetWindowAttribute(
                hwnd, _DWMWA_SYSTEMBACKDROP_TYPE, ctypes.byref(backdrop), ctypes.sizeof(backdrop)
            )
            == 0
        ):
            info["mica_enabled"] = True

    # Trigger non-client recalculation cleanly
    user32.SetWindowPos(hwnd, 0, 0, 0, 0, 0, 0x0027)
    return info


class CustomTitleBar(QFrame):
    """Translucent OBSIDIAN GLASS custom desktop window title bar."""

    minimize_clicked = Signal()
    maximize_restore_clicked = Signal()
    close_clicked = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("CustomTitleBar")
        self.setFixedHeight(44)
        self.setProperty("maximized", "false")

        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 0, 10, 0)
        layout.setSpacing(10)

        self.logo_lbl = QLabel()
        self.logo_lbl.setPixmap(make_brand_pixmap(22))
        self.logo_lbl.setFixedSize(22, 22)
        self.logo_lbl.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        layout.addWidget(self.logo_lbl)

        self.app_name_lbl = QLabel(__app_name__)
        self.app_name_lbl.setStyleSheet(
            "font-size: 12.5px; font-weight: 700; letter-spacing: 0.9px; color: #F1F5F9;"
        )
        self.app_name_lbl.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        layout.addWidget(self.app_name_lbl)

        self.version_lbl = QLabel(f"v{__version__}")
        self.version_lbl.setStyleSheet(
            "font-size: 10.5px; font-weight: 600; color: #B49AFF; "
            "background-color: rgba(147, 102, 255, 0.14); "
            "border: 1px solid rgba(180, 154, 255, 0.25); "
            "border-radius: 6px; padding: 1px 6px;"
        )
        self.version_lbl.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        layout.addWidget(self.version_lbl)

        self.status_pill = QLabel("POST-MATCH ENGINE READY")
        self.status_pill.setStyleSheet(
            "font-size: 10.5px; font-weight: 600; color: #65D9FF; letter-spacing: 0.5px; "
            "background-color: rgba(101, 217, 255, 0.08); "
            "border: 1px solid rgba(101, 217, 255, 0.22); "
            "border-radius: 6px; padding: 2px 8px;"
        )
        self.status_pill.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        layout.addWidget(self.status_pill)

        layout.addStretch(1)

        self.min_btn = QPushButton()
        self.min_btn.setProperty("titleAction", "true")
        self.min_btn.setAccessibleName("Minimize window")
        self.min_btn.setToolTip("Minimize")
        self.min_btn.setIcon(make_icon("minimize", "#CBD5E1", 14))
        self.min_btn.clicked.connect(self.minimize_clicked.emit)
        layout.addWidget(self.min_btn)

        self.max_btn = QPushButton()
        self.max_btn.setProperty("titleAction", "true")
        self.max_btn.setAccessibleName("Maximize or restore window")
        self.max_btn.setToolTip("Maximize")
        self.max_btn.setIcon(make_icon("maximize", "#CBD5E1", 14))
        self.max_btn.clicked.connect(self.maximize_restore_clicked.emit)
        layout.addWidget(self.max_btn)

        self.close_btn = QPushButton()
        self.close_btn.setProperty("titleClose", "true")
        self.close_btn.setAccessibleName("Close application")
        self.close_btn.setToolTip("Close")
        self.close_btn.setIcon(make_icon("close", "#F1F5F9", 14))
        self.close_btn.clicked.connect(self.close_clicked.emit)
        layout.addWidget(self.close_btn)

        self._interactive_controls = (self.min_btn, self.max_btn, self.close_btn)

    def set_maximized_state(self, is_maximized: bool) -> None:
        self.setProperty("maximized", "true" if is_maximized else "false")
        self.style().unpolish(self)
        self.style().polish(self)
        self.max_btn.setIcon(
            make_icon("restore" if is_maximized else "maximize", "#CBD5E1", 14)
        )
        self.max_btn.setToolTip("Restore Down" if is_maximized else "Maximize")

    def set_recording_status(self, active: bool, elapsed: str = "00:00:00") -> None:
        if active:
            self.status_pill.setText(f"● LIVE CAPTURE · {elapsed}")
            self.status_pill.setStyleSheet(
                "font-size: 10.5px; font-weight: 700; color: #FCA5A5; letter-spacing: 0.5px; "
                "background-color: rgba(239, 68, 68, 0.16); "
                "border: 1px solid rgba(239, 68, 68, 0.45); "
                "border-radius: 6px; padding: 2px 8px;"
            )
        else:
            self.status_pill.setText("POST-MATCH ENGINE READY")
            self.status_pill.setStyleSheet(
                "font-size: 10.5px; font-weight: 600; color: #65D9FF; letter-spacing: 0.5px; "
                "background-color: rgba(101, 217, 255, 0.08); "
                "border: 1px solid rgba(101, 217, 255, 0.22); "
                "border-radius: 6px; padding: 2px 8px;"
            )

    def hit_test_region(self, local_pos: QPoint) -> int:
        """Classify a point inside CustomTitleBar for Win32 WM_NCHITTEST."""
        if self.max_btn.geometry().contains(local_pos):
            return (
                _HTMAXBUTTON
                if sys.platform == "win32" and _win32_build_number() >= 22000
                else _HTCLIENT
            )
        for btn in self._interactive_controls:
            if btn.geometry().contains(local_pos):
                return _HTCLIENT
        return _HTCAPTION


class FramelessMainWindow(QMainWindow):
    """QMainWindow with native Win32 edge resizing, Snap Layouts, and custom title bar."""

    _RESIZE_BORDER_PX = 6

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._title_bar: CustomTitleBar | None = None
        self._native_chrome_applied = False
        self._drag_fallback_pos: QPoint | None = None
        self.native_effects_info: dict[str, object] = {}

    def install_custom_title_bar(self, title_bar: CustomTitleBar) -> None:
        self._title_bar = title_bar
        title_bar.minimize_clicked.connect(self.showMinimized)
        title_bar.maximize_restore_clicked.connect(self.toggle_maximize_restore)
        title_bar.close_clicked.connect(self.close)

    def toggle_maximize_restore(self) -> None:
        if self.isMaximized():
            self.showNormal()
        else:
            self.showMaximized()

    def showEvent(self, event: object) -> None:  # noqa: N802 - Qt override
        super().showEvent(event)  # type: ignore[arg-type]
        if not self._native_chrome_applied and sys.platform == "win32":
            self._native_chrome_applied = True
            self.native_effects_info = apply_native_window_effects(int(self.winId()))

    def changeEvent(self, event: object) -> None:  # noqa: N802 - Qt override
        super().changeEvent(event)  # type: ignore[arg-type]
        if self._title_bar is not None:
            self._title_bar.set_maximized_state(self.isMaximized())
        cw = self.centralWidget()
        if cw is not None:
            cw.setProperty("maximized", "true" if self.isMaximized() else "false")
            cw.style().unpolish(cw)
            cw.style().polish(cw)

    def mouseDoubleClickEvent(self, event: object) -> None:  # noqa: N802 - Qt override
        if self._title_bar is not None:
            pos = event.position().toPoint()  # type: ignore[attr-defined]
            local = self._title_bar.mapFrom(self, pos)
            if self._title_bar.rect().contains(local) and (
                self._title_bar.hit_test_region(local) == _HTCAPTION
            ):
                self.toggle_maximize_restore()
                return
        super().mouseDoubleClickEvent(event)  # type: ignore[arg-type]

    def nativeEvent(self, event_type: object, message: object) -> tuple[bool, int]:  # noqa: N802
        if sys.platform != "win32" or bytes(event_type) not in {
            b"windows_generic_MSG",
            b"windows_dispatcher_MSG",
        }:
            return super().nativeEvent(event_type, message)

        msg = wintypes.MSG.from_address(int(message))  # type: ignore[arg-type]
        if msg.message == _WM_NCCALCSIZE and msg.wParam:
            if ctypes.windll.user32.IsZoomed(msg.hWnd):
                params = _NCCALCSIZE_PARAMS.from_address(msg.lParam)
                bw, bh = self._win32_frame_metrics(msg.hWnd)
                params.rgrc[0].left += bw
                params.rgrc[0].top += bh
                params.rgrc[0].right -= bw
                params.rgrc[0].bottom -= bh
            return True, 0

        if msg.message == _WM_GETMINMAXINFO:
            mmi = _MINMAXINFO.from_address(msg.lParam)
            monitor = ctypes.windll.user32.MonitorFromWindow(msg.hWnd, 2)
            mi = _MONITORINFO()
            mi.cbSize = ctypes.sizeof(_MONITORINFO)
            if ctypes.windll.user32.GetMonitorInfoW(monitor, ctypes.byref(mi)):
                work = mi.rcWork
                mon = mi.rcMonitor
                mmi.ptMaxPosition.x = abs(work.left - mon.left)
                mmi.ptMaxPosition.y = abs(work.top - mon.top)
                mmi.ptMaxSize.x = abs(work.right - work.left)
                mmi.ptMaxSize.y = abs(work.bottom - work.top)
                return True, 0

        if msg.message == _WM_NCHITTEST:
            x_phys = ctypes.c_short(msg.lParam & 0xFFFF).value
            y_phys = ctypes.c_short((msg.lParam >> 16) & 0xFFFF).value
            dpr = max(1.0, float(self.devicePixelRatioF()))
            local_pt = self.mapFromGlobal(
                QPoint(int(round(x_phys / dpr)), int(round(y_phys / dpr)))
            )
            rect: QRect = self.rect()

            if not self.isMaximized():
                margin = self._RESIZE_BORDER_PX
                left = local_pt.x() < margin
                right = local_pt.x() >= rect.width() - margin
                top = local_pt.y() < margin
                bottom = local_pt.y() >= rect.height() - margin
                if top and left:
                    return True, _HTTOPLEFT
                if top and right:
                    return True, _HTTOPRIGHT
                if bottom and left:
                    return True, _HTBOTTOMLEFT
                if bottom and right:
                    return True, _HTBOTTOMRIGHT
                if left:
                    return True, _HTLEFT
                if right:
                    return True, _HTRIGHT
                if top:
                    return True, _HTTOP
                if bottom:
                    return True, _HTBOTTOM

            if self._title_bar is not None:
                tb_local = self._title_bar.mapFrom(self, local_pt)
                if self._title_bar.rect().contains(tb_local):
                    return True, self._title_bar.hit_test_region(tb_local)

            return True, _HTCLIENT

        return super().nativeEvent(event_type, message)

    @staticmethod
    def _win32_frame_metrics(hwnd: int) -> tuple[int, int]:
        user32 = ctypes.windll.user32
        get_dpi = getattr(user32, "GetDpiForWindow", None)
        get_sm_dpi = getattr(user32, "GetSystemMetricsForDpi", None)
        if get_dpi is not None and get_sm_dpi is not None:
            dpi = int(get_dpi(hwnd) or 96)
            pad = int(get_sm_dpi(_SM_CXPADDEDBORDER, dpi))
            cx = int(get_sm_dpi(_SM_CXSIZEFRAME, dpi)) + pad
            cy = int(get_sm_dpi(_SM_CYSIZEFRAME, dpi)) + pad
            return cx, cy
        pad = int(user32.GetSystemMetrics(_SM_CXPADDEDBORDER))
        return int(user32.GetSystemMetrics(_SM_CXSIZEFRAME)) + pad, int(
            user32.GetSystemMetrics(_SM_CYSIZEFRAME)
        ) + pad
