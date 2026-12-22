"""Hỏi đáp dựa trên báo cáo đang mở."""

from agents.news_agent import RULES, format_sources
from core import storage
from core.llm_client import generate
from core.search import firecrawl


def ask(kind: str, cid: str, question: str, use_web: bool) -> list[dict]:
    """Trả lời một câu hỏi về báo cáo và trả về cả cuộc hỏi đáp."""
    entry, key = storage.items(kind)[cid], f"{kind}_{cid}"
    history = storage.items("chats").get(key, [])
    found = firecrawl([question], source="web", limit=5) if use_web else []
    past = "\n".join(f"{t['role']}: {t['text']}" for t in history[-6:])
    answer = generate(f"""Trả lời câu hỏi của chuyên viên ngân hàng dựa trên báo cáo và nguồn dưới đây.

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
