"""Tests for Prompt 11 StartupManager, StartupSplashScreen, and LoadingManager components."""

from __future__ import annotations

from pathlib import Path

from keyring.errors import PasswordDeleteError
from PySide6.QtWidgets import QPushButton, QWidget

from sentinel_ai.config import AppPaths, CredentialManager, SettingsStore
from sentinel_ai.persistence import DatabaseManager
from sentinel_ai.ui import (
    AnalysisIntelligencePanel,
    LoadingManager,
    SentinelLoadingOverlay,
    SentinelSpinner,
    StartupManager,
    StartupSplashScreen,
    VoiceWaveIndicator,
    set_button_loading,
)


class _MemKeyring:
    def __init__(self) -> None:
        self._store: dict[tuple[str, str], str] = {}

    def get_password(self, service: str, user: str) -> str | None:
        return self._store.get((service, user))

    def set_password(self, service: str, user: str, pw: str) -> None:
        self._store[(service, user)] = pw

    def delete_password(self, service: str, user: str) -> None:
        key = (service, user)
        if key not in self._store:
            raise PasswordDeleteError("missing")
        del self._store[key]


def test_loading_manager_prevents_duplicates_and_tracks_lifecycle(qtbot) -> None:
    mgr = LoadingManager()
    qtbot.addWidget(mgr)

    events: list[tuple[str, bool, str]] = []
    mgr.task_state_changed.connect(lambda k, a, m: events.append((k, a, m)))

    assert mgr.begin_task("analyze:rec1", "Uploading...") is True
    assert mgr.begin_task("analyze:rec1", "Duplicate") is False
    assert mgr.is_busy("analyze:rec1") is True
    mgr.update_task("analyze:rec1", "Analyzing...")
    mgr.end_task("analyze:rec1")
    assert mgr.is_busy("analyze:rec1") is False
    assert mgr.active_keys() == []
    assert events[-1] == ("analyze:rec1", False, "")


def test_button_spinner_overlay_voice_and_analysis_panel_lifecycle(qtbot) -> None:
    btn = QPushButton("Analyze")
    qtbot.addWidget(btn)
    set_button_loading(btn, True, "Analyzing...")
    assert btn.isEnabled() is False
    assert btn.text() == "Analyzing..."
    set_button_loading(btn, False)
    assert btn.isEnabled() is True
    assert btn.text() == "Analyze"

    spinner = SentinelSpinner(size=28)
    qtbot.addWidget(spinner)
    spinner.show()
    spinner.start()
    assert spinner._timer.isActive()
    spinner.hide()
    assert not spinner._timer.isActive()

    wave = VoiceWaveIndicator()
    qtbot.addWidget(wave)
    wave.show()
    wave.set_active(True)
    assert wave._timer.isActive()
    wave.set_active(False)
    assert not wave._timer.isActive()

    host = QWidget()
    host.resize(500, 340)
    qtbot.addWidget(host)
    overlay = SentinelLoadingOverlay(host, cancellable=True)
    cancelled: list[bool] = []
    overlay.cancel_requested.connect(lambda: cancelled.append(True))
    host.show()
    overlay.show_loading("Syncing", "Please wait...", progress=45)
    assert overlay.isVisible()
    assert overlay.progress.value() == 45
    overlay.cancel_btn.click()
    assert cancelled == [True]
    overlay.hide_loading()
    assert not overlay.isVisible()
    assert not overlay.spinner._timer.isActive()

    panel = AnalysisIntelligencePanel()
    qtbot.addWidget(panel)
    panel.show()
    panel.update_progress(True, 58, "Waiting for AI analysis...")
    assert panel.isVisible()
    assert panel.pct_lbl.text() == "58%"
    assert panel.radar._timer.isActive()
    assert panel._steps[3][1]._state == "completed"
    assert panel._steps[4][1]._state == "active"
    panel.update_progress(False, 0, "")
    assert not panel.isVisible()
    assert not panel.radar._timer.isActive()


def test_startup_manager_completes_real_phases_and_recovers_corrupt_settings(
    qtbot, tmp_path: Path
) -> None:
    paths = AppPaths.from_root(tmp_path / "FreshRoot")
    paths.ensure_directories()
    # Write intentionally corrupted JSON to verify safe non-fatal warning fallback
    paths.settings_path.write_text("{corrupt json", encoding="utf-8")

    store = SettingsStore(paths.settings_path)
    db = DatabaseManager(paths.database_path)
    creds = CredentialManager(service_name="TEST_STARTUP", backend=_MemKeyring())

    splash = StartupSplashScreen(reduced_motion=True)
    qtbot.addWidget(splash)
    splash.show()

    manager = StartupManager(
        paths=paths,
        settings_store=store,
        credentials=creds,
        database=db,
        splash=splash,
    )
    qtbot.addWidget(manager)

    seen_phases: list[str] = []
    manager.phase_changed.connect(lambda msg, _f: seen_phases.append(msg))

    with qtbot.waitSignal(manager.startup_completed, timeout=15000) as sig:
        manager.start()

    result = sig.args[0]
    assert "Initializing SENTINEL..." in seen_phases
    assert "Preparing your coaching environment..." in seen_phases
    assert "Loading intelligence systems..." in seen_phases
    assert "Preparing your workspace..." in seen_phases
    assert "SENTINEL IS READY" in seen_phases
    assert result.warnings, "Corrupted settings should emit a safe recovery warning"
    assert paths.settings_path.with_suffix(".corrupt.json").exists()
    assert result.main_window.isVisible()
    assert not splash.isVisible()
    assert not splash.emblem_stage._timer.isActive()

    result.main_window.close()


def test_splash_error_panel_displays_stage_and_message(qtbot) -> None:
    splash = StartupSplashScreen(reduced_motion=True)
    qtbot.addWidget(splash)
    splash.show()
    splash.show_error("Database initialization", "SQLite file locked or unreadable.")
    assert splash.error_panel.isVisible()
    assert "Database initialization" in splash.status_lbl.text()
    assert "locked" in splash.error_msg_lbl.text()
    splash.stop_and_close()
    assert not splash.isVisible()
