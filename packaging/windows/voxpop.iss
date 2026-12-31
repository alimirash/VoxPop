; Inno Setup installer for VoxPop (per-user, no admin required).
; Pass /DMyAppVersion=<version> to override the fallback version.
#define MyAppName "VoxPop"
#ifndef MyAppVersion
  #define MyAppVersion "0.2.0"
#endif
#define MyAppExeName "VoxPop.exe"

[Setup]
AppId={{8C7D3B5A-2E14-4F8B-9B6C-7A1D5E9F2C31}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher=VoxPop
DefaultDirName={localappdata}\Programs\{#MyAppName}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\..\dist
OutputBaseFilename=VoxPop-Setup-x64
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
SetupIconFile=voxpop.ico
UninstallDisplayIcon={app}\{#MyAppExeName}

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Additional icons:"; Flags: unchecked
Name: "autostart"; Description: "Start VoxPop automatically when I sign in"; GroupDescription: "Startup:"

[Files]
Source: "..\..\dist\VoxPop\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\..\native\tinyasr_bridge.exe"; DestDir: "{app}\native"; Flags: ignoreversion
Source: "..\..\dist\models\*"; DestDir: "{app}\models"; Flags: ignoreversion skipifsourcedoesntexist

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Parameters: "settings"
Name: "{group}\Uninstall {#MyAppName}"; Filename: "{uninstallexe}"
Name: "{userdesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Parameters: "settings"; Tasks: desktopicon
Name: "{userstartup}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Parameters: "--cmd start"; Tasks: autostart

[Run]
Filename: "{app}\{#MyAppExeName}"; Parameters: "--cmd start"; Description: "Start {#MyAppName} now"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "{app}\{#MyAppExeName}"; Parameters: "quit"; Flags: runhidden; RunOnceId: "StopVoxPop"
