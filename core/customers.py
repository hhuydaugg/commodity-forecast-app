"""Khách hàng doanh nghiệp người dùng nhập từ file: đọc, báo lỗi theo từng dòng, lưu mã hoá và tạo file mẫu."""

import csv
import io
import json
import logging
import re
import unicodedata
from datetime import datetime
from typing import NamedTuple

import pandas as pd
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

from core import settings, storage
from core.data_loader import CANNOT_OPEN, decode, to_numbers


class Column(NamedTuple):
    title: str
    required: bool
    aliases: tuple[str, ...]  # tên cột khác cũng hiểu, viết không dấu
    help: str


COLUMNS = {
    "name": Column("Tên doanh nghiệp", True, (
        "ten doanh nghiep", "ten khach hang", "ten kh", "ten dn", "ten cong ty", "doanh nghiep", "khach hang", "cong ty"),
        "Tên đầy đủ hoặc tên thường gọi. Hai doanh nghiệp khác nhau cần hai tên khác nhau."),
    "commodity": Column("Mặt hàng", True, ("mat hang", "ten mat hang", "hang hoa", "ten hang hoa"),
        "Chọn trong danh sách ở trang Mặt hàng. Mỗi dòng một mặt hàng."),
    "role": Column("Vai trò", True, ("vai tro", "mua ban", "mua vao ban ra", "dau vao dau ra"),
        "Mua vào: dùng mặt hàng này làm đầu vào. Bán ra: sản xuất hoặc bán mặt hàng này. Vừa mua vừa bán thì chọn Cả hai."),
    "tax": Column("Mã số thuế", False, ("ma so thue", "mst", "ma thue", "ma so doanh nghiep"),
        "Dùng để phát hiện khách hàng trùng. App không gửi mã này ra ngoài."),
    "industry": Column("Ngành", False, ("nganh", "nganh nghe", "nganh hang", "linh vuc", "nganh kinh doanh", "nganh nghe kinh doanh"),
        "Giúp phần đánh giá hiểu doanh nghiệp làm gì."),
    "debt": Column("Dư nợ (tỷ đồng)", False, ("du no", "tong du no", "du no tin dung", "du no vay", "du no cho vay"),
        "Dùng để xếp khách hàng dư nợ lớn lên trước. App không gửi số này ra ngoài. Đổi đơn vị thì ghi ở tên cột, ví dụ Dư nợ (triệu đồng)."),
}
ROLES = {"mua": "Mua vào", "ban": "Bán ra", "ca_hai": "Cả hai"}
ROLE_ALIASES = {
    "mua": ("mua vao", "mua", "dau vao", "ben mua"), "ban": ("ban ra", "ban", "dau ra", "ben ban"),
    "ca_hai": ("ca hai", "mua va ban", "vua mua vua ban", "mua ban", "mua vao va ban ra", "mua vao ban ra"),
}
UNITS = {"ty": 1, "trieu": 1e-3, "nghin": 1e-6, "ngan": 1e-6, "dong": 1e-9, "vnd": 1e-9}  # sang tỷ đồng; đơn vị lớn xét trước
MAX_DEBT = 100_000  # tỷ đồng; lớn hơn mức này gần như chắc chắn là ghi nhầm đơn vị
EXAMPLES = [
    ("Doanh nghiệp A", "Ngô", "Mua vào", "0100000001", "Chăn nuôi", 120),
    ("Doanh nghiệp A", "Thịt heo", "Bán ra", "0100000001", "Chăn nuôi", 120),
    ("Doanh nghiệp B", "Thép HRC", "Cả hai", None, None, None),
]


# ---------- đọc file ----------

def read_customers(file, commodities: dict[str, dict]) -> dict:
    """Trả về {"rows", "errors", "notes", "ignored"}. Thiếu cột bắt buộc thì ném ValueError nêu đủ các cột thiếu.

    `errors` là dòng không dùng được, `notes` là dòng vẫn dùng nhưng phải bỏ trống một ô.
    """
    table, where, vietnamese = _open(file)
    start, columns = _find_header(table)
    header = table[start] if table else []
    missing = [c.title for key, c in COLUMNS.items() if c.required and key not in columns]
    if missing:
        have = [_text(c) for c in header if _text(c)]
        raise ValueError(
            f"File thiếu {len(missing)} cột bắt buộc: {', '.join(missing)}. "
            + (f"{where} đang có: {', '.join(have[:12])}{'…' if len(have) > 12 else ''}. " if have else f"{where} đang trống. ")
            + "Thêm các cột thiếu hoặc điền theo file mẫu."
        )

    def cell(row, key):
        at = columns.get(key, len(row))
        return row[at] if at < len(row) else None

    body = table[start + 1:]
    raw_debts = [None if _text(cell(row, "debt")) in ("", "-") else cell(row, "debt") for row in body]
    debts = to_numbers(pd.Series(raw_debts, dtype=object), vietnamese) * (_debt_unit(header[columns["debt"]]) if "debt" in columns else 1)

    rows, errors, notes, seen = [], [], [], {}
    for number, row, raw_debt, debt in zip(range(start + 2, start + 2 + len(body)), body, raw_debts, debts):
        name, commodity, role, tax, industry = (_text(cell(row, key)) for key in ("name", "commodity", "role", "tax", "industry"))
        if not any((name, commodity, role, tax, industry, raw_debt)):
            continue
        problems = [f"thiếu {COLUMNS[key].title}" for key, value in (("name", name), ("commodity", commodity), ("role", role)) if not value]
        cid = side = None
        if commodity:
            cid, problem = _find_commodity(commodity, commodities)
            problems += problem
        if role:
            side = next((r for r, aliases in ROLE_ALIASES.items() if _fold(role) in aliases), None)
            if side is None:
                problems.append(f"vai trò “{role}” cần đổi thành {', '.join(list(ROLES.values())[:-1])} hoặc {ROLES['ca_hai']}")
        tax, tax_note = _tax(tax)
        keys = [(kind, value, cid) for kind, value in (("name", _fold(name)), ("tax", tax)) if value and cid]
        if first := next((seen[k] for k in keys if k in seen), None):
            problems.append(f"trùng khách hàng và mặt hàng với dòng {first}")
        if problems:
            errors.append({"row": number, "text": "; ".join(problems)})
            continue
        if tax_note:
            notes.append({"row": number, "text": tax_note})
        readable = raw_debt is not None and 0 <= debt <= MAX_DEBT
        if raw_debt is not None and not readable:
            why = "quá lớn nếu tính bằng tỷ đồng, cần ghi đơn vị ở tên cột" if debt > MAX_DEBT else "không đọc được"
            notes.append({"row": number, "text": f"dư nợ “{_text(raw_debt)}” {why}"})
        seen.update(dict.fromkeys(keys, number))
        rows.append({"name": name, "cid": cid, "role": side, "tax": tax, "industry": industry, "debt": round(float(debt), 6) if readable else None})
    if not rows and not errors:
        raise ValueError("File có đủ cột nhưng chưa có dòng khách hàng nào.")
    ignored = [_text(c) for i, c in enumerate(header) if _text(c) and i not in columns.values()]
    return {"rows": rows, "errors": errors, "notes": notes, "ignored": ignored}


def _open(file) -> tuple[list, str, bool]:
    """Trả về (mọi dòng, cách gọi nơi chứa bảng, số viết kiểu Việt Nam khi không rõ)."""
    try:
        if file.name.lower().endswith(".csv"):
            text = decode(file.read())
            tables = {sep: list(csv.reader(io.StringIO(text), delimiter=sep)) for sep in ",;\t"}
            sep = max(tables, key=lambda s: (len(_find_header(tables[s])[1]), max(map(len, tables[s]), default=0)))
            return tables[sep], "File", sep != ","
        book = load_workbook(io.BytesIO(file.read()), data_only=True)
        sheet = book.worksheets[0]
        return list(sheet.iter_rows(values_only=True)), "File" if len(book.worksheets) == 1 else f"Trang đầu tiên (“{sheet.title}”)", True
    except Exception as e:  # mỗi thư viện đọc file ném một loại lỗi riêng
        raise ValueError(CANNOT_OPEN) from e


def _find_header(table: list) -> tuple[int, dict[str, int]]:
    """Dòng tiêu đề là dòng khớp nhiều cột nhất trong 20 dòng đầu, vì file xuất từ hệ thống hay có tên báo cáo ở trên."""
    found = [(_match(row), any(map(_text, row))) for row in table[:20]]
    at = max(range(len(found)), key=lambda i: (len(found[i][0]), found[i][1]), default=0)
    return at, found[at][0] if found else {}


def _match(row) -> dict[str, int]:
    names = [_fold(c) for c in row]
    found = {key: next((names.index(a) for a in c.aliases if a in names), None) for key, c in COLUMNS.items()}
    found["debt"] = next((i for i, c in enumerate(row) if _debt_unit(c)), None)
    return {key: at for key, at in found.items() if at is not None}


def _debt_unit(header) -> float | None:
    """Hệ số đổi sang tỷ đồng theo đơn vị ghi ở tên cột. None nếu không phải cột dư nợ."""
    words = _fold(header).split()
    if " ".join(w for w in words if w not in (*UNITS, "don", "vi", "tinh", "dvt") and not w.isdigit()) not in COLUMNS["debt"].aliases:
        return None
    return next((scale for unit, scale in UNITS.items() if unit in words), 1)


def _find_commodity(text: str, commodities: dict[str, dict]) -> tuple[str | None, list[str]]:
    """Khớp cả tên đầy đủ (Thép HRC) lẫn tên ngắn (thép), miễn là chỉ trúng một mặt hàng."""
    words = set(_fold(text).split())
    names = {cid: set(_fold(info["name"]).split()) for cid, info in commodities.items()}
    found = [c for c, n in names.items() if n == words] or [c for c, n in names.items() if words and words <= n]
    if len(found) == 1:
        return found[0], []
    if found:
        return None, [f"mặt hàng “{text}” chưa rõ là {' hay '.join(commodities[c]['name'] for c in found)}"]
    return None, [f"app không có mặt hàng “{text}”"]


def _tax(text: str) -> tuple[str, str]:
    digits = re.sub(r"[\s.]", "", text)
    if re.fullmatch(r"\d{9}", digits):
        digits = "0" + digits  # Excel bỏ số 0 ở đầu khi ô là số
    if not digits or re.fullmatch(r"\d{10}(-?\d{3})?|\d{12}", digits):
        return digits, ""
    return "", f"mã số thuế “{text}” không đúng 10, 12 hoặc 13 số"


def _text(value) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return " ".join(unicodedata.normalize("NFC", str(value)).split())


def _fold(value) -> str:
    """Chữ thường, không dấu, chỉ còn chữ và số: “Tên  KH (*)” thành “ten kh”."""
    plain = unicodedata.normalize("NFD", _text(value).lower().replace("đ", "d"))
    return " ".join(re.sub(r"[^a-z0-9]+", " ", "".join(c for c in plain if not unicodedata.combining(c))).split())


# ---------- lưu và dùng ----------

def save(rows: list[dict]) -> None:
    data = {"rows": rows, "time": datetime.now().isoformat(timespec="minutes")}
    storage.save("customers", "list", {"sealed": settings.seal(json.dumps(data, ensure_ascii=False))})


def load() -> dict:
    """{"rows", "time"} của lần nhập gần nhất; chưa nhập thì rows rỗng."""
    kept = storage.items("customers").get("list")
    try:
        return json.loads(settings.unseal(kept["sealed"])) if kept else {"rows": [], "time": None}
    except (OSError, ValueError):  # file chép từ máy khác thì Windows không giải mã được
        logging.exception("Không mở được danh sách khách hàng đã lưu.")
        return {"rows": [], "time": None}


def clear() -> None:
    storage.remove("customers", "list")


def forget_commodity(cid: str) -> None:
    rows = load()["rows"]
    if any(r["cid"] == cid for r in rows):
        save([r for r in rows if r["cid"] != cid])


def as_industries(rows: list[dict], commodity: str) -> list[dict]:
    """Nhóm theo ngành và vai trò, đúng dạng phần đánh giá cần. Mã số thuế và dư nợ không nằm trong này."""
    side = {"mua": f"mua {commodity} làm đầu vào", "ban": f"bán ra {commodity}", "ca_hai": f"vừa mua vừa bán {commodity}"}
    groups = {}
    for r in rows:
        groups.setdefault(", ".join(filter(None, (r["industry"], side[r["role"]]))), []).append(r["name"])
    return [{"nganh": title, "doanh_nghiep": names} for title, names in groups.items()]


# ---------- file mẫu ----------

def template(commodities: dict[str, dict]) -> bytes:
    """File Excel để điền: trang đầu chỉ có tiêu đề, ví dụ nằm ở trang Hướng dẫn để không bị nhập nhầm."""
    book = Workbook()
    sheet, guide, names = book.active, book.create_sheet("Hướng dẫn"), book.create_sheet("Mặt hàng")
    sheet.title = "Khách hàng"
    _header(sheet, [c.title for c in COLUMNS.values()], widths=(38, 22, 14, 18, 26, 18))
    sheet.freeze_panes = "A2"
    for row in range(2, 1001):
        sheet.cell(row, 4).number_format = "@"  # giữ số 0 ở đầu mã số thuế

    _header(names, ["Mặt hàng app đang có"], widths=(34,))
    for info in commodities.values():
        names.append([info["name"]])
    for column, source, what in (("B", f"='Mặt hàng'!$A$2:$A${len(commodities) + 1}", "mặt hàng"), ("C", f'"{",".join(ROLES.values())}"', "vai trò")):
        rule = DataValidation(type="list", formula1=source, allow_blank=True, showErrorMessage=True, errorTitle="Chưa đúng", error=f"Chọn {what} trong danh sách.")
        rule.add(f"{column}2:{column}1000")
        sheet.add_data_validation(rule)

    _header(guide, ["Cột", "Bắt buộc", "Cách ghi"], widths=(26, 22, 70, 18, 18, 18))
    for c in COLUMNS.values():
        guide.append([c.title, "Có" if c.required else "Không", c.help])
    guide.append([])
    for line in ("Mỗi dòng là một khách hàng với một mặt hàng. Khách hàng có hai mặt hàng thì ghi hai dòng.",
                 "Cột không bắt buộc có thể để trống hoặc xoá đi, file vẫn nhập được.",
                 "App chỉ đọc trang đầu tiên của file. Ví dụ dưới đây chỉ để xem, không cần xoá."):
        guide.append([line])
    guide.append([])
    guide.append([c.title for c in COLUMNS.values()])
    for cell in guide[guide.max_row]:
        cell.font = Font(bold=True)
    for example in EXAMPLES:
        guide.append(example)
    for row in guide.iter_rows(min_row=2, max_row=len(COLUMNS) + 1):
        for cell in row:
            cell.alignment = Alignment(wrap_text=True, vertical="top")
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def _header(sheet, titles: list[str], widths: tuple[int, ...]) -> None:
    sheet.append(titles)
    for cell in sheet[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="1F4E79")
    for at, width in enumerate(widths):
        sheet.column_dimensions["ABCDEF"[at]].width = width
