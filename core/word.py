"""Xuất báo cáo tin tức và báo cáo doanh nghiệp ra file Word."""

import io
import re

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.opc.constants import RELATIONSHIP_TYPE
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

FONT = "Times New Roman"
INFERRED = " (suy luận, không có nguồn trực tiếp)"
NEWS_SECTIONS = {"vietnam": "Cung cầu tại Việt Nam", "world": "Cung cầu thế giới", "outlook": "Nhận định của các tổ chức"}
COMPANY_SECTIONS = {"industry": "Thực trạng ngành", "outlook": "Triển vọng 1 đến 12 tháng", "leaders": "Doanh nghiệp đầu ngành"}
LENDING_SECTIONS = {"lending_short": "Lưu ý khi cho vay dưới 12 tháng", "lending_long": "Lưu ý khi cho vay trên 12 tháng", "risks": "Rủi ro khác"}


def news_docx(name: str, entry: dict) -> bytes:
    report = entry["report"]
    doc = _start(f"Tin tức {name[0].lower()}{name[1:]}", entry)
    _paragraph(doc, f"Tin tức nghiêng về hướng {report.direction}. Độ tin cậy {report.confidence}: {report.confidence_reason}")
    for effect, title in {"tăng": "Yếu tố đẩy giá tăng", "giảm": "Yếu tố đẩy giá giảm", "chưa rõ": "Yếu tố chưa rõ hướng"}.items():
        _points(doc, title, [d for d in report.drivers if d.effect == effect])
    for field, title in NEWS_SECTIONS.items():
        _points(doc, title, getattr(report, field))
    if report.watch:
        doc.add_heading("Cần theo dõi", 1)
        for text in report.watch:
            _paragraph(doc, text, "List Bullet")
    return _finish(doc, report, entry)


def companies_docx(name: str, entry: dict) -> bytes:
    report = entry["report"]
    doc = _start(f"Doanh nghiệp chịu tác động của giá {name[0].lower()}{name[1:]}", entry)
    _paragraph(doc, f"Độ tin cậy {report.confidence}: {report.confidence_reason}")
    doc.add_heading("Xếp loại doanh nghiệp", 1)
    order = ["rủi ro", "cần theo dõi", "hưởng lợi"]
    _table(doc, ["Doanh nghiệp", "Tác động", "Lý do", "Cần kiểm tra"], [
        [c.name, c.impact.capitalize(), c.text + _cites(c), c.check] for c in sorted(report.companies, key=lambda c: order.index(c.impact))
    ], [3.2, 2.4, 6.2, 5.2])
    for field, title in COMPANY_SECTIONS.items():
        _points(doc, title, getattr(report, field))
    if report.scenarios:
        doc.add_heading("Kịch bản", 1)
        _table(doc, ["Kịch bản", "Khi nào", "Tác động"], [[s.name.capitalize(), s.trigger, s.effect] for s in report.scenarios], [2.6, 7.2, 7.2])
    for field, title in LENDING_SECTIONS.items():
        _points(doc, title, getattr(report, field))
    return _finish(doc, report, entry)


def _start(title: str, entry: dict):
    doc = Document()
    page = doc.sections[0]
    page.page_width, page.page_height = Cm(21), Cm(29.7)
    page.left_margin = page.right_margin = page.top_margin = page.bottom_margin = Cm(2)
    for style, size in (("Normal", 12), ("Title", 18), ("Heading 1", 13), ("List Bullet", 12), ("List Number", 11)):
        font = doc.styles[style].font
        font.name, font.size, font.color.rgb = FONT, Pt(size), RGBColor(0, 0, 0)
        fonts = doc.styles[style].element.get_or_add_rPr().get_or_add_rFonts()
        for attr in list(fonts.attrib):
            if "Theme" in attr:
                del fonts.attrib[attr]  # phông theo chủ đề của Word được ưu tiên hơn tên phông
        for attr in ("ascii", "hAnsi", "cs", "eastAsia"):
            fonts.set(qn(f"w:{attr}"), FONT)
    doc.styles["Normal"].paragraph_format.space_after = Pt(6)
    title_format = doc.styles["Title"].element.get_or_add_pPr()
    for line in title_format.findall(qn("w:pBdr")):
        title_format.remove(line)  # vạch xanh dưới tiêu đề của mẫu Word mặc định
    doc.core_properties.title = title
    doc.core_properties.author = ""
    doc.add_paragraph(title, "Title")
    note = _paragraph(doc, f"Do mô hình ngôn ngữ viết lúc {entry['time']:%H:%M ngày %d/%m/%Y}, chỉ để tham khảo. Kiểm tra lại số liệu ở bài gốc trước khi dùng cho hồ sơ tín dụng.")
    note.runs[0].italic = True
    _paragraph(doc, entry["report"].headline).runs[0].bold = True
    return doc


def _finish(doc, report, entry: dict) -> bytes:
    if report.missing:
        doc.add_heading("Nguồn chưa nói tới", 1)
        _paragraph(doc, report.missing)
    if entry["sources"]:
        doc.add_heading("Nguồn", 1)
        for i, s in enumerate(entry["sources"], 1):
            p = _paragraph(doc, f"[{i}] {s['title'].rstrip(' .…')}. {', '.join(filter(None, (s['source'], s['date'])))}. ")
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT
            _link(p, s["url"])
    out = io.BytesIO()
    doc.save(out)
    return out.getvalue()


def _clean(text: str) -> str:
    return re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]", "", text)  # Word không mở được file có các ký tự này


def _paragraph(doc, text: str, style: str | None = None):
    return doc.add_paragraph(_clean(text), style)


def _cites(point) -> str:
    return " " + "".join(f"[{n}]" for n in point.sources) if point.sources else INFERRED


def _points(doc, title: str, points: list) -> None:
    if points:
        doc.add_heading(title, 1)
        for p in points:
            _paragraph(doc, p.text + _cites(p), "List Bullet")


def _table(doc, headers: list[str], rows: list[list[str]], widths: list[float]) -> None:
    table = doc.add_table(rows=1, cols=len(headers), style="Table Grid")
    table.autofit = False
    repeat = OxmlElement("w:tblHeader")  # lặp dòng tiêu đề khi bảng sang trang
    table.rows[0]._tr.get_or_add_trPr().append(repeat)
    for row in [headers, *rows]:
        cells = table.rows[0].cells if row is headers else table.add_row().cells
        for cell, text, width in zip(cells, row, widths):
            cell.width = Cm(width)
            run = cell.paragraphs[0].add_run(_clean(text))
            run.font.size = Pt(11)
            run.bold = row is headers or cell is cells[0]
            cell.paragraphs[0].paragraph_format.space_after = Pt(2)
    doc.add_paragraph()


def _link(paragraph, url: str) -> None:
    link = OxmlElement("w:hyperlink")
    link.set(qn("r:id"), paragraph.part.relate_to(url, RELATIONSHIP_TYPE.HYPERLINK, is_external=True))
    run = paragraph.add_run(_clean(url))
    run.font.color.rgb, run.font.underline = RGBColor(0x0A, 0x4A, 0x9C), True
    link.append(run._r)
    paragraph._p.append(link)
