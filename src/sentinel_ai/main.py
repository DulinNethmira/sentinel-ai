"""Application bootstrap and Stage 1 environment diagnostics."""

from __future__ import annotations

import shutil
import sys
from dataclasses import dataclass

from sentinel_ai import __app_name__, __version__
from sentinel_ai.config import (
    AppPaths,
    CredentialManager,
    SettingsStore,
    configure_logging,
)
from sentinel_ai.persistence import DatabaseManager, ProfileRepository


@dataclass(frozen=True, slots=True)
class BootstrapContext:
    """Initialized core foundation services for SENTINEL AI."""

    paths: AppPaths
    settings_store: SettingsStore
    credentials: CredentialManager
    database: DatabaseManager
    schema_version: int
    ffmpeg_executable: str | None


def bootstrap(data_root: str | None = None) -> BootstrapContext:
    """Initialize directories, logging, settings, credentials, and SQLite database."""
    from pathlib import Path

    root_path = Path(data_root) if data_root else None
    paths = AppPaths.from_root(root_path)
    paths.ensure_directories()

    logger = configure_logging(paths.logs_dir)
    logger.info("Bootstrapping %s v%s at %s", __app_name__, __version__, paths.root)

    settings_store = SettingsStore(paths.settings_path)
    settings = settings_store.load()
    if not paths.settings_path.exists():
        settings_store.save(settings)

    credentials = CredentialManager()
    database = DatabaseManager(paths.database_path)
    schema_version = database.initialize()

    # Ensure the default player profile exists on first boot.
    ProfileRepository(database).get_or_create_profile()

    ffmpeg_executable = settings.ffmpeg_path or shutil.which("ffmpeg")
    return BootstrapContext(
        paths=paths,
        settings_store=settings_store,
        credentials=credentials,
        database=database,
        schema_version=schema_version,
        ffmpeg_executable=ffmpeg_executable,
    )


def main() -> int:
    """Run foundation health check (full desktop UI launches here in Stage 6)."""
    ctx = bootstrap()
    print(f"{__app_name__} v{__version__} foundation initialized.")
    print(f"Data directory : {ctx.paths.root}")
    print(f"Database       : {ctx.paths.database_path} (schema v{ctx.schema_version})")
    print(f"FFmpeg         : {ctx.ffmpeg_executable or 'NOT FOUND'}")
    print(f"API Key stored : {'Yes' if ctx.credentials.has_gemini_api_key() else 'No'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
