"""Đánh giá tác động của biến động giá tới ngành và doanh nghiệp, kèm góc nhìn cho vay."""

import re
from typing import Literal

from pydantic import BaseModel, Field

from agents.news_agent import REPORT_RULES, Point, format_extras, format_sources, keep_valid_sources
from core.llm_client import generate
from core.search import SearchError, firecrawl, rank

MAX_COMPANY_SEARCHES = 5  # mỗi lần tìm tốn khoảng 6 credit Firecrawl


class Company(Point):
    name: str = Field(description="Tên doanh nghiệp, chép đúng như trong danh sách")
    impact: Literal["hưởng lợi", "cần theo dõi", "rủi ro"]
    check: str = Field(description="Số liệu hoặc hồ sơ cần kiểm tra thêm trước khi kết luận về doanh nghiệp này")


class Scenario(BaseModel):
    name: Literal["tích cực", "cơ sở", "tiêu cực"]
    trigger: str = Field(description="Điều gì xảy ra thì rơi vào kịch bản này")
    effect: str = Field(description="Tác động tới ngành và nhóm doanh nghiệp chịu ảnh hưởng nhiều nhất")


class IndustryReport(BaseModel):
    headline: str = Field(description="Kết luận chính trong một câu ngắn")
    confidence: Literal["cao", "trung bình", "thấp"]
    confidence_reason: str = Field(description="Vì sao chọn mức tin cậy này, một câu")
    industry: list[Point] = Field(description="Quy mô, cung cầu, dự án mới, xuất nhập khẩu, vị trí của mặt hàng trong chuỗi giá trị")
    outlook: list[Point] = Field(description="Triển vọng 1 đến 12 tháng: động lực và rủi ro")
    leaders: list[Point] = Field(description="Doanh nghiệp đầu ngành: thị phần, lợi thế, kết quả kinh doanh gần nhất")
    companies: list[Company] = Field(description="Đủ mọi doanh nghiệp trong danh sách, mỗi doanh nghiệp một dòng")
    scenarios: list[Scenario]
    lending_short: list[Point] = Field(description="Lưu ý khi cho vay dưới 12 tháng: vốn lưu động, dòng tiền, tồn kho, tài sản bảo đảm")
    lending_long: list[Point] = Field(description="Lưu ý khi cho vay trên 12 tháng: khả năng chịu biến động giá 20 đến 30 phần trăm, khả năng trả nợ")
    risks: list[Point] = Field(description="Rủi ro tiềm ẩn khác: chính sách, môi trường, tỷ giá, địa chính trị")
    missing: str = Field(description="Thông tin quan trọng mà các nguồn không có")


def search_companies(name: str, industries: list[dict]) -> tuple[list[dict], str]:
    """Tìm tài liệu về ngành và doanh nghiệp. Trả về (nguồn, ghi chú khi tìm không được)."""
    # Tìm mỗi lần tối đa ba tên, bỏ mã trong ngoặc: câu dài hơn thì Firecrawl gần như không trả kết quả.
    names = list(dict.fromkeys(re.sub(r"\s*\(.*?\)", "", d) for i in industries for d in i["doanh_nghiep"]))
    groups = [" ".join(names[i:i + 3]) for i in range(0, len(names), 3)][:MAX_COMPANY_SEARCHES]
    queries = [f"ngành {name} Việt Nam cung cầu sản lượng"] + [f"{g} kết quả kinh doanh" for g in groups]
    try:
        return rank(firecrawl(queries, source="web", limit=4, within=("qdr:y",))), ""
    except SearchError as e:
        return [], str(e)


def analyze_industry(
    name: str, industries: list[dict], sources: list[dict], forecast_note: str = "", pdf_text: str = "", note: str = "",
) -> IndustryReport:
    listed = "\n".join(f"- {i['nganh']}: {', '.join(i['doanh_nghiep'])}" for i in industries)
    report = generate(
        f"""Bạn là chuyên viên phân tích ngành của một ngân hàng Việt Nam. Đánh giá giá "{name}" thay đổi
thì các ngành và doanh nghiệp dưới đây chịu tác động ra sao, để đồng nghiệp thẩm định tham khảo.

{REPORT_RULES}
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
    done = {c.name.strip().lower() for c in report.companies}
    names = dict.fromkeys(e for i in industries for e in i["doanh_nghiep"])
    return [n for n in names if n.lower() not in done]
