; Netvora Windows installer (Inno Setup) - per-user, no admin needed.
; Installs to %LOCALAPPDATA%\Programs\Netvora with Start Menu + Desktop
; shortcuts and a proper uninstaller (Windows Settings > Apps).
; User data lives in %APPDATA%\Netvora and is NEVER touched by
; install, update or uninstall.
#define MyAppName "Netvora"
#ifndef MyAppVersion
#define MyAppVersion "1.5.12.16"
#endif

[Setup]
AppId={{8F3A2C41-7B6D-4E91-9A52-NETVORAAPP01}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher=Mussawar Hussain Hydari
DefaultDirName={localappdata}\Programs\Netvora
DefaultGroupName=Netvora
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=..\dist-installer
OutputBaseFilename=Netvora-Setup
SetupIconFile=..\netvora.ico
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
RestartApplications=no
UninstallDisplayIcon={app}\Netvora.exe
UninstallDisplayName=Netvora

[Tasks]
Name: "desktopicon"; Description: "Desktop shortcut banayein"; GroupDescription: "Shortcuts:"

[Files]
Source: "..\dist\Netvora.exe"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\Netvora"; Filename: "{app}\Netvora.exe"; WorkingDir: "{app}"
Name: "{userdesktop}\Netvora"; Filename: "{app}\Netvora.exe"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\Netvora.exe"; Description: "Netvora chalain"; Flags: nowait postinstall skipifsilent
; Silent update (in-app): relaunch after silent install completes.
Filename: "{app}\Netvora.exe"; Flags: nowait; Check: WizardSilent
