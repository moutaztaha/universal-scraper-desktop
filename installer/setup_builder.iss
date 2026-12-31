; Script generated for UniversalScraper Windows Installer
#define MyAppName "UniversalScraper"
#define MyAppVersion "1.0.0"
#define MyAppPublisher "UniversalScraper"
#define MyAppExeName "UniversalScraper.exe"

[Setup]
AppId={{E1B67981-81A2-402F-83C1-4D54497B94B2}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
AllowNoIcons=yes
OutputDir=..\dist_installer
OutputBaseFilename=UniversalScraperSetup
Compression=lzma
SolidCompression=yes
WizardStyle=modern

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "..\dist\UniversalScraper\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
; Note: User credentials, .env, and local database are created dynamically in %LOCALAPPDATA% and never bundled.

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\{cm:UninstallProgram,{#MyAppName}}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent
