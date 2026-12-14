; Inno Setup script of the Windows installer (built by build.py, which passes AppVersion and the paths).
; Installs for the current user only (no administrator rights), in %LOCALAPPDATA%\Programs\Bankparse.
; The data (%LOCALAPPDATA%\Bankparse or the folder chosen in the app) is never touched by an update or an uninstall.

#ifndef AppVersion
  #error AppVersion is required: use build.py
#endif

[Setup]
AppId={{6F0D5B2A-8C4E-4E7B-9A51-2B7C3D9E1F40}
AppName=Bankparse
AppVersion={#AppVersion}
AppVerName=Bankparse {#AppVersion}
AppPublisher=bankparse
DefaultDirName={localappdata}\Programs\Bankparse
DefaultGroupName=Bankparse
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir={#OutputDir}
OutputBaseFilename=Bankparse-Setup-{#AppVersion}
SetupIconFile={#IconFile}
UninstallDisplayIcon={app}\Bankparse.exe
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes

[Languages]
Name: "french"; MessagesFile: "compiler:Languages\French.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
; An update replaces the program files: delete the previous ones first so no stale module is left behind.
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[InstallDelete]
Type: filesandordirs; Name: "{app}\_internal"

[Icons]
Name: "{group}\Bankparse"; Filename: "{app}\Bankparse.exe"
Name: "{userdesktop}\Bankparse"; Filename: "{app}\Bankparse.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\Bankparse.exe"; Description: "{cm:LaunchProgram,Bankparse}"; Flags: nowait postinstall skipifsilent
