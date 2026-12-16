"""Structured rotating logging with secret redaction."""

from __future__ import annotations

import logging
import re
from logging.handlers import RotatingFileHandler
from pathlib import Path

_API_KEY_PATTERN = re.compile(r"(AIza[0-9A-Za-z\-_]{20,})")
_RIOT_SECRET_PATTERN = re.compile(r"(RGAPI-[0-9A-Za-z\-]{16,}|Bearer\s+[0-9A-Za-z\-_.]{16,})")


class SecretRedactingFilter(logging.Filter):
    """Masks Google API keys, Riot API keys, and OAuth bearer tokens before log emission."""

    @staticmethod
    def _redact(text: str) -> str:
        masked = _API_KEY_PATTERN.sub("[REDACTED_API_KEY]", text)
        return _RIOT_SECRET_PATTERN.sub("[REDACTED_RIOT_SECRET]", masked)

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = self._redact(record.msg)
        if record.args:
            redacted_args = tuple(
                self._redact(arg) if isinstance(arg, str) else arg
                for arg in (record.args if isinstance(record.args, tuple) else (record.args,))
            )
            record.args = redacted_args
        return True


def configure_logging(logs_dir: Path, level: int = logging.INFO) -> logging.Logger:
    """Configure root logger for SENTINEL AI with rotating file and console output."""
    logs_dir.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("sentinel_ai")
    logger.setLevel(level)
    logger.propagate = False

    # Clear existing handlers so repeated initialization remains idempotent.
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        handler.close()

    formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    redactor = SecretRedactingFilter()

    file_handler = RotatingFileHandler(
        filename=logs_dir / "sentinel_ai.log",
        maxBytes=5 * 1024 * 1024,
        backupCount=3,
        encoding="utf-8",
    )
    file_handler.setLevel(level)
    file_handler.setFormatter(formatter)
    file_handler.addFilter(redactor)

    console_handler = logging.StreamHandler()
    console_handler.setLevel(level)
    console_handler.setFormatter(formatter)
    console_handler.addFilter(redactor)

    logger.addHandler(file_handler)
    logger.addHandler(console_handler)
    return logger
