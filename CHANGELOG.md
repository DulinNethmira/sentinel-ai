# Changelog

All notable verified changes to **SENTINEL AI** are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

### Added
- **Extreme Performance Optimization, Zero-Copy NVENC & Resource Telemetry (`Stage 9`):**
  - Added [`sentinel_ai.performance`](src/sentinel_ai/performance/monitor.py) (`PerformanceMonitor`, `AdaptivePerformanceAdvisor`) tracking SENTINEL AI + FFmpeg child CPU %, Working Set RAM MB, optional NVIDIA NVML GPU/NVENC % and VRAM, FFmpeg `-progress` FPS/encode speed/drops/disk MB/s cleanly with zero game memory inspection or OS priority tampering.
  - Upgraded `LocalRecorder` with zero-copy GPU `ddagrab` (`d3d11`) -> `h264_nvenc` recording (skipping `hwdownload`, CPU scaling, and `yuv420p` conversion when native resolution matches, with automatic fallback), fast NVENC presets (`-rc-lookahead 0 -no-scenecut 1 -spatial-aq 0 -b_adapt 0 -surfaces 4`), bounded thread queues (`16`/`24`/`32`), `BELOW_NORMAL_PRIORITY_CLASS` on FFmpeg capture processes, and async stderr/progress pipe drainers.
  - Set **Performance Mode** (1080p/native @ 30 FPS NVENC, 6,000 kbps) as the default profile alongside **Balanced** (1080p @ 60 FPS) and **High Quality** (1080p @ 60 FPS manual).
  - Eliminated storing up to 420 uncompressed raw BGR NumPy frames in RAM during `_analyze_timeline_opencv` (`preprocess_recording` now scans metadata indices and seeks only the 6–12 selected keyframes), added streaming chunked `compute_file_sha256()`, and added bounded automatic thumbnail directory pruning.
  - Integrated a live **System Performance & Resource Telemetry** dashboard card into `AISettingsPage` and added reproducible benchmark harness [`scripts/benchmark_capture.py`](scripts/benchmark_capture.py) + [`tests/test_performance.py`](tests/test_performance.py).
- **Product Refinement, Startup Caching & Accessibility Polish (`Stage 8`):**
  - Optimized hardware capability probing (`probe_runtime_encoders` pre-filters compiled FFmpeg encoders and `_has_cached_loopback` adds short TTL caching) and removed redundant initial UI sync calls in `RecordingStudioPage`.
  - Added clean Windows media handle release (`VideoTimelineWidget.release_media()` plus `QMediaPlayer.setSource(QUrl())` on shutdown, deletion, and history wipe) to prevent file locks when deleting recordings or clearing cached audio.
  - Added SQLite `PRAGMA busy_timeout = 30000` and `PRAGMA temp_store = MEMORY` in `DatabaseManager.connect()` for improved database reliability.
  - Enhanced desktop UI polish and accessibility: added QSS rules for `QListWidget`, `QToolTip`, and keyboard `:focus` rings across buttons/tabs/sliders, added animated pulse feedback to `LoadingBanner`, added accessible names/tooltips across sidebar navigation and voice/video controls, and fixed slider track-click/keyboard volume persistence in `CoachingCentrePage`.
- **Final Integration, Error Hardening & Windows Release Packaging (`Stage 7`):**
  - Added `format_friendly_gemini_error()` and 120s HTTP request timeouts in `GeminiClientAdapter`, clearer duplicate-upload warnings and `_analyzing_recording_ids` locks in `AppController`/`MatchAnalysisPage`, and frozen-bundle FFmpeg/FFprobe resolution (`resolve_ffmpeg_executable`, `resolve_ffprobe_executable`) for PyInstaller builds.
  - Added Windows PyInstaller packaging spec ([packaging/sentinel_ai.spec](packaging/sentinel_ai.spec)), automated build + smoke-test script ([scripts/build_windows.ps1](scripts/build_windows.ps1)), [docs/INSTALLATION_AND_BUILD.md](docs/INSTALLATION_AND_BUILD.md), and [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md).
  - Verified the complete 14-step end-to-end acceptance workflow (UI launch -> API key config -> display capture -> MP4 save -> Gemini analysis -> coaching recommendations -> Gemini TTS playback -> persistence across app restart) in `tests/test_acceptance_e2e.py`.
- **Persistent Match Reports, Personal Memory, Timeline & Analytics (`sentinel_ai.profile`, `sentinel_ai.analysis`, `sentinel_ai.persistence`, `sentinel_ai.ui`):**
  - Added longitudinal personal memory (`ProfileUpdater.compute_weakness_trends`, `compare_with_previous_match`) classifying weaknesses as `improving`, `unchanged`, `worsening`, or `inconclusive` (gated on repeated multi-match evidence) and injecting prior-match context into new Gemini analyses.
  - Upgraded `MatchAnalysisPage` with a synchronized **Interactive Video Timeline** (`VideoTimelineWidget` using `QtMultimedia` `QVideoWidget` with play/pause/seek, clickable coaching markers, jump-to-timestamp buttons, and one-click per-observation voice playback) and a **Personalized Development** report tab comparing the current match against prior games.
  - Upgraded `PlayerProfilePage` with four `QPainter` analytics visualizations (`DualTrendChartWidget` for mechanical vs tactical history and `HorizontalBarChartWidget` for weakness frequency, map performance, agent scores, and training consistency) with explicit transparency separating AI visual estimates from objectively measured counts.
  - Added `delete_all_player_history` across Player Profile and AI Settings to remove stored match reports, snapshots, training plans, Q&A, and generated `.wav` audio while preserving raw local MP4 recordings by default.
- **Natural AI Voice & Conversational Coach Interaction (`sentinel_ai.voice`, `sentinel_ai.ui`):**
  - Implemented `GeminiTtsService` using the official `google-genai` `v1beta` Interactions API (`gemini-3.8-flash-tts` / `gemini-3.8-flash-lite-tts` with `speech_metadata` style control, sentence-boundary chunking under 8,192 tokens, multi-chunk WAV merging, raw L16 framing fallback, content-addressed WAV caching, concurrent duplicate-request locking, transient retries, cancellation, and automatic age/size cache cleanup).
  - Implemented `speech_formatter.py` (`format_match_summary_speech`, `format_finding_speech`, `format_qa_answer_speech`) stripping JSON markers, database IDs, snake_case tokens, and robotic timestamps into natural conversational English coaching prose.
  - Implemented `MicrophoneRecorder` (16 kHz mono WAV capture) and `VoiceCoachConversationService` (`gemini-3.5-transcribe` audio upload/delete transcription + previous-match history comparisons + coaching-scope guard + resilient TTS reply fallback).
  - Upgraded `CoachingCentrePage` and `AISettingsPage` with Play Summary, individual finding **Speak Feedback**, Pause/Resume, **Replay**, Stop/Interrupt, **Clean Cache**, inline volume & speaking-speed controls, `auto_play_voice` toggle, **Talk to Coach (Mic)** capture, and 6 interactive coaching prompt chips.
- **Riot Account Integration Architecture, Career Statistics & Rank-Adaptive Coaching (`sentinel_ai.riot`, `sentinel_ai.coaching`, `sentinel_ai.profile`, `sentinel_ai.ui`):**
  - Added `sentinel_ai.riot` provider interface (`RiotDataProvider`, `BackendBrokerRiotProvider`, `RiotSyncService`), documented Riot DTO parsers (`parse_account_me`, `parse_content_catalog`, `parse_matchlist`, `parse_match_dto`, `parse_leaderboard_for_player`), and a separate deployable env-only RSO/API relay (`sentinel_ai.riot.backend_service`) keeping client secrets out of the Windows desktop app.
  - Added explicit Riot policy compliance handling (`Not Connected`, `Riot Approval Required`, `API Credentials Not Configured`, `Connecting`, `Connected`, `Authentication Expired`, `Disconnected`, `Synchronization Failed`), Windows Credential Manager OAuth token storage (`delete_riot_oauth_tokens` + `purge_imported_riot_data` on disconnect), rate-limit handling, and strict blocking of sync while recording.
  - Extended SQLite persistence with migration `006` (`competitive_profile`, `riot_match_records`, `riot_sync_history`, `rank_history`, `riot_content_cache`), explicit `DataProvenance`, and manual unverified competitive rank fallback defaulting honestly to `Unranked`.
  - Added queue-separated `CareerStatsCalculator` computing win rate, K/D, ACS, HS%, ADR (only when genuinely available in telemetry), agent/map splits, coverage windows, and documented formulas without estimating hidden MMR/ELO.
  - Added configurable 6-bracket rank-adaptive coaching calibration (`rank_adaptive.py`), `CompetitiveContextEngine` (with staleness & small-sample reliability checks and a 7-step reasoning hierarchy where match footage always overrides rank assumptions), and upgraded **Competitive Profile** desktop page (`CompetitiveProfilePage`) + Coaching Centre integration.
- **Professional VALORANT Coaching Intelligence (`sentinel_ai.knowledge`, `sentinel_ai.coaching`, `sentinel_ai.profile`):**
  - Expanded `sentinel_ai.knowledge.curriculum` with all 20 competitive coaching pillars (aim fundamentals, crosshair placement, movement, peeking, counter-strafing, duel-taking, positioning, map control, attack/defense strategies, rotations, trading, utility, agent-specific strategies, economy, team coordination, clutches, decision-making, pro fundamentals, and mental discipline) with source and update-date provenance.
  - Added `KnowledgeRepository` (SQLite migration `005`) supporting personal coaching notes and imported `.md`/`.txt` external reference documents.
  - Upgraded `CoachingEngine` to evaluate mechanical, tactical, and visible-information decision-making (no hindsight bias), prioritize the top 3 most impactful weaknesses in a structured 6-part feedback format, separate facts/interpretations/uncertainties, and generate targeted 7-field practice routines.
  - Upgraded `ProfileUpdater.build_development_report()` to track multi-match repeated mistakes, consistent strengths, confirmed improvements (strictly gated on 3+ matches), map/agent weakness splits, mechanical/tactical trends, and training history.
- **Gemini Multimodal Gameplay Analysis Engine (`sentinel_ai.preprocessing`, `sentinel_ai.gemini`, `sentinel_ai.analysis`, `sentinel_ai.coaching`, `sentinel_ai.profile`):**
  - OpenCV scene/HUD activity scanning and representative keyframe extraction (`preprocess_recording`) plus FFmpeg proxy normalization and cancellation support (`AnalysisCancelledError`).
  - `GeminiClientAdapter` using `google-genai` (`Files API` upload/polling/cleanup, `Interactions API` structured JSON output with `response_format`, `agentic`/`static` video processing, background execution polling/cancellation, exponential-backoff retries, and token accounting).
  - Centralized configurable model registry (`ANALYSIS_MODEL_CHOICES`, defaulting to `gemini-3.8-flash` with `gemini-4-hydrogen`, `gemini-4-neon`, and `gemini-3.5-flash-lite` selectable).
  - Structured VALORANT analysis schema (`GeminiMatchAnalysisPayload`, SQLite migration v4) tracking map/agent confidence, important timestamps, observable events with evidence sources (`screen_visual`, `minimap_indicator`, `hud_readout`, `audio_cue`, `uncertain`), positive decisions, mechanical/tactical mistakes, uncertain observations, and areas requiring further review.
  - `PostMatchAnalysisService`, `CoachingEngine`, and `ProfileUpdater` connected directly to `MatchAnalysisPage` with progress tracking, cancellation, and upload confirmation.
- **PySide6 Desktop Application UI (`sentinel_ai.ui`):**
  - Dark charcoal desktop shell (`SentinelMainWindow`, `SidebarRail`, `theme.py`, `icons.py`) with 7 main navigation sections: **Dashboard**, **Recording Studio**, **Match Analysis**, **Coaching Centre**, **Player Profile**, **Match History**, and **AI Settings**.
  - Reusable UI primitives (`CardFrame`, `StatCard`, `StatusBadge`, `EmptyStateWidget`, `LoadingBanner`, `SkillProgressBar`, `SparklineChartWidget`, and floating `ToastManager` alerts).
  - Centralized `AppController` and `FunctionWorker` (`QThreadPool`) connecting UI views to SQLite repositories, atomic settings, Windows Credential Manager, local video capture/import, `QtMultimedia` audio playback, and grounded coaching Q&A.
  - Honest data gating across Dashboard and Player Profile (displaying `"No data yet"` / `"No supporting data"` instead of fabricated metrics, and explicitly labelling the coaching score as an app-generated metric rather than an official VALORANT rank).
- **Display Enumeration & Local Capture (`sentinel_ai.capture`, `sentinel_ai.recording`):**
  - Win32 monitor (`EnumDisplayMonitors`, `EnumDisplaySettingsW`), visible window, microphone, and Windows WASAPI loopback audio device discovery (`PyAudioWPatch`).
  - Runtime hardware encoder probing (`h264_nvenc`, `h264_qsv`, `h264_amf`, `libx264`) and resolution/refresh-rate capability validation (30/60/120 FPS, up to 1920×1080+ when supported).
  - FFmpeg local recording controller (`LocalRecorder` with `ddagrab` primary, `gdigrab` fallback, NVENC low-latency tuning, configurable bitrate, and silence-aligned WASAPI desktop audio muxing).
  - Fragmented-MP4 live capture, unexpected FFmpeg crash recovery, startup orphaned-session recovery, and `CorruptedMediaError` validation on probe/import.
  - Strict recording-active guardrail blocking gameplay analysis and live tactical advice while a match is being recorded.
- **Database Migrations v2–v3 & Extended Settings:**
  - Added `training_plan_items` and `coaching_qa_entries` tables (`CoachingWorkspaceRepository`), recording `started_at`/`ended_at` timestamps (schema v3), and `AppSettings` fields for bitrate, capture backend, desktop loopback device, and 120 FPS support.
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
