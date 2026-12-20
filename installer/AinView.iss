; AinView Windows installer (Inno Setup) - per-user, no admin needed.
; Installs to %LOCALAPPDATA%\Programs\AinView with Start Menu + Desktop
; shortcuts and a proper uninstaller (Windows Settings > Apps).
; User data lives in %APPDATA%\AinView (migrated from %APPDATA%\Netvora by the app) and is NEVER touched by
; install, update or uninstall.
#define MyAppName "AinView"
#ifndef MyAppVersion
#define MyAppVersion "1.5.12.42"
#endif

[Setup]
AppId={{8F3A2C41-7B6D-4E91-9A52-1A2B3C4D5E01}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher=Mussawar Hussain Hydari
DefaultDirName={localappdata}\Programs\AinView
DefaultGroupName=AinView
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=AinView-Setup
SetupIconFile=..\AinView.ico
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
RestartApplications=no
UninstallDisplayIcon={app}\AinView.exe
UninstallDisplayName=AinView

[Tasks]
Name: "desktopicon"; Description: "Create desktop shortcuts"; GroupDescription: "Shortcuts:"

[Files]
Source: "..\dist\AinView.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\dist\AinV-Ai.exe"; DestDir: "{app}"; Flags: ignoreversion skipifsourcedoesntexist

[Icons]
Name: "{group}\AinView"; Filename: "{app}\AinView.exe"; WorkingDir: "{app}"
Name: "{group}\AinV Ai"; Filename: "{app}\AinView.exe"; Parameters: "--ai"; WorkingDir: "{app}"
Name: "{userdesktop}\AinView"; Filename: "{app}\AinView.exe"; WorkingDir: "{app}"; Tasks: desktopicon
Name: "{userdesktop}\AinV Ai"; Filename: "{app}\AinView.exe"; Parameters: "--ai"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\AinView.exe"; Description: "Launch AinView"; Flags: nowait postinstall skipifsilent
Filename: "{app}\AinView.exe"; Parameters: "--ai"; Description: "Launch AinV Ai (separate app, stays in the tray)"; Flags: nowait postinstall skipifsilent unchecked
; No silent auto-launch: silent install/uninstall must finish without
; starting the app (a running app makes silent uninstall hang on close).
