"""PySide6 desktop UI package for SENTINEL AI."""

from __future__ import annotations

import ctypes
import sys

from PySide6.QtWidgets import QApplication

from sentinel_ai import __app_name__, __version__
from sentinel_ai.main import BootstrapContext
from sentinel_ai.ui.main_window import SentinelMainWindow
from sentinel_ai.ui.state import AppController
from sentinel_ai.ui.theme import build_stylesheet


def launch_ui(ctx: BootstrapContext) -> int:
    """Create the QApplication, apply dark tactical styling, and run the desktop UI."""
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
    app.setStyleSheet(build_stylesheet())

    controller = AppController(
        paths=ctx.paths,
        settings_store=ctx.settings_store,
        credentials=ctx.credentials,
        database=ctx.database,
    )
    window = SentinelMainWindow(controller)
    window.show()
    return app.exec()


__all__ = ["AppController", "SentinelMainWindow", "launch_ui"]
