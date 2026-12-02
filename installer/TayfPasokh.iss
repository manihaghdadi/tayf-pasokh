; Installer for the Windows bundle produced by PyInstaller (dist\TayfPasokh).
; Build from the repository root:
;   "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" /DAppVersion=2.3.0 installer\TayfPasokh.iss
; The CI release job does exactly that and attaches the setup.exe to the release.

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

#define AppName "طیف‌پاسخ"
#define AppPublisher "Mani Haghdadi"
#define AppExe "TayfPasokh.exe"

[Setup]
AppId={{9C4E2B57-6A1D-4D2C-9F0B-5E77A1C3D2B4}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher={#AppPublisher}
DefaultDirName={autopf}\TayfPasokh
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
OutputDir=Output
OutputBaseFilename=tayf-pasokh-{#AppVersion}-setup
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
; Per-user installation, so Windows does not ask for administrator rights.
PrivilegesRequired=lowest
UninstallDisplayIcon={app}\{#AppExe}
MinVersion=10.0

[Tasks]
Name: "desktopicon"; Description: "ساخت میان‌بر روی دسکتاپ"; GroupDescription: "میان‌برها:"

[Files]
Source: "..\dist\TayfPasokh\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; Description: "اجرای {#AppName}"; Flags: nowait postinstall skipifsilent
