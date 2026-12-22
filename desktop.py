"""Mở ứng dụng trong một cửa sổ Windows. `python desktop.py --port 8517` thì chỉ chạy phần lõi để xem bằng trình duyệt."""

import ctypes
import os
import sys

# Đặt trước khi nạp numpy: chừa phần lớn CPU cho việc khác, máy yếu không bị treo khi huấn luyện.
for name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(name, str(max(1, min(4, (os.cpu_count() or 2) // 4))))

import logging
import secrets
import socket
import threading
import webbrowser
import winreg
from logging.handlers import RotatingFileHandler

import psutil

from config import APP_DIR, APP_NAME, USER_DIR


def main() -> None:
    USER_DIR.mkdir(parents=True, exist_ok=True)
    log = RotatingFileHandler(USER_DIR / "nhat-ky.log", maxBytes=1_000_000, backupCount=1, encoding="utf-8")
    logging.basicConfig(handlers=[log], level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)

    if "--port" in sys.argv:
        port, token = int(sys.argv[sys.argv.index("--port") + 1]), "xem-thu"
        print(f"http://127.0.0.1:{port}/open/{token}")
        serve(listen(port), token)
        return
    if already_open():
        return

    listener, token = listen(0), secrets.token_urlsafe(32)
    threading.Thread(target=serve, args=(listener, token), daemon=True).start()
    show(f"http://127.0.0.1:{listener.getsockname()[1]}/open/{token}")


def listen(port: int) -> socket.socket:
    sock = socket.socket()
    sock.bind(("127.0.0.1", port))  # máy khác trong mạng không gọi được
    sock.listen()
    return sock


def serve(listener: socket.socket, token: str) -> None:
    import uvicorn

    from server import create_app

    uvicorn.Server(uvicorn.Config(create_app(token), log_config=None, access_log=False)).run(sockets=[listener])


def show(url: str) -> None:
    if not has_webview2():
        webbrowser.open(url)
        # Không có cửa sổ riêng thì hộp thoại này là chỗ để tắt app.
        ctypes.windll.user32.MessageBoxW(None, "Máy chưa có Microsoft Edge WebView2 nên app đang mở trong trình duyệt.\n\nBấm OK để tắt app.", APP_NAME, 0x40)
        return

    import webview

    webview.settings["ALLOW_DOWNLOADS"] = True
    webview.create_window(APP_NAME, url, width=1360, height=880, min_size=(900, 620), text_select=True, zoomable=True)
    webview.start(gui="edgechromium", private_mode=False, storage_path=str(USER_DIR / "webview"), icon=str(APP_DIR / "assets" / "icon.ico"))


def has_webview2() -> bool:
    client = r"Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"
    for root, folder in ((winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node"), (winreg.HKEY_LOCAL_MACHINE, "SOFTWARE"), (winreg.HKEY_CURRENT_USER, "Software")):
        try:
            with winreg.OpenKey(root, f"{folder}\\{client}") as key:
                if winreg.QueryValueEx(key, "pv")[0] not in ("", "0.0.0.0"):
                    return True
        except OSError:
            continue
    return False


def already_open() -> bool:
    """App đang chạy thì đưa cửa sổ cũ lên trước, tránh hai bản cùng ghi một thư mục dữ liệu."""
    user32, kernel32 = ctypes.windll.user32, ctypes.WinDLL("kernel32", use_last_error=True)
    already_open.handle = kernel32.CreateMutexW(None, False, "GiaHangHoa")
    if ctypes.get_last_error() != 183:  # ERROR_ALREADY_EXISTS
        return False
    if window := user32.FindWindowW(None, APP_NAME):
        user32.ShowWindow(window, 9)
        user32.SetForegroundWindow(window)
    return True


if __name__ == "__main__":
    main()
