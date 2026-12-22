"""API nội bộ, lưu trữ, khoá và file Word."""

import io
import json
from datetime import datetime

import pandas as pd
import pytest
from docx import Document
from fastapi.testclient import TestClient

import server
from agents.analysis_agent import IndustryReport
from agents.news_agent import REPORT_RULES, RULES, NewsReport
from config import COMMODITY_MAP
from core import chat, custom_commodity, data_loader, settings, storage, word

POINT = {"text": "Tồn kho giảm 5%", "sources": [1]}
SOURCES = [{"title": "Tin thép", "url": "https://cafef.vn/a", "source": "cafef.vn", "date": "20/12/2026", "text": "nội dung"}]
NEWS = NewsReport(headline="Giá tăng", direction="tăng", confidence="thấp", confidence_reason="Ít nguồn",
                  drivers=[{**POINT, "effect": "tăng"}], vietnam=[POINT], world=[], outlook=[], watch=["Họp OPEC"], missing="Tồn kho")
INDUSTRY = IndustryReport(
    headline="Biên lợi nhuận hẹp lại", confidence="thấp", confidence_reason="Ít nguồn", industry=[POINT], outlook=[], leaders=[],
    companies=[{**POINT, "name": "Hoa Sen", "impact": "rủi ro", "check": "Tồn kho cuối quý"}],
    scenarios=[{"name": "cơ sở", "trigger": "Giá đi ngang", "effect": "Ít thay đổi"}],
    lending_short=[{"text": "Suy luận\x00 của mô hình", "sources": []}], lending_long=[], risks=[], missing="")


@pytest.fixture
def client():
    with TestClient(server.create_app("ma-bi-mat"), base_url="http://127.0.0.1") as c:
        c.get("/open/ma-bi-mat", follow_redirects=False)
        yield c


def run(client, url, **kwargs):
    lines = [json.loads(x) for x in client.post(url, **kwargs).text.splitlines()]
    return lines[-1], [x["stage"] for x in lines[:-1]]


def test_only_the_app_window_can_call_the_api():
    app = server.create_app("ma-bi-mat")
    outsider = TestClient(app, base_url="http://127.0.0.1")
    assert outsider.get("/api/state").status_code == 403
    assert outsider.get("/open/doan-mo", follow_redirects=False).status_code == 403
    assert TestClient(app, base_url="http://evil.example").get("/open/ma-bi-mat").status_code == 403


def test_state_and_market(client):
    state = client.get("/api/state").json()
    assert len(state["commodities"]) == len(COMMODITY_MAP) and state["provider"] is None
    assert state["machine"]["chronos"] in ("no_gpu", "missing")
    assert client.get("/api/market?saved=true").json() == {}
    market = client.get("/api/market").json()
    assert len(market["steel"]["dates"]) == len(market["steel"]["close"]) == 700 and "rubber" not in market
    assert client.get("/api/market?saved=true").json()["steel"] == market["steel"]


def test_offline_uses_the_last_saved_prices(client, monkeypatch):
    client.get("/api/market")
    monkeypatch.setattr(data_loader, "_download", lambda *a: {})
    assert "steel" in client.get("/api/market?reload=true").json()


def test_a_ticker_yahoo_skips_keeps_its_saved_prices(client, monkeypatch):
    client.get("/api/market")
    real = data_loader._download
    monkeypatch.setattr(data_loader, "_download", lambda tickers, period: {t: p for t, p in real(tickers, period).items() if t != "UFV=F"})
    assert "urea" in client.get("/api/market?reload=true").json()


def test_forecast_is_packed_and_reused(client):
    out, stages = run(client, "/api/forecast/steel")
    data = out["result"]
    assert stages and len(data["dates"]) == 60 and set(data["horizons"]) == {"5", "10", "20", "60"}
    month = data["horizons"]["20"]["models"][data["main"]]
    assert len(month["predicted"]) == len(data["horizons"]["20"]["actual"]) == month["n"]
    low, high = data["paths"][data["main"]]["80"]
    assert all(a < m < b for a, m, b in zip(low, data["paths"][data["main"]]["mid"], high))
    again, stages = run(client, "/api/forecast/steel")
    assert again["result"] == data and stages == ["Đang tải giá"]


def test_forecast_without_prices_explains(client):
    assert "chưa có giá" in run(client, "/api/forecast/rubber")[0]["error"]
    assert client.post("/api/forecast/khong-co").status_code == 400


def test_price_file_is_previewed_then_saved(client):
    text = "Ngày;Giá\n" + "\n".join(f"{d:%d/%m/%Y};{1500 + i}" for i, d in enumerate(pd.bdate_range("2025-01-01", periods=30)))
    send = lambda **data: client.post("/api/prices/rubber", files={"file": ("cao-su.csv", text.encode())}, data=data).json()  # noqa: E731
    assert send()["days"] == 30 and storage.items("uploads") == {}
    send(save="true")
    storage.items.cache_clear()  # như mở lại app
    assert client.get("/api/market").json()["rubber"]["close"][-1] == 1529
    client.delete("/api/prices/rubber")
    assert "rubber" not in client.get("/api/market").json()


def test_news_report_survives_a_restart(client, monkeypatch):
    monkeypatch.setattr(server, "search_news", lambda *a: (SOURCES, ""))
    monkeypatch.setattr(server.settings, "current_provider", lambda: "openai")
    monkeypatch.setattr(server, "analyze_news", lambda *a: NEWS)
    out, stages = run(client, "/api/news/steel", data={"days": 7})
    assert out["result"]["report"]["headline"] == "Giá tăng" and "text" not in out["result"]["sources"][0] and len(stages) == 2
    storage.items.cache_clear()
    assert client.get("/api/report/news/steel").json() == out["result"]
    assert "steel" in client.get("/api/state").json()["saved"]["news"]


def test_news_without_a_language_model_keeps_the_links(client, monkeypatch):
    monkeypatch.setattr(server, "search_news", lambda *a: (SOURCES, ""))
    out = run(client, "/api/news/steel")[0]["result"]
    assert out["report"] is None and len(out["sources"]) == 1


@pytest.mark.parametrize("url, data", [("/api/news/steel", {}), ("/api/companies/steel", {"chosen": '["Hoa Sen"]'})])
def test_attachments_need_consent(client, url, data):
    refused = client.post(url, data={**data, "note": "tài liệu nội bộ"})
    assert refused.status_code == 400 and "Xác nhận" in refused.json()["error"]


def test_keys_are_encrypted_on_disk_and_never_returned(client, monkeypatch):
    monkeypatch.setattr(settings, "check_api_key", lambda name, value: "")
    secret = "sk-khoa-that-cua-nguoi-dung"
    reply = client.post("/api/keys/OPENAI_API_KEY", json={"value": f" {secret} "})
    assert reply.json()["keys"]["OPENAI_API_KEY"]["set"] and reply.json()["provider"] == "openai"
    assert settings.api_key("OPENAI_API_KEY") == secret
    assert secret not in reply.text and secret not in settings.KEYS_FILE.read_text()
    client.post("/api/keys/OPENAI_API_KEY", json={"value": ""})
    assert settings.api_key("OPENAI_API_KEY") == ""


def test_a_refused_key_is_not_saved(client, monkeypatch):
    monkeypatch.setattr(settings, "check_api_key", lambda name, value: "OpenAI không nhận khoá này.")
    assert client.post("/api/keys/OPENAI_API_KEY", json={"value": "sai"}).status_code == 400
    assert settings.api_key("OPENAI_API_KEY") == ""


def test_custom_commodity_can_be_added_and_removed_with_its_data(client):
    cid = client.post("/api/commodities", json={"ticker": "COMEX:GC1!", "name": "Vàng"}).json()["id"]
    storage.save("chats", f"news_{cid}", [])
    client.delete(f"/api/commodities/{cid}")
    assert cid not in custom_commodity.commodities() and storage.items("chats") == {}
    assert client.delete("/api/commodities/steel").status_code == 400


def test_added_commodities_do_not_change_other_forecasts(monkeypatch):
    monkeypatch.setattr(custom_commodity, "with_older_prices", lambda ticker, p: p)
    storage.items("custom_commodities")["custom_gc"] = {"yahoo": "GC=F"}
    storage.items("uploads")["rubber"] = 1
    prices = {"steel": 1, "crude_oil": 1, "custom_gc": 1, "rubber": 1}
    assert set(custom_commodity.training_prices(prices, "steel")) == {"steel", "crude_oil"}
    assert set(custom_commodity.training_prices(prices, "custom_gc")) == {"steel", "crude_oil", "custom_gc"}
    assert set(custom_commodity.training_prices(prices, "rubber")) == {"steel", "crude_oil", "rubber"}


def test_a_broken_saved_file_does_not_block_the_others():
    storage.save("chats", "news_steel", [{"role": "user", "text": "x"}])
    (storage.SAVED_DIR / "chats" / "news_corn.json").write_text("{hong", encoding="utf-8")
    storage.items.cache_clear()
    assert list(storage.items("chats")) == ["news_steel"]


@pytest.mark.parametrize("make, report, expected", [
    (word.news_docx, NEWS, ["Yếu tố đẩy giá tăng", "Tồn kho giảm 5% [1]", "Họp OPEC", "[1] Tin thép. cafef.vn, 20/12/2026. https://cafef.vn/a"]),
    (word.companies_docx, INDUSTRY, ["Xếp loại doanh nghiệp", "Suy luận của mô hình (suy luận, không có nguồn trực tiếp)"]),
])
def test_word_file_opens_and_holds_the_report(make, report, expected):
    body = make("Thép HRC", {"report": report, "sources": SOURCES, "time": datetime(2026, 12, 22, 9)})
    doc = Document(io.BytesIO(body))
    text = "\n".join(p.text for p in doc.paragraphs)
    assert all(e in text for e in expected), text
    if report is INDUSTRY:
        assert [c.text for c in doc.tables[0].rows[1].cells] == ["Hoa Sen", "Rủi ro", "Tồn kho giảm 5% [1]", "Tồn kho cuối quý"]


def test_older_prices_are_downloaded_once_and_joined_without_overlap(monkeypatch):
    old = pd.DataFrame({"date": pd.bdate_range("2010-01-01", periods=10), "close": range(10)})
    calls = []
    monkeypatch.setattr(data_loader, "_download", lambda tickers, period: calls.append(period) or {tickers[0]: old})
    recent = pd.DataFrame({"date": old["date"].iloc[6:], "close": 99.0})
    for _ in range(2):
        joined = data_loader.with_older_prices("CL=F", recent)
        assert joined["date"].is_unique and joined["close"].tolist() == [0, 1, 2, 3, 4, 5, 99, 99, 99, 99]
    assert calls == ["max"]


def test_older_prices_failing_to_load_keeps_recent_ones(monkeypatch):
    monkeypatch.setattr(data_loader, "_download", lambda tickers, period: {})
    recent = pd.DataFrame({"date": pd.bdate_range("2020-01-01", periods=3), "close": 1.0})
    assert data_loader.with_older_prices("CL=F", recent) is recent


def test_chat_rules_do_not_mention_report_fields():
    """Nhắc tới trường dữ liệu trong câu hỏi tự do làm mô hình trả lời bằng JSON."""
    assert "sources" not in RULES and REPORT_RULES.startswith(RULES)


@pytest.mark.parametrize("firecrawl_key, used", [("fc-x", "firecrawl"), ("", "openai")])
def test_web_questions_work_with_either_search_key(monkeypatch, firecrawl_key, used):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-x")
    monkeypatch.setenv("FIRECRAWL_API_KEY", firecrawl_key)
    storage.save("news", "steel", {"report": NEWS, "sources": [], "time": datetime.now()})
    called = []
    monkeypatch.setattr(chat, "firecrawl", lambda *a, **k: called.append("firecrawl") or SOURCES)
    monkeypatch.setattr(chat, "openai_search", lambda *a: called.append("openai") or SOURCES)
    monkeypatch.setattr(chat, "generate", lambda prompt: "trả lời")
    assert chat.ask("news", "steel", "Vì sao?", True)[-1]["found"] == SOURCES and called == [used]
