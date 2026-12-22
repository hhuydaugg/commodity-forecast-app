"""Tìm tin và tài liệu bằng Firecrawl; khi không dùng được thì lấy tin từ Google News RSS."""

import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from urllib.parse import quote_plus, urlparse

import feedparser
import requests

from config import FIRECRAWL_KEY
from core.cache import ttl_cache
from core.settings import api_key

FIRECRAWL_URL = "https://api.firecrawl.dev/v2/search"

TRUSTED_DOMAINS = (
    "reuters.com", "bloomberg.com", "ft.com", "cnbc.com", "finance.yahoo.com", "marketwatch.com",
    "businessinsider.com", "investing.com", "tradingeconomics.com",
    "vneconomy.vn", "cafef.vn", "vietstock.vn", "thoibaotaichinhvietnam.vn",
    "moit.gov.vn", "gso.gov.vn", "nso.gov.vn", "customs.gov.vn",
)
EXCLUDE_DOMAINS = (
    "tiktok.com", "facebook.com", "youtube.com", "instagram.com",
    "kenh14.vn", "soha.vn", "eva.vn", "gamek.vn",
)
MIN_ITEMS = 3  # mỗi nhóm trong nước hoặc quốc tế có ít bài hơn thì lấy thêm tiêu đề từ Google News
MAX_ARTICLE_CHARS = 3000
ERRORS = {
    401: "Khoá Firecrawl không hợp lệ. Kiểm tra lại trong Cài đặt.",
    402: "Tài khoản Firecrawl đã hết credit.",
    403: "Firecrawl từ chối yêu cầu này. Kiểm tra quyền của khoá.",
    429: "Firecrawl đang giới hạn tần suất. Chờ một phút rồi thử lại.",
}


class SearchError(Exception):
    """Lỗi tìm kiếm, kèm câu giải thích đọc được cho người dùng."""


def firecrawl(queries: list[str], source: str = "news", limit: int = 6, within: tuple[str, ...] = ("",), vietnam: bool = True) -> list[dict]:
    """Tìm song song mọi truy vấn trong mọi khoảng thời gian (qdr:d, qdr:w, qdr:m, qdr:y), kèm nội dung bài.

    Tốn 2 credit mỗi lần tìm và khoảng 1 credit mỗi bài. Lỗi chỉ được báo khi không lần tìm nào thành công.
    """
    key = api_key(FIRECRAWL_KEY)
    if not key:
        raise SearchError("Chưa có khoá Firecrawl. Thêm khoá trong Cài đặt.")
    bodies = [
        {
            "query": q[:500], "sources": [source], "limit": limit, "timeout": 45000, "country": "VN" if vietnam else "US",
            # PDF tính tiền theo trang: không giới hạn thì một lần tìm có thể tốn hơn 60 credit.
            "scrapeOptions": {"formats": ["markdown"], "onlyMainContent": True, "parsers": [{"type": "pdf", "maxPages": 3}]},
            **({"location": "Vietnam"} if vietnam else {}), **({"tbs": w} if w else {}),
        }
        for q in queries for w in within
    ]
    return _run(bodies, key)


@ttl_cache(30 * 60)
def _run(bodies: list[dict], _key: str) -> list[dict]:
    items, errors = [], []
    with ThreadPoolExecutor(4) as pool:
        for job in [pool.submit(_post, body, _key) for body in bodies]:
            try:
                items += job.result()
            except SearchError as e:
                errors.append(e)
    if errors and not items:
        raise errors[0]
    return items


def _post(body: dict, key: str) -> list[dict]:
    try:
        r = requests.post(FIRECRAWL_URL, json=body, headers={"Authorization": f"Bearer {key}"}, timeout=60)
    except requests.RequestException as e:
        raise SearchError("Không kết nối được Firecrawl.") from e
    if r.status_code != 200:
        raise SearchError(ERRORS.get(r.status_code, f"Firecrawl báo lỗi {r.status_code}."))
    return parse_firecrawl(r.json())


def parse_firecrawl(payload: dict) -> list[dict]:
    """Đưa kết quả news và web về cùng một dạng, bỏ dòng thiếu tiêu đề, sai địa chỉ hoặc thuộc trang bị loại."""
    data = payload.get("data") or {}
    rows = [*(data.get("news") or []), *(data.get("web") or [])]
    return [
        {
            "title": row["title"], "url": row["url"], "source": domain(row["url"]), "date": to_date(row.get("date") or ""),
            "text": plain_text(row.get("markdown") or "") or row.get("snippet") or row.get("description") or "",
        }
        for row in rows
        if row.get("title") and str(row.get("url", "")).startswith(("http://", "https://"))
        # Lọc ở đây vì gửi excludeDomains làm nguồn news của Firecrawl trả kết quả sai hoặc rỗng (thử 12/2026).
        and not domain(row["url"]).endswith(EXCLUDE_DOMAINS)
    ]


def plain_text(markdown: str) -> str:
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", markdown)
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    return re.sub(r"\s*\n\s*", "\n", text).strip()[:MAX_ARTICLE_CHARS]


def to_date(text: str) -> str:
    """'2 days ago' hoặc 'Dec 20, 2026' -> '20/12/2026'. Dạng lạ thì giữ nguyên."""
    ago = re.fullmatch(r"(\d+) (minute|hour|day|week|month)s? ago", text)
    if ago:
        days = {"minute": 1 / 1440, "hour": 1 / 24, "day": 1, "week": 7, "month": 30}[ago[2]]
        return (datetime.now() - timedelta(days=int(ago[1]) * days)).strftime("%d/%m/%Y")
    try:
        return datetime.strptime(text, "%b %d, %Y").strftime("%d/%m/%Y")
    except ValueError:
        return text


def google_news(query: str, days: int, vietnam: bool, limit: int = 8) -> list[dict]:
    locale = "hl=vi&gl=VN&ceid=VN:vi" if vietnam else "hl=en-US&gl=US&ceid=US:en"
    url = f"https://news.google.com/rss/search?q={quote_plus(f'{query} when:{days}d')}&{locale}"
    try:
        r = requests.get(url, timeout=20)
        r.raise_for_status()
    except requests.RequestException as e:
        raise SearchError("Không kết nối được Google News.") from e
    items = []
    for entry in feedparser.parse(r.content).entries[:limit]:
        publisher = entry.get("source", {}).get("title", "Google News")
        published = entry.get("published_parsed")
        items.append({
            "title": entry.title.removesuffix(f" - {publisher}"), "url": entry.link, "source": publisher,
            "date": datetime(*published[:3]).strftime("%d/%m/%Y") if published else "", "text": "",
        })
    return items


def search_news(name: str, name_en: str, days: int, vietnam: bool, world: bool) -> tuple[list[dict], str]:
    """Trả về (danh sách tin, ghi chú). Ghi chú khác rỗng khi phải lấy thêm từ nguồn dự phòng."""
    within = ("qdr:w",) if days <= 7 else ("qdr:w", "qdr:m")
    # Câu dài hơn thì Firecrawl hay trả về rỗng.
    searches = []
    if vietnam:
        searches.append(([f"giá {name} thị trường", f"{name} cung cầu xuất nhập khẩu"], f"giá {name}", True))
    if world:
        searches.append(([f"{name_en} price"], f"{name_en} price", False))

    items, note, error = [], "", None
    for queries, backup_query, in_vietnam in searches:
        found = []
        try:
            found = rank(firecrawl(queries, within=within, vietnam=in_vietnam))
        except SearchError as e:
            note = f"{e} Đang dùng tạm Google News, chỉ có tiêu đề nên phân tích sẽ sơ sài hơn."
        if len(found) < MIN_ITEMS:
            try:
                found += google_news(backup_query, days, in_vietnam)
                note = note or "Firecrawl tìm được ít bài nên danh sách có thêm tiêu đề từ Google News."
            except SearchError as e:
                error = e  # chỉ báo lỗi khi cả hai nhóm đều không có gì
        items += found
    if error and not items:
        raise error
    return rank(items), note


def rank(items: list[dict]) -> list[dict]:
    """Bỏ tin trùng địa chỉ và đưa nguồn uy tín lên trước, giữ nguyên thứ tự còn lại."""
    unique = list({item["url"]: item for item in reversed(items)}.values())[::-1]
    return sorted(unique, key=lambda i: not i["source"].endswith(TRUSTED_DOMAINS))


def domain(url: str) -> str:
    return urlparse(url).netloc.removeprefix("www.")
