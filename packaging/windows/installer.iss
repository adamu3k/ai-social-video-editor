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
WizardImageFile=wizard.bmp
WizardSmallImageFile=wizard_small.bmp
WizardImageStretch=yes
AppVerName={#AppName} {#AppVersion}
AppSupportURL=https://github.com/adamu3k/ai-social-video-editor/issues
AppUpdatesURL=https://github.com/adamu3k/ai-social-video-editor/releases
AppComments=Short clips, captions, music, logo, end screen and AI voiceovers from one video
UninstallDisplayName={#AppName}
CloseApplications=yes
ShowLanguageDialog=no

[Messages]
WelcomeLabel1=Welcome to {#AppName}
WelcomeLabel2=This installs {#AppName} {#AppVersion} on your computer.%n%nTurn one video into a full video and short clips for TikTok, Reels, Shorts, YouTube, Facebook and more - with the best moments found for you (gameplay, church services), captions, music, your logo, an end screen and an AI voiceover. You approve every post.%n%nNo administrator rights are needed.
FinishedLabel=All done. {#AppName} is installed.%n%nThe AI models (about 0.6 GB) download inside the app, so keep the internet on. More languages are in Settings.

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Shortcuts:"
Name: "models"; Description: "Download the AI models when the app opens (about 0.6 GB, speech to text and voices)"; GroupDescription: "AI models:"

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{group}\{#AppName} (server - use it from other devices)"; Filename: "{app}\{#AppExe}"; Parameters: "--server --open"; Comment: "Runs the app as a web server with an API: open it from any browser on your network"
Name: "{group}\Uninstall {#AppName}"; Filename: "{uninstallexe}"
Name: "{userdesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; Description: "Open {#AppName} now"; Flags: nowait postinstall skipifsilent; Tasks: not models
Filename: "{app}\{#AppExe}"; Parameters: "--get-models"; Description: "Open {#AppName} and download the AI models"; Flags: nowait postinstall skipifsilent; Tasks: models
; after a one-click update (silent install) open the app again by itself
Filename: "{app}\{#AppExe}"; Flags: nowait skipifnotsilent
