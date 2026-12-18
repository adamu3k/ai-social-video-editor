; Inno Setup script - built by build.py on Windows (GitHub Actions).
; Installs for the current user only: no admin rights needed.
#ifndef AppVersion
  #define AppVersion "dev"
#endif
#define AppName "AI Social Video Editor"
#define AppExe "AI Social Video Editor.exe"

[Setup]
AppId={{5B7E4C1A-6C2D-4E8B-9C11-AE51C0DE0A24}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=adamu3k
AppPublisherURL=https://github.com/adamu3k/ai-social-video-editor
DefaultDirName={localappdata}\Programs\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir={#OutputDir}
OutputBaseFilename={#OutputName}
Compression=lzma2/fast
SolidCompression=no
SetupIconFile=..\..\assets\icon.ico
UninstallDisplayIcon={app}\{#AppExe}
WizardStyle=modern
CloseApplications=yes

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Shortcuts:"

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{group}\Uninstall {#AppName}"; Filename: "{uninstallexe}"
Name: "{userdesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; Description: "Open {#AppName} now"; Flags: nowait postinstall skipifsilent
