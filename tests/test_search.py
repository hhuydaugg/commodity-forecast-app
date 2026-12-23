from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest

from agents import analysis_agent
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
    assert search.to_date("hôm qua") == "hôm qua" and search.to_date("last week") == "tuần trước"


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


OPENAI_REPLY = {"output": [
    {"type": "web_search_call", "action": {"type": "open_page"}, "results": [{"type": "text_result", "url": "https://vneconomy.vn/a", "snippet": "\ue200cite\ue202turn1view0\ue201 [wordlim: 200] Crawled: today; Content type: text/html; Source: open({}); Total lines: 9\nL0: Trang chủ\nL1: 【7†Chi tiết†x.vn】"}]},
    {"type": "web_search_call", "action": {"type": "search"}, "results": [
        {"type": "text_result", "url": "https://vneconomy.vn/a", "snippet": "\ue200cite\ue202turn0search0\ue201 [wordlim: 200] Published: yesterday; Crawled: today; HRC lên 541 USD/tấn"},
        {"type": "text_result", "url": "https://khong-duoc-chon.vn/x", "snippet": "Published: today; rác"}]},
    {"type": "message", "content": [{"type": "output_text", "text": "Tin mới:\n- Giá tăng 2% (a)\n- Tồn kho giảm 5% (b) (c)", "annotations": [
        {"type": "url_citation", "url": "https://vneconomy.vn/a?utm_source=openai", "title": "Giá HRC", "start_index": 23, "end_index": 26},
        {"type": "url_citation", "url": "https://www.reuters.com/b#p2", "title": "", "start_index": 45, "end_index": 48},
        {"type": "url_citation", "url": "https://www.facebook.com/c", "title": "FB", "start_index": 49, "end_index": 52}]}]},
]}


def test_openai_results_keep_the_original_excerpt_of_cited_pages():
    first, second = search.parse_openai(OPENAI_REPLY)
    assert (first["url"], first["title"], first["source"]) == ("https://vneconomy.vn/a", "Giá HRC", "vneconomy.vn")
    assert first["text"] == "HRC lên 541 USD/tấn\nTrang chủ\nChi tiết"
    assert first["date"] == (datetime.now() - timedelta(days=1)).strftime("%d/%m/%Y")
    # không có đoạn trích gốc thì còn dòng mô hình viết về bài đó
    assert (second["url"], second["title"], second["text"]) == ("https://www.reuters.com/b", "reuters.com", "Tồn kho giảm 5%")


def test_both_services_are_used_and_one_failing_is_only_a_note(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    found = [{"title": str(i), "url": f"https://o.vn/{i}", "source": "o.vn", "date": "", "text": "x"} for i in range(3)]
    monkeypatch.setattr(search, "openai_news", lambda name, days, vietnam: found if vietnam else [])
    monkeypatch.setattr(search, "google_news", lambda *a: pytest.fail("đủ bài thì không cần"))
    monkeypatch.setattr(search.requests, "post", reply(200, PAYLOAD))
    items, note = search.search_news("Thép", "steel", 7, True, False)
    assert len(items) == 5 and note == ""
    search._run.clear()
    monkeypatch.setattr(search.requests, "post", reply(402))
    items, note = search.search_news("Thép", "steel", 7, True, False)
    assert len(items) == 3 and "credit" in note and "Google" not in note
    monkeypatch.delenv("FIRECRAWL_API_KEY")  # chỉ có khoá OpenAI là cách dùng bình thường, không phải lỗi
    assert search.search_news("Thép", "steel", 7, True, False) == (search.rank(found), "")


def test_companies_are_searched_for_recent_news(monkeypatch):
    industries = [{"nganh": "x", "doanh_nghiep": ["Công ty Cổ phần Tập đoàn Hòa Phát (HPG)", "B", "C", "D"]}]
    asked, scraped = [], []
    page = lambda url: [{"title": "t", "url": url, "source": "s", "date": "", "text": ""}]  # noqa: E731
    monkeypatch.setattr(analysis_agent, "firecrawl", lambda queries, source="news", **k: scraped.append((source, queries)) or page("https://f"))
    monkeypatch.setattr(analysis_agent, "openai_news", lambda *a: [])
    monkeypatch.setattr(analysis_agent, "openai_search", lambda task, days: asked.append(task) or page(f"https://o/{len(task)}"))
    analysis_agent.search_companies("Thép", industries)
    assert ("news", ["Hòa Phát B C", "D"]) in scraped and asked == []  # chỉ có Firecrawl thì vẫn tìm tin mới
    scraped.clear()
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    items, note = analysis_agent.search_companies("Thép", industries)
    assert [s for s, _ in scraped] == ["web"] and len(items) == 3 and note == ""
    assert any("Công ty Cổ phần Tập đoàn Hòa Phát (HPG); B; C." in a for a in asked) and any("sau: D." in a for a in asked)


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


def test_a_company_listed_under_two_spellings_is_not_reported_as_skipped():
    report = SimpleNamespace(companies=[SimpleNamespace(name="Masan MEATLife"), SimpleNamespace(name="Dabaco (DBC)")])
    industries = [{"nganh": "x", "doanh_nghiep": ["Masan MEATLife (MEATDeli)", "Dabaco"]}, {"nganh": "y", "doanh_nghiep": ["Masan MEATLife", "Vissan"]}]
    assert analysis_agent.missing_companies(report, industries) == ["Vissan"]
