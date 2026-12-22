# Đóng gói thành thư mục chứa GiaHangHoa.exe. Chạy bằng packaging/build.ps1.
from pathlib import Path

ROOT = Path(SPECPATH).parent

a = Analysis(
    [str(ROOT / "desktop.py")],
    pathex=[str(ROOT)],
    datas=[
        (str(ROOT / "web" / "dist"), "web/dist"),
        (str(ROOT / "data" / "doanh_nghiep.xlsx"), "data"),
        (str(ROOT / "assets"), "assets"),
        (str(ROOT / "packaging" / "GIAY-PHEP.txt"), "."),
    ],
    # Các thư viện này chỉ được nhắc tới trong nhánh tuỳ chọn của thư viện khác, app không dùng.
    excludes=["torch", "transformers", "matplotlib", "IPython", "tkinter", "PIL", "pytest", "sympy", "onnx"],
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, exclude_binaries=True, name="GiaHangHoa", console=False, upx=False,
          icon=str(ROOT / "assets" / "icon.ico"), version=str(ROOT / "packaging" / "version.txt"),
          manifest=str(ROOT / "packaging" / "app.manifest"))
COLLECT(exe, a.binaries, a.datas, name="GiaHangHoa", upx=False)
