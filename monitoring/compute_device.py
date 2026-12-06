"""Select the compute device used by both inference and training."""

import os
import sys


def resolve_device(requested=None):
    import torch

    requested = requested if requested is not None else os.getenv("GSMS_DEVICE", "auto")
    if requested not in {"auto", "cpu", "cuda"}:
        raise ValueError("计算设备须为 auto、cpu 或 cuda。")
    if requested == "cpu":
        return "cpu"
    if torch.cuda.is_available():
        return "cuda:0"
    if requested == "cuda":
        if torch.version.cuda is None:
            raise RuntimeError(
                "当前 .venv 中为 CPU 版 PyTorch。请运行 python gsms.py install --device cuda。"
            )
        raise RuntimeError(
            f"已安装 CUDA {torch.version.cuda} 版 PyTorch，但无法访问 NVIDIA GPU。"
            "请检查 NVIDIA 驱动、设备可见性和 CUDA wheel 版本。"
        )
    return "cpu"


def main(requested):
    try:
        import torch

        device = resolve_device(requested)
        if device.startswith("cuda"):
            from torchvision.ops import nms

            boxes = torch.tensor([[0.0, 0.0, 1.0, 1.0]], device=device)
            scores = torch.tensor([1.0], device=device)
            if nms(boxes, scores, 0.5).tolist() != [0]:
                raise RuntimeError("CUDA 识别算子校验失败。")
            print(
                f"CUDA {torch.version.cuda} | {torch.cuda.get_device_name(device)} | PyTorch {torch.__version__}"
            )
        else:
            print(f"CPU | PyTorch {torch.__version__}")
    except (RuntimeError, ValueError, OSError, ImportError) as exc:
        print(exc, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
