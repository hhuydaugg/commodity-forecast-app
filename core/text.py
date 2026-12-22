"""Viết số kiểu Việt Nam."""


def num(x: float, like: float | None = None) -> str:
    """1467.0 -> 1.467; 81.45 -> 81,45; 2.4749 -> 2,475. `like` giữ cùng số chữ số lẻ với một giá khác."""
    size = abs(x if like is None else like)
    digits = 3 if size < 10 else 2 if size < 1000 else 0
    return f"{x:,.{digits}f}".translate(str.maketrans(",.-", ".,−"))


def pct(x: float, sign: bool = True) -> str:
    if abs(x) < 0.0005:
        return "0,0%"
    return f"{x * 100:{'+' if sign else ''}.1f}%".translate(str.maketrans(".-", ",−"))
