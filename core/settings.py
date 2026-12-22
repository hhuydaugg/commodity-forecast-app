"""Khoá API và lựa chọn của người dùng trên máy này."""

import base64
import ctypes
import json
import os
from ctypes import wintypes

import requests

from config import FIRECRAWL_KEY, LLM_PROVIDERS, USER_DIR

KEYS_FILE = USER_DIR / "keys.json"
SETTINGS_FILE = USER_DIR / "settings.json"
KEY_NAMES = {**{p["key"]: p["label"] for p in LLM_PROVIDERS.values()}, FIRECRAWL_KEY: "Firecrawl"}


def api_key(env_name: str) -> str:
    """Khoá người dùng nhập trong app được ưu tiên hơn khoá trong .env."""
    sealed = _read(KEYS_FILE).get(env_name)
    if sealed:
        try:
            return unseal(sealed)
        except (OSError, ValueError):
            pass  # file chép từ máy khác thì Windows không giải mã được
    return os.getenv(env_name, "")


def set_api_key(env_name: str, value: str) -> None:
    """Lưu khoá, mã hoá bằng Windows để chỉ tài khoản này trên máy này đọc được. Để trống là xoá."""
    keys = _read(KEYS_FILE)
    keys.pop(env_name, None)
    if value.strip():
        keys[env_name] = seal(value.strip())
    _write(KEYS_FILE, keys)


def seal(text: str) -> str:
    """Mã hoá bằng Windows để chỉ tài khoản này trên máy này đọc được."""
    return base64.b64encode(_dpapi(text.encode(), protect=True)).decode()


def unseal(sealed: str) -> str:
    return _dpapi(base64.b64decode(sealed), protect=False).decode()


def check_api_key(env_name: str, value: str) -> str:
    """Gọi thử một địa chỉ miễn phí của nhà cung cấp. Trả về câu lỗi, rỗng nếu khoá dùng được."""
    url, headers = {
        "OPENAI_API_KEY": ("https://api.openai.com/v1/models", {"Authorization": f"Bearer {value}"}),
        "GEMINI_API_KEY": ("https://generativelanguage.googleapis.com/v1beta/models?pageSize=1", {"x-goog-api-key": value}),
        "FIRECRAWL_API_KEY": ("https://api.firecrawl.dev/v2/team/credit-usage", {"Authorization": f"Bearer {value}"}),
    }.get(env_name, (None, None))
    if url is None:
        return ""
    try:
        status = requests.get(url, headers=headers, timeout=20).status_code
    except (requests.RequestException, UnicodeError):
        return f"Không kết nối được {KEY_NAMES[env_name]} để thử khoá. Kiểm tra mạng rồi lưu lại."
    if status in (400, 401, 403):
        return f"{KEY_NAMES[env_name]} không nhận khoá này. Kiểm tra xem đã chép đủ chưa."
    return ""


def preference(name: str, default=None):
    return _read(SETTINGS_FILE).get(name, default)


def set_preference(name: str, value) -> None:
    _write(SETTINGS_FILE, {**_read(SETTINGS_FILE), name: value})


def current_provider() -> str | None:
    """Nhà cung cấp đang chọn, hoặc nhà cung cấp đầu tiên có khoá. None nếu chưa có khoá nào."""
    ready = [p for p, info in LLM_PROVIDERS.items() if api_key(info["key"])]
    chosen = preference("llm_provider")
    return chosen if chosen in ready else next(iter(ready), None)


def _read(file) -> dict:
    try:
        return json.loads(file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _write(file, data: dict) -> None:
    file.parent.mkdir(parents=True, exist_ok=True)
    draft = file.with_suffix(".tmp")
    draft.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    draft.replace(file)


class _Blob(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("data", ctypes.POINTER(ctypes.c_char))]


def _dpapi(raw: bytes, protect: bool) -> bytes:
    call = ctypes.windll.crypt32.CryptProtectData if protect else ctypes.windll.crypt32.CryptUnprotectData
    source, out = _Blob(len(raw), ctypes.create_string_buffer(raw, len(raw))), _Blob()
    if not call(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(out)):  # 1: không hiện hộp thoại
        raise ctypes.WinError()
    try:
        return ctypes.string_at(out.data, out.size)
    finally:
        ctypes.windll.kernel32.LocalFree(out.data)
