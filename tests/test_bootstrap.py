"""Integration tests for application bootstrap and installed Stage 1 dependencies."""

from __future__ import annotations

import logging
from pathlib import Path

from google import genai
from PySide6.QtCore import QObject

from sentinel_ai.main import bootstrap


def test_bootstrap_initializes_workspace_and_database(tmp_path: Path) -> None:
    ctx = bootstrap(data_root=str(tmp_path / "app_data"))

    try:
        assert ctx.schema_version == 1
        assert ctx.paths.database_path.is_file()
        assert ctx.paths.settings_path.is_file()
        assert ctx.paths.recordings_dir.is_dir()
    finally:
        logger = logging.getLogger("sentinel_ai")
        for handler in list(logger.handlers):
            logger.removeHandler(handler)
            handler.close()


def test_core_sdks_import_cleanly() -> None:
    assert hasattr(genai, "Client")
    obj = QObject()
    assert obj is not None
