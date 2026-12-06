"""Dataset editing and local YOLOv5 training endpoints."""

import json
import logging
import math
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory, TemporaryFile
from threading import Lock
import time
from uuid import uuid4
from zipfile import ZIP_DEFLATED, ZipFile

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.http import FileResponse, JsonResponse
from django.views.decorators.http import require_GET, require_POST
from PIL import Image, UnidentifiedImageError
import yaml

from ..compute_device import resolve_device

logger = logging.getLogger(__name__)
dataset_lock = Lock()
training_process = None
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}


def error(message, status=400):
    return JsonResponse({"success": False, "error": message}, status=status)


def train_log():
    return settings.TRAINING_DIR / "training.log"


def names_for(dataset):
    classes_file = dataset / "classes.json"
    if not classes_file.is_file():
        return {}
    names = json.loads(classes_file.read_text(encoding="utf-8"))
    if not isinstance(names, dict) or sorted(names.values()) != list(range(len(names))):
        raise ValueError(
            "类别编号必须从 0 开始连续排列。请核对数据集的 classes.json 与标签。"
        )
    return names


def dataset_dirs(dataset):
    for group in ("images", "labels"):
        for split in ("train", "val"):
            (dataset / group / split).mkdir(parents=True, exist_ok=True)


def running():
    return training_process is not None and training_process.poll() is None


def store_image(image, annotations):
    if image is None or not isinstance(annotations, list) or not annotations:
        raise ValueError("请上传图片并提供至少一个标注。")
    suffix = Path(image.name).suffix.lower()
    if suffix not in IMAGE_EXTENSIONS:
        raise ValueError("请选择 JPG、PNG、BMP 或 WebP 图片。")
    with Image.open(image) as content:
        content.verify()
    image.seek(0)
    dataset = settings.CUSTOM_DATASET_DIR
    names = names_for(dataset)
    rows = []
    for annotation in annotations:
        name = annotation["class"].strip()
        box = [float(annotation["bbox"][axis]) for axis in ("x", "y", "w", "h")]
        if (
            not name
            or len(name) > 100
            or not all(math.isfinite(v) and 0 <= v <= 1 for v in box)
            or min(box[2:]) <= 0
        ):
            raise ValueError("类别或框选坐标无效。")
        index = names.setdefault(name, len(names))
        rows.append(" ".join([str(index), *(f"{value:.8f}" for value in box)]))
    dataset_dirs(dataset)
    stem = uuid4().hex
    image_path = dataset / "images" / "train" / (stem + suffix)
    label_path = dataset / "labels" / "train" / (stem + ".txt")
    classes_path = dataset / "classes.json"
    try:
        with image_path.open("wb") as stream:
            for chunk in image.chunks():
                stream.write(chunk)
        label_path.write_text("\n".join(rows) + "\n", encoding="utf-8")
        temp_classes = dataset / ".classes.json.tmp"
        temp_classes.write_text(json.dumps(names, ensure_ascii=False), encoding="utf-8")
        temp_classes.replace(classes_path)
    except OSError:
        image_path.unlink(missing_ok=True)
        label_path.unlink(missing_ok=True)
        raise


def save(request, *, multiple):
    with dataset_lock:
        if running():
            return error("训练期间无法修改数据集。", 409)
        try:
            if multiple:
                annotations = json.loads(request.POST["annotations"])
            else:
                annotations = [
                    {
                        "class": request.POST["class"],
                        "bbox": json.loads(request.POST["bbox"]),
                    }
                ]
            store_image(request.FILES.get("image"), annotations)
        except (
            ValueError,
            TypeError,
            KeyError,
            AttributeError,
            UnidentifiedImageError,
        ) as exc:
            return error(str(exc))
        return JsonResponse(
            {"success": True, "message": f"已保存 {len(annotations)} 个标注。"}
        )


@login_required
@require_POST
def save_annotation(request):
    return save(request, multiple=False)


@login_required
@require_POST
def save_multiple_annotations(request):
    return save(request, multiple=True)


def images_in(directory):
    if not directory.is_dir():
        return []
    return sorted(
        path
        for path in directory.rglob("*")
        if path.is_file() and path.suffix.lower() in IMAGE_EXTENSIONS
    )


@login_required
@require_GET
def get_annotation_count(request):
    return JsonResponse(
        {"count": len(images_in(settings.CUSTOM_DATASET_DIR / "images" / "train"))}
    )


def training_status():
    log = train_log()
    if not log.is_file():
        return "not_started", ""
    with log.open("rb") as stream:
        stream.seek(max(log.stat().st_size - 96 * 1024, 0))
        output = re.sub(
            r"\x1b\[[0-9;]*m", "", stream.read().decode("utf-8", errors="replace")
        )
    if running():
        return "running", output
    if training_process is not None:
        return ("completed" if training_process.returncode == 0 else "error"), output
    if (
        "Training completed" in output
        or "训练完成" in output
        or "epochs completed" in output
    ):
        return "completed", output
    return ("error" if output.strip() else "not_started"), output


@login_required
@require_GET
def get_training_status(request):
    status, output = training_status()
    return JsonResponse(
        {"status": status, "output": output[-1000:], "raw_output": output}
    )


@login_required
@require_POST
def clear_training_log(request):
    with dataset_lock:
        if running():
            return error("训练运行中。", 409)
        train_log().unlink(missing_ok=True)
    return JsonResponse({"success": True, "message": "已清空训练日志。"})


def prepare_training_data():
    dataset = settings.CUSTOM_DATASET_DIR
    dataset_dirs(dataset)
    names = names_for(dataset) or {"object": 0}
    images = dataset / "images"
    training_images = images_in(images / "train")
    validation_images = images_in(images / "val")
    if not training_images or (len(training_images) < 2 and not validation_images):
        raise ValueError("请提供训练集和验证集，或在训练集中保存至少两张已标注图片。")
    if not validation_images:
        # Reuse one sample for validation without moving the original training files.
        original = training_images.pop()
        validation_images = [original]
    config = {
        "train": [path.as_posix() for path in training_images],
        "val": [path.as_posix() for path in validation_images],
        "names": {index: name for name, index in names.items()},
    }
    # YOLOv5 interprets list entries as directories or files containing image paths.
    # Store split lists outside the dataset, alongside the generated config.
    root = settings.TRAINING_DIR
    for split in ("train", "val"):
        path = root / f"{split}.txt"
        path.write_text("\n".join(config[split]) + "\n", encoding="utf-8")
        config[split] = path.as_posix()
    path = root / "data.yaml"
    path.write_text(yaml.safe_dump(config, allow_unicode=True), encoding="utf-8")
    return path


@login_required
@require_POST
def start_training(request):
    global training_process
    try:
        epochs = int(request.POST.get("epochs", "100"))
        workers = int(request.POST.get("workers", "2"))
        if not 1 <= epochs <= 1000 or not 0 <= workers <= 8:
            raise ValueError("训练轮数应为 1–1000，数据加载进程应为 0–8。")
    except ValueError as exc:
        return error(str(exc))
    with dataset_lock:
        if running():
            return error("训练已经在运行。", 409)
        train_script = settings.YOLOV5_DIR / "train.py"
        if not train_script.is_file() or not settings.MODEL_WEIGHTS.is_file():
            return error("缺少 YOLOv5 源码或基础权重，请重新运行安装命令。", 503)
        try:
            device = resolve_device()
        except (RuntimeError, ValueError, ImportError, OSError) as exc:
            return error(str(exc), 503)
        try:
            config = prepare_training_data()
        except (ValueError, TypeError) as exc:
            return error(str(exc))
        command = [
            sys.executable,
            "-Es",
            "-X",
            "utf8",
            "-u",
            str(train_script),
            "--img",
            "640",
            "--batch",
            "16",
            "--epochs",
            str(epochs),
            "--data",
            str(config),
            "--weights",
            str(settings.MODEL_WEIGHTS),
            "--device",
            device.removeprefix("cuda:"),
            "--workers",
            str(workers),
            "--project",
            str(settings.TRAINING_DIR),
            "--name",
            "exp",
        ]
        env = {
            **os.environ,
            "TORCH_FORCE_NO_WEIGHTS_ONLY_LOAD": "1",
            "YOLO_AUTOINSTALL": "false",
            "YOLOv5_AUTOINSTALL": "false",
            "WANDB_MODE": "disabled",
            "COMET_MODE": "DISABLED",
            "YOLO_CONFIG_DIR": str(settings.LOG_DIR / "yolo"),
            "YOLOV5_CONFIG_DIR": str(settings.LOG_DIR / "yolov5"),
            "MPLCONFIGDIR": str(settings.LOG_DIR / "matplotlib"),
        }
        try:
            with train_log().open("wb") as output:
                training_process = subprocess.Popen(
                    command,
                    cwd=settings.YOLOV5_DIR,
                    stdout=output,
                    stderr=subprocess.STDOUT,
                    env=env,
                    creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
                )
        except OSError:
            logger.exception("启动训练进程失败")
            return error("无法启动训练进程。", 500)
    return JsonResponse({"success": True, "message": "训练已启动。"})


@login_required
@require_POST
def import_model(request):
    try:
        data = json.loads(request.body)
        name = data["model_name"].strip()
        if not name.endswith(".pt"):
            name += ".pt"
        if (
            not re.fullmatch(r"[\w.-]+\.pt", name)
            or name.startswith(".")
            or len(name) > 100
        ):
            raise ValueError("模型名称只能包含字母、数字、下划线、连字符和点。")
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        return error(str(exc))

    with dataset_lock:
        if running():
            return error("请等待训练结束后再导入模型。", 409)
        runs = [
            path
            for path in settings.TRAINING_DIR.glob("exp*")
            if path.is_dir() and re.fullmatch(r"exp\d*", path.name)
        ]
        runs.sort(key=lambda path: int(path.name[3:] or "0"), reverse=True)
        checkpoint = next(
            (
                run / "weights" / "best.pt"
                for run in runs
                if (run / "weights" / "best.pt").is_file()
            ),
            None,
        )
        if checkpoint is None:
            return error("没有找到已完成训练的 best.pt。", 404)
        target = settings.MODEL_CACHE_DIR / name
        if name in {"yolov5s.pt", "yolov5s-uav.pt", "yolov5s-widerface.pt"}:
            return error("请选择与内置模型不同的名称。", 409)
        if (
            target.exists() or time.time() - checkpoint.stat().st_mtime > 3600
        ) and data.get("confirmed") is not True:
            return JsonResponse(
                {
                    "success": False,
                    "needs_confirmation": True,
                    "message": "结果已保存超过一小时，或模型库中已有同名文件。是否继续导入？",
                }
            )
        settings.MODEL_CACHE_DIR.mkdir(parents=True, exist_ok=True)
        temporary = target.with_name(f".{uuid4().hex}.tmp")
        try:
            shutil.copyfile(checkpoint, temporary)
            temporary.replace(target)
        finally:
            temporary.unlink(missing_ok=True)
    return JsonResponse({"success": True, "message": f"已导入 {name}。"})


@login_required
@require_POST
def clear_dataset(request):
    with dataset_lock:
        if running():
            return error("训练期间无法修改数据集。", 409)
        dataset = settings.CUSTOM_DATASET_DIR
        if dataset.is_dir():
            shutil.rmtree(dataset)
        dataset_dirs(dataset)
    return JsonResponse({"success": True, "message": "已清空数据集。"})


@login_required
@require_GET
def download_dataset(request):
    dataset = settings.CUSTOM_DATASET_DIR
    with dataset_lock:
        if not dataset.is_dir():
            return error("数据集目录不存在。", 404)
        output = TemporaryFile()
        try:
            with ZipFile(output, "w", ZIP_DEFLATED) as archive:
                for path in dataset.rglob("*"):
                    if not path.is_symlink() and (path.is_dir() or path.is_file()):
                        archive.write(path, path.relative_to(dataset.parent).as_posix())
            output.seek(0)
        except BaseException:
            output.close()
            raise
    return FileResponse(output, as_attachment=True, filename="dataset.zip")


def relative_dataset_path(value):
    if (
        "\\" in value
        or ":" in value
        or value.startswith("/")
        or ".." in PurePosixPath(value).parts
    ):
        raise ValueError("数据集文件路径无效。")
    parts = PurePosixPath(value).parts
    for offset in (0, 1):
        relative = parts[offset:]
        if relative in (
            ("classes.json",),
            ("data.yaml",),
            ("data.yml",),
            ("dataset.yaml",),
        ):
            return Path(*relative)
        if len(relative) >= 3 and relative[1] in {"train", "val"}:
            suffix = Path(relative[-1]).suffix.lower()
            if (
                relative[0] == "images"
                and suffix in IMAGE_EXTENSIONS
                or relative[0] == "labels"
                and suffix == ".txt"
            ):
                return Path(*relative)
    return None


@login_required
@require_POST
def upload_dataset(request):
    files = request.FILES.getlist("files")
    paths = request.POST.getlist("relative_paths")
    if not files or len(files) != len(paths):
        return error("请选择包含 images 和 labels 目录的 YOLO 数据集。")

    with dataset_lock:
        if running():
            return error("训练期间无法上传数据集。", 409)
        settings.TRAINING_DIR.mkdir(parents=True, exist_ok=True)
        try:
            with TemporaryDirectory(dir=settings.TRAINING_DIR) as work:
                stage = Path(work) / "dataset"
                dataset_dirs(stage)
                for image, relative_name in zip(files, paths):
                    path = relative_dataset_path(relative_name)
                    if path is None:
                        continue
                    target = stage / path
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with target.open("xb") as stream:
                        for chunk in image.chunks():
                            stream.write(chunk)
                if not images_in(stage / "images" / "train") or not any(
                    (stage / "labels" / "train").rglob("*.txt")
                ):
                    raise ValueError(
                        "images/train 和 labels/train 须包含训练图片及标签。"
                    )
                if not (stage / "classes.json").exists():
                    for config_name in ("data.yaml", "data.yml", "dataset.yaml"):
                        config = stage / config_name
                        if config.is_file():
                            names = (
                                yaml.safe_load(config.read_text(encoding="utf-8")) or {}
                            ).get("names")
                            if isinstance(names, list):
                                names = dict(enumerate(names))
                            if isinstance(names, dict):
                                mapping = {
                                    str(name): int(index)
                                    for index, name in names.items()
                                }
                                (stage / "classes.json").write_text(
                                    json.dumps(mapping, ensure_ascii=False),
                                    encoding="utf-8",
                                )
                            break
                names_for(stage)
                previous = Path(work) / "previous"
                target = settings.CUSTOM_DATASET_DIR
                if target.exists():
                    target.rename(previous)
                try:
                    stage.rename(target)
                except OSError:
                    if previous.exists():
                        previous.rename(target)
                    raise
        except (OSError, ValueError, TypeError, AttributeError, yaml.YAMLError) as exc:
            return error(f"上传失败。{exc}")
    return JsonResponse({"success": True, "message": "数据集已上传。"})
