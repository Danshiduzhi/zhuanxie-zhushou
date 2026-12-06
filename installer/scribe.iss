; Scribe (转写助手) Windows 安装包脚本 (Inno Setup 7)
; 编译: tools\build_installer.bat  或  ISCC.exe installer\scribe.iss
;
; 是否把离线模型打进安装包:
;   ISCC.exe installer\scribe.iss        -> 完整版(含模型, 约 3.3 GB)
;   ISCC.exe installer\scribe_slim.iss   -> 精简版(约 1.1 GB, 首次转写时联网下载模型)

; 1 = 打包离线模型(完整版)  0 = 不打包(精简版)
; 精简版请用 installer\scribe_slim.iss, ISCC 的 /D 传进来是字符串, 无法直接当整数用
#ifndef WithModels
  #define WithModels 1
#endif

#define MyAppName "Scribe"
#define MyAppNameZh "转写助手"
#define MyAppVersion "2.3"
#define MyAppPublisher "旦史独支"
#define MyAppExeName "Scribe.exe"
#define AppId "{{5F3B9C21-7E4A-4C8B-9D16-2A8E6F0B7C34}"
#define DistDir "..\dist\Scribe"

#if WithModels
  #define SetupSuffix ""
#else
  #define SetupSuffix "-slim"
#endif

[Setup]
AppId={#AppId}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={localappdata}\Programs\Scribe
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
; 装到用户目录, 不需要管理员权限
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=Scribe_Setup_{#MyAppVersion}{#SetupSuffix}
Compression=lzma2/fast
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
UninstallDisplayIcon={app}\{#MyAppExeName}
UninstallDisplayName={#MyAppName}
; 卸载时保留用户数据(视频/文档在 %LOCALAPPDATA%\Scribe, 不随程序删除)
SetupLogging=yes

[Languages]
; 英文为默认, 中文系统自动切换
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "chs"; MessagesFile: "compiler:Languages\ChineseSimplified.isl"

[CustomMessages]
en.CreateDesktopIcon=Create a desktop shortcut
chs.CreateDesktopIcon=创建桌面快捷方式
en.AdditionalTasks=Additional tasks:
chs.AdditionalTasks=附加任务：
en.CoreDesc=Scribe application
chs.CoreDesc=Scribe 主程序
en.ModelsDesc=Offline model large-v3 (~2.9 GB; works without network. Skip to download on first run)
chs.ModelsDesc=离线识别模型 large-v3（约 2.9 GB，装完即可断网使用；不装则首次转写时联网下载）
en.LaunchApp=Launch {#MyAppName}
chs.LaunchApp=立即启动 {#MyAppName}

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalTasks}"; Flags: checkedonce

[Components]
Name: "core"; Description: "{cm:CoreDesc}"; Types: full compact custom; Flags: fixed
#if WithModels
Name: "models"; Description: "{cm:ModelsDesc}"; Types: full
#endif

[Files]
; 主程序 + 依赖 + 前端 + ffmpeg
Source: "{#DistDir}\*"; DestDir: "{app}"; Excludes: "models\*, *.pyc, __pycache__, 01_视频\*, 02_音频\*, 03_转写\*, 04_文档\*, data\*, logs\*, config.json, app.url, portable.flag"; Flags: ignoreversion recursesubdirs createallsubdirs; Components: core
; 识别模型(可选组件)
#if WithModels
Source: "{#DistDir}\models\*"; DestDir: "{app}\models"; Flags: ignoreversion recursesubdirs createallsubdirs skipifsourcedoesntexist; Components: models
#endif

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\Uninstall {#MyAppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchApp}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; 只清理程序目录内的缓存, 用户工作目录在 %LOCALAPPDATA%\Scribe, 不删
Type: filesandordirs; Name: "{app}\__pycache__"
