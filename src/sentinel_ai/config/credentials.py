"""Secure API key storage backed by Windows Credential Manager via keyring."""

from __future__ import annotations

import logging
from typing import Protocol

import keyring
from keyring.errors import KeyringError, PasswordDeleteError

logger = logging.getLogger("sentinel_ai.config.credentials")


class CredentialBackendError(RuntimeError):
    """Raised when the OS credential store cannot be accessed or updated."""


class KeyringBackendProtocol(Protocol):
    """Structural protocol allowing isolated keyring injection in tests."""

    def get_password(self, service_name: str, username: str) -> str | None: ...
    def set_password(self, service_name: str, username: str, password: str) -> None: ...
    def delete_password(self, service_name: str, username: str) -> None: ...


class CredentialManager:
    """Manages sensitive credentials using Windows Credential Manager."""

    DEFAULT_SERVICE = "SENTINEL_AI"
    GEMINI_KEY_ACCOUNT = "gemini_api_key"
    RIOT_OAUTH_ACCOUNT = "riot_oauth_tokens"

    def __init__(
        self,
        service_name: str = DEFAULT_SERVICE,
        backend: KeyringBackendProtocol | None = None,
    ) -> None:
        self._service_name = service_name
        self._backend = backend if backend is not None else keyring

    @property
    def service_name(self) -> str:
        return self._service_name

    def set_gemini_api_key(self, api_key: str) -> None:
        """Validate and securely store the user's Gemini API key."""
        cleaned = api_key.strip()
        if not cleaned:
            raise ValueError("API key must not be empty.")
        try:
            self._backend.set_password(self._service_name, self.GEMINI_KEY_ACCOUNT, cleaned)
            logger.info("Stored Gemini API key in OS credential manager.")
        except KeyringError as exc:
            raise CredentialBackendError(
                f"Failed to save API key to Windows Credential Manager: {exc}"
            ) from exc

    def get_gemini_api_key(self) -> str | None:
        """Retrieve the stored Gemini API key, or None if not configured."""
        try:
            value = self._backend.get_password(self._service_name, self.GEMINI_KEY_ACCOUNT)
        except KeyringError as exc:
            raise CredentialBackendError(
                f"Failed to read API key from Windows Credential Manager: {exc}"
            ) from exc
        if value is None:
            return None
        stripped = value.strip()
        return stripped or None

    def has_gemini_api_key(self) -> bool:
        """Return True if a non-empty Gemini API key is currently stored."""
        return self.get_gemini_api_key() is not None

    def delete_gemini_api_key(self) -> bool:
        """Remove the stored Gemini API key. Returns True if a key existed."""
        try:
            self._backend.delete_password(self._service_name, self.GEMINI_KEY_ACCOUNT)
            logger.info("Deleted Gemini API key from OS credential manager.")
            return True
        except PasswordDeleteError:
            return False
        except KeyringError as exc:
            raise CredentialBackendError(
                f"Failed to delete API key from Windows Credential Manager: {exc}"
            ) from exc

    def set_riot_oauth_tokens(self, serialized_tokens: str) -> None:
        """Securely store RSO OAuth tokens (never passwords or cookies) in OS keyring."""
        cleaned = serialized_tokens.strip()
        if not cleaned:
            raise ValueError("Token payload must not be empty.")
        try:
            self._backend.set_password(self._service_name, self.RIOT_OAUTH_ACCOUNT, cleaned)
            logger.info("Stored Riot OAuth token bundle in OS credential manager.")
        except KeyringError as exc:
            raise CredentialBackendError(
                f"Failed to save Riot OAuth tokens to Windows Credential Manager: {exc}"
            ) from exc

    def get_riot_oauth_tokens(self) -> str | None:
        """Retrieve serialized RSO OAuth token bundle, or None if not connected."""
        try:
            value = self._backend.get_password(self._service_name, self.RIOT_OAUTH_ACCOUNT)
        except KeyringError as exc:
            raise CredentialBackendError(
                f"Failed to read Riot OAuth tokens from Windows Credential Manager: {exc}"
            ) from exc
        if value is None:
            return None
        stripped = value.strip()
        return stripped or None

    def delete_riot_oauth_tokens(self) -> bool:
        """Remove stored Riot OAuth tokens cleanly on disconnect."""
        try:
            self._backend.delete_password(self._service_name, self.RIOT_OAUTH_ACCOUNT)
            logger.info("Deleted Riot OAuth tokens from OS credential manager.")
            return True
        except PasswordDeleteError:
            return False
        except KeyringError as exc:
            raise CredentialBackendError(
                f"Failed to delete Riot OAuth tokens from Windows Credential Manager: {exc}"
            ) from exc
