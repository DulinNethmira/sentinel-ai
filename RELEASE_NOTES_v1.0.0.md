# SENTINEL AI v1.0.0 — First Public Release

**Release Date:** December 24, 2026  
**Website:** https://sentinel-ai-coach.github.io/  
**Platform:** Windows 10 / Windows 11 (64-bit)

SENTINEL AI v1.0.0 is the first public desktop release of our post-match VALORANT gameplay coaching platform built with PySide6, local FFmpeg hardware capture, Google Gemini multimodal review, natural English voice debriefs, and an official Riot RSO integration architecture.

---

## Downloads

| Artifact | Purpose |
| --- | --- |
| **`SENTINEL_AI_Setup_v1.0.0_win64.exe`** *(Recommended)* | Full Windows Setup wizard. Installs SENTINEL AI, creates Start Menu & optional Desktop shortcuts, checks/installs **Microsoft VC++ Redistributable (x64)**, and **automatically installs FFmpeg & FFprobe** (via WinGet or official `gyan.dev` essentials fallback into `ffmpeg\`). |
| **`SENTINEL_AI_v1.0.0_win64_portable.zip`** | Standalone portable bundle (unzip anywhere and run `SENTINEL_AI.exe`). Requires FFmpeg on `PATH` or placed under `SENTINEL_AI\ffmpeg\`. |
| **`SHA256SUMS.txt`** | SHA-256 verification checksums for both release packages. |

*(Unsigned open-source beta build: if Windows SmartScreen prompts on first launch, click **More info → Run anyway**.)*

---

## Highlights in v1.0.0

- **OBSIDIAN GLASS Frameless Desktop App:** Custom native Win32 title bar with Windows 11 Mica/rounded corners (Windows 10 glass fallback), collapsible grouped sidebar, 8 cohesive workspaces, custom SVG icons, interactive trend tooltips, and `reduced_motion` support.
- **Branded Startup & Intelligent Loading System:** Real 5-phase `StartupManager` splash (`sentinel_logo.png` + scanning ring, SQLite `PRAGMA quick_check`, corrupted `settings.json` backup recovery, zero startup cloud calls), `LoadingManager`, 8-stage `AnalysisIntelligencePanel`, and `VoiceWaveIndicator`.
- **Lightweight Local Screen Capture:** Zero-copy Windows Desktop Duplication (`ddagrab`) → NVIDIA NVENC (`h264_nvenc`) with Intel QSV / `gdigrab` / `libx264` fallback, Performance Mode default (1080p / 30 FPS), WASAPI loopback desktop audio, fragmented MP4 crash recovery, and live Win32 / NVML resource telemetry.
- **Post-Match Gemini Multimodal Analysis:** Configurable model registry (`gemini-3.8-flash` default, `gemini-4-hydrogen`, `gemini-4-neon`, `gemini-3.5-flash-lite`), streaming low-RAM OpenCV preprocessing, structured Pydantic VALORANT findings, evidence-source tagging, upload confirmation, cancellation, and friendly error translation.
- **Rank-Adaptive Coaching & 20-Pillar Knowledge Base:** Top-3 prioritized weaknesses in 6-part feedback cards, 7-field personalized drills, 6 competitive rank brackets, multi-match weakness trend memory (gated on 3+ matches), synchronized interactive video timeline, and personal analytics charts.
- **Natural Voice Coach & Mic Q&A:** Official Gemini TTS (`gemini-3.8-flash-tts` on `v1beta`), SHA-256 WAV caching, pause/resume/replay/stop controls, and microphone coaching Q&A (`gemini-3.5-transcribe`).
- **Riot RSO Architecture (Approval Pending):** Provider interface, DTO parsers, server-side relay (`sentinel_ai.riot.backend_service`), explicit browser opt-in UI, **Disconnect & Purge Riot Data**, and manual unverified rank fallback (active immediately offline).

---

## Known Limitations & Policy Notice

- **Riot Games API:** Live Riot Sign On & match-history sync require approved Riot Games Production Application access and RSO credentials. Until approved, use manual rank entry in **Competitive Profile**.
- **Bring Your Own Gemini API Key:** AI match review and voice generation require your own Google AI Studio Gemini API key (stored securely in Windows Credential Manager). Local recording and library management work completely offline without a key.
- **Hardware Testing Note:** Automated capture, QSV/software encoding, UI, startup, and packaging tests were verified locally on Windows 10 (`i3-7100U` / Intel HD Graphics 620). NVIDIA RTX 4060 NVENC live-match FPS overhead should be validated with `scripts/benchmark_capture.py` on your gaming PC.
- **Non-Affiliation:** SENTINEL AI isn't endorsed by Riot Games and doesn't reflect the views or opinions of Riot Games or anyone officially involved in producing or managing Riot Games properties.
