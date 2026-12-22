import numpy as np
import pandas as pd
import pytest

from models.forecast import ANCHORS, BASELINE, ENSEMBLE, FOUNDATION, MODELS, make_features, make_panel, run_forecast, season


def random_walk(n=900, seed=0):
    rng = np.random.default_rng(seed)
    close = 100 * np.exp(np.cumsum(rng.normal(0, 0.015, n)))
    return pd.DataFrame({
        "date": pd.bdate_range("2021-01-01", periods=n), "close": close,
        "high": close * 1.01, "low": close * 0.99,
    })


def fake_chronos(baskets):
    """Thay cho Chronos-3: kết quả phụ thuộc mọi giá trong rổ, nên rò rỉ dù một giá cũng làm test hỏng."""
    return [np.array([x[-1] + np.linspace(0, np.concatenate(basket).std() / 100, 60) for x in basket]) for basket in baskets]


def run(df, others=2, foundation=fake_chronos):
    """Dự báo `df` trong một rổ có thêm vài chuỗi ngẫu nhiên khác."""
    return run_forecast({"x": df, **{f"o{i}": random_walk(seed=10 + i) for i in range(others)}}, "x", foundation)


@pytest.fixture(scope="module")
def result():
    return run(random_walk())


def test_features_do_not_see_the_future():
    """Mọi cột đặc trưng tại ngày t, kể cả mùa vụ và đà của rổ, phải giống nhau dù có hay không có dữ liệu sau t."""
    basket = {c: random_walk(1500, seed=i) for i, c in enumerate("ab")}
    cut = 1200
    full = make_panel(basket)["a"].set_index("t").loc[cut]
    past = make_panel({c: df.iloc[: cut + 1] for c, df in basket.items()})["a"].set_index("t").loc[cut]
    features = [c for c in full.index if not c.startswith(("y_", "end_"))]
    assert {"season@60", "basket_21", "value_756"} <= set(features)
    pd.testing.assert_series_equal(full[features], past[features])


def test_season_feature_finds_a_yearly_pattern():
    date = pd.Series(pd.bdate_range("2015-01-01", periods=2000))
    y = pd.Series(np.where(date.dt.month == 3, 1.0, -0.1))
    value = pd.Series(season(date, y), index=date)
    assert value["2022-03-15"] > 0.4 > 0 > value["2022-08-15"]
    assert value["2015-03-16"] == 0  # chưa có năm trước để so


def test_first_lag_is_todays_return():
    df = random_walk()
    X, sigma = make_features(df)
    today = np.log(df["close"].iloc[-1] / df["close"].iloc[-2]) / sigma.iloc[-1]
    assert X["ret_1"].iloc[-1] == pytest.approx(today)


def test_backtest_does_not_use_prices_after_the_origin():
    """Đổi toàn bộ giá sau một mốc thì dự báo tại các mốc trước đó phải giữ nguyên."""
    df = random_walk()
    a = run(df).backtest
    changed = df.copy()
    changed.loc[800:, ["close", "high", "low"]] *= 3
    b = run(changed).backtest
    pd.testing.assert_series_equal(a.loc[a["t"] < 800, "pred"], b.loc[b["t"] < 800, "pred"])


def test_chronos_gets_the_whole_basket_up_to_each_origin():
    df, seen = random_walk(), []
    run(df, foundation=lambda baskets: seen.extend(baskets) or fake_chronos(baskets))
    log_price = np.log(df["close"]).to_numpy(np.float32)
    assert all(len(basket) == 3 for basket in seen)
    ends = [int(np.flatnonzero(log_price == basket[2][-1])[0]) for basket in seen]  # "x" đứng cuối theo tên
    assert ends[-1] == len(df) - 1 and all(len(b[0]) == len(b[2]) for b in seen)
    assert df["date"].iloc[ends[:-1]].dt.day_of_week.eq(0).mean() > 0.95  # đầu tuần


def test_prices_from_different_sources_can_share_a_basket():
    """Yahoo trả ngày theo giây, CSV theo micro giây, file tải lên có thể theo nano giây."""
    basket = {unit: random_walk(seed=i).astype({"date": f"datetime64[{unit}]"}) for i, unit in enumerate(["s", "us", "ns"])}
    for unit in basket:
        assert run_forecast(basket, unit, fake_chronos).models == list(MODELS)


def test_works_without_chronos():
    r = run(random_walk(), foundation=None)
    assert FOUNDATION not in r.models and FOUNDATION in MODELS
    assert r.contrib[20].sum() == pytest.approx(r.point[ENSEMBLE][20])


def test_path_and_interval(result):
    path = result.path(ENSEMBLE, 60)
    assert len(path) == 60
    assert path["date"].iloc[0] > result.last_date
    assert path["date"].dt.day_of_week.max() < 5
    assert (path["lower"] < path["predicted"]).all() and (path["predicted"] < path["upper"]).all()
    assert (np.diff(np.log(path["upper"] / path["predicted"])) >= -1e-12).all()
    wide = result.path(ENSEMBLE, 60, level=0.95)
    assert (wide["upper"] >= path["upper"]).all()


def test_random_walk_is_not_reported_as_predictable(result):
    for h in ANCHORS:
        m = result.metrics(ENSEMBLE, h)
        assert m["skill"] < 0.05
        assert result.metrics(BASELINE, h)["skill"] == 0
    assert result.metrics(ENSEMBLE, 5)["coverage"] == pytest.approx(0.8, abs=0.12)


def test_contributions_add_up_to_the_forecast(result):
    for h in ANCHORS:
        assert result.contrib[h].sum() == pytest.approx(result.point[ENSEMBLE][h])


def test_every_model_has_every_horizon(result):
    assert result.models == list(MODELS)
    assert all(set(v) == set(ANCHORS) for v in result.point.values())


def test_short_history_is_refused():
    with pytest.raises(ValueError, match="ít nhất"):
        run(random_walk(200))


def test_negative_price_day_is_skipped():
    df = random_walk()
    df.loc[500, ["close", "low"]] = -37.63
    assert len(run(df).history) == len(df) - 1


def test_single_short_series_still_works():
    """Khi Yahoo lỗi và chỉ có một file tải lên dài hơn mức tối thiểu."""
    r = run(random_walk(410), others=0)
    assert len(r.path(ENSEMBLE, 60)) == 60 and r.metrics(ENSEMBLE, 60)["n"] > 0


def test_price_note_states_the_real_direction():
    from core.forecast_service import price_note
    prices = pd.DataFrame({"date": pd.date_range("2026-01-01", periods=120), "close": [100.0] * 60 + [80.0] * 60})
    note = price_note(prices, "cent/giạ", "Ngô, CBOT")
    assert "Giá ngày 30/04/2026: 80,00 cent/giạ" in note and "1 tháng qua 0,0%, 3 tháng qua −20,0%" in note and "1 năm" not in note
