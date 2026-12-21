# SENTINEL AI — System Architecture

## 1. Product Scope & Gameplay Integrity Contract

SENTINEL AI is a native Windows desktop application for **post-match** VALORANT gameplay recording, multimodal review, personalized coaching, and natural English voice feedback.

### Strict Integrity Boundaries
SENTINEL AI operates strictly as an out-of-game desktop recorder and post-match reviewer:
- **Allowed:** Standard OS desktop/display capture (`ddagrab` / `gdigrab`), local MP4 encoding via FFmpeg, local OpenCV preprocessing after recording completes, post-match Gemini multimodal analysis, SQLite persistence, and Windows Credential Manager API key storage.
- **Prohibited (Never Implemented):**
  - Process memory reading or handle inspection of `VALORANT-Win64-Shipping.exe` or Vanguard
  - DLL injection, API hooking, or anti-cheat bypasses
  - Simulated keyboard/mouse input (`SendInput`, macros, aim/recoil control)
  - Hidden or transparent in-game overlays
  - Real-time tactical callouts, enemy position prediction, or automated live analysis during an active match

Analysis may only be initiated explicitly by the user **after** a recording has stopped.

---

## 2. Verified Google Gemini API & Model Specifications

Verified against official Google Gemini API documentation and the `google-genai` Python SDK (`>= 3.8.0` required; `google-generativeai` is deprecated and never used).

### Selected Models
| Subsystem | Model ID | API Surface | Verified Capabilities & Limits |
| :--- | :--- | :--- | :--- |
| **Primary Match & Clip Analysis** | `gemini-4-hydrogen` | Interactions API (`v1` default) | 1,048,576 unified token context window; 65,536 max synchronous output tokens; accepts Video + Audio + Image + Text; supports **Agentic video understanding** (`processing="agentic"`), custom static clipping (`start_offset`, `end_offset`, `fps` in `(0, 24]`, `content_layers`), per-item `resolution` (`low`/`medium` = 70 tok/frame, `high` = 280 tok/frame, audio = 25 tok/s), `thinking` (`low`, `medium`, `high`, `xhigh`), and Pydantic JSON `response_format`. |
| **Deep Tactical Escalation (Optional)** | `gemini-4-neon` | Interactions API (`v1` default) | Higher-reasoning frontier model (1M unified context) selectable by user for deep VOD review when higher latency/cost is acceptable. |
| **Fast Triage / Frame Checks** | `gemini-3.5-flash-lite` | Interactions API (`v1` default) | 1M input / 64K output tokens; low-cost high-throughput option for lightweight summarization or metadata tagging. |
| **Coaching Speech Synthesis (TTS)** | `gemini-3.8-flash-tts` (default) / `gemini-3.8-flash-lite-tts` | Interactions API (`v1beta` required) | Text-only input (8,192 input token limit; 16,384 output token limit); audio-only output; supports `speech_metadata` (`style`, `speaker`), inline vocal tags (e.g. `<short pause>`), prebuilt studio voices (`Orus`, `Charon`, `Kore`, `Iapetus`, `Schedar`, etc.) + Extended Voice Library (`client.voices.list()`). Unary `stream=False` returns complete 24 kHz mono 16-bit PCM WAV (`audio/wav`); streaming returns raw `audio/l16` chunks. |

### Video Input Strategy
- **Files API (`client.files.upload`)**: Required for match recordings (> 20 MB total request size; supports up to 20 GB paid / 2 GB free, retained 48 hours). Poll `client.files.get()` until `state.name == "ACTIVE"`. Delete remote file after analysis when `delete_remote_file_after_analysis` is enabled.
- **Two-Stage Cost/Precision Pipeline**:
  1. For full-match VODs (> 5–10 minutes), use `"processing": "agentic"` with `background=True` (polling `client.interactions.get()`) or segmented round-level static clips (`start_offset`/`end_offset` + `fps=1.0..2.0`, `resolution="high"` on combat/HUD moments, `"low"` on buy/rotations).
  2. Enforce structured Pydantic validation via `response_format={"type": "text", "mime_type": "application/json", "schema": Model.model_json_schema()}`.

---

## 3. Modular System Architecture (12 Subsystems)

```
+-------------------------------------------------------------------------+
|                         1. Desktop UI (PySide6)                         |
|  MainWindow | CapturePanel | AnalysisView | CoachAudioBar | ProfileView |
+------------------------------------+------------------------------------+
                                     | Qt Signals / Worker Controller
+------------------------------------v------------------------------------+
|                      Application Workers (QThreadPool)                  |
+----------+--------------+---------------+---------------+---------------+
| 2.Screen | 3.Video      | 4.Video       | 7.Coaching    | 10.Voice Gen  |
| Capture  | Recording    | Preprocessing | Intelligence  | & Playback    |
| (Win32/  | (FFmpeg      | (OpenCV/      | (Correlates   | (TTS +        |
|  Qt)     |  subprocess) |  FFmpeg)      |  evidence)    |  QtMultimedia)|
+----+-----+------+-------+-------+-------+-------+-------+-------+-------+
     |            |               |               |               |
     |            v               v               v               v
     |     [Local MP4s]   [Clips/Frames]   +------+---------------+------+
     |                                     |     5. Gemini Integration    |
     |                                     | (google-genai isolated SDK)  |
     |                                     +--------------+---------------+
     |                                                    |
     v                                     +--------------v---------------+
+----+---------------------------------+   |     6. Gameplay Analysis     |
| 12. Configuration & Logging          |   | (VOD orchestration, schemas) |
|  Settings | RotatingLog | Keyring    |   +--------------+---------------+
+----+---------------------------------+                  |
     |                                     +--------------v---------------+
     |                                     |  8. VALORANT Knowledge Base  |
     |                                     | (Maps, Agents, Econ, Rules)  |
     |                                     +--------------+---------------+
     |                                                    |
     +-------------------------------------+--------------v---------------+
                                           | 9. Player Profile & Memory   |
                                           | (Skill trends, weaknesses)   |
                                           +--------------+---------------+
                                                          |
                                           +--------------v---------------+
                                           | 11. Database & Persistence   |
                                           | (SQLite WAL + Repositories)  |
                                           +------------------------------+
```

### Package Layout & Implementation Status (`src/sentinel_ai/`)

| Package | Responsibility | Current Status |
| :--- | :--- | :--- |
| `config/` | App paths (`%LOCALAPPDATA%\SentinelAI`), JSON settings (`AppSettings`, `SettingsStore`), rotating log + key redaction (`SecretRedactingFilter`), Windows Credential Manager (`CredentialManager`). | **Implemented (Stage 1)** |
| `persistence/` | Pydantic v2 domain models, SQLite WAL database manager with `schema_migrations` (v6), typed repositories (`RecordingRepository`, `AnalysisRepository`, `AudioRepository`, `ProfileRepository`, `CoachingWorkspaceRepository`, `KnowledgeRepository`, `CompetitiveProfileRepository`, `RiotMatchRepository`). | **Implemented (Stage 1 + v2–v6)** |
| `knowledge/` | Curated VALORANT maps, agents & roles, economy rules, 16:9 HUD regions, mistake taxonomy, and 20-pillar competitive coaching curriculum (`curriculum.py`). | **Implemented (Stage 1 + Prompt 5)** |
| `capture/` | Win32 display/window enumeration (`EnumDisplayMonitors`), WASAPI loopback device discovery, and runtime encoder/FPS/resolution validation. | **Implemented (Stage 2)** |
| `recording/` | FFmpeg subprocess manager (`ddagrab` primary, `gdigrab` fallback), runtime encoder probing (`h264_nvenc`, `h264_qsv`, `h264_amf`, `libx264`), WASAPI loopback audio recorder (`PyAudioWPatch`), fragmented-MP4 crash recovery, `ffprobe`/OpenCV validation. | **Implemented (Stage 2)** |
| `preprocessing/` | OpenCV timeline/HUD activity sampling, bounded keyframe JPEG extraction, FFmpeg upload proxy transcoding, and cancellation support. | **Implemented (Stage 3)** |
| `gemini/` | Isolated `google-genai` client wrapper (`Files API` upload/poll/cleanup, `Interactions API` structured JSON + background polling/cancel, retries, Q&A). | **Implemented (Stage 4)** |
| `analysis/` | Post-match 10-step analysis orchestrator combining preprocessed video, VALORANT knowledge context, and player history into validated `MatchAnalysisReport`s. | **Implemented (Stage 4)** |
| `coaching/` | Severity/confidence ranking, 6-part finding cards, personalized routines, 6-bracket rank-adaptive framing (`rank_adaptive.py`), `CompetitiveContextEngine`, and spoken debrief script generation. | **Implemented (Stage 4 + Prompts 5 / 5.1)** |
| `profile/` | Longitudinal `PlayerSkillSnapshot` persistence, multi-match `DevelopmentReport`, cross-match weakness trend memory (`improving`/`unchanged`/`worsening`/`inconclusive`), and queue-separated `CareerStatsCalculator`. | **Implemented (Stage 4 + Prompts 5 / 5.1 / 7)** |
| `riot/` | Official Riot Games integration architecture (`BackendBrokerRiotProvider`, `RiotSyncService`, strict DTO parsers, env-only deployable `backend_service`, and policy compliance). | **Architecture Implemented (Awaiting Riot Production Approval)** |
| `voice/` | Gemini TTS (`gemini-3.8-flash-tts` on `v1beta` with `speech_metadata`), natural speech formatting, SHA-256 WAV cache & cleanup, `MicrophoneRecorder`, and `gemini-3.5-transcribe` -> Coach Q&A -> TTS conversational pipeline. | **Implemented (Stage 5)** |
| `ui/` | PySide6 **OBSIDIAN GLASS** frameless Windows desktop shell (`FramelessMainWindow` + `CustomTitleBar` native Win32 chrome with Win11 Mica/rounded corners & Win10 fallback, collapsible `SidebarRail`, 8 redesigned workspaces, `StartupSplashScreen` + real 5-phase `StartupManager`, centralized `LoadingManager` / `AnalysisIntelligencePanel` / `VoiceWaveIndicator` with auto-halting `hideEvent` timers and `reduced_motion` sync, `AppController`, `QThreadPool` workers, `QtMultimedia` player; zero direct `google-genai` or SQL imports). | **Implemented (Stage 11 — OBSIDIAN GLASS & Startup System)** |

---

## 4. Data & Control Flow

1. **Pre-Match / Recording (Planned — Stage 2):** User selects a display/source and quality preset in `ui/` and clicks **Start Recording**. `recording/` spawns FFmpeg writing `.mp4` locally to `%LOCALAPPDATA%\SentinelAI\recordings\`.
2. **Match Complete (Planned — Stage 2):** User clicks **Stop Recording**. FFmpeg gracefully finalizes the MP4 (`moov` atom written), `preprocessing/` probes duration/resolution/FPS, and `RecordingRepository` saves the `RecordingSession` (`status="recorded"`).
3. **Explicit Post-Match Review (Planned — Stages 3–5):**
   - `preprocessing/` builds an upload-ready proxy/segments and local evidence thumbnails.
   - `gemini/` uploads via `client.files.upload()`, waits for `ACTIVE`, and queries `gemini-4-hydrogen` with structured JSON output.
   - `analysis/` + `coaching/` validate Pydantic outputs against `knowledge/` and `profile/`, persisting `MatchAnalysisReport`, `MistakeEvidence`, and `PlayerSkillSnapshot` rows.
   - `voice/` synthesizes `.wav` via `gemini-3.8-flash-tts` (`v1beta`), stores `CoachingAudioAsset`, and plays audio asynchronously.

---

## 5. Error Handling & Resilience Design

- **Credential Security:** `CredentialManager` wraps `keyring` errors into `CredentialBackendError` and rejects blank keys (`ValueError`). `SecretRedactingFilter` masks `AIza...` patterns from logs before emission.
- **Database Integrity:** `DatabaseManager.connect()` enforces `PRAGMA foreign_keys = ON`, `PRAGMA journal_mode = WAL`, 30s lock timeout, and transactional commit/rollback. Deleting a `RecordingSession` cascades to `match_reports`, `mistake_evidences`, `coaching_audio_assets`, and `player_skill_snapshots`.
- **Atomic Settings Persistence:** `SettingsStore.save()` writes to a `.tmp` sibling and atomically replaces `settings.json` to prevent corruption on crash.
- **Background Worker Isolation (Planned — Stages 2–6):** All FFmpeg, OpenCV, Gemini API, and TTS synthesis work runs off the Qt UI thread via `QThreadPool` workers with explicit cancellation, status updates in SQLite (`recording` → `recorded` → `preprocessing` → `analyzing` → `analyzed` / `failed`), and retry/backoff on transient network errors.

---

## 6. Technical Limitations & External Dependencies

### External Dependencies
1. **Python 3.12+** (64-bit Windows) — verified `Python 3.12.10`.
2. **FFmpeg & FFprobe** — verified `FFmpeg 9.0.2-full_build` (`ddagrab`, `gdigrab`, `h264_nvenc`, `h264_amf`, `h264_qsv`, `libx264`).
3. **Google Gemini API Key** — user-supplied, stored in Windows Credential Manager (`keyring`), never bundled or committed.
4. **Python Packages:** `google-genai >= 3.8.0`, `PySide6 >= 6.8.0`, `pydantic >= 2.10.0`, `keyring >= 25.5.0`, `opencv-python >= 4.10.0`, `numpy >= 2.0.0`.

### Technical Limitations & Mitigations
1. **Exclusive Fullscreen Capture on Windows:** VALORANT in *Exclusive Fullscreen* can block GDI (`gdigrab`) capture. *Mitigation:* Use `ddagrab` (Desktop Duplication API) as primary display capturer and instruct users to use **Windowed Fullscreen**.
2. **System Audio Capture:** Capturing desktop loopback audio alongside `ddagrab`/`gdigrab` requires Windows WASAPI loopback or compatible audio device selection. *Mitigation:* Probe available audio devices in Stage 2 with graceful fallback to video-only capture.
3. **Video Token & File Size Growth:** Long 1080p60 matches create multi-GB files and high token counts. *Mitigation:* Post-match upload proxy normalization in Stage 3 + `processing="agentic"` / round-clipping in Stage 4.
4. **Gemini TTS Input Token Cap:** `gemini-3.8-flash-tts` enforces an 8,192 input token limit and `v1beta`. *Mitigation:* Chunk long debrief scripts in `coaching/` and synthesize/concatenate cleanly in `voice/`.
