"""Application filesystem path resolution for SENTINEL AI."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def default_data_root() -> Path:
    """Return the default Windows local app data directory for SENTINEL AI."""
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        return Path(local_app_data) / "SentinelAI"
    return Path.home() / "AppData" / "Local" / "SentinelAI"


@dataclass(frozen=True, slots=True)
class AppPaths:
    """Resolved local directories and files used by SENTINEL AI."""

    root: Path
    recordings_dir: Path
    processed_dir: Path
    audio_dir: Path
    thumbnails_dir: Path
    logs_dir: Path
    database_path: Path
    settings_path: Path

    @classmethod
    def from_root(cls, root: Path | None = None) -> AppPaths:
        """Build an AppPaths instance rooted at ``root`` or the OS default."""
        base = (root or default_data_root()).resolve()
        return cls(
            root=base,
            recordings_dir=base / "recordings",
            processed_dir=base / "processed",
            audio_dir=base / "audio",
            thumbnails_dir=base / "thumbnails",
            logs_dir=base / "logs",
            database_path=base / "sentinel_ai.db",
            settings_path=base / "settings.json",
        )

    def ensure_directories(self) -> None:
        """Create all required application directories if they do not exist."""
        for directory in (
            self.root,
            self.recordings_dir,
            self.processed_dir,
            self.audio_dir,
            self.thumbnails_dir,
            self.logs_dir,
        ):
            directory.mkdir(parents=True, exist_ok=True)
