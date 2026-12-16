# SENTINEL AI — Installation, Build & Release Guide

## 1. End-User Windows Installation & Configuration

### System Requirements
- **OS:** Windows 10 or Windows 11 (64-bit)
- **FFmpeg & FFprobe:** Required for desktop screen capture (`ddagrab` / `gdigrab`) and post-match video proxy normalization.
  - Install via WinGet: `winget install Gyan.FFmpeg`
  - Or place `ffmpeg.exe` and `ffprobe.exe` into the sidecar folder `SENTINEL_AI\ffmpeg\` beside `SENTINEL_AI.exe`, or select the path directly in **AI Settings**.
- **Display Mode:** Run VALORANT in **Windowed Fullscreen** for reliable Desktop Duplication capture.

### First-Run Configuration
1. Launch `SENTINEL_AI.exe` (all user data is stored in `%LOCALAPPDATA%\SentinelAI\`: `sentinel_ai.db`, `settings.json`, `recordings\`, `audio\`, `processed\`, `thumbnails\`, `logs\`).
2. Open **AI Settings** and paste your **Google AI Studio Gemini API Key** (stored securely in Windows Credential Manager via `keyring`, never in source files or plain text settings).
3. Review **API Usage & Privacy Controls** (`Ask for confirmation before uploading`, `Local-Only Mode`, `Auto-play generated voice`).
4. Open **Competitive Profile** to set your competitive rank (manually entered while official Riot Production Application approval is pending; see [RIOT_INTEGRATION.md](RIOT_INTEGRATION.md)).

---

## 2. Building the Standalone Windows Executable (PyInstaller)

### Prerequisites
- Python 3.12+ (64-bit)
- Git

### Developer Environment Setup
```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
```

For local development only, `.env.example` documents optional environment variables (`GEMINI_API_KEY`, `SENTINEL_DATA_DIR`, and server-side Riot broker placeholders). Never commit a real `.env` file.

### Building `dist\SENTINEL_AI\SENTINEL_AI.exe`
```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\build_windows.ps1
```
The script:
1. Generates `packaging/sentinel_ai.ico` from `sentinel_ai.ui.icons.make_brand_pixmap`.
2. Builds the windowed PySide6 distribution bundle using [sentinel_ai.spec](../packaging/sentinel_ai.spec).
3. Smoke-tests `dist\SENTINEL_AI\SENTINEL_AI.exe --check` against an isolated temporary `--data-root`.

### FFmpeg Distribution Licensing Note
Common prebuilt Windows FFmpeg distributions (such as `Gyan.FFmpeg`) are compiled with `--enable-gpl --enable-version3`. Because SENTINEL AI has not yet selected an open-source license, GPL FFmpeg binaries are **not** bundled into the repository or proprietary executable by default. End users install FFmpeg independently or supply an LGPL build beside `SENTINEL_AI.exe` under `ffmpeg\`.
