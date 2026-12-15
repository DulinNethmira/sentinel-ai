# Contributing to SENTINEL AI

Thank you for contributing to **SENTINEL AI**. Please follow these standards to keep the codebase clean, reliable, and safe.

## Development Environment

- **OS:** Windows 10 or Windows 11 (64-bit)
- **Python:** 3.12+
- **FFmpeg:** Required on `PATH` for Stage 2+ capture and preprocessing features

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
```

## Coding Standards

- Follow **PEP 8** with a maximum line length of **100 characters** (enforced via Ruff).
- Use full **Python 3.12 type annotations** (`from __future__ import annotations`, union types `X | None`).
- Keep UI (`sentinel_ai.ui`), Gemini API calls (`sentinel_ai.gemini`), persistence (`sentinel_ai.persistence`), and capture (`sentinel_ai.capture` / `sentinel_ai.recording`) strictly decoupled.
- Never block the UI thread for recording, video processing, API calls, or audio playback.
- Never introduce live in-match overlays, memory reading, game hooks, input automation, or anti-cheat bypasses.
- Never commit placeholder features presented as working functionality.

## Testing & Linting

Run linting and the full test suite before every commit or pull request:

```powershell
ruff check src tests
pytest
```

Add or update tests whenever behavior, schemas, persistence migrations, or domain logic change.

## Git Workflow & Commit Messages

- Keep `main` stable and deployable.
- Develop substantial features on a dedicated branch (e.g. `feat/stage-2-recording`) and merge only after all checks pass.
- Use [Conventional Commits](https://www.conventionalcommits.org/):
  - `feat:` new functionality
  - `fix:` bug fixes
  - `docs:` documentation updates
  - `test:` test additions or updates
  - `refactor:` internal structural improvements
  - `chore:` tooling, dependencies, or repository maintenance

## Secrets & Private Media Rule

**Never commit:**
- `.env` files, Gemini API keys, tokens, or passwords
- Personal gameplay recordings (`.mp4`, `.mkv`, `.mov`, `.avi`)
- Generated coaching audio (`.wav`, `.mp3`, `.pcm`)
- Local SQLite databases (`.db`, `.sqlite`, `.sqlite3`) or private player reports
- Any logs or screenshots containing personal identifiers or credentials
