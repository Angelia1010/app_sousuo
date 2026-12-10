; Inno Setup 安装包脚本（Inno Setup 6）。由 build_windows.ps1 调用：
;   ISCC.exe /DAppVersion=0.1.0 packaging\windows\installer.iss
; 输入：build\dist\MallAISearch（PyInstaller 产物）  输出：build\installer\MallAISearch-Setup-<版本>.exe

#ifndef AppVersion
  #define AppVersion "0.1.0"
#endif
#define AppName "商城AI搜索"
#define AppExe "MallAISearch.exe"
#define SrcDir "..\..\build\dist\MallAISearch"

[Setup]
AppId={{6A1F4C2E-8B7D-4E3A-9C55-2F0B1D7E9A41}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=App Sousuo
DefaultDirName={autopf}\MallAISearch
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
OutputDir=..\..\build\installer
OutputBaseFilename=MallAISearch-Setup-{#AppVersion}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
; 默认装到当前用户，无需管理员权限；安装时可选择为所有用户安装
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
UninstallDisplayIcon={app}\{#AppExe}
SetupLogging=yes

[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "创建桌面快捷方式"; GroupDescription: "快捷方式:"

[Files]
Source: "{#SrcDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExe}"; WorkingDir: "{app}"
Name: "{group}\配置大模型"; Filename: "{app}\{#AppExe}"; Parameters: "--config"; WorkingDir: "{app}"
Name: "{group}\重建商品库"; Filename: "{app}\{#AppExe}"; Parameters: "--ingest"; WorkingDir: "{app}"
Name: "{group}\卸载 {#AppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; Description: "立即启动 {#AppName}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; 用户目录 %LOCALAPPDATA%\MallAISearch 里的 .env 和数据库默认保留，重装后配置不丢
Type: filesandordirs; Name: "{app}"
