# Build standalone Windows distribution bundle for SENTINEL AI using PyInstaller.
# Note on FFmpeg licensing: SENTINEL AI does not bundle GPL-licensed FFmpeg builds inside the
# repository. End users can install FFmpeg on PATH (e.g. `winget install Gyan.FFmpeg`) or place
# an appropriately licensed ffmpeg.exe / ffprobe.exe under `dist/SENTINEL_AI/ffmpeg/`.

$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $PSScriptRoot
Push-Location $Root

try {
    $Python = Join-Path $Root ".venv\Scripts\python.exe"
    $PyInstaller = Join-Path $Root ".venv\Scripts\pyinstaller.exe"

    if (-not (Test-Path $Python)) {
        throw "Virtual environment Python not found at $Python"
    }

    Write-Host "1/3 Generating application icon..." -ForegroundColor Cyan
    $IconOut = Join-Path $Root "packaging\sentinel_ai.ico"
    & $Python -c "
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt
from sentinel_ai.ui.icons import make_brand_pixmap
app = QApplication([])
pix = make_brand_pixmap(128)
ok = pix.toImage().scaled(256, 256, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation).save(r'$IconOut', 'ICO')
assert ok, 'Failed to render ICO icon'
"

    Write-Host "2/3 Running PyInstaller..." -ForegroundColor Cyan
    & $PyInstaller --noconfirm --clean (Join-Path $Root "packaging\sentinel_ai.spec")

    $ExePath = Join-Path $Root "dist\SENTINEL_AI\SENTINEL_AI.exe"
    if (-not (Test-Path $ExePath)) {
        throw "Expected executable was not created at $ExePath"
    }

    Write-Host "3/3 Verifying standalone executable diagnostics..." -ForegroundColor Cyan
    $SmokeDataRoot = Join-Path $env:TEMP ("sentinel_exe_smoke_" + [guid]::NewGuid().ToString("N"))
    $SmokeProc = Start-Process -FilePath $ExePath `
        -ArgumentList "--check", "--data-root", "`"$SmokeDataRoot`"" `
        -Wait -PassThru
    if ($SmokeProc.ExitCode -ne 0) {
        throw "Frozen executable --check failed with exit code $($SmokeProc.ExitCode)"
    }
    Remove-Item -Recurse -Force $SmokeDataRoot -ErrorAction SilentlyContinue

    Write-Host "Build verified: $ExePath" -ForegroundColor Green
}
finally {
    Pop-Location
}
