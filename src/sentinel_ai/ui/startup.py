"""Real 5-phase StartupManager and OBSIDIAN GLASS frameless StartupSplashScreen."""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass
from typing import Any

from PySide6.QtCore import QEasingCurve, QPointF, QPropertyAnimation, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QLinearGradient,
    QPainter,
    QPen,
    QRadialGradient,
)
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from sentinel_ai import __app_name__, __version__
from sentinel_ai.config import AppPaths, CredentialManager, SettingsStore
from sentinel_ai.persistence import DatabaseManager, ProfileRepository
from sentinel_ai.ui.icons import make_brand_pixmap
from sentinel_ai.ui.loading import SentinelProgressBar
from sentinel_ai.ui.main_window import SentinelMainWindow
from sentinel_ai.ui.state import AppController
from sentinel_ai.ui.theme import build_stylesheet

logger = logging.getLogger("sentinel_ai.ui.startup")


@dataclass(frozen=True, slots=True)
class StartupStepResult:
    """Outcome summary returned after completing all real startup initialization phases."""

    controller: AppController
    main_window: SentinelMainWindow
    warnings: list[str]


class _SplashEmblemStage(QWidget):
    """Centered official SENTINEL AI emblem encircled by a restrained scanning ring."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(164, 164)
        self._logo = make_brand_pixmap(84)
        self._angle = 0.0
        self._pulse = 0.0
        self._progress_ratio = 0.0
        self._reduced = False

        self._timer = QTimer(self)
        self._timer.setInterval(33)  # ~30 FPS lightweight vector rendering
        self._timer.timeout.connect(self._tick)

    def start(self) -> None:
        if not self._reduced and self.isVisible():
            self._timer.start()
        self.update()

    def stop(self) -> None:
        self._timer.stop()

    def set_progress(self, ratio: float) -> None:
        self._progress_ratio = max(0.0, min(1.0, ratio))
        self.update()

    def set_reduced_motion(self, reduced: bool) -> None:
        self._reduced = reduced
        if reduced:
            self._timer.stop()
        elif self.isVisible():
            self._timer.start()

    def showEvent(self, event: object) -> None:  # noqa: N802
        super().showEvent(event)  # type: ignore[arg-type]
        if not self._reduced:
            self._timer.start()

    def hideEvent(self, event: object) -> None:  # noqa: N802
        self._timer.stop()
        super().hideEvent(event)  # type: ignore[arg-type]

    def _tick(self) -> None:
        self._angle = (self._angle + 2.6) % 360.0
        self._pulse = (self._pulse + 0.09) % (2.0 * math.pi)
        self.update()

    def paintEvent(self, event: object) -> None:  # noqa: N802
        del event
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        cx, cy = self.width() / 2.0, self.height() / 2.0

        # Subtle ambient violet glow behind shield
        glow_alpha = 46 + int(18 * math.sin(self._pulse)) if not self._reduced else 48
        rad_grad = QRadialGradient(QPointF(cx, cy), 78.0)
        rad_grad.setColorAt(0.0, QColor(147, 102, 255, glow_alpha))
        rad_grad.setColorAt(0.6, QColor(101, 217, 255, 18))
        rad_grad.setColorAt(1.0, QColor(9, 11, 18, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(rad_grad)
        p.drawEllipse(QPointF(cx, cy), 78.0, 78.0)

        # Inner hairline ring
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(255, 255, 255, 20), 1.0))
        p.drawEllipse(QPointF(cx, cy), 62.0, 62.0)

        # Outer track + real progress illumination arc
        outer_rect = QRectF(cx - 72.0, cy - 72.0, 144.0, 144.0)
        p.setPen(QPen(QColor(255, 255, 255, 16), 2.0))
        p.drawEllipse(outer_rect)

        if self._progress_ratio > 0.0:
            p_grad = QLinearGradient(outer_rect.left(), 0, outer_rect.right(), outer_rect.bottom())
            p_grad.setColorAt(0.0, QColor("#9366FF"))
            p_grad.setColorAt(1.0, QColor("#65D9FF"))
            p_pen = QPen(p_grad, 2.4)
            p_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(p_pen)
            p.drawArc(outer_rect, 90 * 16, int(-360.0 * self._progress_ratio * 16))

        # Rotating scanning segment + orbiting dot
        scan_rect = QRectF(cx - 62.0, cy - 62.0, 124.0, 124.0)
        scan_pen = QPen(QColor(101, 217, 255, 170), 1.6)
        scan_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(scan_pen)
        p.drawArc(scan_rect, int(-self._angle * 16), int(58 * 16))

        ang_rad = math.radians(self._angle)
        ox = cx + math.cos(ang_rad) * 62.0
        oy = cy + math.sin(ang_rad) * 62.0
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#65D9FF"))
        p.drawEllipse(QPointF(ox, oy), 2.8, 2.8)

        # Official SENTINEL AI emblem
        lw = 84.0
        p.drawPixmap(QRectF(cx - lw / 2.0, cy - lw / 2.0, lw, lw).toRect(), self._logo)
        p.end()


class StartupSplashScreen(QFrame):
    """Frameless OBSIDIAN GLASS splash screen tied directly to real initialization phases."""

    retry_requested = Signal()
    safe_reset_requested = Signal()
    exit_requested = Signal()

    def __init__(self, *, reduced_motion: bool = False, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._reduced = reduced_motion
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.SplashScreen
            | Qt.WindowType.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setFixedWidth(560)
        self.setMinimumHeight(392)
        self.setWindowTitle(f"{__app_name__} — Starting")

        outer = QVBoxLayout(self)
        outer.setContentsMargins(10, 10, 10, 10)

        self.shell = QFrame()
        self.shell.setObjectName("splashShell")
        self.shell.setStyleSheet(
            "QFrame#splashShell { background: qlineargradient(x1:0,y1:0,x2:1,y2:1,"
            "stop:0 rgba(9, 11, 18, 0.97), stop:0.5 rgba(15, 20, 36, 0.97),"
            "stop:1 rgba(10, 13, 24, 0.98));"
            "border: 1px solid rgba(180, 154, 255, 0.28); "
            "border-top: 1px solid rgba(255, 255, 255, 0.20); "
            "border-radius: 18px; }"
        )
        inner = QVBoxLayout(self.shell)
        inner.setContentsMargins(36, 28, 36, 26)
        inner.setSpacing(10)
        inner.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.emblem_stage = _SplashEmblemStage()
        self.emblem_stage.set_reduced_motion(reduced_motion)
        inner.addWidget(self.emblem_stage, alignment=Qt.AlignmentFlag.AlignCenter)

        self.wordmark = QLabel(__app_name__)
        self.wordmark.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.wordmark.setStyleSheet(
            "font-size: 24px; font-weight: 800; letter-spacing: 3.2px; color: #F8FAFC; "
            "border: none; background: transparent;"
        )
        inner.addWidget(self.wordmark)

        self.subtitle = QLabel("COMPETITIVE GAMEPLAY INTELLIGENCE")
        self.subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.subtitle.setStyleSheet(
            "font-size: 10.5px; font-weight: 700; letter-spacing: 1.8px; color: #B49AFF; "
            "border: none; background: transparent;"
        )
        inner.addWidget(self.subtitle)

        self.tagline = QLabel("Your competitive intelligence starts here.")
        self.tagline.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.tagline.setStyleSheet(
            "font-size: 12px; color: #8A99B3; border: none; background: transparent;"
        )
        inner.addWidget(self.tagline)

        inner.addSpacing(8)

        self.progress = SentinelProgressBar()
        self.progress.set_indeterminate(True)
        inner.addWidget(self.progress)

        self.status_lbl = QLabel("Initializing SENTINEL...")
        self.status_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.status_lbl.setStyleSheet(
            "font-size: 12px; font-weight: 500; color: #CBD5E1; "
            "border: none; background: transparent;"
        )
        self.status_lbl.setWordWrap(True)
        inner.addWidget(self.status_lbl)

        self.version_lbl = QLabel(f"v{__version__}")
        self.version_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.version_lbl.setStyleSheet(
            "font-size: 10.5px; color: #5B6B85; border: none; background: transparent;"
        )
        inner.addWidget(self.version_lbl)

        # Error & recovery panel (hidden unless an actual initialization phase fails)
        self.error_panel = QFrame()
        self.error_panel.setObjectName("splashErrorPanel")
        self.error_panel.setStyleSheet(
            "QFrame#splashErrorPanel { background-color: rgba(239, 68, 68, 0.14); "
            "border: 1px solid rgba(239, 68, 68, 0.42); border-radius: 10px; }"
        )
        ep_l = QVBoxLayout(self.error_panel)
        ep_l.setContentsMargins(12, 10, 12, 10)
        ep_l.setSpacing(8)
        self.error_msg_lbl = QLabel("")
        self.error_msg_lbl.setStyleSheet(
            "color: #FCA5A5; font-size: 11.5px; border: none; background: transparent;"
        )
        self.error_msg_lbl.setWordWrap(True)
        ep_l.addWidget(self.error_msg_lbl)

        ep_btns = QHBoxLayout()
        ep_btns.setSpacing(8)
        self.retry_btn = QPushButton("Retry")
        self.retry_btn.setProperty("variant", "primary")
        self.retry_btn.clicked.connect(self.retry_requested.emit)
        self.reset_btn = QPushButton("Reset Settings")
        self.reset_btn.clicked.connect(self.safe_reset_requested.emit)
        self.exit_btn = QPushButton("Exit")
        self.exit_btn.setProperty("variant", "danger")
        self.exit_btn.clicked.connect(self.exit_requested.emit)
        ep_btns.addWidget(self.retry_btn)
        ep_btns.addWidget(self.reset_btn)
        ep_btns.addWidget(self.exit_btn)
        ep_l.addLayout(ep_btns)
        self.error_panel.setVisible(False)
        inner.addWidget(self.error_panel)

        outer.addWidget(self.shell)
        self._center_on_primary_screen()

    def _center_on_primary_screen(self) -> None:
        screen = QApplication.primaryScreen()
        if screen is None:
            return
        geo = screen.availableGeometry()
        self.move(
            geo.x() + (geo.width() - self.width()) // 2,
            geo.y() + (geo.height() - self.height()) // 2,
        )

    def set_phase(self, message: str, fraction: float | None) -> None:
        self.error_panel.setVisible(False)
        self.adjustSize()
        self.status_lbl.setText(message)
        if fraction is None:
            self.progress.set_indeterminate(True)
        else:
            self.progress.set_indeterminate(False)
            self.progress.setValue(int(round(max(0.0, min(1.0, fraction)) * 100)))
            self.emblem_stage.set_progress(fraction)

    def show_error(self, stage_name: str, message: str) -> None:
        self.emblem_stage.stop()
        self.progress.set_indeterminate(False)
        self.status_lbl.setText(f"Startup halted during: {stage_name}")
        self.error_msg_lbl.setText(message)
        self.error_panel.setVisible(True)
        self.adjustSize()
        self._center_on_primary_screen()

    def fade_in(self) -> None:
        if self._reduced:
            self.setWindowOpacity(1.0)
            self.show()
            return
        self.setWindowOpacity(0.0)
        self.show()
        anim = QPropertyAnimation(self, b"windowOpacity", self)
        anim.setDuration(240)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        anim.setStartValue(0.0)
        anim.setEndValue(1.0)
        anim.start()
        self._fade_anim = anim

    def stop_and_close(self) -> None:
        self.emblem_stage.stop()
        self.hide()
        self.close()


class StartupManager(QFrame):
    """Coordinates real startup phases without artificial waits or startup cloud requests."""

    phase_changed = Signal(str, object)  # (message, fraction | None)
    startup_failed = Signal(str, str)  # (stage_name, error_message)
    startup_completed = Signal(object)  # StartupStepResult

    def __init__(
        self,
        *,
        paths: AppPaths,
        settings_store: SettingsStore,
        credentials: CredentialManager,
        database: DatabaseManager,
        splash: StartupSplashScreen | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.hide()
        self._paths = paths
        self._settings_store = settings_store
        self._credentials = credentials
        self._database = database
        self._splash = splash
        self._warnings: list[str] = []

        if self._splash is not None:
            self.phase_changed.connect(self._splash.set_phase)
            self.startup_failed.connect(self._splash.show_error)
            self._splash.retry_requested.connect(self.start)
            self._splash.safe_reset_requested.connect(self._reset_corrupted_settings_and_retry)

    def _reset_corrupted_settings_and_retry(self) -> None:
        try:
            from sentinel_ai.config import AppSettings

            self._settings_store.save(AppSettings())
            self._warnings.append("Corrupted settings.json was reset cleanly to defaults.")
        except Exception as exc:
            self.startup_failed.emit("Settings recovery", f"Could not reset settings: {exc}")
            return
        self.start()

    def start(self) -> None:
        """Execute real startup phases sequentially on Qt event ticks without UI lockup."""
        self._warnings.clear()
        self._controller: AppController | None = None
        self._window: SentinelMainWindow | None = None
        self._run_phase_1()

    def _pump(self) -> None:
        app = QApplication.instance()
        if app is not None:
            app.processEvents()

    def _run_phase_1(self) -> None:
        self.phase_changed.emit("Initializing SENTINEL...", 0.15)
        self._pump()
        try:
            self._paths.ensure_directories()
            try:
                settings = self._settings_store.load()
            except Exception as exc:
                logger.warning("Settings load failed, flagging warning: %s", exc)
                from sentinel_ai.config import AppSettings

                backup_note = ""
                try:
                    settings_path = self._settings_store.path
                    if settings_path.exists():
                        backup_path = settings_path.with_suffix(".corrupt.json")
                        backup_path.write_bytes(settings_path.read_bytes())
                        backup_note = f" Backup saved to {backup_path.name}."
                    settings = AppSettings()
                    self._settings_store.save(settings)
                except Exception as recover_exc:
                    logger.exception("Corrupted settings recovery failed: %s", recover_exc)
                    self.startup_failed.emit(
                        "Application settings",
                        f"Saved settings could not be parsed ({exc}) and safe recovery failed: "
                        f"{recover_exc}",
                    )
                    return
                self._warnings.append(
                    f"Saved settings could not be parsed ({exc}) and were reset to defaults."
                    f"{backup_note}"
                )
            self._loaded_settings = settings
        except Exception as exc:
            logger.exception("Phase 1 failed: %s", exc)
            self.startup_failed.emit("Application environment", str(exc))
            return
        QTimer.singleShot(0, self._run_phase_2)

    def _run_phase_2(self) -> None:
        self.phase_changed.emit("Preparing your coaching environment...", 0.38)
        self._pump()
        try:
            schema_ver = self._database.initialize()
            with self._database.connect() as conn:
                check = conn.execute("PRAGMA quick_check;").fetchone()
                status = str(check[0]) if check else "unknown"
                if status.lower() != "ok":
                    raise RuntimeError(f"SQLite integrity check reported: {status}")
            ProfileRepository(self._database).get_or_create_profile()
            logger.info("Startup DB check passed (schema v%d)", schema_ver)
        except Exception as exc:
            logger.exception("Phase 2 failed: %s", exc)
            self.startup_failed.emit("Database initialization", str(exc))
            return
        QTimer.singleShot(0, self._run_phase_3)

    def _run_phase_3(self) -> None:
        self.phase_changed.emit("Loading intelligence systems...", 0.62)
        self._pump()
        try:
            self._controller = AppController(
                paths=self._paths,
                settings_store=self._settings_store,
                credentials=self._credentials,
                database=self._database,
            )
            # Deliberately local-only: never call Gemini or Riot network APIs at startup.
            _ = self._controller.has_api_key()
        except Exception as exc:
            logger.exception("Phase 3 failed: %s", exc)
            self.startup_failed.emit("Core services", str(exc))
            return
        QTimer.singleShot(0, self._run_phase_4)

    def _run_phase_4(self) -> None:
        self.phase_changed.emit("Preparing your workspace...", 0.84)
        self._pump()
        try:
            assert self._controller is not None
            app = QApplication.instance()
            if isinstance(app, QApplication):
                app.setStyleSheet(
                    build_stylesheet(reduced_motion=self._controller.get_settings().reduced_motion)
                )
            self._window = SentinelMainWindow(self._controller)
        except Exception as exc:
            logger.exception("Phase 4 failed: %s", exc)
            self.startup_failed.emit("Interface initialization", str(exc))
            return
        QTimer.singleShot(0, self._run_phase_5)

    def _run_phase_5(self) -> None:
        self.phase_changed.emit("SENTINEL IS READY", 1.0)
        self._pump()
        assert self._controller is not None and self._window is not None

        for warn in self._warnings:
            self._controller.toast_requested.emit("warning", "Startup Notice", warn)

        win = self._window
        reduced = bool(self._controller.get_settings().reduced_motion)
        if not reduced:
            win.setWindowOpacity(0.0)
            win.show()
            fade = QPropertyAnimation(win, b"windowOpacity", win)
            fade.setDuration(240)
            fade.setEasingCurve(QEasingCurve.Type.OutCubic)
            fade.setStartValue(0.0)
            fade.setEndValue(1.0)
            fade.start()
            win._startup_fade_anim = fade  # type: ignore[attr-defined]
        else:
            win.setWindowOpacity(1.0)
            win.show()

        if self._splash is not None:
            self._splash.stop_and_close()

        self.startup_completed.emit(
            StartupStepResult(
                controller=self._controller,
                main_window=win,
                warnings=list(self._warnings),
            )
        )


def run_startup_sequence(ctx: Any) -> int:
    """Launch the OBSIDIAN GLASS splash immediately and execute real initialization."""
    app = QApplication.instance() or QApplication([])
    assert isinstance(app, QApplication)

    # Peek reduced_motion preference cleanly before splash opens (never fails on bad JSON)
    reduced = False
    try:
        reduced = bool(ctx.settings_store.load().reduced_motion)
    except Exception:
        pass

    splash = StartupSplashScreen(reduced_motion=reduced)
    splash.exit_requested.connect(app.quit)
    splash.fade_in()

    manager = StartupManager(
        paths=ctx.paths,
        settings_store=ctx.settings_store,
        credentials=ctx.credentials,
        database=ctx.database,
        splash=splash,
    )
    # Keep live reference until app exits cleanly
    app._sentinel_startup_manager = manager  # type: ignore[attr-defined]
    app._sentinel_splash = splash  # type: ignore[attr-defined]
    QTimer.singleShot(0, manager.start)
    return app.exec()
