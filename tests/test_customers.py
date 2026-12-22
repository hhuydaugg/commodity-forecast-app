"""File khách hàng: cột thiếu, dòng sai, dư nợ không bắt buộc, và những gì không được ra khỏi máy."""

import io
import json

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook, load_workbook

import server
from agents import analysis_agent
from config import COMMODITY_MAP
from core import customers, storage
from tests.test_server import INDUSTRY, run

HEADER = ["Tên doanh nghiệp", "Mặt hàng", "Vai trò"]


def named(name, data):
    file = io.BytesIO(data)
    file.name = name
    return file


def xlsx(*rows, name="kh.xlsx"):
    book, out = Workbook(), io.BytesIO()
    for row in rows:
        book.active.append(row)
    book.save(out)
    return named(name, out.getvalue())


def read(file):
    return customers.read_customers(file, COMMODITY_MAP)


@pytest.fixture
def client():
    with TestClient(server.create_app("ma"), base_url="http://127.0.0.1") as c:
        c.get("/open/ma", follow_redirects=False)
        yield c


def test_every_missing_column_is_named_at_once():
    with pytest.raises(ValueError) as e:
        read(xlsx(["Tên KH", "MST", "Địa chỉ"], ["A", "0100000001", "Hà Nội"]))
    assert "thiếu 2 cột bắt buộc: Mặt hàng, Vai trò. File đang có: Tên KH, MST, Địa chỉ." in str(e.value)
    with pytest.raises(ValueError, match="thiếu 3 cột"):
        read(xlsx())


@pytest.mark.parametrize("header, row", [
    (HEADER, ["A", "Ngô", "Mua vào"]),  # không có cột dư nợ
    ([*HEADER, "Dư nợ (tỷ đồng)"], ["A", "Ngô", "Mua vào", None]),
    ([*HEADER, "Dư nợ (tỷ đồng)"], ["A", "Ngô", "Mua vào", "-"]),
])
def test_debt_is_optional(header, row):
    found = read(xlsx(header, row))
    assert found["rows"] == [{"name": "A", "cid": "corn", "role": "mua", "tax": "", "industry": "", "debt": None}]
    assert found["errors"] == found["notes"] == []


@pytest.mark.parametrize("title, value, expected", [
    ("Dư nợ", 120.5, 120.5), ("Dư nợ (tỷ đồng)", "1.200,5", 1200.5), ("Dư nợ (triệu đồng)", 120500, 120.5),
    ("Tổng dư nợ 31/12/2026 (VND)", 120_500_000_000, 120.5), ("DƯ NỢ - ĐVT: NGHÌN ĐỒNG", 120_500_000, 120.5),
])
def test_debt_unit_comes_from_the_column_title(title, value, expected):
    assert read(xlsx([*HEADER, title], ["A", "Ngô", "Mua vào", value]))["rows"][0]["debt"] == expected


def test_a_bad_debt_or_tax_code_keeps_the_customer():
    found = read(xlsx([*HEADER, "MST", "Dư nợ"], ["A", "Ngô", "Mua", 100109106, "n/a"], ["B", "Ngô", "Bán", "12", 120_000_000_000]))
    assert [(r["name"], r["tax"], r["debt"]) for r in found["rows"]] == [("A", "0100109106", None), ("B", "", None)]
    assert [n["row"] for n in found["notes"]] == [2, 3, 3] and "đơn vị ở tên cột" in found["notes"][2]["text"]


def test_wrong_rows_are_listed_with_their_excel_row():
    found = read(xlsx(
        ["BÁO CÁO KHÁCH HÀNG"], [], ["Khách hàng (*)", "Tên hàng hóa", "VAI TRÒ", "Mã số thuế", "SĐT"],
        ["A", "thép", "mua vào", "0100000001", "09"], [], ["B", "Thép cuộn", "Mua vào"], ["C", None, "x"],
        ["a ", "Thép HRC", "Bán ra"], ["Tên khác", "Thép HRC", "Bán ra", "0100000001"], ["A", "Ngô", "Cả hai", "0100000001"],
    ))
    assert [(r["name"], r["cid"], r["role"]) for r in found["rows"]] == [("A", "steel", "mua"), ("A", "corn", "ca_hai")]
    assert {e["row"]: e["text"] for e in found["errors"]} == {
        6: "app không có mặt hàng “Thép cuộn”", 7: "thiếu Mặt hàng; vai trò “x” cần đổi thành Mua vào, Bán ra hoặc Cả hai",
        8: "trùng khách hàng và mặt hàng với dòng 4", 9: "trùng khách hàng và mặt hàng với dòng 4",
    }
    assert found["ignored"] == ["SĐT"]


def test_an_ambiguous_commodity_is_asked_about():
    names = {"a": {"name": "Thép HRC"}, "b": {"name": "Thép cây"}}
    found = customers.read_customers(xlsx(HEADER, ["A", "thép", "Mua vào"]), names)
    assert found["errors"][0]["text"] == "mặt hàng “thép” chưa rõ là Thép HRC hay Thép cây"


@pytest.mark.parametrize("sep, encoding", [(";", "utf-8-sig"), (",", "utf-8"), ("\t", "utf-16"), (";", "cp1258")])
def test_csv_files(sep, encoding):
    # cp1258 lưu dấu thanh tách rời nên phải ghép lại mới khớp tên cột
    import unicodedata
    text = "\r\n".join(["Danh sách", sep.join(["Tên KH", "Mặt hàng", "Vai trò", "Dư nợ"]), sep.join(["Dabaco", "Ngô", "Mua vào", "120"])])
    data = text.encode(encoding) if encoding != "cp1258" else _to_cp1258(text)
    row = read(named("kh.csv", data))["rows"][0]
    assert (row["name"], row["cid"], row["debt"]) == ("Dabaco", "corn", 120) and unicodedata.is_normalized("NFC", row["name"])


def _to_cp1258(text):
    import unicodedata
    tones = "\u0300\u0301\u0303\u0309\u0323"
    out = ""
    for c in unicodedata.normalize("NFC", text):
        parts = unicodedata.normalize("NFD", c)
        tone = "".join(p for p in parts if p in tones)
        out += unicodedata.normalize("NFC", "".join(p for p in parts if p not in tones)) + tone
    return out.encode("cp1258")


@pytest.mark.parametrize("file, message", [
    (named("hong.xlsx", b"khong phai excel"), "Không mở được"), (named("rong.csv", b""), "thiếu 3 cột"), (xlsx(HEADER), "chưa có dòng khách hàng"),
])
def test_unusable_files_are_refused(file, message):
    with pytest.raises(ValueError, match=message):
        read(file)


def test_the_template_is_accepted_once_filled(client):
    reply = client.get("/api/customers/template")
    assert "attachment" in reply.headers["content-disposition"]
    with pytest.raises(ValueError, match="chưa có dòng khách hàng"):
        read(named("mau.xlsx", reply.content))
    book, out = load_workbook(io.BytesIO(reply.content)), io.BytesIO()
    names = [c.value for c in book["Mặt hàng"]["A"][1:]]
    assert names == [i["name"] for i in COMMODITY_MAP.values()] and len(book.worksheets[0].data_validations.dataValidation) == 2
    choices = [(f"DN {i}", name, list(customers.ROLES.values())[i % 3], None, "Ngành", 5) for i, name in enumerate(names)]
    for i, row in enumerate([*choices, *customers.EXAMPLES], 2):  # mọi lựa chọn trong danh sách và cả ví dụ đều phải nhập được
        for at, value in enumerate(row, 1):
            book.worksheets[0].cell(i, at, value)
    book.save(out)
    found = read(named("mau.xlsx", out.getvalue()))
    assert len(found["rows"]) == len(names) + len(customers.EXAMPLES) and found["errors"] == found["notes"] == found["ignored"] == []


def send(client, file, **data):
    return client.post("/api/customers", files={"file": (file.name, file.getvalue())}, data=data)


def test_preview_then_save_encrypted_then_delete(client):
    file = xlsx([*HEADER, "MST", "Dư nợ"], ["Nhỏ", "Ngô", "Mua vào", "0100000001", 1], ["Bí Mật", "Ngô", "Bán ra", None, 50], ["Không nợ", "Ngô", "Bán ra"], ["Lỗi", "?", "Bán ra"])
    preview = send(client, file).json()
    assert (preview["rows"], preview["count"], preview["commodities"], preview["largest"]) == (3, 3, [["Ngô", 3]], {"name": "Bí Mật", "debt": 50})
    assert len(preview["errors"]) == 1 and storage.items("customers") == {}
    state = send(client, file, save="true").json()
    corn = next(c for c in state["commodities"] if c["id"] == "corn")
    assert [c["name"] for c in corn["customers"]] == ["Bí Mật", "Nhỏ", "Không nợ"] and state["customers"]["count"] == 3
    on_disk = next((storage.SAVED_DIR / "customers").iterdir()).read_text(encoding="utf-8")
    assert "Bí Mật" not in on_disk and "0100000001" not in on_disk
    storage.items.cache_clear()  # như mở lại app
    assert len(customers.load()["rows"]) == 3
    assert send(client, xlsx(HEADER, ["A", "?", "Mua"]), save="true").status_code == 400 and len(customers.load()["rows"]) == 3
    assert client.delete("/api/customers").json()["customers"]["count"] == 0
    assert not list((storage.SAVED_DIR / "customers").iterdir())


def test_customers_leave_the_machine_only_with_consent_and_never_with_debt_or_tax(client, monkeypatch):
    send(client, xlsx([*HEADER, "Ngành", "MST", "Dư nợ"], ["Công ty Cổ phần Tập đoàn Dabaco Việt Nam", "Thép HRC", "Mua vào", "Xây dựng", "0100000001", 777.25], ["Khách khác", "Thép HRC", "Bán ra"]), save="true")
    url, own = "/api/companies/steel", json.dumps(["Công ty Cổ phần Tập đoàn Dabaco Việt Nam"])
    refused = client.post(url, data={"chosen": "[]", "own": own})
    assert refused.status_code == 400 and "Xác nhận" in refused.json()["error"]

    sent = []
    monkeypatch.setattr(analysis_agent, "firecrawl", lambda queries, **k: sent.extend(queries) or [])
    monkeypatch.setattr(analysis_agent, "generate", lambda prompt, schema: sent.append(prompt) or INDUSTRY)
    out = run(client, url, data={"chosen": '["Hoa Sen"]', "own": own, "own_consent": "true"})[0]
    assert "result" in out, out
    assert "Dabaco Việt Nam Hoa Sen kết quả kinh doanh" in sent
    assert "- Xây dựng, mua Thép HRC làm đầu vào: Công ty Cổ phần Tập đoàn Dabaco Việt Nam\n" in sent[-1]
    everything = "\n".join(sent)
    assert not any(secret in everything for secret in ("777", "0100000001", "Khách khác"))


def test_removing_a_commodity_removes_its_customers():
    customers.save([{"name": n, "cid": c, "role": "mua", "tax": "", "industry": "", "debt": None} for n, c in (("A", "custom_x"), ("B", "corn"))])
    customers.forget_commodity("custom_x")
    assert [r["name"] for r in customers.load()["rows"]] == ["B"]
