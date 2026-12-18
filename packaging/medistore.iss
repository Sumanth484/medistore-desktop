#define AppName "Medistore"
#define AppVersion "0.1.0"
#define AppPublisher "Medistore"

[Setup]
AppId={{C7B50416-CE84-4AF7-B16B-54D1AC05C743}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher={#AppPublisher}
DefaultDirName={autopf}\Medistore
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
ArchitecturesAllowed=x64
ArchitecturesInstallIn64BitMode=x64
PrivilegesRequired=admin
OutputDir=output
OutputBaseFilename=MedistoreSetup-{#AppVersion}
UninstallDisplayIcon={app}\Medistore.exe
WizardStyle=modern
LicenseFile=..\LICENSE
CloseApplications=yes
RestartApplications=no
Uninstallable=yes

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Additional icons:"; Flags: unchecked

[Files]
Source: "build\desktop\Medistore\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "build\backend\MedistoreBackend\*"; DestDir: "{app}\backend\MedistoreBackend"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\frontend\dist\*"; DestDir: "{app}\frontend\dist"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\Medistore.exe"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\Medistore.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\Medistore.exe"; Description: "Launch {#AppName}"; Flags: postinstall nowait skipifsilent