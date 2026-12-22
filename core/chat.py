"""Hỏi đáp dựa trên báo cáo đang mở."""

from agents.analysis_agent import BANKING
from agents.news_agent import ECONOMICS, RULES, format_sources
from config import FIRECRAWL_KEY
from core import storage
from core.llm_client import generate
from core.search import firecrawl, openai_ready, openai_search
from core.settings import api_key


def ask(kind: str, cid: str, question: str, use_web: bool) -> list[dict]:
    """Trả lời một câu hỏi về báo cáo và trả về cả cuộc hỏi đáp."""
    entry, key = storage.items(kind)[cid], f"{kind}_{cid}"
    history = storage.items("chats").get(key, [])
    found = []
    if use_web:
        by_openai = openai_ready() and not api_key(FIRECRAWL_KEY)
        found = openai_search(f"Tìm tài liệu để trả lời câu hỏi: {question}", 365) if by_openai else firecrawl([question], source="web", limit=5)
    past = "\n".join(f"{t['role']}: {t['text']}" for t in history[-6:])
    answer = generate(f"""Trả lời câu hỏi của chuyên viên ngân hàng dựa trên báo cáo và nguồn dưới đây.

{ECONOMICS}
{BANKING if kind == "companies" else ""}

{RULES}
- Trả lời thẳng vào câu hỏi trong một đến ba đoạn ngắn, chữ thường, không dùng Markdown. Không đủ thông tin thì nói rõ thiếu gì.
- Ghi nguồn bằng tên báo trong ngoặc đơn.

<bao_cao>
{entry["report"].model_dump_json()}
</bao_cao>
{format_sources(entry["sources"] + found)}
Hội thoại trước đó:
{past}

Câu hỏi: {question}""")
    history = [*history, {"role": "user", "text": question}, {"role": "assistant", "text": answer, "found": found}]
    storage.save("chats", key, history)
    return history
