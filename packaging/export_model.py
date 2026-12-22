"""Chuyển Chronos-3 small sang ONNX 16-bit cho models/foundation.py. Chỉ cần chạy lại khi đổi phiên bản mô hình.

Cần card NVIDIA và: pip install torch==2.11.0+cu128 chronos-forecasting==3.0.0 onnx==1.24.0 onnxscript==0.7.2
    --extra-index-url https://download.pytorch.org/whl/cu128
Mã nguồn và trọng số Chronos-3 của Amazon, giấy phép Apache 2.0.
"""

from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

import numpy as np
import onnx
import torch
from chronos import Chronos3Pipeline
from onnx import numpy_helper

REPO, REVISION = "amazon/chronos-3-small", "970fce788f2d59b637d65c748afc6e6ee580a14c"
OUT = Path(__file__).parent.parent / "assets" / "chronos3"
SERIES, CONTEXT, DAYS = 12, 2048, 60


class Median(torch.nn.Module):
    """Giá đã đệm NaN bên trái và số nhóm của từng dòng -> trung vị 64 ngày tới."""

    def __init__(self, model):
        super().__init__()
        self.model = model

    def forward(self, context, group):
        return self.model(context=context, group_ids=group, num_output_patches=4).quantile_preds[:, self.model.median_index].float()


def sample_basket() -> tuple[np.ndarray, np.ndarray]:
    lengths = np.array([2048, 2048, 1500, 300])
    steps = np.random.default_rng(7).normal(0.0002, 0.015, (len(lengths), CONTEXT))
    return (4 + np.cumsum(steps, axis=1)).astype(np.float32), lengths


def fix_reshapes(model: onnx.ModelProto) -> None:
    """DirectML không nhận Reshape có -1 đi cùng allowzero, nên ghi thẳng kích thước đã biết."""
    graph = model.graph
    shapes = {v.name: [d.dim_value for d in v.type.tensor_type.shape.dim] for v in [*graph.value_info, *graph.output]}
    names = {i.name for i in graph.initializer}
    for node in graph.node:
        if node.op_type == "Reshape":
            shape = shapes[node.output[0]]
            name = "shape_" + "x".join(map(str, shape))
            if name not in names:
                graph.initializer.append(numpy_helper.from_array(np.array(shape, np.int64), name))
                names.add(name)
            node.input[1] = name
            del node.attribute[:]


def main() -> None:
    if not torch.cuda.is_available():
        raise SystemExit("Cần card NVIDIA. Không chạy trên CPU vì có thể làm treo máy.")
    torch.set_num_threads(4)
    # Phép này chỉ sắp lại thứ tự các phân vị, ONNX không có và trung vị không đổi.
    torch.Tensor.cummax = lambda self, dim: SimpleNamespace(values=self)
    model = Chronos3Pipeline.from_pretrained(REPO, revision=REVISION, device_map="cuda", dtype=torch.float16).model.eval()
    median = Median(model).eval()

    prices, lengths = sample_basket()
    n = len(lengths)
    context = np.full((SERIES, CONTEXT), np.nan, np.float32)
    for row, x, length in zip(context, prices, lengths):
        row[-length:] = x[-length:]
    group = np.arange(SERIES)
    group[:n] = 0
    x, g = torch.tensor(context).cuda(), torch.tensor(group).cuda()

    OUT.mkdir(parents=True, exist_ok=True)
    with torch.no_grad(), TemporaryDirectory(dir=OUT) as tmp:
        paths = ((median(x, g) - median(-x, g)) / 2)[:n, :DAYS].cpu().numpy()
        torch.onnx.export(median, (x, g), f"{tmp}/raw.onnx", dynamo=True, opset_version=18, external_data=True,
                          input_names=["context", "group"], output_names=["median"])
        exported = onnx.load(f"{tmp}/raw.onnx")
    fix_reshapes(exported)
    for old in OUT.glob("model.*"):
        old.unlink()
    onnx.save_model(exported, str(OUT / "model.onnx"), save_as_external_data=True, location="model.bin", size_threshold=1024)
    np.savez_compressed(OUT / "selftest.npz", prices=prices, lengths=lengths, paths=paths)


if __name__ == "__main__":
    main()
