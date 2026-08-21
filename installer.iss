; ================================================================
;  MA-PDF Gateway – Inno Setup Installer
;  Per-User-Installation in %LOCALAPPDATA% (kein Admin nötig).
;
;  Build:    .\build.ps1   (empfohlen — übergibt die Version automatisch)
;  Manuell:  ISCC.exe /DAppVersion=1.1.0 installer.iss
; ================================================================

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

#define AppName       "MA-PDF Gateway"
#define AppPublisher  "MA-Multiservice.de"
#define AppURL        "https://ma-multiservice.de"
#define AppExeName    "MA-PDF-Gateway.exe"

[Setup]
; Eindeutige App-ID — NICHT ändern, sonst werden Updates als Fremd-App erkannt.
AppId={{6FB2D8E1-3C5E-4A8A-9C7B-9F1A2D3E4F50}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} v{#AppVersion}
AppPublisher={#AppPublisher}
AppPublisherURL={#AppURL}
AppSupportURL={#AppURL}
AppUpdatesURL={#AppURL}
VersionInfoVersion={#AppVersion}

; --- Per-User-Installation: kein Admin nötig, keine UAC-Abfrage ---
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
DefaultDirName={localappdata}\Programs\{#AppName}
DefaultGroupName={#AppName}

; Installations-Optionen
DisableProgramGroupPage=yes
DisableDirPage=auto
AllowNoIcons=yes
UsePreviousAppDir=yes
UsePreviousGroup=yes

; Komprimierung & Look
Compression=lzma2/ultra
SolidCompression=yes
WizardStyle=modern
SetupIconFile=icon.ico
UninstallDisplayIcon={app}\{#AppExeName}
UninstallDisplayName={#AppName}

; Output
OutputDir=installer
OutputBaseFilename=MA-PDF-Gateway-Setup-v{#AppVersion}

; Architektur
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "german"; MessagesFile: "compiler:Languages\German.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "dist\MA-PDF-Gateway\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExeName}"
Name: "{group}\{cm:UninstallProgram,{#AppName}}"; Filename: "{uninstallexe}"
Name: "{userdesktop}\{#AppName}"; Filename: "{app}\{#AppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExeName}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; Caches/Logs liegen unter Documents — die behalten wir bewusst, damit
; Nutzereinstellungen ein Reinstall überleben.
Type: filesandordirs; Name: "{app}"
