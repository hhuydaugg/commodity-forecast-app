"""Những gì người dùng tạo ra: báo cáo, hỏi đáp, mặt hàng tự thêm, file giá. Lưu trên đĩa, mở lại app vẫn còn.

Mỗi mục là một file riêng trong USER_DIR/saved/<loại>/, nên hỏng một file không mất phần còn lại.
"""

import json
import logging
from datetime import datetime
from functools import cache
from threading import RLock

import pandas as pd
from pydantic import BaseModel

from config import USER_DIR

KINDS = ("news", "companies", "chats", "custom_commodities", "custom_enterprises", "uploads", "customers")
SAVED_DIR = USER_DIR / "saved"
_lock = RLock()


@cache
def items(kind: str) -> dict:
    """Mọi mục của một loại, đọc từ đĩa ở lần gọi đầu."""
    found = {}
    for file in sorted((SAVED_DIR / kind).glob("*.*")):
        if file.name.endswith("~"):
            continue  # bản ghi dở
        try:
            found[file.stem] = _read(kind, file)
        except (ValueError, OSError, KeyError):
            logging.exception("Không đọc được %s, bỏ qua.", file)
    return found


def save(kind: str, key: str, value) -> None:
    folder = SAVED_DIR / kind
    with _lock:
        folder.mkdir(parents=True, exist_ok=True)
        file = folder / f"{key}.{'csv' if kind == 'uploads' else 'json'}"
        draft = file.with_name(file.name + ".tmp~")  # ghi xong mới đổi tên, mất điện giữa chừng không hỏng bản cũ
        if kind == "uploads":
            value.to_csv(draft, index=False)
        else:
            draft.write_text(json.dumps(value, ensure_ascii=False, default=_plain), encoding="utf-8")
        draft.replace(file)
        items(kind)[key] = value


def remove(kind: str, key: str) -> None:
    with _lock:
        items(kind).pop(key, None)
        for file in (SAVED_DIR / kind).glob(f"{key}.*"):
            file.unlink()


def _plain(value):
    if isinstance(value, BaseModel):
        return value.model_dump()
    if isinstance(value, datetime):
        return value.isoformat()
    raise TypeError(type(value).__name__)


def _read(kind: str, file):
    if kind == "uploads":
        return pd.read_csv(file, parse_dates=["date"])
    value = json.loads(file.read_text(encoding="utf-8"))
    if kind in ("news", "companies"):
        from agents.analysis_agent import IndustryReport
        from agents.news_agent import NewsReport

        value["time"] = datetime.fromisoformat(value["time"])
        if value["report"]:
            value["report"] = (NewsReport if kind == "news" else IndustryReport).model_validate(value["report"])
    return value
