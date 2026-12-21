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
from sentinel_ai.ui.main_window import SentinelMainWindow
from sentinel_ai.ui.state import AppController
from sentinel_ai.ui.theme import PALETTE, build_stylesheet


def launch_ui(ctx: BootstrapContext) -> int:
    """Create the QApplication, apply OBSIDIAN GLASS styling, and run the desktop UI."""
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

    controller = AppController(
        paths=ctx.paths,
        settings_store=ctx.settings_store,
        credentials=ctx.credentials,
        database=ctx.database,
    )
    app.setStyleSheet(build_stylesheet(reduced_motion=controller.get_settings().reduced_motion))

    window = SentinelMainWindow(controller)
    window.show()
    return app.exec()


__all__ = [
    "PALETTE",
    "AppController",
    "CustomTitleBar",
    "FramelessMainWindow",
    "SentinelMainWindow",
    "apply_native_window_effects",
    "build_stylesheet",
    "launch_ui",
]
