; Build with ISCC 7 from the unpacked setup source archive.
[Setup]
AppId=dev.getred.red-k1
AppName=Red K1
AppVersion=0.1.0
AppPublisher=Red K1
DefaultDirName={localappdata}\Programs\Red K1
PrivilegesRequired=lowest
SetupArchitecture=x64
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=.
OutputBaseFilename=red-k1-desktop-x86_64-pc-windows-gnu-setup
SetupIconFile=RedK1.ico
UninstallDisplayIcon={app}\red-k1-desktop.exe
ChangesAssociations=yes
Compression=lzma2
SolidCompression=yes

[Files]
Source: "app\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; Flags: unchecked

[Icons]
Name: "{userprograms}\Red K1"; Filename: "{app}\red-k1-desktop.exe"; WorkingDir: "{userdocs}"
Name: "{userdesktop}\Red K1"; Filename: "{app}\red-k1-desktop.exe"; WorkingDir: "{userdocs}"; Tasks: desktopicon

[Registry]
; Offer the editor in Open With. Windows and the user choose the default.
Root: HKCU; Subkey: "Software\Classes\Applications\red-k1-desktop.exe"; ValueType: string; ValueName: "FriendlyAppName"; ValueData: "Red K1"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\Applications\red-k1-desktop.exe\shell\open\command"; ValueType: string; ValueData: """{app}\red-k1-desktop.exe"" -- ""%1"""
Root: HKCU; Subkey: "Software\Classes\RedK1.Text"; ValueType: string; ValueData: "Text Document"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\RedK1.Text\DefaultIcon"; ValueType: string; ValueData: """{app}\red-k1-desktop.exe"",0"
Root: HKCU; Subkey: "Software\Classes\RedK1.Text\shell\open\command"; ValueType: string; ValueData: """{app}\red-k1-desktop.exe"" -- ""%1"""
Root: HKCU; Subkey: "Software\Classes\.txt\OpenWithProgids"; ValueType: string; ValueName: "RedK1.Text"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\RedK1\Capabilities"; ValueType: string; ValueName: "ApplicationName"; ValueData: "Red K1"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\RedK1\Capabilities"; ValueType: string; ValueName: "ApplicationDescription"; ValueData: "Open and edit text files with Red K1."
Root: HKCU; Subkey: "Software\RedK1\Capabilities"; ValueType: string; ValueName: "ApplicationIcon"; ValueData: """{app}\red-k1-desktop.exe"",0"
Root: HKCU; Subkey: "Software\RedK1\Capabilities\FileAssociations"; ValueType: string; ValueName: ".txt"; ValueData: "RedK1.Text"
Root: HKCU; Subkey: "Software\RegisteredApplications"; ValueType: string; ValueName: "Red K1"; ValueData: "Software\RedK1\Capabilities"; Flags: uninsdeletevalue

[Run]
Filename: "{app}\red-k1-desktop.exe"; WorkingDir: "{userdocs}"; Flags: nowait; Check: RestartRequested

[Code]
function OpenProcess(Access: Cardinal; Inherit: Boolean; PID: Cardinal): THandle;
  external 'OpenProcess@kernel32.dll stdcall';
function WaitForSingleObject(Process: THandle; Timeout: Cardinal): Cardinal;
  external 'WaitForSingleObject@kernel32.dll stdcall';
function CloseHandle(Process: THandle): Boolean;
  external 'CloseHandle@kernel32.dll stdcall';

function RestartRequested: Boolean;
begin
  Result := ExpandConstant('{param:REVIDERESTART|0}') = '1';
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  PID: Integer;
  Parent: THandle;
begin
  Result := '';
  PID := StrToIntDef(ExpandConstant('{param:REVIDEPID|0}'), 0);
  if PID <= 0 then Exit;
  Parent := OpenProcess($00100000, False, PID);
  if Parent = 0 then Exit;
  if WaitForSingleObject(Parent, 30000) <> 0 then
    Result := 'Red K1 is still running.';
  CloseHandle(Parent);
end;
