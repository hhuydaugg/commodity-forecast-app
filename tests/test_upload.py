"""Đọc file giá người dùng tải lên: ngày và số kiểu Việt Nam, kiểu Mỹ, và những file phải từ chối."""

import io

import pandas as pd
import pytest

from core.data_loader import read_upload

DAYS = ["2026-01-05", "2026-01-06", "2026-01-13", "2026-01-14"]
VN_DAYS = ["05/01/2026", "06/01/2026", "13/01/2026", "14/01/2026"]
US_DAYS = ["01/05/2026", "01/06/2026", "01/13/2026", "01/14/2026"]


def upload(name, data):
    file = io.BytesIO(data)
    file.name = name
    return file


def csv(days, prices, sep=";", header=("Ngày", "Giá"), encoding="utf-8-sig"):
    quote = (lambda v: f'"{v}"') if sep == "," else str
    lines = [sep.join(header)] + [sep.join((d, quote(p))) for d, p in zip(days, prices)]
    return upload("gia.csv", "\r\n".join(lines).encode(encoding))


def xlsx(**columns):
    out = io.BytesIO()
    pd.DataFrame(columns).to_excel(out, index=False)
    return upload("gia.xlsx", out.getvalue())


@pytest.mark.parametrize("file, prices", [
    (csv(VN_DAYS, ["1.234,5", "1.240,0", "1.250,5", "1.260,5"]), [1234.5, 1240, 1250.5, 1260.5]),
    (csv(VN_DAYS, ["1234.5", "1240", "1250.5", "1260.5"], sep=","), [1234.5, 1240, 1250.5, 1260.5]),
    (csv(VN_DAYS, ["52.000", "51.500", "51.000", "53.000"]), [52000, 51500, 51000, 53000]),  # đồng/kg
    (csv(VN_DAYS, ["2,475", "2,480", "2,491", "2,502"]), [2.475, 2.48, 2.491, 2.502]),
    (csv(VN_DAYS, ["52 000", "51 500", "51 000", "53 000"], sep="\t", encoding="utf-16"), [52000, 51500, 51000, 53000]),
    (csv(VN_DAYS, ["100", "101", "102", "103"], encoding="cp1258"), [100, 101, 102, 103]),
    (csv(US_DAYS, ["1,234.50", "1,240.00", "1,250.50", "1,260.50"], sep=",", header=("Date", "Price")), [1234.5, 1240, 1250.5, 1260.5]),
    (csv(US_DAYS, ["3.456", "3.460", "3.471", "3.482"], sep=",", header=("Date", "Price")), [3.456, 3.46, 3.471, 3.482]),
    (csv(DAYS, ["0.884", "0.901", "0.912", "0.925"], sep=",", header=("date", "close")), [0.884, 0.901, 0.912, 0.925]),
    (xlsx(**{"Ngày": VN_DAYS, "Giá": ["1.234,5", "1.240,0", "1.250,5", "1.260,5"]}), [1234.5, 1240, 1250.5, 1260.5]),
    (xlsx(**{"Ngày": pd.to_datetime(DAYS), "Giá": [1234.5, 1240, 1250.5, 1260.5]}), [1234.5, 1240, 1250.5, 1260.5]),
])
def test_dates_and_numbers_are_read_as_written(file, prices):
    df, skipped = read_upload(file)
    assert df["date"].dt.strftime("%Y-%m-%d").tolist() == DAYS
    assert df["close"].tolist() == pytest.approx(prices)
    assert skipped == 0


def test_investing_com_vietnamese_columns():
    file = csv(VN_DAYS, ["1,5", "1,6", "1,7", "1,8"], sep=",", header=("Ngày", "Lần cuối"))
    assert read_upload(file)[0]["close"].iloc[-1] == 1.8


def test_high_and_low_use_the_same_decimal_mark_as_close():
    file = xlsx(**{"Ngày": VN_DAYS, "Giá": ["2.475"] * 4, "High": ["2.4801"] * 4})
    df, _ = read_upload(file)
    assert df["close"].iloc[0] == 2.475 and df["high"].iloc[0] == 2.4801


def test_unreadable_rows_are_counted():
    df, skipped = read_upload(csv([*VN_DAYS, "Nguồn: phòng KD", "32/01/2026", "15/01/2026"], ["1", "2", "3", "4", "", "5", "n/a"]))
    assert len(df) == 4 and skipped == 3


@pytest.mark.parametrize("file, message", [
    (xlsx(**{"Ngày": [pd.Timestamp("2026-05-01"), "13/01/2026"], "Giá": [1, 2]}), "định dạng lại"),
    (csv(["13/01/2026", "01/14/2026"], ["1", "2"]), "ngày/tháng"),
    (csv(VN_DAYS, ["1"] * 4, header=("A", "B")), "cột ngày"),
    (csv(["x", "y"], ["1", "2"]), "Không đọc được dòng nào"),
    (upload("hong.xlsx", b"khong phai excel"), "Không mở được"),
    (upload("rong.csv", b""), "Không mở được"),
])
def test_doubtful_files_are_refused(file, message):
    with pytest.raises(ValueError, match=message):
        read_upload(file)
