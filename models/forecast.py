"""Lõi dự báo giá hàng hoá.

Mỗi mô hình dự báo lợi suất log tích luỹ từ hôm nay tới từng mốc trong ANCHORS, chia cho
biến động hiện tại. Cách này giữ được các đợt giá phá đỉnh (mô hình cây không ngoại suy
được mức giá) và cho phép đo sai số đúng tại chân trời người dùng chọn.

ElasticNet và LightGBM học riêng từng mặt hàng. Ridge học chung cả rổ vì các đặc trưng của
nó (mùa vụ, giá đắt hay rẻ, đà chung) cần nhiều năm và nhiều mặt hàng mới ước lượng được.
Chronos-3 (models/foundation.py) đã được huấn luyện sẵn và chỉ tham gia khi máy có card đồ hoạ rời.

Mọi con số chất lượng đều lấy từ kiểm định lùi: tại mỗi mốc quá khứ, mô hình chỉ được học
những dòng mà kết quả đã biết trước mốc đó.
"""

from dataclasses import dataclass
from math import erfc, sqrt

import numpy as np
import pandas as pd
from lightgbm import LGBMRegressor
from sklearn.linear_model import ElasticNetCV, Ridge
from sklearn.model_selection import TimeSeriesSplit
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

ANCHORS = (1, 5, 10, 20, 40, 60)
MIN_ROWS = 400  # số ngày giá tối thiểu của một mặt hàng
MIN_TRAIN = 150  # số dòng tối thiểu để huấn luyện
WARMUP = 126
TEST_YEARS = 4
ORIGIN_STEP = 5  # mỗi tuần một mốc kiểm định, tức khoảng 5 ngày giao dịch
SEASON_YEARS = 15
CONTEXT = 2048  # số ngày giá gần nhất đưa vào mô hình nền tảng

BASELINE = "Giữ nguyên giá"
ENSEMBLE = "Kết hợp"
POOLED = "Ridge cả rổ"
FOUNDATION = "Chronos-3"
MODELS = (ENSEMBLE, FOUNDATION, POOLED, "ElasticNet", "LightGBM", BASELINE)

FEATURE_GROUPS = {
    "Đà giá 1–5 ngày": ("ret_", "cum_5"),
    "Đà giá 10–63 ngày": ("cum_10", "cum_21", "cum_63"),
    "Giá cao hay thấp so với quá khứ": ("dist_63", "value_"),
    "Mức biến động": ("vol_", "range_"),
    "Mùa vụ": ("month_", "season"),
    "Đà chung của cả rổ hàng hoá": ("basket_",),
    "Chronos-3 đọc diễn biến giá": ("chronos",),
}


def make_features(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.Series]:
    """Đặc trưng riêng của một mặt hàng biết được tại ngày t, và biến động ngày sigma_t."""
    p = np.log(df["close"])
    r = p.diff()
    sigma = r.ewm(span=60, min_periods=20).std()

    X = pd.DataFrame(index=df.index)
    for k in range(5):
        X[f"ret_{k + 1}"] = r.shift(k) / sigma
    for n in (5, 10, 21, 63):
        X[f"cum_{n}"] = (p - p.shift(n)) / (sigma * sqrt(n))
    X["dist_63"] = (p - p.rolling(63).mean()) / (sigma * sqrt(63))
    X["vol_ratio"] = r.rolling(10).std() / sigma
    if {"high", "low"} <= set(df.columns):
        spread = np.log((df["high"] / df["low"]).where(lambda s: s >= 1))
        X["range_10"] = spread.rolling(10, min_periods=5).mean() / sigma
    month = 2 * np.pi * df["date"].dt.day_of_year / 365.25
    X["month_sin"], X["month_cos"] = np.sin(month), np.cos(month)

    for n in (252, 756):
        X[f"value_{n}"] = (p - p.rolling(n, min_periods=n // 2).mean()) / (sigma * sqrt(n))
    high, low = p.rolling(252, min_periods=126).max(), p.rolling(252, min_periods=126).min()
    X["value_range"] = (p - low) / (high - low) - 0.5
    return X.replace([np.inf, -np.inf], np.nan).clip(-8, 8).fillna(0.0), sigma


def season(date: pd.Series, y: pd.Series) -> np.ndarray:
    """Kết quả trung bình của cùng thời điểm (±10 ngày) các năm trước, kéo về 0 khi có ít năm.

    Năm gần nhất cũng cách t gần 12 tháng, dài hơn chân trời xa nhất, nên nhãn dùng ở đây đều đã biết.
    """
    daily = pd.Series(y.clip(-4, 4).to_numpy(), index=date).resample("D").mean().rolling(21, center=True, min_periods=5).mean()
    past = np.vstack([daily.reindex(date - pd.DateOffset(years=k)).to_numpy() for k in range(1, SEASON_YEARS + 1)])
    return np.nansum(past, axis=0) / ((~np.isnan(past)).sum(axis=0) + 5)


def _basket_momentum(frames: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Đà giá trung bình của cả rổ theo ngày."""
    return pd.DataFrame({
        f"basket_{n}": pd.DataFrame({cid: f.set_index("date")[f"cum_{n}"] for cid, f in frames.items()})
        .sort_index().ffill(limit=5).mean(axis=1)
        for n in (21, 63)
    }).rename_axis("date").reset_index()


def make_panel(prices: dict[str, pd.DataFrame]) -> dict[str, pd.DataFrame]:
    """Bảng đặc trưng của từng mặt hàng, gồm cả đà chung của rổ và nhãn tại mỗi chân trời."""
    frames = {}
    for cid, history in prices.items():
        # Giá âm (dầu WTI ngày 20/4/2020) không có log nên phải bỏ.
        df = history[history["close"] > 0].sort_values("date").reset_index(drop=True)
        df["date"] = df["date"].astype("datetime64[ns]")  # mỗi nguồn giá trả một đơn vị thời gian khác nhau
        if len(df) < MIN_ROWS:
            continue
        X, sigma = make_features(df)
        # Mốc kiểm định là ngày giao dịch đầu tuần, để các mặt hàng dùng chung một lượt chạy Chronos-3.
        origin = ~df["date"].dt.to_period("W").duplicated()
        frames[cid] = X.assign(date=df["date"], close=df["close"], sigma=sigma, t=np.arange(len(df)), origin=origin)
    if not frames:
        return {}
    basket = _basket_momentum(frames)
    for cid, f in frames.items():
        f = pd.merge_asof(f, basket, on="date")
        p = np.log(f["close"])
        extra = {}
        for h in ANCHORS:
            extra[f"y_{h}"] = p.shift(-h) - p
            extra[f"end_{h}"] = f["date"].shift(-h)
            extra[f"season@{h}"] = season(f["date"], extra[f"y_{h}"] / (f["sigma"] * sqrt(h)))
        frames[cid] = pd.concat([f, pd.DataFrame(extra)], axis=1).iloc[WARMUP:]
    return frames


def _columns(frame: pd.DataFrame, h: int) -> dict[str, list[str]]:
    own = [c for c in frame if c.startswith(("ret_", "cum_", "dist_", "vol_", "range_", "month_"))]
    pooled = [c for c in frame if c.startswith(("value_", "basket_"))] + [f"season@{h}"]
    return {POOLED: pooled, "ElasticNet": own, "LightGBM": own}


def _fit(own: pd.DataFrame, pool: pd.DataFrame, h: int) -> dict:
    """Huấn luyện ba mô hình; `own` và `pool` chỉ chứa dòng đã biết kết quả tại thời điểm huấn luyện."""
    models = {
        POOLED: make_pipeline(StandardScaler(), Ridge(alpha=1e4)),
        # gap=h: nhãn chồng lấn nhau, thiếu khoảng cách này thì phần kiểm tra bị lộ kết quả.
        "ElasticNet": make_pipeline(
            StandardScaler(),
            ElasticNetCV(l1_ratio=0.5, alphas=20, cv=TimeSeriesSplit(3, gap=min(h, len(own) // 8)), max_iter=5000),
        ),
        "LightGBM": LGBMRegressor(
            n_estimators=120, learning_rate=0.03, num_leaves=7, min_child_samples=80,
            subsample=0.7, subsample_freq=1, colsample_bytree=0.7, reg_lambda=5.0,
            random_state=42, n_jobs=1, verbose=-1,
        ),
    }
    for name, model in models.items():
        rows = pool if name == POOLED else own
        y = (rows[f"y_{h}"] / (rows["sigma"] * sqrt(h))).clip(-4, 4)
        model.fit(rows[_columns(rows, h)[name]], y)
    return models


def _foundation_moves(panel: dict[str, pd.DataFrame], cid: str, rows: pd.DataFrame, foundation) -> pd.DataFrame:
    """Lợi suất log mà mô hình nền tảng dự báo cho `cid`: mỗi dòng một mốc t, mỗi cột một chân trời."""
    series = {c: (f["date"].to_numpy(), np.log(f["close"]).to_numpy(np.float32)) for c, f in sorted(panel.items())}
    baskets, places = [], []
    for day in rows["date"].to_numpy():
        basket = {}
        for c, (date, price) in series.items():
            n = date.searchsorted(day, side="right")
            if n >= WARMUP and day - date[n - 1] <= np.timedelta64(10, "D"):  # bỏ chuỗi quá ngắn hoặc đã ngừng cập nhật
                basket[c] = price[max(0, n - CONTEXT):n]
        baskets.append(list(basket.values()))
        places.append((list(basket).index(cid), basket[cid][-1]))
    steps = np.array(ANCHORS) - 1
    moves = [paths[i][steps] - last for paths, (i, last) in zip(foundation(baskets), places)]
    return pd.DataFrame(moves, index=rows["t"].to_numpy(), columns=ANCHORS)


def _predict_all(fitted: dict, rows: pd.DataFrame, h: int, moves: pd.DataFrame | None) -> dict[str, np.ndarray]:
    out = {name: m.predict(rows[_columns(rows, h)[name]]) for name, m in fitted.items()}
    if moves is not None:
        out[FOUNDATION] = moves.loc[rows["t"], h].to_numpy() / (rows["sigma"].to_numpy() * sqrt(h))
    out[BASELINE] = np.zeros(len(rows))
    # Trung bình đều, tính cả mốc giá không đổi. Chạy thử trên 4 năm, sai số bình quân thấp hơn mọi mô hình riêng lẻ.
    out[ENSEMBLE] = np.mean(list(out.values()), axis=0)
    return out


def _conformal_q(scores: np.ndarray, level: float) -> float:
    k = min(int(np.ceil((len(scores) + 1) * level)), len(scores))
    return float(np.sort(scores)[k - 1])


def _dm_pvalue(diff: np.ndarray, lags: int) -> float:
    """Diebold–Mariano hai phía; phương sai Newey–West vì các mốc kiểm định chồng lấn."""
    n, d = len(diff), diff - diff.mean()
    var = d @ d / n + 2 * sum((1 - k / (lags + 1)) * (d[k:] @ d[:-k]) / n for k in range(1, lags + 1))
    if var <= 0:
        return 1.0
    return erfc(abs(diff.mean()) / sqrt(var / n) / sqrt(2))


@dataclass
class ForecastResult:
    history: pd.DataFrame
    sigma: float
    backtest: pd.DataFrame  # một dòng cho mỗi (mốc gốc, chân trời, mô hình)
    point: dict[str, dict[int, float]]  # mô hình -> chân trời -> lợi suất log dự báo
    contrib: dict[int, pd.Series]  # chân trời -> đóng góp của từng nhóm (lợi suất log, mô hình Kết hợp)

    @property
    def models(self) -> list[str]:
        return [m for m in MODELS if m in self.point]

    @property
    def last_price(self) -> float:
        return float(self.history["close"].iloc[-1])

    @property
    def last_date(self) -> pd.Timestamp:
        return self.history["date"].iloc[-1]

    def _rows(self, model: str, h: int) -> pd.DataFrame:
        b = self.backtest
        return b[(b["model"] == model) & (b["h"] == h)]

    def path(self, model: str, horizon: int, level: float = 0.8) -> pd.DataFrame:
        """Đường dự báo theo ngày giao dịch, kèm khoảng dự báo."""
        days = np.arange(1, horizon + 1)
        mu = np.interp(days, (0, *ANCHORS), [0.0, *(self.point[model][h] for h in ANCHORS)])
        q = np.interp(days, ANCHORS, [_conformal_q(self._rows(model, h)["score"].to_numpy(), level) for h in ANCHORS])
        width = np.maximum.accumulate(q * self.sigma * np.sqrt(days))
        # shortcut: bỏ T7/CN nhưng chưa bỏ ngày nghỉ của từng sàn, cần lịch sàn nếu dùng để khớp ngày đáo hạn.
        return pd.DataFrame({
            "date": pd.bdate_range(self.last_date + pd.Timedelta(days=1), periods=horizon),
            "predicted": self.last_price * np.exp(mu),
            "lower": self.last_price * np.exp(mu - width),
            "upper": self.last_price * np.exp(mu + width),
        })

    def metrics(self, model: str, h: int, level: float = 0.8) -> dict:
        """Chất lượng đo tại đúng chân trời h, so với giả định giá không đổi."""
        rows, base = self._rows(model, h), self._rows(BASELINE, h)
        err, base_err = rows["abs_err"].to_numpy(), base["abs_err"].to_numpy()
        moved = rows["pred"].to_numpy() != 0
        hit = np.sign(rows["pred"]) == np.sign(rows["actual"])

        # Độ phủ: tại mỗi mốc chỉ hiệu chỉnh bằng các sai số đã biết lúc đó.
        t, score, covered = rows["t"].to_numpy(), rows["score"].to_numpy(), []
        for i in range(len(rows)):
            known = score[t + h <= t[i]]
            if len(known) >= 30:
                covered.append(score[i] <= _conformal_q(known, level))

        p_value = _dm_pvalue(err - base_err, int(np.ceil(h / ORIGIN_STEP))) if model != BASELINE else 1.0
        skill = 1 - err.mean() / base_err.mean()
        verdict = "tie" if p_value >= 0.1 else ("better" if skill > 0 else "worse")
        return {
            "mape": float(np.mean(rows["abs_pct"])),
            "skill": float(skill),
            "p_value": p_value,
            "verdict": verdict,
            "hit_rate": float(hit[moved].mean()) if moved.any() else None,
            "coverage": float(np.mean(covered)) if covered else None,
            "n": len(rows),
        }

    def backtest_series(self, model: str, h: int) -> pd.DataFrame:
        """Giá dự báo trước h ngày đặt cạnh giá thực tế của ngày đích."""
        rows = self._rows(model, h)
        close, date = self.history["close"].to_numpy(), self.history["date"].to_numpy()
        t = rows["t"].to_numpy()
        return pd.DataFrame({
            "date": date[t + h], "actual": close[t + h],
            "predicted": close[t] * np.exp(rows["pred"].to_numpy()),
        })


def run_forecast(prices: dict[str, pd.DataFrame], cid: str, foundation=None, on_step=lambda done, total: None) -> ForecastResult:
    """Huấn luyện, kiểm định lùi và dự báo mặt hàng `cid`, dùng giá của cả rổ để học phần chung.

    Mỗi bảng giá cần cột date, close (thêm high, low nếu có). `foundation` là hàm như
    models.foundation.forecast_paths; không truyền thì chỉ dùng các mô hình tự huấn luyện.
    """
    panel = make_panel(prices)
    if cid not in panel:
        n = int((prices[cid]["close"] > 0).sum())
        raise ValueError(f"Chỉ có {n} ngày giá, cần ít nhất {MIN_ROWS} ngày để huấn luyện và kiểm định.")
    own, pool = panel[cid], pd.concat(panel.values(), ignore_index=True)
    history = prices[cid][prices[cid]["close"] > 0].sort_values("date").reset_index(drop=True)

    # Chuỗi ngắn thì bắt đầu kiểm định muộn hơn, chừa phần đầu để huấn luyện.
    first = max(own["date"].iloc[-1] - pd.DateOffset(years=TEST_YEARS), own["date"].iloc[min(MIN_TRAIN + max(ANCHORS), len(own) // 2)])
    refits = [first + pd.DateOffset(years=k) for k in range(TEST_YEARS + 1)]

    today = own.iloc[[-1]]
    moves = None
    if foundation:
        origins = own[own["origin"] & (own["date"] >= first) & (own["t"] < own["t"].iloc[-1])]
        moves = _foundation_moves(panel, cid, pd.concat([origins, today]), foundation)

    records, contrib, point = [], {}, {}
    for step, h in enumerate(ANCHORS):
        on_step(step, len(ANCHORS))
        known = own[own[f"y_{h}"].notna()]
        known_pool = pool[pool[f"y_{h}"].notna()]
        for start, stop in zip(refits, refits[1:]):
            test = known[(known["date"] >= start) & (known["date"] < stop) & known["origin"]]
            if test.empty:
                continue
            fitted = _fit(known[known[f"end_{h}"] < start], known_pool[known_pool[f"end_{h}"] < start], h)
            scale = test["sigma"].to_numpy() * sqrt(h)
            price, actual = test["close"].to_numpy(), test[f"y_{h}"].to_numpy()
            target = price * np.exp(actual)
            for name, z in _predict_all(fitted, test, h, moves).items():
                pred = z * scale
                abs_err = np.abs(price * np.exp(pred) - target)
                records.append(pd.DataFrame({
                    "model": name, "h": h, "t": test["t"].to_numpy(), "pred": pred, "actual": actual,
                    "score": np.abs(actual - pred) / scale, "abs_err": abs_err, "abs_pct": abs_err / target,
                }))

        fitted = _fit(known, known_pool, h)
        scale = float(today["sigma"].iloc[0]) * sqrt(h)
        z_today = _predict_all(fitted, today, h, moves)
        for name, z in z_today.items():
            point.setdefault(name, {})[h] = float(z[0] * scale)
        contrib[h] = _explain(fitted, today, h, z_today) * scale

    return ForecastResult(history, float(own["sigma"].iloc[-1]), pd.concat(records, ignore_index=True), point, contrib)


def _explain(fitted: dict, row: pd.DataFrame, h: int, z: dict[str, np.ndarray]) -> pd.Series:
    """Tách dự báo của mô hình Kết hợp thành phần đóng góp của từng nhóm; tổng bằng đúng dự báo."""
    columns, parts = _columns(row, h), []
    for name in (POOLED, "ElasticNet"):
        scaler, linear = fitted[name][0], fitted[name][-1]
        parts.append(pd.Series(scaler.transform(row[columns[name]])[0] * linear.coef_, index=columns[name]))
        parts.append(pd.Series({"base": linear.intercept_}))
    trees = np.asarray(fitted["LightGBM"].predict(row[columns["LightGBM"]], pred_contrib=True))[0]
    parts.append(pd.Series(trees, index=[*columns["LightGBM"], "base"]))
    if FOUNDATION in z:
        parts.append(pd.Series({"chronos": z[FOUNDATION][0]}))
    total = pd.concat(parts) / (len(z) - 1)  # số thành viên của mô hình Kết hợp

    grouped = {}
    for label, prefixes in FEATURE_GROUPS.items():
        mine = total[[c.startswith(prefixes) for c in total.index]]
        if len(mine):
            grouped[label] = mine.sum()
    grouped["Xu hướng nền dài hạn"] = total["base"].sum()
    return pd.Series(grouped)
