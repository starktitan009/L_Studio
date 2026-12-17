; Inno Setup script for Lawlite Studio. Build with:  iscc /DAppVersion=9.2.1 build\installer.iss
#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
[Setup]
AppId={{8F1C2B7A-4D3E-4C55-9A21-6E0B5D9C1A77}
AppName=Lawlite Studio
AppVersion={#AppVersion}
AppPublisher=Batna Lohith
AppPublisherURL=https://github.com/starktitan009/L_Studio
AppSupportURL=https://github.com/starktitan009/L_Studio/issues
DefaultDirName={autopf}\Lawlite Studio
DefaultGroupName=Lawlite Studio
OutputDir=..\dist
OutputBaseFilename=LawliteStudio-Setup-{#AppVersion}
SetupIconFile=..\app\assets\icon.ico
UninstallDisplayIcon={app}\LawliteStudio.exe
LicenseFile=..\LICENSE
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=lowest
ArchitecturesInstallIn64BitMode=x64compatible
[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; Flags: unchecked
[Files]
Source: "..\dist\LawliteStudio\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion
[Icons]
Name: "{group}\Lawlite Studio"; Filename: "{app}\LawliteStudio.exe"
Name: "{autodesktop}\Lawlite Studio"; Filename: "{app}\LawliteStudio.exe"; Tasks: desktopicon
[Run]
Filename: "{app}\LawliteStudio.exe"; Description: "Launch Lawlite Studio"; Flags: nowait postinstall skipifsilent
