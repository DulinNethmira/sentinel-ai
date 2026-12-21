"""PySide6 OBSIDIAN GLASS desktop UI package for SENTINEL AI."""

from __future__ import annotations

import ctypes
import sys

from PySide6.QtWidgets import QApplication

from sentinel_ai import __app_name__, __version__
from sentinel_ai.main import BootstrapContext
from sentinel_ai.ui.chrome import (
    CustomTitleBar,
    FramelessMainWindow,
    apply_native_window_effects,
)
from sentinel_ai.ui.loading import (
    AnalysisIntelligencePanel,
    LoadingManager,
    SentinelEmptyState,
    SentinelLoadingDialog,
    SentinelLoadingOverlay,
    SentinelProgressBar,
    SentinelProgressStep,
    SentinelSpinner,
    SentinelStatusIndicator,
    VoiceWaveIndicator,
    set_button_loading,
)
from sentinel_ai.ui.main_window import SentinelMainWindow
from sentinel_ai.ui.startup import StartupManager, StartupSplashScreen, run_startup_sequence
from sentinel_ai.ui.state import AppController
from sentinel_ai.ui.theme import PALETTE, build_stylesheet


def launch_ui(ctx: BootstrapContext) -> int:
    """Create the QApplication and run the real StartupManager + OBSIDIAN GLASS splash."""
    if sys.platform == "win32":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
                "SentinelAI.DesktopCoach"
            )
        except Exception:
            pass
    app = QApplication.instance() or QApplication(sys.argv)
    assert isinstance(app, QApplication)
    app.setApplicationName(__app_name__)
    app.setApplicationVersion(__version__)
    app.setOrganizationName("SentinelAI")

    reduced = False
    try:
        reduced = bool(ctx.settings_store.load().reduced_motion)
    except Exception:
        pass
    app.setStyleSheet(build_stylesheet(reduced_motion=reduced))
    return run_startup_sequence(ctx)


__all__ = [
    "PALETTE",
    "AnalysisIntelligencePanel",
    "AppController",
    "CustomTitleBar",
    "FramelessMainWindow",
    "LoadingManager",
    "SentinelEmptyState",
    "SentinelLoadingDialog",
    "SentinelLoadingOverlay",
    "SentinelMainWindow",
    "SentinelProgressBar",
    "SentinelProgressStep",
    "SentinelSpinner",
    "SentinelStatusIndicator",
    "StartupManager",
    "StartupSplashScreen",
    "VoiceWaveIndicator",
    "apply_native_window_effects",
    "build_stylesheet",
    "launch_ui",
    "run_startup_sequence",
    "set_button_loading",
]
