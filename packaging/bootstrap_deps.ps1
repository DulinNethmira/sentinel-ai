# SENTINEL AI Installer Dependency Bootstrapper
# Installs missing runtime prerequisites cleanly without bundling GPL binaries in the repo:
#   1. Microsoft Visual C++ 2015-2022 Redistributable (x64) when vcruntime DLLs are missing.
#   2. FFmpeg + FFprobe (checks existing sidecar/PATH first, then fetches official gyan.dev
#      essentials zip directly into <AppDir>\ffmpeg\, with WinGet Gyan.FFmpeg fallback).

[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$AppDir,
    [switch]$SkipVC,
    [switch]$SkipFFmpeg,
    [switch]$NoPause,
    [string]$LogPath = (Join-Path $env:LOCALAPPDATA "SentinelAI\logs\installer_deps.log")
)

$ErrorActionPreference = "Stop"
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
# SilentlyContinue avoids PowerShell 5.1 progress-bar slowdown on large downloads (10x+ faster).
$ProgressPreference = "SilentlyContinue"

$LogDir = Split-Path -Parent $LogPath
if (-not (Test-Path $LogDir)) {
    New-Item -ItemType Directory -Path $LogDir -Force | Out-Null
}

function Write-Log {
    param([string]$Message, [string]$Level = "INFO")
    $stamp = (Get-Date).ToString("yyyy-MM-dd HH:mm:ss")
    $line = "$stamp | $Level | $Message"
    Add-Content -Path $LogPath -Value $line -Encoding UTF8
    switch ($Level) {
        "OK"      { Write-Host "[OK]   $Message" -ForegroundColor Green }
        "WARN"    { Write-Host "[WARN] $Message" -ForegroundColor Yellow }
        "ERROR"   { Write-Host "[ERR]  $Message" -ForegroundColor Red }
        default   { Write-Host "[INFO] $Message" -ForegroundColor Cyan }
    }
}

function Refresh-ProcessPath {
    $machine = [Environment]::GetEnvironmentVariable("Path", "Machine")
    $user = [Environment]::GetEnvironmentVariable("Path", "User")
    $combined = @($machine, $user) | Where-Object { $_ }
    if ($combined.Count -gt 0) {
        $env:Path = ($combined -join ";")
    }
}

function Test-FFmpegAvailable {
    param([string]$TargetDir)
    $sidecarFfmpeg = Join-Path $TargetDir "ffmpeg\ffmpeg.exe"
    $sidecarFfprobe = Join-Path $TargetDir "ffmpeg\ffprobe.exe"
    if ((Test-Path $sidecarFfmpeg) -and (Test-Path $sidecarFfprobe)) {
        return $sidecarFfmpeg
    }
    Refresh-ProcessPath
    $cmdFfmpeg = Get-Command "ffmpeg.exe" -ErrorAction SilentlyContinue
    $cmdFfprobe = Get-Command "ffprobe.exe" -ErrorAction SilentlyContinue
    if ($cmdFfmpeg -and $cmdFfprobe) {
        return $cmdFfmpeg.Source
    }
    return $null
}

Write-Host ""
Write-Host "==========================================================" -ForegroundColor DarkMagenta
Write-Host "  SENTINEL AI v1.0.0 - Runtime Prerequisites Setup" -ForegroundColor White
Write-Host "==========================================================" -ForegroundColor DarkMagenta
Write-Host ""
Write-Log "Target AppDir: $AppDir"

$HadWarning = $false

# ------------------------------------------------------------------
# 1. Microsoft Visual C++ 2015-2022 Redistributable (x64)
# ------------------------------------------------------------------
if ($SkipVC) {
    Write-Log "Skipping Visual C++ Redistributable check (-SkipVC)."
}
else {
    $sys32 = Join-Path $env:SystemRoot "System32"
    $hasVc140 = Test-Path (Join-Path $sys32 "vcruntime140.dll")
    $hasVc140_1 = Test-Path (Join-Path $sys32 "vcruntime140_1.dll")
    if ($hasVc140 -and $hasVc140_1) {
        Write-Log "Microsoft Visual C++ x64 runtime already present." "OK"
    }
    else {
        Write-Log "Downloading Microsoft Visual C++ 2015-2022 Redistributable (x64)..."
        $vcExe = Join-Path $env:TEMP ("sentinel_vc_redist_x64_" + [guid]::NewGuid().ToString("N") + ".exe")
        try {
            Invoke-WebRequest -Uri "https://aka.ms/vs/17/release/vc_redist.x64.exe" `
                -OutFile $vcExe -UseBasicParsing -TimeoutSec 120
            Write-Log "Installing Visual C++ Redistributable silently..."
            $proc = Start-Process -FilePath $vcExe -ArgumentList "/install", "/quiet", "/norestart" `
                -Wait -PassThru
            if ($proc.ExitCode -eq 0 -or $proc.ExitCode -eq 3010 -or $proc.ExitCode -eq 1638) {
                Write-Log "Visual C++ Redistributable ready (exit $($proc.ExitCode))." "OK"
            }
            else {
                $HadWarning = $true
                Write-Log "Visual C++ installer exited with code $($proc.ExitCode). Install manually if launch fails." "WARN"
            }
        }
        catch {
            $HadWarning = $true
            Write-Log "Could not auto-install Visual C++ Redistributable: $($_.Exception.Message)" "WARN"
        }
        finally {
            Remove-Item -Path $vcExe -Force -ErrorAction SilentlyContinue
        }
    }
}

# ------------------------------------------------------------------
# 2. FFmpeg & FFprobe (required for screen capture & video probing)
# ------------------------------------------------------------------
if ($SkipFFmpeg) {
    Write-Log "Skipping FFmpeg check (-SkipFFmpeg)."
}
else {
    $existing = Test-FFmpegAvailable -TargetDir $AppDir
    if ($existing) {
        Write-Log "FFmpeg & FFprobe already available at: $existing" "OK"
    }
    else {
        $ffmpegInstalled = $false
        $destDir = Join-Path $AppDir "ffmpeg"
        $tmpRoot = Join-Path $env:TEMP ("sentinel_ffmpeg_" + [guid]::NewGuid().ToString("N"))
        $zipPath = Join-Path $tmpRoot "ffmpeg-release-essentials.zip"
        $extractDir = Join-Path $tmpRoot "extracted"

        # Primary: official gyan.dev essentials archive straight into <AppDir>\ffmpeg\
        try {
            New-Item -ItemType Directory -Path $extractDir -Force | Out-Null
            Write-Log "Downloading official FFmpeg essentials archive (gyan.dev)..."
            Write-Host "  (Usually ~90 MB. Please wait...)" -ForegroundColor Gray
            Invoke-WebRequest -Uri "https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip" `
                -OutFile $zipPath -UseBasicParsing -TimeoutSec 300

            Write-Log "Extracting ffmpeg.exe and ffprobe.exe into $destDir..."
            Expand-Archive -Path $zipPath -DestinationPath $extractDir -Force

            $foundFfmpeg = Get-ChildItem -Path $extractDir -Recurse -Filter "ffmpeg.exe" | Select-Object -First 1
            $foundFfprobe = Get-ChildItem -Path $extractDir -Recurse -Filter "ffprobe.exe" | Select-Object -First 1
            if (-not $foundFfmpeg -or -not $foundFfprobe) {
                throw "Downloaded archive did not contain both ffmpeg.exe and ffprobe.exe."
            }

            New-Item -ItemType Directory -Path $destDir -Force | Out-Null
            Copy-Item -Path $foundFfmpeg.FullName -Destination (Join-Path $destDir "ffmpeg.exe") -Force
            Copy-Item -Path $foundFfprobe.FullName -Destination (Join-Path $destDir "ffprobe.exe") -Force

            & (Join-Path $destDir "ffmpeg.exe") -version | Out-Null
            if ($LASTEXITCODE -eq 0) {
                $ffmpegInstalled = $true
                Write-Log "FFmpeg & FFprobe installed and verified in $destDir" "OK"
            }
            else {
                throw "ffmpeg.exe -version exited with code $LASTEXITCODE"
            }
        }
        catch {
            Write-Log "Direct FFmpeg download failed: $($_.Exception.Message)" "WARN"
        }
        finally {
            Remove-Item -Path $tmpRoot -Recurse -Force -ErrorAction SilentlyContinue
        }

        # Fallback: WinGet Gyan.FFmpeg
        if (-not $ffmpegInstalled) {
            $winget = Get-Command "winget.exe" -ErrorAction SilentlyContinue
            if ($winget) {
                try {
                    Write-Log "Trying fallback installation via WinGet (Gyan.FFmpeg)..."
                    & $winget.Source install --id Gyan.FFmpeg --exact --silent `
                        --accept-package-agreements --accept-source-agreements
                    if (Test-FFmpegAvailable -TargetDir $AppDir) {
                        $ffmpegInstalled = $true
                        Write-Log "FFmpeg installed via WinGet successfully." "OK"
                    }
                    else {
                        Write-Log "WinGet completed but ffmpeg.exe is not yet visible on PATH." "WARN"
                    }
                }
                catch {
                    Write-Log "WinGet FFmpeg install failed: $($_.Exception.Message)" "WARN"
                }
            }
        }

        if (-not $ffmpegInstalled) {
            $HadWarning = $true
            Write-Log "FFmpeg could not be installed automatically (offline or blocked)." "WARN"
            Write-Host ""
            Write-Host "  SENTINEL AI itself is installed cleanly! To enable screen recording later," -ForegroundColor Yellow
            Write-Host "  run this command in PowerShell when online:" -ForegroundColor Yellow
            Write-Host "      winget install Gyan.FFmpeg" -ForegroundColor White
            Write-Host ""
        }
    }
}

Write-Host ""
if ($HadWarning) {
    Write-Log "Dependency setup completed with warnings. See $LogPath" "WARN"
}
else {
    Write-Log "All runtime prerequisites are ready." "OK"
}

if (-not $NoPause -and $HadWarning) {
    Start-Sleep -Seconds 3
}

# Always exit 0 so SENTINEL AI installation completes even if the PC is temporarily offline.
exit 0
