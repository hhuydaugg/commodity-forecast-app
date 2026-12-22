; Trình cài đặt. Chạy bằng packaging/build.ps1 sau khi PyInstaller xong.
#define Version "2.1.0"

[Setup]
AppId={{6E0C3A52-7B0F-4B7E-9E57-2D8B61A4C9F1}
AppName=Giá hàng hoá
AppVersion={#Version}
AppVerName=Giá hàng hoá {#Version}
DefaultDirName={localappdata}\Programs\GiaHangHoa
DisableDirPage=no
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.18362
AppMutex=GiaHangHoa
CloseApplications=yes
WizardStyle=modern
SetupIconFile=..\assets\icon.ico
UninstallDisplayIcon={app}\GiaHangHoa.exe
VersionInfoVersion={#Version}
OutputDir=dist
; Không kèm số phiên bản để link tải trong README luôn trỏ tới bản mới nhất.
OutputBaseFilename=GiaHangHoa-cai-dat
Compression=lzma2/normal
LZMANumBlockThreads=2
SolidCompression=no

[Languages]
Name: vi; MessagesFile: Vietnamese.isl

[Tasks]
Name: desktopicon; Description: "Tạo biểu tượng trên màn hình nền"

[InstallDelete]
; Bản cũ có thể để lại thư viện không còn dùng. Dữ liệu người dùng nằm ở {app}\du-lieu nên không bị đụng tới.
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "dist\GiaHangHoa\*"; DestDir: "{app}"; Excludes: "\du-lieu,model.bin"; Flags: recursesubdirs ignoreversion
Source: "dist\GiaHangHoa\_internal\assets\chronos3\model.bin"; DestDir: "{app}\_internal\assets\chronos3"; Flags: ignoreversion nocompression skipifsourcedoesntexist

[Icons]
Name: "{autoprograms}\Giá hàng hoá"; Filename: "{app}\GiaHangHoa.exe"
Name: "{autodesktop}\Giá hàng hoá"; Filename: "{app}\GiaHangHoa.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\GiaHangHoa.exe"; Description: "Mở Giá hàng hoá"; Flags: nowait postinstall skipifsilent
