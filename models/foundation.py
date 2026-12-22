"""Chronos-3, mô hình nền tảng chuỗi thời gian, dự báo cả rổ hàng hoá cùng lúc trên card đồ hoạ.

Bản ONNX do packaging/export_model.py tạo ra, chạy qua DirectML nên dùng được card NVIDIA, AMD và Intel Arc.
Không bao giờ chạy trên CPU: một lần kiểm định lùi mất hơn 10 phút và có thể làm treo máy.
"""

import hashlib
import logging
from functools import lru_cache
from threading import Lock

import numpy as np
import psutil

from config import APP_DIR, CACHE_DIR
from core.settings import preference

FOLDER = APP_DIR / "assets" / "chronos3"
SERIES, CONTEXT, DAYS = 12, 2048, 60  # số chuỗi và số ngày đầu vào cố định lúc xuất ONNX
MIN_VRAM_MB = 2000
MIN_FREE_RAM = 2 * 10**9
_lock = Lock()
_state = {"failure": "", "tested": False}


@lru_cache(maxsize=1)
def gpu() -> dict | None:
    """Card rời có nhiều bộ nhớ nhất. Card tích hợp bị bỏ qua vì dùng chung RAM với cả máy."""
    try:
        import onnxruntime as ort

        found = [
            {"name": d.device.metadata.get("Description", "Card đồ hoạ"),
             "vram_mb": int(d.device.metadata.get("DxgiVideoMemory", "0").split()[0]), "device": d}
            for d in ort.get_ep_devices()
            if d.ep_name == "DmlExecutionProvider" and d.device.metadata.get("Discrete") == "1"
        ]
    except Exception:
        logging.exception("Không đọc được thông tin card đồ hoạ.")
        return None
    return max(found, key=lambda g: g["vram_mb"], default=None)


def status() -> str:
    """ready, off (người dùng tắt), missing (bản cài thiếu mô hình), no_gpu, weak_gpu hoặc failed."""
    if preference("chronos", "auto") == "off":
        return "off"
    if not (FOLDER / "model.bin").exists():
        return "missing"
    if gpu() is None:
        return "no_gpu"
    if gpu()["vram_mb"] < MIN_VRAM_MB:
        return "weak_gpu"
    return "failed" if _state["failure"] else "ready"


def forecast_paths(baskets: list[list[np.ndarray]], progress=lambda done, total: None) -> list[np.ndarray]:
    """Đường giá log 60 ngày tới (trung vị) của từng chuỗi trong mỗi rổ.

    Mỗi rổ gồm giá tới đúng một ngày và phải chạy riêng: các chuỗi trong một lượt nhìn thấy nhau, trộn
    nhiều ngày thì mốc cũ biết trước giá của mốc sau. Kết quả được lưu theo nội dung đầu vào.
    """
    folder = CACHE_DIR / "chronos-onnx"
    folder.mkdir(parents=True, exist_ok=True)
    out, session = [], None
    with _lock:
        try:
            for i, basket in enumerate(baskets):
                key = hashlib.sha256(f"{[len(x) for x in basket]}".encode() + b"".join(x.tobytes() for x in basket))
                file = folder / f"{key.hexdigest()}.npy"
                try:
                    out.append(np.load(file))
                    continue
                except (OSError, ValueError, EOFError):
                    pass  # chưa tính, hoặc file ghi dở
                session = session or _open()
                progress(i, len(baskets))
                out.append(_predict(session, basket))
                np.save(file, out[-1])
        except MemoryError as e:  # thiếu RAM chỉ là nhất thời, lần sau thử lại
            raise RuntimeError(str(e)) from e
        except Exception as e:
            _state["failure"] = str(e)[:300]
            raise RuntimeError(_state["failure"]) from e
    return out


def _open():
    """Nạp mô hình lên card. Không giữ lại sau khi tính xong vì nó chiếm khoảng 1 GB RAM."""
    import onnxruntime as ort

    if psutil.virtual_memory().available < MIN_FREE_RAM:
        raise MemoryError("Máy còn dưới 2 GB RAM trống nên chưa chạy Chronos-3.")
    options = ort.SessionOptions()
    options.log_severity_level = 3
    options.enable_mem_pattern = False  # DirectML yêu cầu
    options.intra_op_num_threads = 2
    options.add_provider_for_devices([gpu()["device"]], {})
    session = ort.InferenceSession(str(FOLDER / "model.onnx"), options)
    if session.get_providers()[0] != "DmlExecutionProvider":
        raise OSError("Card đồ hoạ không nhận mô hình.")
    if not _state["tested"]:
        # Trình điều khiển lỗi có thể cho số sai mà không báo, nên so với kết quả mẫu trước khi tin.
        sample = np.load(FOLDER / "selftest.npz")
        basket = [sample["prices"][i, -n:] for i, n in enumerate(sample["lengths"])]
        if np.abs(_predict(session, basket) - sample["paths"]).max() > 0.01:
            raise OSError("Card đồ hoạ tính sai kết quả mẫu.")
        _state["tested"] = True
    return session


def _predict(session, basket: list[np.ndarray]) -> np.ndarray:
    n = len(basket)
    context, group = np.full((SERIES, CONTEXT), np.nan, np.float32), np.arange(SERIES)
    group[:n] = 0  # cùng nhóm thì học chéo; các dòng đệm đứng riêng
    for row, x in zip(context, basket):
        row[-len(x):] = x
    run = lambda x: session.run(None, {"context": x, "group": group})[0][:n, :DAYS]  # noqa: E731
    path = run(context)
    # Trung bình với dự báo của chuỗi lật dấu để không thiên về một hướng, như pipeline gốc của Chronos-3.
    mirrored = np.array([x.min() != 0 for x in basket])
    path[mirrored] = (path[mirrored] - run(-context)[mirrored]) / 2
    return path
