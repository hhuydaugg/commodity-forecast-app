"""Đánh giá tác động của biến động giá tới ngành và doanh nghiệp, kèm góc nhìn cho vay."""

import re
from typing import Literal

from pydantic import BaseModel, Field

from agents.news_agent import ECONOMICS, REPORT_RULES, Point, format_extras, format_sources, keep_valid_sources
from config import FIRECRAWL_KEY
from core.llm_client import generate
from core.search import firecrawl, gather, openai_news, openai_ready, openai_search, rank
from core.settings import api_key

MAX_COMPANY_SEARCHES = 5  # mỗi lần tìm tốn khoảng 6 credit Firecrawl
# Tên trong hồ sơ ngân hàng thường là tên pháp lý đầy đủ, quá dài để tìm.
LEGAL_FORM = re.compile(r"^(?:tổng\s+)?(?:công\s+ty|cty)\s+(?:cổ\s+phần|cp|tnhh)\s+(?:(?:mtv|một\s+thành\s+viên|hai\s+thành\s+viên(?:\s+trở\s+lên)?)\s+)?(?:tập\s+đoàn\s+)?", re.IGNORECASE)

BANKING = """Góc nhìn thẩm định tín dụng, xét lần lượt cho từng doanh nghiệp:
1. Vị trí trong chuỗi giá trị: mua vào, bán ra hay cả hai; mặt hàng này chiếm phần lớn hay nhỏ trong chi phí hoặc doanh thu.
2. Khả năng chuyển giá: mức cạnh tranh, hợp đồng giá cố định hay thả nổi, có phòng hộ giá không.
3. Biên lợi nhuận và dòng tiền: giá đổi làm giá vốn, tồn kho, kỳ thu tiền và nhu cầu vốn lưu động đổi theo hướng nào.
   Giá giảm sau khi đã trữ hàng giá cao cũng là rủi ro.
4. Khả năng trả nợ: đòn bẩy, khả năng trả lãi, hệ số trả nợ DSCR, vay ngoại tệ trong khi doanh thu bằng đồng.
5. Tài sản bảo đảm: hàng tồn kho và khoản phải thu mất giá đúng lúc doanh nghiệp yếu đi thì không bù được rủi ro.
Có số liệu trong nguồn thì tính thử khi giá đổi 20 đến 30 phần trăm và viết rõ phép tính. Không có thì nêu con số cần xin
từ doanh nghiệp, tuyệt đối không tự đặt ra tỷ trọng chi phí, biên lợi nhuận hay hệ số nợ."""

COMPANY_NEWS = """Tìm tin mới nhất về từng doanh nghiệp Việt Nam sau: {}.
Ưu tiên tin trong 90 ngày qua, không có thì lùi tối đa 12 tháng. Cần đủ cả tin tốt lẫn tin xấu: kết quả kinh doanh quý gần nhất,
nợ vay, dòng tiền, tồn kho, mở rộng hoặc cắt giảm công suất, đơn hàng, trái phiếu, xử phạt, kiện tụng, nợ thuế, thay đổi lãnh đạo.
Bài nói về một doanh nghiệp khác trùng hoặc gần giống tên thì bỏ. Liệt kê tối đa 3 bài khác nhau cho mỗi doanh nghiệp."""


class Company(Point):
    name: str = Field(description="Tên doanh nghiệp, chép đúng như trong danh sách")
    text: str = Field(description="Nêu trước số liệu của doanh nghiệp này nếu nguồn có (doanh thu, lợi nhuận, nợ, tồn kho), rồi giá đổi tác động qua kênh nào: chi phí hoặc doanh thu, rồi biên lợi nhuận và dòng tiền, rồi khả năng trả nợ. Hai đến bốn câu, giữ nguyên số liệu trong nguồn")
    impact: Literal["hưởng lợi", "cần theo dõi", "rủi ro"] = Field(description="Tác động ròng lên khả năng trả nợ nếu giá đi theo kịch bản cơ sở")
    check: str = Field(description="Hai đến ba số liệu hoặc hồ sơ quan trọng nhất cần xin riêng doanh nghiệp này để khẳng định hoặc bác bỏ nhận định trên. Không dùng chung một danh sách cho mọi doanh nghiệp")


class Scenario(BaseModel):
    name: Literal["tích cực", "cơ sở", "tiêu cực"]
    trigger: str = Field(description="Điều gì xảy ra thì rơi vào kịch bản này, kèm mức giá nếu phần dự báo giá có khoảng giá")
    effect: str = Field(description="Bên mua và bên bán chịu tác động ra sao tới biên lợi nhuận và dòng tiền, nhóm nào nặng nhất")


class IndustryReport(BaseModel):
    headline: str = Field(description="Kết luận chính trong một câu ngắn, khớp với hướng giá gần đây và khoảng dự báo")
    confidence: Literal["cao", "trung bình", "thấp"]
    confidence_reason: str = Field(description="Vì sao chọn mức tin cậy này, một câu")
    industry: list[Point] = Field(description="Quy mô, cung cầu, công suất và dự án mới, tồn kho, xuất nhập khẩu, mức cạnh tranh, vị trí của mặt hàng trong chuỗi giá trị")
    outlook: list[Point] = Field(description="Triển vọng 1 đến 6 tháng và 6 đến 12 tháng: động lực, rủi ro, yếu tố nào tạm thời và yếu tố nào kéo dài")
    leaders: list[Point] = Field(description="Doanh nghiệp đầu ngành: thị phần, lợi thế, kết quả kinh doanh gần nhất")
    companies: list[Company] = Field(description="Đủ mọi doanh nghiệp trong danh sách, mỗi doanh nghiệp một dòng")
    scenarios: list[Scenario]
    lending_short: list[Point] = Field(description="Lưu ý khi cho vay dưới 12 tháng: vòng quay vốn lưu động, kỳ thu tiền, tuổi và giá trị tồn kho, tài sản bảo đảm, hạn mức khi giá đầu vào tăng")
    lending_long: list[Point] = Field(description="Lưu ý khi cho vay trên 12 tháng hoặc cho vay dự án: công suất và đầu ra, cạnh tranh, vốn tự có, DSCR khi giá đổi 20 đến 30 phần trăm")
    risks: list[Point] = Field(description="Rủi ro tiềm ẩn khác: chính sách, môi trường, tỷ giá và lãi suất, phụ thuộc nguyên liệu nhập khẩu, địa chính trị, sự kiện ít xảy ra nhưng thiệt hại lớn")
    missing: str = Field(description="Thông tin quan trọng mà các nguồn không có")


def search_companies(name: str, industries: list[dict]) -> tuple[list[dict], str]:
    """Tìm kết quả kinh doanh và tin mới nhất về ngành và doanh nghiệp. Trả về (nguồn, ghi chú khi có lượt tìm lỗi)."""
    # Tên ngắn -> tên đầy đủ. Bỏ mã trong ngoặc và loại hình công ty: câu dài hơn thì Firecrawl gần như không trả kết quả.
    names = {LEGAL_FORM.sub("", _bare(d)): d for i in industries for d in i["doanh_nghiep"]}
    groups = [list(names)[i:i + 3] for i in range(0, len(names), 3)][:MAX_COMPANY_SEARCHES]
    jobs = []
    if api_key(FIRECRAWL_KEY) or not openai_ready():  # thiếu cả hai khoá thì để Firecrawl nói cách thêm khoá
        queries = [f"ngành {name} Việt Nam cung cầu sản lượng"] + [f"{' '.join(g)} kết quả kinh doanh" for g in groups]
        jobs.append(lambda: firecrawl(queries, source="web", limit=4, within=("qdr:y",)))
        if not openai_ready():
            jobs.append(lambda: firecrawl([" ".join(g) for g in groups], limit=4, within=("qdr:m",)))
    if openai_ready():
        jobs.append(lambda: openai_news(name, 30, True))
        jobs += [lambda g=g: openai_search(COMPANY_NEWS.format("; ".join(names[n] for n in g)), 365) for g in groups]
    items, notes = gather(jobs)
    return rank(items), " ".join(notes if items else [*notes, "Báo cáo này không có nguồn từ web."])


def analyze_industry(
    name: str, industries: list[dict], sources: list[dict], forecast_note: str = "", pdf_text: str = "", note: str = "",
) -> IndustryReport:
    listed = "\n".join(f"- {i['nganh']}: {', '.join(i['doanh_nghiep'])}" for i in industries)
    report = generate(
        f"""Bạn là chuyên viên phân tích kinh tế ngành và rủi ro tín dụng của một ngân hàng Việt Nam. Đánh giá giá "{name}"
thay đổi thì các ngành và doanh nghiệp dưới đây chịu tác động ra sao, để đồng nghiệp thẩm định tham khảo.

{ECONOMICS}

{BANKING}

{REPORT_RULES}
- Đánh giá khách quan: xét cả tin tốt lẫn tin xấu, dùng số liệu của kỳ mới nhất và nói rõ là kỳ nào. Tin cũ và tin mới trái nhau thì theo tin mới.
  Thông tin chỉ do chính doanh nghiệp công bố thì nói rõ như vậy. Không tìm thấy tin về doanh nghiệp nào thì nói là chưa tìm thấy, đừng coi đó là tin tốt.
- Xếp loại đủ mọi doanh nghiệp trong danh sách. Thiếu bằng chứng thì chọn "cần theo dõi" và nói rõ cần kiểm tra gì.
- Phân biệt doanh nghiệp mua mặt hàng này làm đầu vào với doanh nghiệp bán ra: giá tăng tác động ngược nhau.
- Phần cho vay chỉ nêu điều cần lưu ý và cần kiểm tra. Không khuyến nghị giải ngân, thu hẹp hay từ chối tín dụng.

Danh sách ngành và doanh nghiệp:
{listed}

{forecast_note}

{format_sources(sources)}
{format_extras(pdf_text, note)}""",
        IndustryReport,
    )
    return keep_valid_sources(report, len(sources))


def missing_companies(report: IndustryReport, industries: list[dict]) -> list[str]:
    """Doanh nghiệp có trong danh sách nhưng mô hình bỏ sót, để báo ra thay vì im lặng."""
    done = {_bare(c.name).lower() for c in report.companies}
    names = dict.fromkeys(e for i in industries for e in i["doanh_nghiep"])
    return [n for n in names if _bare(n).lower() not in done]


def _bare(name: str) -> str:
    """Bỏ mã hoặc tên khác trong ngoặc: danh mục có cả “Masan MEATLife” lẫn “Masan MEATLife (MEATDeli)”."""
    return re.sub(r"\s*\(.*?\)", "", name).strip()
