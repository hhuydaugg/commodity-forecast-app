"""Ghép mặt hàng với ngành và doanh nghiệp trong data/doanh_nghiep.xlsx."""

import pandas as pd

from config import DATA_DIR

# Từ khoá trong tên mặt hàng -> cụm từ cần tìm trong mô tả ngành.
KEYWORDS = {
    "thép": ["thép", "sắt", "gang"],
    "dầu": ["dầu"],
    "xăng": ["xăng"],
    "heo": ["heo"],
    "cà phê": ["cà phê"],
    "cao su": ["cao su"],
    "nhựa": ["nhựa", "pvc", "hóa dầu"],
    "phân bón": ["phân bón", "hóa chất nông nghiệp", "đạm"],
    "sữa": ["sữa"],
    "ngô": ["ngô", "bắp", "thức ăn chăn nuôi"],
    "đường": ["mía đường", "ra cho đường"],
    "cotton": ["cotton", "bông", "dệt", "sợi"],
    "vàng": ["vàng"],
}


def load_industries() -> pd.DataFrame:
    df = pd.read_excel(DATA_DIR / "doanh_nghiep.xlsx", engine="openpyxl")
    df.columns = ["nganh", "doanh_nghiep"]
    return df.dropna().astype(str).apply(lambda col: col.str.strip())


def industries_for(commodity_name: str) -> list[dict]:
    """Trả về [{"nganh": ..., "doanh_nghiep": [...]}] cho một mặt hàng."""
    name = commodity_name.lower()
    words = [w for key, values in KEYWORDS.items() if key in name for w in values] or [name]
    return [
        {"nganh": row.nganh, "doanh_nghiep": [e.strip() for e in row.doanh_nghiep.split(",") if e.strip()]}
        for row in load_industries().itertuples()
        if any(w in row.nganh.lower() for w in words)
    ]
