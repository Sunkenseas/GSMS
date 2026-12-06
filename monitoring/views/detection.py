from datetime import UTC, datetime
from io import BytesIO
import json
import logging
from zipfile import ZipFile, ZIP_DEFLATED

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.http import FileResponse, JsonResponse
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from ..detector import ObjectDetector, model_path
from ..models import DetectionLog

logger = logging.getLogger(__name__)


@login_required
@require_GET
def get_model_classes(request):
    name = request.GET.get("model")
    if not name:
        models = sorted(
            path.name
            for path in settings.MODEL_CACHE_DIR.glob("*.pt")
            if path.is_file() and not path.is_symlink()
        )
        return JsonResponse({"models": models, "default_classes": []})
    try:
        return JsonResponse({"classes": ObjectDetector(model_path(name)).get_classes()})
    except ValueError as exc:
        return JsonResponse({"error": str(exc)}, status=404)
    except Exception:
        logger.exception("加载模型类别失败")
        return JsonResponse({"error": "无法读取模型类别，请查看后端日志。"}, status=500)


@login_required
@require_POST
def save_log(request):
    try:
        data = json.loads(request.body)
        message = data.get("message")
        if not isinstance(message, str) or not 1 <= len(message) <= 255:
            raise ValueError("日志内容应包含 1–255 个字符。")
        timestamp_ms = data.get("timestamp")
        timestamp = (
            datetime.fromtimestamp(timestamp_ms / 1000, UTC)
            if timestamp_ms
            else timezone.now()
        )
    except (AttributeError, ValueError, TypeError, OverflowError, OSError):
        return JsonResponse(
            {"success": False, "error": "无效的日志内容或时间。"}, status=400
        )
    DetectionLog.objects.create(message=message, timestamp=timestamp)
    return JsonResponse({"success": True})


@login_required
@require_GET
def get_logs(request):
    logs = DetectionLog.objects.order_by("-timestamp")[:1000]
    return JsonResponse(
        {
            "success": True,
            "logs": [
                {
                    "id": log.id,
                    "message": log.display_message,
                    "timestamp": int(log.timestamp.timestamp() * 1000),
                }
                for log in logs
            ],
        }
    )


@login_required
@require_POST
def clear_logs(request):
    DetectionLog.objects.all().delete()
    return JsonResponse({"success": True})


@login_required
@require_GET
def download_logs(request):
    output = BytesIO()
    with (
        ZipFile(output, "w", ZIP_DEFLATED) as archive,
        archive.open("detection_logs.txt", "w") as stream,
    ):
        stream.write("检测日志导出\n\n".encode("utf-8"))
        for log in DetectionLog.objects.order_by("-timestamp").iterator():
            timestamp = timezone.localtime(log.timestamp).strftime("%Y-%m-%d %H:%M:%S")
            stream.write(f"{timestamp}  {log.display_message}\n".encode("utf-8"))
    output.seek(0)
    return FileResponse(output, as_attachment=True, filename="detection_logs.zip")
