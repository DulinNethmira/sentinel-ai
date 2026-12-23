; SENTINEL AI v1.0.0 — Inno Setup 6 Windows x64 Installer Script
; Builds dist\release\SENTINEL_AI_Setup_v<AppVersion>_win64.exe
;
; Does NOT redistribute GPL FFmpeg binaries inside the installer executable.
; Instead, runs packaging\bootstrap_deps.ps1 during setup to detect existing
; Visual C++ runtime and FFmpeg/FFprobe, installing them automatically from
; official Microsoft / gyan.dev / WinGet sources when missing.

#ifndef AppVersion
  #define AppVersion "1.0.0"
#endif

#define AppName "SENTINEL AI"
#define AppPublisher "SENTINEL AI"
#define AppURL "https://sentinel-ai-coach.github.io/"
#define AppSupportURL "https://github.com/DulinNethmira/sentinel-ai/issues"
#define AppExeName "SENTINEL_AI.exe"
#define RepoRoot ".."

[Setup]
AppId={{A7C9E2B4-5D18-4F62-9B3C-2E8A71D04F19}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher={#AppPublisher}
AppPublisherURL={#AppURL}
AppSupportURL={#AppSupportURL}
AppUpdatesURL=https://github.com/DulinNethmira/sentinel-ai/releases
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
AllowNoIcons=yes
LicenseFile={#RepoRoot}\LICENSE
OutputDir={#RepoRoot}\dist\release
OutputBaseFilename=SENTINEL_AI_Setup_v{#AppVersion}_win64
SetupIconFile=sentinel_ai.ico
UninstallDisplayIcon={app}\{#AppExeName}
UninstallDisplayName={#AppName} {#AppVersion}
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
DisableProgramGroupPage=yes
CloseApplications=yes
RestartApplications=no
VersionInfoVersion={#AppVersion}.0
VersionInfoCompany={#AppPublisher}
VersionInfoDescription={#AppName} Windows Setup Installer
VersionInfoProductName={#AppName}
VersionInfoProductVersion={#AppVersion}

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"
Name: "installdeps"; Description: "Automatically verify and install FFmpeg, FFprobe & Visual C++ runtime (Recommended)"; GroupDescription: "Runtime Prerequisites:"

[Files]
Source: "{#RepoRoot}\dist\SENTINEL_AI\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "bootstrap_deps.ps1"; DestDir: "{tmp}"; Flags: deleteafterinstall
Source: "{#RepoRoot}\LICENSE"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#RepoRoot}\README.md"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExeName}"; IconFilename: "{app}\{#AppExeName}"
Name: "{group}\{cm:UninstallProgram,{#AppName}}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExeName}"; IconFilename: "{app}\{#AppExeName}"; Tasks: desktopicon

[Run]
Filename: "powershell.exe"; \
  Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{tmp}\bootstrap_deps.ps1"" -AppDir ""{app}"""; \
  StatusMsg: "Checking and installing Visual C++ runtime & FFmpeg..."; \
  Flags: waituntilterminated runasoriginaluser; \
  Tasks: installdeps

Filename: "{app}\{#AppExeName}"; \
  Description: "{cm:LaunchProgram,{#StringChange(AppName, '&', '&&')}}"; \
  Flags: nowait postinstall skipifsilent

[UninstallDelete]
Type: filesandordirs; Name: "{app}\ffmpeg"

[Code]
procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then
  begin
    // Ensure %LOCALAPPDATA%\SentinelAI exists cleanly for logs/settings
    ForceDirectories(ExpandConstant('{localappdata}\SentinelAI\logs'));
  end;
end;
