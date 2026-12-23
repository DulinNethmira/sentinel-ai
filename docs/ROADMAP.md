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

## Stage 2 — Display Enumeration & Local Recording Engine *(Completed)*
- [x] Implement `sentinel_ai.capture`: Win32 monitor & window enumeration (`EnumDisplayMonitors`, refresh rate detection), WASAPI loopback discovery, and runtime encoder/FPS/resolution capability validation.
- [x] Implement `sentinel_ai.recording`: FFmpeg subprocess controller (`ddagrab` primary, `gdigrab` fallback), runtime encoder probing (`h264_nvenc`, `h264_qsv`, `h264_amf`, `libx264`), configurable bitrate/presets, silence-aligned WASAPI desktop audio muxing, fragmented MP4 crash recovery, and corrupted-file handling.
- [x] Verify with live desktop recording, capability validation, audio loopback, corruption handling, and crash-recovery tests (`pytest`).

## Stage 3 — Post-Match Video Preprocessing Pipeline *(Completed)*
- [x] Implement `sentinel_ai.preprocessing`: upload-proxy resolution/bitrate normalization, OpenCV motion/scene/HUD keyframe extraction, activity segment detection, and cancellation support.
- [x] Verify with synthetic video and cancellation integration tests.

## Stage 4 — Gemini Integration, Analysis & Coaching Intelligence *(Completed)*
- [x] Implement `sentinel_ai.gemini`: isolated `google-genai` client (`Files API` upload/poll/delete, `Interactions API` structured JSON output, background execution/cancellation, retries, token usage tracking) with configurable model registry defaulting to `gemini-3.8-flash`.
- [x] Implement `sentinel_ai.analysis`, `sentinel_ai.coaching`, and `sentinel_ai.profile`: evidence-backed `MatchAnalysisReport` generation, severity ranking, cross-match trend correlation, skill snapshot updates, and spoken debrief script generation.
- [x] Verify with mocked SDK contract tests, corrupted-input tests, and real local-recorded MP4 end-to-end pipeline verification.

## Stage 4.5 — Professional Coach Intelligence, Competitive Profile & Riot Architecture *(Completed Architecture / Riot Approval Pending)*
- [x] Implement 20-pillar VALORANT curriculum, user knowledge notes/imports, 6-part feedback cards, 7-field personalized drills, and 3+ match improvement gating.
- [x] Implement `PlayerCompetitiveProfile`, SQLite v6 persistence, manual unverified rank editor fallback, queue-separated `CareerStatsCalculator`, 6-bracket rank-adaptive reasoning, and `CompetitiveContextEngine`.
- [x] Implement `sentinel_ai.riot` official DTO parsers, RSO provider interface, async `RiotSyncService` with recording-active guard, and separately deployable server broker (`backend_service`).
- [!] Live Riot Account OAuth & `VAL-*` endpoint verification — **blocked pending official Riot Production Application Approval & RSO client credentials**.

## Stage 5 — Gemini TTS Voice Generation & Conversational Coach *(Completed)*
- [x] Wire `PySide6.QtMultimedia` (`QMediaPlayer` + `QAudioOutput`) play, pause/resume, replay, stop/interrupt, seek, volume, and speaking speed controls in Coaching Centre.
- [x] Implement `sentinel_ai.voice`: `gemini-3.8-flash-tts` (`v1beta`) synthesis with `speech_metadata`, natural prose formatting, SHA-256 WAV caching, duplicate prevention, automatic cache pruning, `MicrophoneRecorder`, and `gemini-3.5-transcribe` -> Coach Q&A -> TTS voice chat.

## Stage 6 — PySide6 Desktop Application UI *(Completed)*
- [x] Implement `sentinel_ai.ui`: dark charcoal 8-section desktop shell (`Dashboard`, `Recording Studio`, `Match Analysis`, `Coaching Centre`, `Player Profile`, `Competitive Profile`, `Match History`, `AI Settings`) backed by `QThreadPool` workers, persistent SQLite v6 workspace, and Windows Credential Manager integration.
- [x] Verify with `pytest-qt` widget/signal/persistence tests and desktop application launch verification.

## Stage 7 — Windows Packaging & Release QA *(Completed)*
- [x] Configure `pyinstaller` Windows build (`dist/SENTINEL_AI/SENTINEL_AI.exe`), sidecar/PATH FFmpeg discovery, Windows `AppUserModelID`, and build smoke check (`scripts/build_windows.ps1`).
- [x] Write and verify end-to-end 14-step acceptance workflow, duplicate-upload protection, friendly error handling, installation/build guide, and troubleshooting documentation.

## Stage 10 — OBSIDIAN GLASS Desktop GUI Rebuild *(Completed)*
- [x] Implement native Win32 frameless window chrome (`FramelessMainWindow`, `CustomTitleBar`, DWM shadow, Windows 11 Mica/corners, Windows 10 static glass fallback, Snap Layouts hit-testing, edge/corner resizing).
- [x] Build centralized OBSIDIAN GLASS tokens, reusable glass widget library, collapsible grouped `SidebarRail`, interactive chart hover tooltips, and `reduced_motion` support.
- [x] Redesign all 8 workspaces cleanly and verify visually via multi-resolution screenshot inspection (`1260×700` inside `1366×768` and `1600×900`).

## Stage 11 — Startup Experience & Intelligent Loading System *(Completed)*
- [x] Implement frameless OBSIDIAN GLASS `StartupSplashScreen` with official logo, rotating scanning ring, progress illumination, and inline error/recovery panel (`Retry`, `Reset Settings`, `Exit`).
- [x] Implement real 5-phase `StartupManager` (app environment & corrupted `settings.json` backup recovery, SQLite `PRAGMA quick_check` & migrations, local-only service init with zero startup Gemini/Riot network calls, workspace construction, smooth fade handoff).
- [x] Build centralized `LoadingManager`, `SentinelSpinner`, `SentinelProgressBar`, `SentinelLoadingOverlay`, `SentinelLoadingDialog`, `SentinelStatusIndicator`, `SentinelProgressStep`, `SentinelEmptyState`, `set_button_loading`, `VoiceWaveIndicator`, and 8-stage `AnalysisIntelligencePanel`.
- [x] Verify timer cleanup on `hideEvent`, `reduced_motion` sync, visual screenshots, and resource overhead (`tests/test_startup_and_loading.py`).

## Stage 12 — v1.0.0 Public Release & Windows Setup Installer *(Completed)*
- [x] Bump version to `1.0.0` (`pyproject.toml`, `sentinel_ai.__init__`), fix `CompetitiveProfilePage` caption slicing, and add MIT `LICENSE`, `CODE_OF_CONDUCT.md`, and `RELEASE_NOTES_v1.0.0.md`.
- [x] Build Inno Setup 6 Windows x64 installer (`packaging/sentinel_ai_setup.iss` + `packaging/bootstrap_deps.ps1`) with automatic Visual C++ x64 runtime and FFmpeg/FFprobe setup, plus `scripts/build_release.ps1` producing setup `.exe`, portable `.zip`, and `SHA256SUMS.txt`.
- [x] Upgrade public website & organization repo (`sentinel-ai-coach/sentinel-ai-coach.github.io`) with v1.0.0 downloads, 5-screen showcase, `changelog.html`, `404.html`, `robots.txt`, `sitemap.xml`, `README.md`, and `LICENSE`.
