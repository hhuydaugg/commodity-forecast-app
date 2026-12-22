# Tạo trình cài đặt: packaging\dist\GiaHangHoa-<phiên bản>-cai-dat.exe
# Cần Node 22, môi trường .venv như trong README, và assets\chronos3 (tạo bằng packaging\export_model.py; thiếu thì app chạy với ba mô hình nhẹ).
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot)
function Step($name, [scriptblock]$run) { Write-Host "== $name"; & $run; if ($LASTEXITCODE) { throw "$name bị lỗi, mã $LASTEXITCODE" } }

$python = '.venv\Scripts\python.exe'
Step 'Chạy test' { & $python -m pytest -q }
Step 'Dựng giao diện' { npm --prefix web ci; if (-not $LASTEXITCODE) { npm --prefix web run build } }
Step 'Đóng gói' { & $python -m PyInstaller packaging\app.spec --noconfirm --distpath packaging\dist --workpath packaging\build }
Step 'Lấy Inno Setup' { npm install --prefix packaging\tools innosetup@6.4.1 }
Step 'Tạo trình cài đặt' { & packaging\tools\node_modules\innosetup\bin\ISCC.exe /Q packaging\installer.iss }
Get-ChildItem packaging\dist\*-cai-dat.exe
