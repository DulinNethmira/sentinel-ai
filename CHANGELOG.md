# Changelog

All notable verified changes to **SENTINEL AI** are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

### Added
- **Project Foundation & Packaging (`Stage 1`):**
  - Python 3.12+ package layout (`pyproject.toml`, `src/sentinel_ai/`) covering all 12 modular subsystem boundaries.
  - Application bootstrapper (`sentinel_ai.main.bootstrap`) verifying data paths, settings initialization, database schema migration, and FFmpeg detection.
- **Configuration, Logging & Credential Storage (`sentinel_ai.config`):**
  - OS-standard local data paths under `%LOCALAPPDATA%\SentinelAI` (`AppPaths`).
  - Pydantic-validated JSON configuration with atomic writes (`AppSettings`, `SettingsStore`).
  - Rotating file and console logging with automatic API-key redaction (`SecretRedactingFilter`).
  - Windows Credential Manager integration via `keyring` (`CredentialManager`).
- **Domain Schemas & SQLite Persistence (`sentinel_ai.persistence`):**
  - Pydantic v2 domain models for capture sources, recording quality, match analysis reports, visual mistake evidence, coaching recommendations, audio assets, skill snapshots, and player profiles.
  - SQLite persistence (`DatabaseManager`) using WAL journal mode, `PRAGMA foreign_keys = ON`, versioned `schema_migrations`, and typed repositories (`RecordingRepository`, `AnalysisRepository`, `AudioRepository`, `ProfileRepository`).
- **Curated VALORANT Knowledge Base (`sentinel_ai.knowledge`):**
  - Agent roster and role responsibilities, competitive map pool metadata, economy buy-phase rules, 16:9 HUD inspection regions, and standardized mistake taxonomy codes (`MECH_*`, `TAC_*`, `ECON_*`).
- **Tests & Repository Hygiene:**
  - Verified unit and integration test suite (`tests/test_bootstrap.py`, `tests/test_config.py`, `tests/test_knowledge.py`, `tests/test_persistence.py`) with 13 passing tests.
  - Repository documentation (`README.md`, `CONTRIBUTING.md`, `SECURITY.md`, `docs/ARCHITECTURE.md`, `docs/ROADMAP.md`), `.gitignore`, `.env.example`, GitHub issue/PR templates, and Windows CI workflow.
