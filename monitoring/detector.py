import os
from pathlib import Path
import re
from threading import Lock

from django.conf import settings
from .compute_device import resolve_device

_model_load_lock = Lock()


def model_path(name):
    if not isinstance(name, str) or not re.fullmatch(r"[\w.-]+\.pt", name):
        raise ValueError("请选择模型库中的 .pt 文件。")
    path = settings.MODEL_CACHE_DIR / name
    if path.is_symlink() or not path.is_file():
        raise ValueError("没有找到所选模型。")
    return path


class ObjectDetector:
    """Load a trusted checkpoint with the bundled YOLOv5 code."""

    def __init__(self, path):
        os.environ.setdefault("YOLO_CONFIG_DIR", str(settings.LOG_DIR / "yolo"))
        os.environ.setdefault("YOLOV5_CONFIG_DIR", str(settings.LOG_DIR / "yolov5"))
        os.environ.setdefault("MPLCONFIGDIR", str(settings.LOG_DIR / "matplotlib"))
        import torch

        if not (settings.YOLOV5_DIR / "hubconf.py").is_file():
            raise RuntimeError("缺少 YOLOv5 源码，请重新运行安装命令。")
        self.device = resolve_device()
        # The pinned upstream revision uses the legacy PyTorch checkpoint loader.
        with _model_load_lock:
            old_value = os.environ.get("TORCH_FORCE_NO_WEIGHTS_ONLY_LOAD")
            os.environ["TORCH_FORCE_NO_WEIGHTS_ONLY_LOAD"] = "1"
            os.environ["YOLO_AUTOINSTALL"] = "false"
            try:
                self.model = torch.hub.load(
                    str(settings.YOLOV5_DIR),
                    "custom",
                    path=str(Path(path).resolve()),
                    source="local",
                    device=self.device,
                )
            finally:
                if old_value is None:
                    os.environ.pop("TORCH_FORCE_NO_WEIGHTS_ONLY_LOAD", None)
                else:
                    os.environ["TORCH_FORCE_NO_WEIGHTS_ONLY_LOAD"] = old_value
        self.model.eval()

    def detect(self, frame):
        import cv2

        results = self.model(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
        return results.xyxy[0].cpu().numpy()

    def get_class_name(self, class_id):
        return self.model.names[class_id]

    def get_classes(self):
        names = self.model.names
        return list(names.values()) if isinstance(names, dict) else list(names)
