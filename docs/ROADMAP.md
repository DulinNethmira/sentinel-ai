# SENTINEL AI — Development Roadmap

Status legend:
- `[x]` **Completed** — implemented, tested, and verified
- `[-]` **In Progress** — active current work
- `[!]` **Blocked** — awaiting external input or dependency
- `[ ]` **Planned** — scheduled for an upcoming stage

---

## Stage 1 — Project Foundation, Schemas, Knowledge & Persistence *(Completed)*
- [x] Inspect workspace and verify official Google Gemini API models/SDK (`google-genai >= 3.8.0`, `gemini-4-hydrogen`, `gemini-3.8-flash-tts`).
- [x] Initialize `pyproject.toml`, `.gitignore`, `.env.example`, repository docs (`README.md`, `CHANGELOG.md`, `CONTRIBUTING.md`, `SECURITY.md`, `docs/ARCHITECTURE.md`), and GitHub CI/templates.
- [x] Implement `sentinel_ai.config`: OS paths (`AppPaths`), atomic JSON settings (`AppSettings`, `SettingsStore`), rotating log + key redaction, Windows Credential Manager (`CredentialManager`).
- [x] Implement `sentinel_ai.persistence`: Pydantic v2 schemas, SQLite WAL `DatabaseManager`, versioned `schema_migrations`, typed repositories (`RecordingRepository`, `AnalysisRepository`, `AudioRepository`, `ProfileRepository`).
- [x] Implement `sentinel_ai.knowledge`: VALORANT competitive agents, maps, economy rules, HUD regions, and standardized mistake taxonomy.
- [x] Verify Stage 1 with `ruff check` and `pytest` (13/13 tests passing).

## Stage 2 — Display Enumeration & Local Recording Engine *(Planned — Next)*
- [ ] Implement `sentinel_ai.capture`: Windows monitor & window enumeration (`EnumDisplayMonitors`, DPI-aware coordinates) and `CaptureSource` selection.
- [ ] Implement `sentinel_ai.recording`: FFmpeg subprocess controller (`ddagrab` primary, `gdigrab` fallback), encoder probing (`h264_nvenc`, `h264_amf`, `h264_qsv`, `libx264`), audio loopback discovery, quality presets, and graceful MP4 finalization.
- [ ] Verify with unit tests + live short desktop recording test verified via `ffprobe` and OpenCV.

## Stage 3 — Post-Match Video Preprocessing Pipeline *(Planned)*
- [ ] Implement `sentinel_ai.preprocessing`: `ffprobe` metadata probing, upload-proxy resolution/bitrate normalization, OpenCV motion/scene keyframe extraction, round-clip trimming, and thumbnail generation.
- [ ] Verify with synthetic video integration tests.

## Stage 4 — Gemini Integration, Analysis & Coaching Intelligence *(Planned)*
- [ ] Implement `sentinel_ai.gemini`: isolated `google-genai` client (`Files API` upload/poll/delete, `Interactions API` structured JSON output, retries, token usage tracking).
- [ ] Implement `sentinel_ai.analysis`, `sentinel_ai.coaching`, and `sentinel_ai.profile`: evidence-backed `MatchAnalysisReport` generation, severity ranking, cross-match trend correlation, skill snapshot updates, and spoken debrief script generation.
- [ ] Verify with mocked SDK contract tests + optional live key integration test.

## Stage 5 — Gemini TTS Voice Generation & Desktop Playback *(Planned)*
- [ ] Implement `sentinel_ai.voice`: `gemini-3.8-flash-tts` (`v1beta`) synthesis with `speech_metadata`, local WAV caching, and async playback via `PySide6.QtMultimedia`.
- [ ] Verify WAV integrity, chunking under 8,192 input tokens, and playback state tests.

## Stage 6 — PySide6 Desktop Application UI *(Planned)*
- [ ] Implement `sentinel_ai.ui`: dark tactical Windows desktop shell (Capture Dashboard, Match Library & Evidence Report Viewer, Coach Audio Player, Player Profile Trends, Settings / Credential Dialog) backed by `QThreadPool` workers.
- [ ] Verify with `pytest-qt` widget/signal tests and interactive desktop launch verification.

## Stage 7 — Windows Packaging & Performance Verification *(Planned)*
- [ ] Configure `pyinstaller` Windows build (`SENTINEL_AI.exe`), bundle assets/FFmpeg handling, and benchmark recording overhead on target Windows hardware.
- [ ] Run clean-environment smoke verification and tag initial tested release.
