"""Tìm tin bằng Firecrawl và công cụ tìm web của OpenAI; ít kết quả thì lấy thêm tiêu đề từ Google News RSS."""

import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from urllib.parse import quote_plus, urldefrag, urlparse

import feedparser
import requests

from config import FIRECRAWL_KEY, LLM_PROVIDERS
from core.cache import ttl_cache
from core.llm_client import short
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
OPENAI = LLM_PROVIDERS["openai"]
OPENAI_SEARCHES = 3  # mỗi lượt gồm vài truy vấn; để mô hình tự quyết thì một lần tìm mất hơn một phút và 60.000 token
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


def openai_ready() -> bool:
    return bool(api_key(OPENAI["key"]))


def openai_news(name: str, days: int, vietnam: bool) -> list[dict]:
    where = "tại Việt Nam" if vietnam else "trên thị trường quốc tế, tìm bằng tiếng Anh"
    return openai_search(f"""Tìm tin đăng trong {days} ngày qua về giá và cung cầu "{name}" {where}.
Ưu tiên bài có số liệu về giá, sản lượng, tồn kho, xuất nhập khẩu hoặc chính sách thuế.
Liệt kê tối đa 8 bài khác nhau.""", days, vietnam)


def openai_search(task: str, days: int, vietnam: bool = True) -> list[dict]:
    """Bài do mô hình của OpenAI tìm và chọn. Nội dung là đoạn trích gốc của bài, không phải lời mô hình kể lại."""
    return _openai_search(task, days, vietnam, f"{datetime.now():%d/%m/%Y}", api_key(OPENAI["key"]))


@ttl_cache(30 * 60)
def _openai_search(task: str, days: int, vietnam: bool, today: str, _key: str) -> list[dict]:
    from openai import OpenAI

    try:
        reply = OpenAI(api_key=_key, timeout=120).responses.create(
            model=OPENAI["model"], max_tool_calls=OPENAI_SEARCHES, include=["web_search_call.results"],
            tools=[{"type": "web_search", "user_location": {"type": "approximate", "country": "VN" if vietnam else "US"}}],
            input=f"""Hôm nay là {today}. {task}

Chọn nguồn từ báo kinh tế, cơ quan nhà nước, sở giao dịch chứng khoán, hiệp hội ngành và hãng tin hàng hoá.
Bỏ trang chủ, trang danh mục, bảng giá tự động và bài quảng cáo. Mỗi bài viết một dòng ngắn nêu số liệu chính và trích dẫn đúng bài đó.""",
        )
    except Exception as e:  # SDK có nhiều loại lỗi riêng
        raise SearchError(f"Tìm web bằng OpenAI báo lỗi: {short(e)}") from e
    oldest = datetime.now() - timedelta(days=days + 1)
    return [i for i in parse_openai(reply.model_dump()) if not (d := _day(i["date"])) or d >= oldest]


def parse_openai(reply: dict) -> list[dict]:
    """Lấy các bài mô hình đã trích dẫn, ghép với đoạn trích gốc mà công cụ tìm trả về."""
    excerpts, items = {}, {}
    calls = [o for o in reply["output"] if o["type"] == "web_search_call"]
    # Đoạn trích lúc tìm chỉ gồm câu liên quan nên đứng trước; trang mở ra thì lẫn cả thanh điều hướng.
    for call in sorted(calls, key=lambda c: c["action"]["type"] != "search"):
        for r in call.get("results") or []:
            if r.get("url"):
                excerpts.setdefault(_clean_url(r["url"]), []).append(r.get("snippet") or "")
    for part in (p for o in reply["output"] if o["type"] == "message" for p in o["content"] if p["type"] == "output_text"):
        for note in part["annotations"]:
            if note["type"] != "url_citation" or not usable(note["url"]):
                continue
            url, before = _clean_url(note["url"]), part["text"][:note["start_index"]]
            found = excerpts.get(url, [])
            published = re.search(r"Published: ([^;\n]+)", " ".join(found))
            items.setdefault(url, {
                "title": note["title"] or domain(url), "url": url, "source": domain(url), "date": to_date(published[1]) if published else "",
                # Tài liệu của OpenAI chưa cam kết trả đoạn trích, nên khi thiếu thì dùng dòng mô hình viết về bài đó.
                "text": _plain_excerpt("\n".join(found)) or before.rpartition("\n")[2].strip(" -*(["),
            })
    return list(items.values())


def _plain_excerpt(text: str) -> str:
    """Bỏ mã trích dẫn, phần đầu đề kỹ thuật, số dòng và ký hiệu liên kết mà công cụ tìm chèn vào."""
    text = re.sub(r"\ue200.*?\ue201|\[wordlim: \d+\]|\u200b", "", text)
    text = re.sub(r"(?:Published|Crawled|Content type|Source|Total lines): [^;\n]*(?:;|$)", "", text, flags=re.MULTILINE)
    text = re.sub(r"【\d+†([^】†]*)[^】]*】", r"\1", text)
    return plain_text(re.sub(r"^\s*L\d+: ?", "", text, flags=re.MULTILINE))


def _clean_url(url: str) -> str:
    return re.sub(r"[?&]utm_source=openai$", "", urldefrag(url).url)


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
        # Lọc ở đây vì gửi excludeDomains làm nguồn news của Firecrawl trả kết quả sai hoặc rỗng (thử 12/2026).
        if row.get("title") and usable(str(row.get("url", "")))
    ]


def usable(url: str) -> bool:
    return url.startswith(("http://", "https://")) and not domain(url).endswith(EXCLUDE_DOMAINS)


def plain_text(markdown: str) -> str:
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", markdown)
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    return re.sub(r"\s*\n\s*", "\n", text).strip()[:MAX_ARTICLE_CHARS]


def to_date(text: str) -> str:
    """'2 days ago', 'yesterday' hoặc 'Dec 20, 2026' -> '20/12/2026'. Dạng lạ thì giữ nguyên."""
    text = {"today": "0 day ago", "yesterday": "1 day ago", "last week": "tuần trước", "last month": "tháng trước"}.get(text, text)
    ago = re.fullmatch(r"(\d+) (minute|hour|day|week|month)s? ago", text)
    if ago:
        days = {"minute": 1 / 1440, "hour": 1 / 24, "day": 1, "week": 7, "month": 30}[ago[2]]
        return (datetime.now() - timedelta(days=int(ago[1]) * days)).strftime("%d/%m/%Y")
    try:
        return datetime.strptime(text, "%b %d, %Y").strftime("%d/%m/%Y")
    except ValueError:
        return text


def _day(text: str) -> datetime | None:
    try:
        return datetime.strptime(text, "%d/%m/%Y")
    except ValueError:
        return None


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


def gather(jobs: list) -> tuple[list[dict], list[str]]:
    """Chạy song song mọi lượt tìm. Lượt lỗi thành ghi chú, không làm mất kết quả của lượt khác."""
    items, notes = [], []
    with ThreadPoolExecutor(6) as pool:
        for job in [pool.submit(j) for j in jobs]:
            try:
                items += job.result()
            except SearchError as e:
                notes.append(str(e))
    return items, list(dict.fromkeys(notes))


def search_news(name: str, name_en: str, days: int, vietnam: bool, world: bool) -> tuple[list[dict], str]:
    """Trả về (danh sách tin, ghi chú). Có khoá nào thì tìm bằng dịch vụ đó; ghi chú khác rỗng khi có dịch vụ lỗi hoặc phải lấy thêm tiêu đề."""
    within = ("qdr:w",) if days <= 7 else ("qdr:w", "qdr:m")
    # Câu dài hơn thì Firecrawl hay trả về rỗng.
    searches = []
    if vietnam:
        searches.append(([f"giá {name} thị trường", f"{name} cung cầu xuất nhập khẩu"], f"giá {name}", True))
    if world:
        searches.append(([f"{name_en} price"], f"{name_en} price", False))

    def one(queries, backup_query, here):
        jobs = []
        if api_key(FIRECRAWL_KEY) or not openai_ready():  # thiếu cả hai khoá thì để Firecrawl nói cách thêm khoá
            jobs.append(lambda: firecrawl(queries, within=within, vietnam=here))
        if openai_ready():
            jobs.append(lambda: openai_news(name if here else name_en, days, here))
        return gather(jobs)

    items, notes, error = [], [], None
    with ThreadPoolExecutor(2) as pool:
        groups = list(pool.map(lambda s: one(*s), searches))
    for (_, backup_query, here), (found, problems) in zip(searches, groups):
        notes += problems
        if len(rank(found)) < MIN_ITEMS:
            try:
                found += google_news(backup_query, days, here)
                notes.append("Tìm được ít bài nên danh sách có thêm tin từ Google News, chỉ có tiêu đề nên phân tích sẽ sơ sài hơn.")
            except SearchError as e:
                error = e  # chỉ báo lỗi khi cả hai nhóm đều không có gì
        items += found
    if error and not items:
        raise error
    return rank(items), " ".join(dict.fromkeys(notes))


def rank(items: list[dict]) -> list[dict]:
    """Bỏ tin trùng địa chỉ và đưa nguồn uy tín lên trước, giữ nguyên thứ tự còn lại."""
    unique = list({item["url"]: item for item in reversed(items)}.values())[::-1]
    return sorted(unique, key=lambda i: not i["source"].endswith(TRUSTED_DOMAINS))


def domain(url: str) -> str:
    return urlparse(url).netloc.removeprefix("www.")
