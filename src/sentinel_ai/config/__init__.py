"""Configuration, paths, logging, and Windows Credential Manager access."""

from __future__ import annotations

from sentinel_ai.config.credentials import CredentialBackendError, CredentialManager
from sentinel_ai.config.logging_setup import configure_logging
from sentinel_ai.config.paths import AppPaths, default_data_root
from sentinel_ai.config.settings import AppSettings, SettingsStore

__all__ = [
    "AppPaths",
    "AppSettings",
    "CredentialBackendError",
    "CredentialManager",
    "SettingsStore",
    "configure_logging",
    "default_data_root",
]
