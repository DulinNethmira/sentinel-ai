# SENTINEL AI — Installation, Build & Release Guide

## 1. End-User Windows Installation (Recommended)

### System Requirements
- **OS:** Windows 10 (1809+) or Windows 11 (64-bit)
- **Display Mode:** Run VALORANT in **Windowed Fullscreen** for reliable Desktop Duplication capture.
- **GPU (Recommended):** NVIDIA GPU (e.g., RTX 4060) with current drivers for hardware `h264_nvenc` encoding; Intel QSV (`h264_qsv`) and software `libx264` fallbacks are supported.

### One-Step Setup Installer
1. Download **`SENTINEL_AI_Setup_v1.0.0_win64.exe`** from [GitHub Releases](https://github.com/DulinNethmira/sentinel-ai/releases).
2. Run the installer (works per-user without requiring admin rights by default; supports all-users install).
3. Keep **"Automatically verify and install FFmpeg, FFprobe & Visual C++ runtime"** checked:
   - Checks for `vcruntime140.dll` / `vcruntime140_1.dll` and silently installs Microsoft's official x64 VC++ Redistributable if missing.
   - Checks for existing `ffmpeg.exe` / `ffprobe.exe` on `PATH` or in `{app}\ffmpeg\`; if missing, automatically downloads the official `gyan.dev` essentials zip directly into `{app}\ffmpeg\` (with `winget install Gyan.FFmpeg` fallback) and verifies `ffmpeg.exe -version`.
   - Logs actions to `%LOCALAPPDATA%\SentinelAI\logs\installer_deps.log`.
4. Launch **SENTINEL AI** from the Start Menu or Desktop shortcut.

### Portable ZIP Alternative
Unzip `SENTINEL_AI_v1.0.0_win64_portable.zip` anywhere and run `SENTINEL_AI.exe`. Ensure FFmpeg is installed via `winget install Gyan.FFmpeg` or place `ffmpeg.exe` and `ffprobe.exe` under `SENTINEL_AI\ffmpeg\`.

### First-Run Configuration
1. Launch `SENTINEL_AI.exe` (all user data is stored in `%LOCALAPPDATA%\SentinelAI\`: `sentinel_ai.db`, `settings.json`, `recordings\`, `audio\`, `processed\`, `thumbnails\`, `logs\`).
2. Open **AI Settings** and paste your **Google AI Studio Gemini API Key** (stored securely in Windows Credential Manager via `keyring`, never in source files or plain text settings).
3. Review **API Usage & Privacy Controls** (`Ask for confirmation before uploading`, `Local-Only Mode`, `Auto-play generated voice`).
4. Open **Competitive Profile** to set your competitive rank (manually entered while official Riot Production Application approval is pending; see [RIOT_INTEGRATION.md](RIOT_INTEGRATION.md)).

---

## 2. Building the Executable & Setup Installer

### Prerequisites
- Python 3.12+ (64-bit) & Git
- [Inno Setup 6](https://jrsoftware.org/isinfo.php) (`winget install JRSoftware.InnoSetup`) for compiling `SENTINEL_AI_Setup_v<Ver>_win64.exe`

### Developer Environment Setup
```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
```

For local development only, `.env.example` documents optional environment variables (`GEMINI_API_KEY`, `SENTINEL_DATA_DIR`, and server-side Riot broker placeholders). Never commit a real `.env` file.

### Building Full v1.0+ Release Artifacts
```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\build_release.ps1
```
The release script produces inside `dist\release\`:
1. `SENTINEL_AI_Setup_v1.0.0_win64.exe` (Inno Setup 6 installer with automatic VC++ & FFmpeg bootstrap)
2. `SENTINEL_AI_v1.0.0_win64_portable.zip` (portable zipped bundle)
3. `SHA256SUMS.txt` (SHA-256 verification checksums)

To build only the PyInstaller folder (`dist\SENTINEL_AI\SENTINEL_AI.exe`), run `.\scripts\build_windows.ps1`.

### FFmpeg Distribution Licensing Note
Common prebuilt Windows FFmpeg distributions (such as `Gyan.FFmpeg`) are compiled with `--enable-gpl --enable-version3`. Even though SENTINEL AI uses the MIT License, FFmpeg binaries are **not** bundled inside the repository or installer executable. Instead, `packaging/bootstrap_deps.ps1` downloads FFmpeg directly from official external sources (`gyan.dev` / WinGet) onto the user's machine at install time under FFmpeg's own license terms.
