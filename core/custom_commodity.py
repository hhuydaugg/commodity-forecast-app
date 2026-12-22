"""Danh mục đang dùng: mặt hàng có sẵn cộng với mặt hàng người dùng thêm."""

import re

from config import COMMODITY_MAP
from core import customers, storage
from core.commodity_mapping import industries_for
from core.data_loader import load_market, saved_market, with_older_prices


def commodities() -> dict[str, dict]:
    return {**COMMODITY_MAP, **storage.items("custom_commodities")}


def all_prices(saved_only: bool = False) -> dict:
    """Giá theo mã mặt hàng. File người dùng tải lên được ưu tiên hơn Yahoo; mất mạng thì dùng giá đã lưu."""
    items = commodities()
    tickers = tuple(sorted({i["yahoo"] for i in items.values() if i["yahoo"]}))
    market = saved_market(tickers)
    if not saved_only:
        try:
            market = {**market, **load_market(tickers)}  # Yahoo đôi khi bỏ sót một mã, dùng lại giá đã lưu của mã đó
        except ConnectionError:
            if not market:
                raise
    prices = {cid: market[i["yahoo"]] for cid, i in items.items() if i["yahoo"] in market}
    return {**prices, **storage.items("uploads")}


def training_prices(prices: dict, cid: str) -> dict:
    """Rổ giá để dự báo `cid`: các mặt hàng có sẵn cộng với `cid`, kéo dài về trước nếu lấy từ Yahoo.

    Mặt hàng tự thêm và file tải lên không vào rổ của mặt hàng khác, để số dự báo không đổi theo từng người dùng.
    """
    items, uploads = commodities(), storage.items("uploads")
    return {
        c: p if c in uploads else with_older_prices(items[c]["yahoo"], p)
        for c, p in prices.items() if c == cid or (c in COMMODITY_MAP and c not in uploads)
    }


def resolve_ticker(text: str) -> str:
    """Nhận mã Yahoo (GC=F), mã TradingView (COMEX:GC1!) hoặc link TradingView, trả về mã Yahoo."""
    text = text.strip()
    link = re.search(r"(?:/symbols/|symbol=)(?:[A-Z0-9_]+(?:-|:|%3A))?([A-Z0-9!.]+)", text, re.IGNORECASE)
    symbol = (link.group(1) if link else text.split(":")[-1]).upper()
    for info in COMMODITY_MAP.values():
        if info["tv_symbol"] == symbol and info["yahoo"]:
            return info["yahoo"]
    future = re.fullmatch(r"([A-Z]{2,4})1!", symbol)
    return f"{future.group(1)}=F" if future else symbol


def add_commodity(text: str, name: str, name_en: str, unit: str) -> str:
    """Thêm mặt hàng sau khi kiểm tra mã có giá thật. Trả về mã mặt hàng; lỗi thì ném ValueError."""
    ticker = resolve_ticker(text)
    for info in commodities().values():
        if info["yahoo"] == ticker:
            raise ValueError(f"Mã {ticker} đã có trong danh mục: {info['name']}.")
    try:
        load_market((ticker,))
    except ConnectionError:
        raise ValueError(f"Yahoo Finance không có giá cho mã {ticker}. Kiểm tra lại mã rồi thử lại.") from None
    cid = "custom_" + re.sub(r"[^a-z0-9]+", "_", ticker.lower()).strip("_")
    storage.save("custom_commodities", cid, {
        "name": name.strip(), "name_en": name_en.strip() or name.strip(), "unit": unit.strip(),
        "yahoo": ticker, "tv_symbol": None, "contract": ticker,
    })
    return cid


def remove_commodity(cid: str) -> None:
    """Xoá mặt hàng tự thêm cùng mọi thứ đã lưu về nó."""
    for kind in ("custom_commodities", "custom_enterprises", "uploads", "news", "companies"):
        storage.remove(kind, cid)
    for kind in ("news", "companies"):
        storage.remove("chats", f"{kind}_{cid}")
    customers.forget_commodity(cid)


def related_industries(cid: str) -> list[dict]:
    """Ngành trong file Excel cộng với danh sách doanh nghiệp người dùng tự nhập."""
    name = commodities()[cid]["name"]
    own = [e.strip() for e in storage.items("custom_enterprises").get(cid, "").splitlines() if e.strip()]
    extra = [{"nganh": "Doanh nghiệp bạn đã nhập", "doanh_nghiep": own}] if own else []
    return industries_for(name) + extra
