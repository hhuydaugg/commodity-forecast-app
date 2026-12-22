from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest

from agents.news_agent import NewsReport, keep_valid_sources
from core import search

# Rút gọn từ ví dụ trong tài liệu API v2 của Firecrawl.
PAYLOAD = {
    "success": True,
    "data": {
        "news": [
            {"title": "Steel rises", "snippet": "HRC up 2%", "url": "https://www.reuters.com/a", "date": "2 days ago", "position": 1},
            {"title": None, "url": "https://x.com/no-title"},
            {"title": "Bad link", "url": "javascript:alert(1)"},
            {"title": "Trang bị loại", "url": "https://www.facebook.com/groups/1"},
        ],
        "web": [{"title": "Thép", "description": "Cung cầu", "markdown": "![ảnh](https://x/i.png) Giá [HRC](https://x) tăng", "url": "https://blog.example.com/b"}],
    },
}


@pytest.fixture(autouse=True)
def key(monkeypatch):
    search._run.clear()
    monkeypatch.setenv("FIRECRAWL_API_KEY", "fc-test")


def reply(status, payload=None):
    return lambda *a, **k: SimpleNamespace(status_code=status, json=lambda: payload)


def test_parses_news_and_web_and_drops_unusable_rows(monkeypatch):
    monkeypatch.setattr(search.requests, "post", reply(200, PAYLOAD))
    items = search.firecrawl(["thép"])
    assert [i["url"] for i in items] == ["https://www.reuters.com/a", "https://blog.example.com/b"]
    assert (items[0]["source"], items[0]["text"]) == ("reuters.com", "HRC up 2%")
    assert items[0]["date"] == (datetime.now() - timedelta(days=2)).strftime("%d/%m/%Y")
    assert items[1]["text"] == "Giá HRC tăng"


def test_dates_are_shown_the_vietnamese_way():
    assert search.to_date("Dec 20, 2026") == "20/12/2026"
    assert search.to_date("hôm qua") == "hôm qua"


def test_one_failed_query_does_not_lose_the_others(monkeypatch):
    replies = iter([(500, None), (200, PAYLOAD)])
    monkeypatch.setattr(search, "ThreadPoolExecutor", lambda n: ThreadPoolExecutor(1))
    monkeypatch.setattr(search.requests, "post", lambda *a, **k: reply(*next(replies))())
    assert len(search.firecrawl(["a", "b"])) == 2


def test_few_results_are_topped_up_from_google_news(monkeypatch):
    monkeypatch.setattr(search.requests, "post", reply(200, {"data": {"news": []}}))
    monkeypatch.setattr(search, "google_news", lambda *a: [{"title": "t", "url": "https://u", "source": "s", "date": "", "text": ""}])
    items, note = search.search_news("Thép", "steel", 7, True, False)
    assert len(items) == 1 and "Google News" in note


@pytest.mark.parametrize("status,text", [(401, "không hợp lệ"), (402, "credit"), (429, "tần suất"), (500, "500")])
def test_failure_becomes_a_note_not_a_news_item(monkeypatch, status, text):
    monkeypatch.setattr(search.requests, "post", reply(status))
    monkeypatch.setattr(search, "google_news", lambda *a: [{"title": "t", "url": "https://u", "source": "s", "date": "", "text": ""}])
    items, note = search.search_news("Thép", "steel", 7, True, False)
    assert text in note and "Google News" in note
    assert [i["title"] for i in items] == ["t"]


def test_missing_key_never_calls_firecrawl(monkeypatch):
    monkeypatch.delenv("FIRECRAWL_API_KEY")
    monkeypatch.setattr(search.requests, "post", lambda *a, **k: pytest.fail("không được gọi"))
    with pytest.raises(search.SearchError, match="khoá Firecrawl"):
        search.firecrawl(["thép"])


def test_trusted_sources_come_first_without_duplicates():
    a, b = {"url": "1", "source": "blog.vn"}, {"url": "2", "source": "cafef.vn"}
    assert search.rank([a, b, a]) == [b, a]


def test_citations_to_missing_sources_are_removed():
    point = {"text": "x", "sources": [1, 9, 0, 2, 2]}
    report = NewsReport(headline="h", direction="tăng", confidence="thấp", confidence_reason="r",
                        drivers=[{**point, "effect": "tăng"}], vietnam=[point], world=[], outlook=[], watch=[], missing="")
    keep_valid_sources(report, 2)
    assert report.drivers[0].sources == report.vietnam[0].sources == [1, 2]
