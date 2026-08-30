; =============================================================================
;  Hex Stock Min Diameter Calculator - Inno Setup Script
;  Compile this with Inno Setup 6+ (free from https://jrsoftware.org/isinfo.php)
;  to produce a professional Windows 11 installer.
; =============================================================================

#define MyAppName "Hex Stock Min Diameter Calculator"
#define MyAppVersion "1.0.0"
#define MyAppPublisher "Precision Shop Tools"
#define MyAppExeName "HexMinDia.exe"
#define MyAppURL ""

[Setup]
; Unique AppId – do not change after first release
AppId={{8F3A2B1C-9D4E-4F5A-A6B7-C8D9E0F1A2B3}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
;AppPublisherURL={#MyAppURL}
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
AllowNoIcons=yes
; Output
OutputDir=installer_output
OutputBaseFilename=HexMinDia_Setup_v{#MyAppVersion}
; Optional icon for the installer itself (uncomment if you have app_icon.ico)
SetupIconFile=app_icon.ico
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=admin
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
DisableProgramGroupPage=yes
UninstallDisplayIcon={app}\{#MyAppExeName}
; Close apps that might lock the files
CloseApplications=yes

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
; Main executable produced by PyInstaller (--onefile)
Source: "dist\{#MyAppExeName}"; DestDir: "{app}"; Flags: ignoreversion

; AI-generated industrial images (copied next to the .exe so resource_path finds them)
Source: "header.jpg"; DestDir: "{app}"; Flags: ignoreversion
Source: "fitting.jpg"; DestDir: "{app}"; Flags: ignoreversion
; Optional full-res background
; Source: "bg_full.jpg"; DestDir: "{app}"; Flags: ignoreversion

; If you prefer --onedir instead of --onefile, comment the three lines above and use:
; Source: "dist\HexMinDia\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\{cm:UninstallProgram,{#MyAppName}}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent

[Code]
// Optional: simple check that we are on Windows 10/11
function InitializeSetup(): Boolean;
begin
  Result := True;
end;
