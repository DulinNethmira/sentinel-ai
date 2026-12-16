# SENTINEL AI — Troubleshooting Guide

## 1. Screen Capture & Recording

- **Recording fails to start or black screen captured:**
  - Switch VALORANT from *Exclusive Fullscreen* to **Windowed Fullscreen** so Windows Desktop Duplication (`ddagrab`) can read frames cleanly.
  - Ensure **Recording Studio** detects FFmpeg (`Settings -> FFmpeg Executable Override` or `winget install Gyan.FFmpeg`).
- **60 or 120 FPS option disabled / warns unsupported:**
  - Verify your monitor refresh rate in Windows Display Settings and ensure hardware encoding (`h264_nvenc` / `h264_amf` / `h264_qsv`) or your CPU can sustain the target frame rate.
- **No desktop audio recorded:**
  - Check Windows Sound playback devices in Recording Studio (`WASAPI Loopback`). If a device fails or disconnects, SENTINEL AI gracefully falls back to video-only capture with a warning rather than losing the recording.
- **App crashed or closed unexpectedly while recording:**
  - SENTINEL AI writes fragmented MP4 segments (`-movflags frag_keyframe+empty_moov`) and automatically recovers partial playable recordings on startup.

## 2. Google Gemini API & Post-Match Analysis

- **"Gemini API key appears invalid or lacks permission":**
  - Open **AI Settings**, click **Clear Key**, re-paste your active Google AI Studio key, click **Save Key**, then click **Test Connection**.
- **"Gemini API quota or rate limit exceeded (HTTP 429)":**
  - Switch to `gemini-3.8-flash` or `gemini-3.5-flash-lite`, keep **Max Upload Resolution** at `720p`, or wait before retrying.
- **"Local-Only Mode Enabled":**
  - Cloud uploads, post-match analysis, and Gemini TTS are intentionally blocked when **Local-Only Mode** is checked in AI Settings.
- **Duplicate upload / re-analyze prompt:**
  - When a match report already exists for a recording, SENTINEL AI notifies you before re-uploading so you do not waste API quota unnecessarily.

## 3. Voice Generation & Audio Playback

- **TTS voice fails during coaching or Q&A:**
  - Written coaching analysis and Q&A answers are saved cleanly even if `gemini-3.8-flash-tts` encounters a temporary outage or rate limit. Use **Clean Cache** in Coaching Centre if old WAV files consume storage.
- **Microphone button reports "No active microphone":**
  - Verify your headset/mic in Windows Privacy Settings (`Allow desktop apps to access your microphone`) and test typing questions directly in Coaching Centre Q&A.

## 4. Riot Account Integration & Data Reset

- **Riot Sign On shows "API Credentials Not Configured" or "Riot Approval Required":**
  - Riot VALORANT production endpoints require an approved Riot Production Application and server-side RSO broker (`RIOT_API_KEY`, `RIOT_RSO_CLIENT_ID`, `RIOT_RSO_CLIENT_SECRET`). Use the manual profile editor in **Competitive Profile** in the meantime.
- **Resetting stored reports and audio:**
  - Use **Delete History & Audio** in **Player Profile** or **AI Settings**. Your raw `.mp4` gameplay recordings stay safely on disk unless you delete individual recordings explicitly.
