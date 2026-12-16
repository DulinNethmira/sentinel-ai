"""Application bootstrap and desktop entry point for SENTINEL AI."""

from __future__ import annotations

import argparse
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
from sentinel_ai.recording import resolve_ffmpeg_executable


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

    ffmpeg_executable = resolve_ffmpeg_executable(settings.ffmpeg_path)
    return BootstrapContext(
        paths=paths,
        settings_store=settings_store,
        credentials=credentials,
        database=database,
        schema_version=schema_version,
        ffmpeg_executable=ffmpeg_executable,
    )


def _print_diagnostics(ctx: BootstrapContext) -> None:
    print(f"{__app_name__} v{__version__} foundation initialized.")
    print(f"Data directory : {ctx.paths.root}")
    print(f"Database       : {ctx.paths.database_path} (schema v{ctx.schema_version})")
    print(f"FFmpeg         : {ctx.ffmpeg_executable or 'NOT FOUND'}")
    print(f"API Key stored : {'Yes' if ctx.credentials.has_gemini_api_key() else 'No'}")


def main(argv: list[str] | None = None) -> int:
    """Launch the SENTINEL AI desktop application (or run --check diagnostics)."""
    parser = argparse.ArgumentParser(prog="sentinel-ai", description="SENTINEL AI Desktop Coach")
    parser.add_argument(
        "--check",
        action="store_true",
        help="Initialize data directory and print foundation diagnostics without launching UI.",
    )
    parser.add_argument(
        "--data-root",
        default=None,
        help="Optional override directory for settings, logs, recordings, and SQLite database.",
    )
    args = parser.parse_args(argv)

    ctx = bootstrap(data_root=args.data_root)
    if args.check:
        _print_diagnostics(ctx)
        return 0

    from sentinel_ai.ui import launch_ui

    return launch_ui(ctx)


if __name__ == "__main__":
    sys.exit(main())
