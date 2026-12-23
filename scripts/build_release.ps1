# Complete v1.0+ Windows release builder for SENTINEL AI:
#   1. Builds standalone PyInstaller bundle (dist\SENTINEL_AI\SENTINEL_AI.exe) + --check
#   2. Archives portable zip (dist\release\SENTINEL_AI_v<Ver>_win64_portable.zip)
#   3. Compiles Inno Setup 6 installer (dist\release\SENTINEL_AI_Setup_v<Ver>_win64.exe)
#   4. Writes SHA256SUMS.txt covering both release artifacts

param(
    [string]$Version = "",
    [switch]$SkipPyInstaller
)

$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $PSScriptRoot
Push-Location $Root

try {
    $Python = Join-Path $Root ".venv\Scripts\python.exe"
    if (-not $Version) {
        $Version = (& $Python -c "import sentinel_ai; print(sentinel_ai.__version__)").Trim()
    }
    if (-not $Version) {
        throw "Could not resolve version from sentinel_ai.__version__"
    }

    Write-Host "=== Building SENTINEL AI v$Version Release ===" -ForegroundColor Magenta

    # 1. PyInstaller standalone bundle
    if (-not $SkipPyInstaller) {
        & (Join-Path $PSScriptRoot "build_windows.ps1")
        if ($LASTEXITCODE -ne 0) {
            throw "build_windows.ps1 failed with exit code $LASTEXITCODE"
        }
    }

    $BundleDir = Join-Path $Root "dist\SENTINEL_AI"
    if (-not (Test-Path (Join-Path $BundleDir "SENTINEL_AI.exe"))) {
        throw "Missing PyInstaller bundle at $BundleDir\SENTINEL_AI.exe"
    }

    $ReleaseDir = Join-Path $Root "dist\release"
    if (Test-Path $ReleaseDir) {
        Remove-Item -Recurse -Force $ReleaseDir
    }
    New-Item -ItemType Directory -Path $ReleaseDir -Force | Out-Null

    # 2. Portable ZIP
    $PortableZip = Join-Path $ReleaseDir "SENTINEL_AI_v${Version}_win64_portable.zip"
    Write-Host "Creating portable zip: $PortableZip" -ForegroundColor Cyan
    Compress-Archive -Path $BundleDir -DestinationPath $PortableZip -CompressionLevel Optimal

    # 3. Inno Setup 6 installer
    $IsccCandidates = @(
        (Get-Command iscc.exe -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Source -ErrorAction SilentlyContinue),
        (Join-Path $env:LOCALAPPDATA "Programs\Inno Setup 6\ISCC.exe"),
        "C:\Program Files (x86)\Inno Setup 6\ISCC.exe",
        "C:\Program Files\Inno Setup 6\ISCC.exe"
    ) | Where-Object { $_ -and (Test-Path $_) }

    $Iscc = $IsccCandidates | Select-Object -First 1
    if (-not $Iscc) {
        throw "Inno Setup 6 compiler (ISCC.exe) not found. Install JRSoftware.InnoSetup via WinGet."
    }

    Write-Host "Compiling Windows installer with: $Iscc" -ForegroundColor Cyan
    $IssFile = Join-Path $Root "packaging\sentinel_ai_setup.iss"
    & $Iscc "/DAppVersion=$Version" $IssFile
    if ($LASTEXITCODE -ne 0) {
        throw "ISCC failed with exit code $LASTEXITCODE"
    }

    $SetupExe = Join-Path $ReleaseDir "SENTINEL_AI_Setup_v${Version}_win64.exe"
    if (-not (Test-Path $SetupExe)) {
        throw "Expected installer was not produced at $SetupExe"
    }

    # 4. SHA-256 Checksums
    $SumsPath = Join-Path $ReleaseDir "SHA256SUMS.txt"
    $Lines = @()
    foreach ($File in @($SetupExe, $PortableZip)) {
        $Hash = (Get-FileHash -Path $File -Algorithm SHA256).Hash.ToLowerInvariant()
        $Name = Split-Path -Leaf $File
        $Lines += "$Hash  $Name"
    }
    Set-Content -Path $SumsPath -Value ($Lines -join "`r`n") -Encoding ASCII

    Write-Host ""
    Write-Host "=== Release v$Version Artifacts Ready ===" -ForegroundColor Green
    Get-ChildItem $ReleaseDir | Format-Table Name, @{Label="Size (MB)"; Expression={[math]::Round($_.Length / 1MB, 2)}} -AutoSize
    Write-Host "Checksums:" -ForegroundColor Cyan
    Get-Content $SumsPath
}
finally {
    Pop-Location
}
