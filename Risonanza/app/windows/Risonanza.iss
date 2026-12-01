; Installer Windows di Risonanza (Inno Setup 6). Lo usa build.py: iscc /DVersion=... /DSrc=... /DIcon=... /DOutDir=...
#ifndef Version
  #define Version "1.0.0"
#endif
[Setup]
AppId={{8C3A51E2-7F4D-4B19-A0E6-5D2C9B7E1F43}
AppName=Risonanza
AppVersion={#Version}
AppPublisher=ProgettiQlc
DefaultDirName={autopf}\Risonanza
DefaultGroupName=Risonanza
OutputDir={#OutDir}
OutputBaseFilename=Risonanza-{#Version}-Windows-Setup
SetupIconFile={#Icon}
UninstallDisplayIcon={app}\Risonanza.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "it"; MessagesFile: "compiler:Languages\Italian.isl"

[Tasks]
Name: "desktopicon"; Description: "Icona sul desktop"; GroupDescription: "Collegamenti:"

[Files]
Source: "{#Src}\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{group}\Risonanza"; Filename: "{app}\Risonanza.exe"
Name: "{autodesktop}\Risonanza"; Filename: "{app}\Risonanza.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\Risonanza.exe"; Description: "Avvia Risonanza"; Flags: nowait postinstall skipifsilent
