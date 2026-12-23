#define MyAppName "ALAMIN SCREEN TEXT COPIER"
#define MyAppVersion "1.0.0"
#define MyAppPublisher "Mr. Alamin"
#define MyAppExeName "ALAMIN_SCREEN_TEXT_COPIER.exe"

[Setup]
AppId={{A7C8A8A0-5E55-4E4F-9F7D-0123456789AB}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={autopf}\Alamin Screen Text Copier
DefaultGroupName={#MyAppName}
OutputDir=..\release
OutputBaseFilename=ALAMIN_SCREEN_TEXT_COPIER_Setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesInstallIn64BitMode=x64
PrivilegesRequired=lowest
UninstallDisplayIcon={app}\{#MyAppExeName}

[Files]
Source: "..\dist\ALAMIN_SCREEN_TEXT_COPIER.exe"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Additional icons:"

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Launch {#MyAppName}"; Flags: postinstall nowait skipifsilent
