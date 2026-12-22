"""Mọi test chạy với thư mục dữ liệu tạm, giá giả, không khoá API và không đụng card đồ hoạ."""

import numpy as np
import pandas as pd
import pytest

from core import data_loader, forecast_service, settings, storage
from models import foundation


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    close = 100 * np.exp(np.cumsum(np.random.default_rng(1).normal(0, 0.015, 700)))
    prices = pd.DataFrame({"Date": pd.bdate_range("2024-01-01", periods=700), "Close": close, "High": close * 1.01, "Low": close * 0.99, "Volume": 1000.0})
    monkeypatch.setattr(data_loader.yf, "download", lambda tickers, **k: pd.concat({t: prices.set_index("Date") for t in tickers}, axis=1))
    monkeypatch.setattr(data_loader, "CACHE_DIR", tmp_path)
    monkeypatch.setattr(forecast_service, "CACHE_DIR", tmp_path)
    monkeypatch.setattr(storage, "SAVED_DIR", tmp_path / "saved")
    monkeypatch.setattr(settings, "KEYS_FILE", tmp_path / "keys.json")
    monkeypatch.setattr(settings, "SETTINGS_FILE", tmp_path / "settings.json")
    monkeypatch.setattr(foundation, "gpu", lambda: None)
    for key in settings.KEY_NAMES:
        monkeypatch.delenv(key, raising=False)
    data_loader.load_market.clear()
    storage.items.cache_clear()
    yield
    storage.items.cache_clear()
