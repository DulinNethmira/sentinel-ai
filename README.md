<div align="center">
  <img src="docs/assets/sentinel_banner.png" alt="SENTINEL AI — Competitive Gameplay Coach" width="100%" />
  <br /><br />
  <p>
    <img src="docs/assets/sentinel_logo.png" alt="SENTINEL AI Logo" width="52" align="absmiddle" />&nbsp;&nbsp;
    <strong>SENTINEL AI — Competitive Gameplay Intelligence</strong>
  </p>
  <p>Turn recorded rounds into clear, evidence-based coaching.</p>
  <p>
    <img src="https://img.shields.io/badge/platform-Windows-6474FF?style=for-the-badge&logo=windows&logoColor=white" alt="Windows" />
    <img src="https://img.shields.io/badge/status-early%20development-9B7BFF?style=for-the-badge" alt="Early development" />
    <img src="https://img.shields.io/badge/AI-Google%20Gemini-4285F4?style=for-the-badge&logo=googlegemini&logoColor=white" alt="Google Gemini" />
    <img src="https://img.shields.io/badge/interface-PySide6-41A58D?style=for-the-badge" alt="PySide6" />
  </p>
  <p><em>See the pattern. Understand the decision. Improve with intent.</em></p>
</div>

---

## Overview

**SENTINEL AI** is a Windows desktop coaching platform in development. It is designed to turn completed VALORANT gameplay recordings into structured, personalized reviews using Google's Gemini multimodal AI.

Instead of offering generic tips, SENTINEL aims to connect coaching feedback to observable moments in a recording, explain why a decision mattered, and track recurring strengths and weaknesses across matches. Coaching can be delivered as written analysis and natural English voice feedback.

SENTINEL is designed around **post-match review**. It is not an in-match assistant, aim tool, game modification, or anti-cheat bypass.

> **Project status:** **Windows Release Candidate (Stage 11 — OBSIDIAN GLASS UI, Startup/Loading System & Performance-Hardened)**. All core modules—custom native Win32 frameless **OBSIDIAN GLASS** desktop interface (Win11 Mica/corners + Win10 fallback, collapsible rail, interactive charts), real 5-phase branded `StartupSplashScreen` / `StartupManager` & centralized `LoadingManager` (`AnalysisIntelligencePanel` + `VoiceWaveIndicator`), desktop recording (`ddagrab` zero-copy D3D11 -> `h264_nvenc` / `h264_qsv` / `gdigrab` fallback), Performance/Balanced/High presets, Win32/NVML resource telemetry & adaptive capture advisor, streaming low-RAM OpenCV preprocessing, Gemini multimodal analysis (`gemini-3.8-flash`), 20-pillar rank-adaptive coaching intelligence, official Riot RSO integration architecture (pending Riot production approval), Gemini TTS (`gemini-3.8-flash-tts`) + voice conversation (`gemini-3.5-transcribe`), synchronized timeline + analytics, SQLite WAL persistence (schema v6), and standalone PyInstaller Windows bundle (`dist/SENTINEL_AI/SENTINEL_AI.exe`)—are implemented and verified.

## Product principles

| Principle | What it means |
|---|---|
| **Evidence first** | Feedback should reference a visible event and timestamp. Uncertain observations must be labelled as uncertain. |
| **Post-match by design** | Recording and review are separate. Tactical analysis starts only after a recording has ended and the user requests analysis. |
| **Performance conscious** | Keep capture and encoding lightweight; defer AI reasoning and detailed analysis until after recording. |
| **Player-centred** | Track patterns over multiple reviews instead of judging a player from one isolated moment. |
| **Privacy aware** | Keep recordings local by default and clearly disclose when selected media is sent to a cloud AI service. |

## Planned capabilities

- **Desktop recording** — choose a display, configure capture quality, and save gameplay recordings locally. *(Planned — Stage 2)*
- **AI match review** — analyze selected completed recordings with Gemini multimodal models. *(Planned — Stage 4)*
- **Evidence-linked coaching** — connect observations to timestamps, explain the decision, and suggest a focused improvement. *(Planned — Stage 4)*
- **Natural voice feedback** — generate and play professional English coaching explanations. *(Planned — Stage 5)*
- **Persistent player memory & analytics** — synchronized interactive video timeline, multi-match weakness trend classification (`improving` / `unchanged` / `worsening` / `inconclusive`), mechanical/tactical charts, map/agent splits, training consistency tracking, and full history + audio cleanup while keeping raw recordings local. *(Implemented & verified — `sentinel_ai.profile`, `sentinel_ai.ui`)*
- **Match library** — organize recordings, reports, and review history. *(Persistence ready in Stage 1; UI planned — Stage 6)*
- **Performance controls** — offer recording profiles, bounded buffers, hardware-encoding support, and resource monitoring. *(Planned — Stage 2 & 6)*

All capabilities remain subject to implementation, testing, and the applicable platform and service rules.

## How it is intended to work

```mermaid
flowchart TD
    A[Select a display] --> B[Record gameplay locally]
    B --> C[Stop and finalize recording]
    C --> D[User starts a review]
    D --> E[Preprocess selected video segments]
    E --> F[Gemini multimodal analysis]
    F --> G[Validate evidence and observations]
    G --> H[Generate coaching report]
    H --> I[Generate natural voice feedback]
    H --> J[Save report to player history]
    I --> K[Listen and review]
    J --> L[Track development over time]
```

## Technology stack

| Area | Technology | Purpose & Current State |
|---|---|---|
| Desktop application | Python 3.12+, PySide6 (`>= 6.8.0`) | Native Windows interface *(Stage 6)* |
| Screen capture | Windows Desktop Duplication (`ddagrab`) / `gdigrab` | Capture selected display *(Stage 2)* |
| Video pipeline | FFmpeg (`>= 9.0` verified locally) | Recording, remuxing, and preprocessing *(Stages 2–3)* |
| Hardware encoding | NVIDIA NVENC / AMD AMF / Intel QSV / `libx264` | Reduce CPU-based encoding overhead *(Stage 2)* |
| Local vision utilities | OpenCV (`opencv-python >= 4.10.0`), NumPy | Post-match frame and clip preprocessing *(Stage 3)* |
| AI analysis | Google Gemini API via `google-genai >= 3.8.0` (`gemini-4-hydrogen`, `gemini-4-neon`, `gemini-3.5-flash-lite`) | Multimodal video understanding *(Stage 4)* |
| Voice | Google Gemini TTS (`gemini-3.8-flash-tts`, `gemini-3.8-flash-lite-tts` on `v1beta`) | Natural spoken coaching *(Stage 5)* |
| Data, validation & secrets | SQLite (WAL), Pydantic (`>= 2.10.0`), `keyring` | **Implemented & tested in Stage 1** |
| Packaging | PyInstaller | Windows application distribution *(Stage 7)* |

## Performance philosophy

Gameplay responsiveness takes priority over recording quality and background features. The intended design is deliberately conservative:

- Use supported hardware video encoding when available; do not assume NVENC makes capture overhead-free.
- Avoid continuous AI inference, OCR, and detailed computer-vision analysis while recording.
- Keep frame queues and memory buffers bounded so a slow encoder cannot create unbounded resource usage.
- Prefer dropping a recording frame over blocking the capture pipeline or allowing queues to grow indefinitely.
- Defer video preprocessing, Gemini requests, report generation, and voice synthesis until the user starts a post-match review.
- Measure the application's impact against a comparable baseline, including average FPS, 1% lows, frame times, CPU, GPU, RAM, and dropped recording frames.

Performance targets are goals to be measured on real hardware, not guarantees.

## Privacy and data handling

SENTINEL is intended to keep raw recordings on the user's machine unless the user explicitly starts an AI review that requires cloud processing. Before any upload is implemented, the application must clearly explain what media or extracted clips will be sent to Google Gemini.

The project:

- Stores local data in `%LOCALAPPDATA%\SentinelAI` (`recordings`, `processed`, `audio`, `thumbnails`, `logs`, `sentinel_ai.db`, `settings.json`).
- Stores API credentials using **Windows Credential Manager** via `keyring` (`sentinel_ai.config.CredentialManager`).
- Masks API keys in application logs (`SecretRedactingFilter`).
- Never commits API keys, `.env` files, private recordings, generated voice files, databases, or personal reports.

Users should review Google's current API terms and data-handling documentation before submitting private recordings.

## Game integrity and scope

SENTINEL is intended for recording and reviewing completed gameplay. It must not:

- Read or modify VALORANT process memory.
- Inject DLLs, install game hooks, or interact with Vanguard.
- Automate mouse or keyboard input.
- Provide aim assistance, target tracking, hidden overlays, or live tactical instructions.
- Attempt to reveal hidden or unavailable in-game information.

All observations must come from media the user is authorized to capture. The project does not claim approval or endorsement by Riot Games. Review Riot's current third-party application policies before using or distributing tools alongside the game.

## Development status

| Area | Status |
|---|---|
| Product requirements and architecture | **Complete** (`docs/ARCHITECTURE.md`, `docs/ROADMAP.md`) |
| Config, logging & Windows Credential Manager | **Implemented & verified** (`sentinel_ai.config`) |
| Pydantic schemas, SQLite WAL persistence & VALORANT KB | **Implemented & verified** (`sentinel_ai.persistence`, `sentinel_ai.knowledge`) |
| Recording and capture pipeline | **Implemented (`sentinel_ai.capture`, `sentinel_ai.recording`)** |
| Post-match video preprocessing pipeline | **Implemented (`sentinel_ai.preprocessing`)** |
| Gemini video analysis & rank-adaptive coaching intelligence | **Implemented & verified (`sentinel_ai.gemini`, `sentinel_ai.analysis`, `sentinel_ai.coaching`, `sentinel_ai.profile`)** |
| Competitive Profile & Riot RSO integration architecture | **Implemented with manual fallback & mocked Riot tests (`sentinel_ai.riot`; live Riot access awaits production approval)** |
| Natural voice feedback (`gemini-3.8-flash-tts`) & mic coach Q&A | **Implemented & verified (`sentinel_ai.voice`, `QtMultimedia` WAV playback)** |
| PySide6 desktop application UI (8 sections) | **Implemented & verified (`sentinel_ai.ui`)** |
| Windows packaging & end-to-end release QA | **Implemented & verified (`packaging/sentinel_ai.spec`, `scripts/build_windows.ps1`)** |

This table is updated as features are implemented and verified. Features are never marked complete based only on generated code.

## Development setup

### Prerequisites

- Windows 10 or Windows 11, 64-bit
- Python 3.12+ (`py -3.12`)
- Git
- FFmpeg & FFprobe available on `PATH` (for Stage 2+ capture/preprocessing)
- A Google AI Studio API key for Gemini features (Stage 4+)
- Optional approved Riot Games Production API + RSO backend deployment (see [docs/RIOT_INTEGRATION.md](docs/RIOT_INTEGRATION.md); desktop coaching & manual rank profiles work completely offline without Riot connectivity)

### Local Setup & Verification

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"

# Verify lint, tests, diagnostics, and launch desktop UI
ruff check src tests
pytest
python -m sentinel_ai.main --check
python -m sentinel_ai.main
```

### Configuration

API keys are stored in **Windows Credential Manager** via `sentinel_ai.config.CredentialManager` (and in the Stage 6 Settings dialog). See [`.env.example`](.env.example) for development-only placeholder variable names; never commit a real `.env` file.

## Roadmap

- [x] Establish repository structure, coding standards, architecture docs, and Stage 1 foundation (`config`, `persistence`, `knowledge`).
- [x] Implement Windows display enumeration, capability validation, WASAPI desktop audio, and local FFmpeg screen recording (`Stage 2`).
- [x] Add post-match OpenCV/FFmpeg video preprocessing (`Stage 3`).
- [x] Integrate Gemini video analysis, coaching intelligence, and profile updates (`Stage 4`).
- [x] Add natural English voice generation (`gemini-3.8-flash-tts`) and conversational mic coach (`Stage 5`).
- [x] Build the PySide6 desktop application UI and non-blocking workers (`Stage 6`).
- [x] Complete reliability QA, 14-step acceptance workflow, and PyInstaller Windows packaging (`Stage 7`).

See [docs/ROADMAP.md](docs/ROADMAP.md), [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md), [docs/RIOT_INTEGRATION.md](docs/RIOT_INTEGRATION.md), [docs/INSTALLATION_AND_BUILD.md](docs/INSTALLATION_AND_BUILD.md), and [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md) for setup, build, and troubleshooting instructions.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) and [SECURITY.md](SECURITY.md) before opening a pull request.

## Disclaimer

SENTINEL AI is an independent project and is **not affiliated with, endorsed by, or sponsored by Riot Games or Google**. VALORANT is a trademark of Riot Games, Inc. Google Gemini is a product and service of Google. Product names are used only to describe compatibility and intended integrations.

The project is intended for educational gameplay recording and post-match review. Users are responsible for complying with the applicable game policies, API terms, local laws, and recording-consent requirements.

## License

No open-source license has been selected yet. Until a license is added to this repository, all rights remain with the project owner and standard copyright restrictions apply. A license will be added when the distribution and contribution model is decided.

---

<div align="center">
  <strong>SENTINEL AI</strong><br />
  <sub>Review with evidence. Train with purpose. Improve over time.</sub>
</div>
