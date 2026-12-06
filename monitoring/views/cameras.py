from collections import Counter
import json
import logging

from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.views.decorators.http import require_http_methods

from ..cameras import (
    DEFAULT_CAMERA,
    camera_for_index,
    cameras_on_host,
    selected_camera,
    select_camera,
)

logger = logging.getLogger(__name__)


@login_required
@require_http_methods(["GET", "POST"])
def camera_settings(request):
    selected = selected_camera()
    try:
        available = cameras_on_host()
    except Exception:
        logger.exception("无法枚举摄像头")
        return JsonResponse(
            {"success": False, "error": "无法获取摄像头列表，请检查安装和摄像头权限。"},
            status=503,
        )
    available.insert(0, camera_for_index(DEFAULT_CAMERA))

    if request.method == "POST":
        try:
            camera_id = json.loads(request.body)["camera_id"]
            camera = next(
                (camera for camera in available if camera.id == camera_id), None
            )
            if camera is None:
                raise ValueError
        except (ValueError, KeyError, TypeError):
            return JsonResponse(
                {"success": False, "error": "该摄像头已不可用，请刷新列表。"},
                status=400,
            )
        select_camera(camera.id)
        selected = camera.id

    if fallback := camera_for_index(selected):
        if selected != DEFAULT_CAMERA:
            available.insert(0, fallback)
    names = Counter(camera.name for camera in available)
    choices = [
        {
            "id": camera.id,
            "name": camera.name
            if names[camera.name] == 1
            else f"{camera.name}（索引 {camera.index}）",
            "available": True,
        }
        for camera in available
    ]
    if not any(camera.id == selected for camera in available):
        choices.insert(
            0, {"id": selected, "name": "所选摄像头未连接", "available": False}
        )
    return JsonResponse({"selected": selected, "cameras": choices})
