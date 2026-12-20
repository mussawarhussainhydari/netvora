; AinV Solution Windows installer (Inno Setup) - per-user, no admin needed.
; Installs to %LOCALAPPDATA%\Programs\AinV Solution with Start Menu + Desktop
; shortcuts and a proper uninstaller (Windows Settings > Apps).
; Same AppId as AinView (install-over upgrade); installs to the new
; Programs\AinV Solution folder and deletes the old AinView program
; files/shortcuts (see [InstallDelete]). Program file: AinV-Solution.exe. User data lives in %APPDATA%\AinView (migrated from %APPDATA%\Netvora by the app) and is NEVER touched by
; install, update or uninstall.
#define MyAppName "AinV Solution"
#ifndef MyAppVersion
#define MyAppVersion "1.5.12.48"
#endif

[Setup]
AppId={{8F3A2C41-7B6D-4E91-9A52-1A2B3C4D5E01}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher=Mussawar Hussain Hydari
DefaultDirName={localappdata}\Programs\AinV Solution
DefaultGroupName=AinV Solution
UsePreviousAppDir=no
UsePreviousGroup=no
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=AinV-Solution-Setup
SetupIconFile=..\AinV-Solution.ico
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
RestartApplications=no
UninstallDisplayIcon={app}\AinV-Solution.exe
UninstallDisplayName=AinV Solution

[InstallDelete]
; Upgrade from AinView: remove the old program files and shortcuts so only
; AinV Solution remains. User data in %APPDATA%\AinView is never touched.
Type: files; Name: "{localappdata}\Programs\AinView\AinView.exe"
Type: files; Name: "{localappdata}\Programs\AinView\AinV-Ai.exe"
Type: files; Name: "{userdesktop}\AinView.lnk"
Type: files; Name: "{userprograms}\AinView\AinView.lnk"
Type: files; Name: "{userprograms}\AinView\AinV Ai.lnk"
Type: dirifempty; Name: "{userprograms}\AinView"

[Tasks]
Name: "desktopicon"; Description: "Create desktop shortcuts"; GroupDescription: "Shortcuts:"

[Files]
Source: "..\dist\AinV-Solution.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\dist\AinV-Ai.exe"; DestDir: "{app}"; Flags: ignoreversion skipifsourcedoesntexist

[Icons]
Name: "{group}\AinV Solution"; Filename: "{app}\AinV-Solution.exe"; WorkingDir: "{app}"
Name: "{group}\AinV Ai"; Filename: "{app}\AinV-Solution.exe"; Parameters: "--ai"; WorkingDir: "{app}"
Name: "{userdesktop}\AinV Solution"; Filename: "{app}\AinV-Solution.exe"; WorkingDir: "{app}"; Tasks: desktopicon
Name: "{userdesktop}\AinV Ai"; Filename: "{app}\AinV-Solution.exe"; Parameters: "--ai"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\AinV-Solution.exe"; Description: "Launch AinV Solution"; Flags: nowait postinstall skipifsilent
Filename: "{app}\AinV-Solution.exe"; Parameters: "--ai"; Description: "Launch AinV Ai (separate app, stays in the tray)"; Flags: nowait postinstall skipifsilent unchecked
; No silent auto-launch: silent install/uninstall must finish without
; starting the app (a running app makes silent uninstall hang on close).
