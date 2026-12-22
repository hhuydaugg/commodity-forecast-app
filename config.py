"""Cấu hình chung: danh mục mặt hàng, nguồn giá, mô hình ngôn ngữ và khoá API (đọc từ .env)."""

import os
import sys
from pathlib import Path

from dotenv import load_dotenv

APP_NAME = "Giá hàng hoá"
VERSION = "2.0.0"
APP_DIR = Path(__file__).parent  # file đi kèm app; trong bản đóng gói cũng là thư mục chứa mã
DATA_DIR = APP_DIR / "data"


def _user_dir() -> Path:
    """Nơi ghi dữ liệu: cạnh file exe để người dùng chọn được ổ đĩa lúc cài, hoặc hồ sơ Windows nếu không ghi được ở đó."""
    if not getattr(sys, "frozen", False):
        return APP_DIR / ".cache"
    beside = Path(sys.executable).parent / "du-lieu"
    try:
        beside.mkdir(exist_ok=True)
        (beside / ".thu").write_text("")
        (beside / ".thu").unlink()
        return beside
    except OSError:
        return Path(os.environ["LOCALAPPDATA"]) / "GiaHangHoa"


USER_DIR = _user_dir()
CACHE_DIR = USER_DIR / "cache"  # xoá đi thì app tự tải và tính lại

load_dotenv(APP_DIR / ".env")

# `unit` là đơn vị sàn niêm yết (nhiều mã nông sản
# tính bằng cent). `contract` nói rõ giá đang xem là hợp đồng nào, vì có mã chỉ là giá tham chiếu gần nhất.
COMMODITY_MAP = {
    "steel": {
        "name": "Thép HRC", "name_en": "Hot-rolled coil steel", "unit": "USD/short ton",
        "yahoo": "HRC=F", "tv_symbol": "HC1!", "contract": "Thép cuộn cán nóng Mỹ, CME",
    },
    "crude_oil": {
        "name": "Dầu (dầu thô)", "name_en": "Crude oil", "unit": "USD/thùng",
        "yahoo": "CL=F", "tv_symbol": "CL1!", "contract": "Dầu WTI, NYMEX",
    },
    "gas": {
        "name": "Xăng RBOB", "name_en": "RBOB gasoline", "unit": "USD/gallon",
        "yahoo": "RB=F", "tv_symbol": "RB1!", "contract": "Xăng RBOB, NYMEX",
    },
    "pork": {
        "name": "Thịt heo", "name_en": "Lean hogs pork", "unit": "cent/lb",
        "yahoo": "HE=F", "tv_symbol": "PRK1!", "contract": "Heo nạc Mỹ, CME. Không phải giá heo hơi Việt Nam",
    },
    "coffee": {
        "name": "Cà phê Robusta", "name_en": "Robusta coffee", "unit": "cent/lb",
        "yahoo": "KC=F", "tv_symbol": "RC1!", "contract": "Cà phê Arabica, ICE. Chưa có nguồn giá Robusta miễn phí",
    },
    "rubber": {
        "name": "Cao su", "name_en": "Natural rubber", "unit": "",
        "yahoo": None, "tv_symbol": "RU1!", "contract": "",
    },
    "pvc": {
        "name": "Nhựa (PVC)", "name_en": "PVC resin", "unit": "",
        "yahoo": None, "tv_symbol": None, "contract": "",
    },
    "urea": {
        "name": "Phân bón (UREA)", "name_en": "Urea fertilizer", "unit": "USD/short ton",
        "yahoo": "UFV=F", "tv_symbol": "UR1!", "contract": "Urê hạt FOB vịnh Mexico, CME",
    },
    "milk": {
        "name": "Sữa (nguyên liệu)", "name_en": "Milk dairy", "unit": "USD/cwt",
        "yahoo": "DC=F", "tv_symbol": "WMP1!", "contract": "Sữa Class III Mỹ, CME. Không phải bột sữa nguyên kem",
    },
    "corn": {
        "name": "Ngô", "name_en": "Corn", "unit": "cent/giạ",
        "yahoo": "ZC=F", "tv_symbol": "ZC1!", "contract": "Ngô, CBOT",
    },
    "sugar": {
        "name": "Đường", "name_en": "Sugar", "unit": "cent/lb",
        "yahoo": "SB=F", "tv_symbol": "W1!", "contract": "Đường thô số 11, ICE",
    },
    "cotton": {
        "name": "Cotton", "name_en": "Cotton", "unit": "cent/lb",
        "yahoo": "CT=F", "tv_symbol": "CF1!", "contract": "Bông số 2, ICE",
    },
}

# Số ngày giao dịch -> nhãn trên giao diện. Mỗi mốc phải có trong models.forecast.ANCHORS.
HORIZONS = {5: "1 tuần", 10: "2 tuần", 20: "1 tháng", 60: "3 tháng"}

# Mô hình ngôn ngữ của từng nhà cung cấp; đổi bằng biến môi trường, không cần sửa mã.
# Có nhiều khoá thì dùng nhà cung cấp đứng trước, trừ khi người dùng chọn khác trong Cài đặt.
LLM_PROVIDERS = {
    "openai": {"label": "OpenAI", "key": "OPENAI_API_KEY", "model": os.getenv("OPENAI_MODEL", "gpt-6.1-terra")},
    "gemini": {"label": "Google Gemini", "key": "GEMINI_API_KEY", "model": os.getenv("GEMINI_MODEL", "gemini-3.8-flash")},
    "qwen": {"label": "Qwen", "key": "QWEN_API_KEY", "model": os.getenv("QWEN_MODEL", "qwen3.7-plus")},
}
QWEN_BASE_URL = os.getenv("QWEN_BASE_URL", "https://dashscope-intl.aliyuncs.com/compatible-mode/v1")

FIRECRAWL_KEY = "FIRECRAWL_API_KEY"
