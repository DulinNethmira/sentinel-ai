"""Tests for configuration paths, settings store, logging redaction, and credential manager."""

from __future__ import annotations

import logging
from pathlib import Path
from uuid import uuid4

import keyring
import pytest
from keyring.errors import KeyringError, PasswordDeleteError
from pydantic import ValidationError

from sentinel_ai.config import (
    DEFAULT_ANALYSIS_MODEL,
    DEFAULT_TTS_MODEL,
    AppPaths,
    AppSettings,
    CredentialBackendError,
    CredentialManager,
    SettingsStore,
    configure_logging,
)


class _InMemoryKeyring:
    """Isolated in-memory keyring backend for deterministic unit tests."""

    def __init__(self, *, fail_on_read: bool = False) -> None:
        self._store: dict[tuple[str, str], str] = {}
        self._fail_on_read = fail_on_read

    def get_password(self, service_name: str, username: str) -> str | None:
        if self._fail_on_read:
            raise KeyringError("Simulated keyring failure")
        return self._store.get((service_name, username))

    def set_password(self, service_name: str, username: str, password: str) -> None:
        self._store[(service_name, username)] = password

    def delete_password(self, service_name: str, username: str) -> None:
        key = (service_name, username)
        if key not in self._store:
            raise PasswordDeleteError("Not found")
        del self._store[key]


def test_app_paths_creates_expected_subdirectories(tmp_path: Path) -> None:
    paths = AppPaths.from_root(tmp_path / "SentinelRoot")
    paths.ensure_directories()

    assert paths.recordings_dir.is_dir()
    assert paths.processed_dir.is_dir()
    assert paths.audio_dir.is_dir()
    assert paths.thumbnails_dir.is_dir()
    assert paths.logs_dir.is_dir()
    assert paths.database_path.parent == paths.root


def test_settings_store_roundtrip_and_validation(tmp_path: Path) -> None:
    store = SettingsStore(tmp_path / "settings.json")
    default_settings = store.load()
    assert default_settings.analysis_model == DEFAULT_ANALYSIS_MODEL
    assert default_settings.tts_model == DEFAULT_TTS_MODEL

    updated = AppSettings(
        capture_fps=60,
        quality_preset="high",
        analysis_model="gemini-4-neon",
        tts_voice="Charon",
    )
    store.save(updated)
    reloaded = store.load()
    assert reloaded == updated

    with pytest.raises(ValidationError):
        AppSettings(capture_fps=5)


def test_logging_redacts_api_keys(tmp_path: Path) -> None:
    logs_dir = tmp_path / "logs"
    logger = configure_logging(logs_dir, level=logging.INFO)
    fake_secret = "AIzaSyD1234567890abcdefghijklmnopqrstuvwx"
    logger.info("Using key %s for test", fake_secret)

    for handler in logger.handlers:
        handler.flush()
        handler.close()
    logger.handlers.clear()

    log_content = (logs_dir / "sentinel_ai.log").read_text(encoding="utf-8")
    assert fake_secret not in log_content
    assert "[REDACTED_API_KEY]" in log_content


def test_credential_manager_isolated_crud() -> None:
    backend = _InMemoryKeyring()
    creds = CredentialManager(service_name="TEST_SERVICE", backend=backend)

    assert not creds.has_gemini_api_key()
    assert creds.get_gemini_api_key() is None
    assert creds.delete_gemini_api_key() is False

    with pytest.raises(ValueError):
        creds.set_gemini_api_key("   ")

    creds.set_gemini_api_key("  AIzaTestKey12345678901234567890  ")
    assert creds.has_gemini_api_key()
    assert creds.get_gemini_api_key() == "AIzaTestKey12345678901234567890"

    assert creds.delete_gemini_api_key() is True
    assert not creds.has_gemini_api_key()


def test_credential_manager_wraps_backend_errors() -> None:
    creds = CredentialManager(backend=_InMemoryKeyring(fail_on_read=True))
    with pytest.raises(CredentialBackendError):
        creds.get_gemini_api_key()


def test_windows_credential_manager_roundtrip_ephemeral_service() -> None:
    # Verify real Windows Credential Manager (WinVaultKeyring) using an ephemeral test service.
    backend_name = type(keyring.get_keyring()).__name__
    if "WinVault" not in backend_name:
        pytest.skip(f"Windows Vault backend unavailable ({backend_name})")

    ephemeral_service = f"SENTINEL_AI_TEST_{uuid4().hex}"
    creds = CredentialManager(service_name=ephemeral_service)
    try:
        creds.set_gemini_api_key("AIzaTestEphemeralKey1234567890123")
        assert creds.get_gemini_api_key() == "AIzaTestEphemeralKey1234567890123"
    finally:
        creds.delete_gemini_api_key()
    assert creds.get_gemini_api_key() is None
