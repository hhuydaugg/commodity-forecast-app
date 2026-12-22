"""Chạy dự báo, gói kết quả cho giao diện và tóm tắt cho mô hình ngôn ngữ."""

import hashlib
import json
import logging
from threading import Lock

import numpy as np
import pandas as pd

from config import CACHE_DIR, HORIZONS
from core.custom_commodity import all_prices, training_prices
from core.text import num, pct
from models import foundation
from models.forecast import BASELINE, ENSEMBLE, ForecastResult, run_forecast

LAYOUT = 1  # tăng khi đổi mô hình hoặc cấu trúc gói kết quả, để bỏ các kết quả đã lưu
_one_at_a_time = Lock()  # hai lượt huấn luyện cùng lúc có thể làm máy yếu bị treo


def forecast(cid: str, report=lambda stage: None) -> dict:
    """Gói dự báo của một mặt hàng, dạng JSON được. Giá chưa đổi thì lấy lại kết quả đã lưu."""
    if _one_at_a_time.locked():
        report("Đang chờ lượt tính trước xong")
    with _one_at_a_time:
        return _forecast(cid, report)


def _forecast(cid: str, report) -> dict:
    report("Đang tải giá")
    prices = training_prices(all_prices(), cid)
    use_foundation = foundation.status() == "ready"
    key = hashlib.sha256(f"{LAYOUT}{use_foundation}".encode())
    for c, df in sorted(prices.items()):
        key.update(f"{c}{len(df)}{df['date'].iloc[-1]}".encode() + df["close"].to_numpy(float).tobytes())
    file = CACHE_DIR / "forecast" / f"{cid}-{key.hexdigest()[:24]}.json"
    try:
        return json.loads(file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        pass

    def on_step(done: int, total: int) -> None:
        report(f"Đang huấn luyện và chạy thử trên 4 năm qua, {done * 100 // total}%")

    result = None
    if use_foundation:
        report("Đang chuẩn bị Chronos-3")
        try:
            result = run_forecast(prices, cid, lambda baskets: foundation.forecast_paths(
                baskets, lambda done, total: report(f"Chronos-3 đang chạy thử trên 4 năm qua, {done * 100 // total}%")), on_step)
        except RuntimeError:  # hết bộ nhớ, hoặc card đồ hoạ lỗi
            logging.exception("Chronos-3 không chạy được, dùng các mô hình còn lại.")
    complete = result is not None or not use_foundation
    data = pack(result or run_forecast(prices, cid, on_step=on_step))
    if complete:
        file.parent.mkdir(parents=True, exist_ok=True)
        for old in file.parent.glob(f"{cid}-*.json"):
            old.unlink()
        file.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return data


def pack(result: ForecastResult) -> dict:
    """Mọi con số trang dự báo cần, để đổi mốc hay mô hình không phải gọi lại."""
    longest = max(HORIZONS)
    paths = {level: {m: result.path(m, longest, level) for m in result.models} for level in (0.8, 0.95)}
    horizons = {}
    for h in HORIZONS:
        first = result.backtest_series(result.models[0], h)
        horizons[str(h)] = {
            "reasons": [[label, float(v)] for label, v in result.contrib[h].sort_values(key=abs, ascending=False).items()],
            "dates": _days(first["date"]), "actual": _round(first["actual"]),
            "models": {
                m: {**{k: v for k, v in result.metrics(m, h).items() if k != "coverage"},
                    "coverage": {"80": result.metrics(m, h, 0.8)["coverage"], "95": result.metrics(m, h, 0.95)["coverage"]},
                    "predicted": _round(result.backtest_series(m, h)["predicted"])}
                for m in result.models
            },
        }
    return {
        "last_date": f"{result.last_date:%Y-%m-%d}", "last_price": result.last_price, "models": result.models,
        "main": ENSEMBLE, "baseline": BASELINE, "horizons": horizons,
        "dates": _days(paths[0.8][ENSEMBLE]["date"]),
        "paths": {m: {
            "mid": _round(paths[0.8][m]["predicted"]),
            "80": [_round(paths[0.8][m]["lower"]), _round(paths[0.8][m]["upper"])],
            "95": [_round(paths[0.95][m]["lower"]), _round(paths[0.95][m]["upper"])],
        } for m in result.models},
    }


def _days(dates: pd.Series) -> list[str]:
    return pd.to_datetime(dates).dt.strftime("%Y-%m-%d").tolist()


def _round(values: pd.Series) -> list[float]:
    return [float(f"{v:.6g}") for v in np.asarray(values, float)]


def price_note(prices: pd.DataFrame, unit: str, source: str) -> str:
    """Giá gần đây để đưa vào câu lệnh; thiếu nó thì mô hình ngôn ngữ dễ kết luận ngược với diễn biến thật."""
    last, moves = prices.iloc[-1], []
    for label, days in (("1 tháng", 30), ("3 tháng", 91), ("1 năm", 365)):
        before = prices[prices["date"] < last["date"] - pd.Timedelta(days=days)]
        if len(before):
            moves.append(f"{label} qua {pct(last['close'] / before['close'].iloc[-1] - 1)}")
    return (f"Giá gần đây (số liệu của ứng dụng, không đánh số trích dẫn):\nLoại giá: {source}. "
            f"Giá ngày {last['date']:%d/%m/%Y}: {num(last['close'])} {unit}. Thay đổi: {', '.join(moves) or 'chưa đủ dữ liệu'}.")


def forecast_note(data: dict) -> str:
    """Tóm tắt dự báo để đưa vào câu lệnh cho mô hình ngôn ngữ."""
    lines = []
    path = data["paths"][data["main"]]
    for h in (20, 60):
        m = data["horizons"][str(h)]["models"][data["main"]]
        verdict = {
            "better": f"sai số của mô hình thấp hơn {pct(m['skill'], sign=False)} so với việc giả định giá giữ nguyên.",
            "worse": f"sai số của mô hình cao hơn {pct(-m['skill'], sign=False)} so với việc giả định giá giữ nguyên. Nên coi giá hiện tại là dự báo tốt hơn.",
            "tie": "mô hình không tốt hơn rõ rệt so với việc giả định giá giữ nguyên. Nên dùng khoảng giá, đừng dựa vào con số giữa.",
        }[m["verdict"]]
        low, high = path["80"]
        lines.append(f"Sau {HORIZONS[h]}: dự báo giữa {num(path['mid'][h - 1])}, khoảng 80% từ {num(low[h - 1])} đến {num(high[h - 1])}. Qua {m['n']} mốc kiểm định lùi, {verdict}")
    return "Dự báo giá của ứng dụng (không phải nguồn tin, không đánh số trích dẫn):\n" + "\n".join(lines)
