; Per-user Inno Setup 6 installer script for Redseal (no Admin/UAC required)
#define AppName "Redseal"
#define AppVersion "1.0.0"
#define AppPublisher "Redseal"
#define AppExeName "Redseal.exe"

[Setup]
AppId={{8C3A4E12-6F91-4B7A-9D5E-2A1B7C4E9F01}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher={#AppPublisher}
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
DisableProgramGroupPage=yes
ChangesAssociations=yes
OutputDir=..\release
OutputBaseFilename=Redseal-{#AppVersion}-Setup
SetupIconFile=redseal.ico
UninstallDisplayIcon={app}\{#AppExeName}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"
Name: "associate"; Description: "Associate .pvlt vault files with {#AppName}"; GroupDescription: "File associations:"

[Files]
Source: "..\dist\Redseal\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExeName}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExeName}"; Tasks: desktopicon

[Registry]
; Per-user .pvlt association under HKCU (zero admin rights needed)
Root: HKA; Subkey: "Software\Classes\.pvlt"; ValueType: string; ValueName: ""; ValueData: "Redseal.VaultFile"; Flags: uninsdeletevalue; Tasks: associate
Root: HKA; Subkey: "Software\Classes\Redseal.VaultFile"; ValueType: string; ValueName: ""; ValueData: "Redseal Encrypted Vault"; Flags: uninsdeletekey; Tasks: associate
Root: HKA; Subkey: "Software\Classes\Redseal.VaultFile\DefaultIcon"; ValueType: string; ValueName: ""; ValueData: "{app}\{#AppExeName},0"; Tasks: associate
Root: HKA; Subkey: "Software\Classes\Redseal.VaultFile\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#AppExeName}"" ""%1"""; Tasks: associate

[Run]
Filename: "{app}\{#AppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(AppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent
