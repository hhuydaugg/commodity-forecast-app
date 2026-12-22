"""Giá lịch sử: tải từ Yahoo Finance hoặc đọc từ file người dùng tải lên."""

import io
import re
import unicodedata
from datetime import datetime
from typing import Optional

import pandas as pd
import yfinance as yf

from config import CACHE_DIR
from core.cache import ttl_cache

# Mặc định yfinance ghi bộ nhớ đệm múi giờ vào ổ hệ thống.
(CACHE_DIR / "yfinance").mkdir(parents=True, exist_ok=True)
yf.set_tz_cache_location(str(CACHE_DIR / "yfinance"))

CANNOT_OPEN = "Không mở được file này. Lưu lại thành Excel (.xlsx) không đặt mật khẩu hoặc CSV UTF-8 rồi tải lên lần nữa."
COLUMN_ALIASES = {
    "date": ("date", "ngày", "ngay", "timestamp"),
    "close": ("close", "price", "giá", "gia", "value", "đóng cửa", "giá đóng cửa", "lần cuối"),
    "open": ("open", "mở", "mở cửa"), "high": ("high", "cao", "cao nhất"), "low": ("low", "thấp", "thấp nhất"),
    "volume": ("volume", "vol.", "kl", "khối lượng"),
}


@ttl_cache(15 * 60)
def load_market(tickers: tuple[str, ...]) -> dict[str, pd.DataFrame]:
    """Tải 10 năm giá ngày cho mọi mã trong một lần gọi. Mã không có dữ liệu sẽ vắng mặt."""
    prices = _download(tickers, "10y")
    if not prices:
        raise ConnectionError("Yahoo Finance không trả dữ liệu.")
    for ticker, df in prices.items():
        _file("recent", ticker).parent.mkdir(parents=True, exist_ok=True)
        df.to_csv(_file("recent", ticker), index=False)
    return prices


def saved_market(tickers: tuple[str, ...]) -> dict[str, pd.DataFrame]:
    """Giá của lần tải gần nhất, để mở app là có ngay và vẫn xem được khi mất mạng."""
    return {t: pd.read_csv(_file("recent", t), parse_dates=["date"]) for t in tickers if _file("recent", t).exists()}


def _file(folder: str, ticker: str):
    return CACHE_DIR / folder / f"{re.sub(r'[^A-Za-z0-9]+', '_', ticker)}.csv"


def with_older_prices(ticker: str, recent: pd.DataFrame) -> pd.DataFrame:
    """Nối thêm giá cũ hơn 10 năm để huấn luyện. Phần này không đổi nên chỉ tải một lần rồi lưu trên đĩa."""
    file = _file("history", ticker)
    if file.exists():
        old = pd.read_csv(file, parse_dates=["date"])
    else:
        old = _download((ticker,), "max").get(ticker)
        if old is None:
            return recent  # tải không được thì vẫn dự báo bằng 10 năm, lần sau thử lại
        file.parent.mkdir(parents=True, exist_ok=True)
        old.to_csv(file, index=False)
    return pd.concat([old[old["date"] < recent["date"].iloc[0]], recent], ignore_index=True)


def _download(tickers: tuple[str, ...], period: str) -> dict[str, pd.DataFrame]:
    # Mặc định của yfinance là 10 giây, không đủ để tải hết lịch sử và khi đó mã bị báo nhầm là không có giá.
    raw = yf.download(list(tickers), period=period, group_by="ticker", auto_adjust=True, progress=False, timeout=60)
    prices = {}
    for ticker in tickers:
        if ticker in raw.columns.get_level_values(0):
            rows = raw[ticker].dropna(subset=["Close"])
            if len(rows):
                prices[ticker] = standardize(rows.rename_axis("date").reset_index()).drop_duplicates("date", keep="last").reset_index(drop=True)
    return prices


def read_upload(file) -> tuple[pd.DataFrame, int]:
    """Đọc CSV hoặc Excel có cột ngày và cột giá. Trả về (giá, số dòng phải bỏ vì không đọc được)."""
    sep = ","
    try:
        if file.name.lower().endswith(".csv"):
            text = decode(file.read())
            sep = max(",;\t", key=text.lstrip().splitlines()[0].count)
            df = pd.read_csv(io.StringIO(text), sep=sep, dtype=str)
        else:
            df = pd.read_excel(file)
    except Exception as e:  # mỗi thư viện đọc file ném một loại lỗi riêng
        raise ValueError(CANNOT_OPEN) from e
    out = standardize(df, semicolon=sep == ";")
    if out.empty:
        raise ValueError("Không đọc được dòng nào có đủ ngày và giá.")
    written = df[[_find_column(df, COLUMN_ALIASES[c]) for c in ("date", "close")]].notna().any(axis=1).sum()
    return out.drop_duplicates("date", keep="last").reset_index(drop=True), int(written) - len(out)


def standardize(df: pd.DataFrame, semicolon: bool = False) -> pd.DataFrame:
    """Đưa về các cột date, close và open, high, low, volume nếu có; sắp theo ngày."""
    found = {name: _find_column(df, aliases) for name, aliases in COLUMN_ALIASES.items()}
    if found["date"] is None or found["close"] is None:
        raise ValueError(
            "File cần một cột ngày (Date hoặc Ngày) và một cột giá (Close, Price hoặc Giá). "
            f"Các cột đang có: {', '.join(map(str, df.columns))}."
        )
    date, day_first = _read_dates(df[found.pop("date")])
    columns = {name: df[col] for name, col in found.items() if col is not None}
    prices = pd.concat([col for name, col in columns.items() if name != "volume"])
    decimal = _decimal_mark(prices[prices.map(_is_text)].map(_no_spaces), vietnamese=day_first or semicolon)
    out = pd.DataFrame({"date": date} | {name: _read_numbers(col, decimal) for name, col in columns.items()})
    return out.dropna(subset=["date", "close"]).sort_values("date", kind="stable").reset_index(drop=True)


def decode(raw: bytes) -> str:
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16")
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("cp1258")  # Excel tiếng Việt khi lưu CSV không chọn UTF-8


def _read_dates(raw: pd.Series) -> tuple[pd.Series, bool]:
    """Trả về (ngày, có phải file viết ngày trước tháng). Không phân biệt được thì từ chối thay vì đoán."""
    if pd.api.types.is_datetime64_any_dtype(raw):
        return raw.dt.tz_localize(None), False
    parts = raw.astype("string").str.strip().str.extract(r"^(\d{1,2})[/.\-](\d{1,2})[/.\-]\d{2}")[raw.map(_is_text)].dropna().astype(int)
    if len(parts) and raw.map(lambda v: isinstance(v, datetime)).any():
        # Excel kiểu Mỹ đổi 05/01 thành ngày 1/5 nhưng để nguyên 13/01 thành chữ, nên các ô ngày đã bị đảo.
        raise ValueError("Cột ngày có ô là ngày, có ô là chữ nên có thể ngày và tháng đã bị đảo. Trong Excel, định dạng lại cả cột thành ngày/tháng/năm rồi tải lên lần nữa.")
    day_over, month_over = (parts[0] > 12).any(), (parts[1] > 12).any()
    if day_over and month_over:
        raise ValueError("Cột ngày có dòng viết ngày/tháng, có dòng viết tháng/ngày. Sửa về cùng một kiểu rồi tải lên lần nữa.")
    day_first = len(parts) > 0 and not month_over
    return pd.to_datetime(raw, format="mixed", dayfirst=day_first, errors="coerce"), day_first


def _is_text(v) -> bool:
    return isinstance(v, str)


def _no_spaces(v: str) -> str:
    return re.sub(r"\s", "", v)


def _decimal_mark(texts: pd.Series, vietnamese: bool) -> str:
    """Dấu phần lẻ dùng trong cả file. Chỉ khi mọi số đều kiểu 52.000 mới phải dựa vào `vietnamese`."""
    for decimal, thousands in ((",", "."), (".", ",")):
        d, t = re.escape(decimal), re.escape(thousands)
        # Có số không thể hiểu cách khác: 1234,5 hoặc 0,884 hoặc 1.234,5 hoặc 1.234.567.
        sure = rf"-?(?:\d*{d}(?!\d{{3}}$)\d+|(?:0|\d{{4,}}){d}\d+|\d{{1,3}}(?:{t}\d{{3}})+{d}\d+|\d{{1,3}}(?:{t}\d{{3}}){{2,}})"
        if texts.map(lambda v: re.fullmatch(sure, v) is not None).any():
            return decimal
    return "," if vietnamese else "."


def to_numbers(raw: pd.Series, vietnamese: bool) -> pd.Series:
    """Đọc một cột số lẫn chữ; không đọc được thì là NaN."""
    return _read_numbers(raw, _decimal_mark(raw[raw.map(_is_text)].map(_no_spaces), vietnamese))


def _read_numbers(raw: pd.Series, decimal: str) -> pd.Series:
    if pd.api.types.is_numeric_dtype(raw):
        return raw
    d, t = re.escape(decimal), re.escape("." if decimal == "," else ",")
    number = re.compile(rf"-?(?:\d+|\d{{1,3}}(?:{t}\d{{3}})+)(?:{d}\d+)?")

    def read(v):
        if not _is_text(v):
            return v
        v = _no_spaces(v)
        return float(re.sub(t, "", v).replace(decimal, ".")) if number.fullmatch(v) else None

    return pd.to_numeric(raw.map(read), errors="coerce")


def _find_column(df: pd.DataFrame, aliases: tuple[str, ...]) -> Optional[str]:
    names = {unicodedata.normalize("NFC", str(c)).strip().lower(): c for c in df.columns}
    return next((names[a] for a in aliases if a in names), None)
