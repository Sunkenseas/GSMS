from datetime import datetime, timedelta
import json
import logging
from pathlib import Path
from tempfile import TemporaryFile
from zipfile import ZipFile

from django.contrib.auth.decorators import login_required
from django.http import FileResponse, Http404, JsonResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from ..models import VideoSegment, SystemConfig

logger = logging.getLogger(__name__)
DEFAULT_RETENTION = 72


def completed_videos():
    return VideoSegment.objects.filter(status="completed").order_by("-start_time")


def retention_hours():
    return int(SystemConfig.get_value("retention_hours", str(DEFAULT_RETENTION)))


def local_time(value):
    return timezone.localtime(value).strftime("%Y-%m-%d %H:%M:%S") if value else "—"


def video_data(video):
    return {
        "id": video.id,
        "start_time": local_time(video.start_time),
        "end_time": local_time(video.end_time),
        "duration": video.get_duration_display(),
        "size": video.get_file_size_display(),
        "status": video.get_status_display(),
    }


@login_required
@require_GET
def get_video_list(request):
    start_date = request.GET.get("start_date")
    end_date = request.GET.get("end_date")
    videos = completed_videos()
    try:
        if start_date:
            begin = timezone.make_aware(datetime.strptime(start_date, "%Y-%m-%d"))
            videos = videos.filter(start_time__gte=begin)
        if end_date:
            end = timezone.make_aware(
                datetime.strptime(end_date, "%Y-%m-%d")
            ) + timedelta(days=1)
            videos = videos.filter(end_time__lt=end)
        if not start_date and not end_date:
            videos = videos.filter(
                start_time__gte=timezone.now() - timedelta(hours=retention_hours())
            )
    except (ValueError, OverflowError):
        return JsonResponse({"error": "请选择有效日期。"}, status=400)
    rows = [video_data(video) for video in videos.iterator() if video.file_exists()]
    return JsonResponse({"videos": rows, "total_count": len(rows)})


@login_required
@require_GET
def get_latest_video(request):
    for video in completed_videos().order_by("-end_time").iterator():
        if video.file_exists():
            return JsonResponse(video_data(video))
    return JsonResponse({"error": "没有可用的录像。"}, status=404)


@login_required
@require_GET
def download_video(request, video_id):
    video = get_object_or_404(completed_videos(), id=video_id)
    try:
        stream = Path(video.file_path).open("rb")
    except FileNotFoundError as exc:
        raise Http404("录像文件已不存在。") from exc
    return FileResponse(stream, as_attachment=True, filename=Path(video.file_path).name)


def video_archive(videos, filename):
    # Use a temporary disk file so large downloads do not consume application memory.
    output = TemporaryFile()
    try:
        with ZipFile(output, "w") as archive:
            for video in videos.iterator():
                path = Path(video.file_path)
                try:
                    archive.write(path, arcname=f"{video.id}_{path.name}")
                except FileNotFoundError:
                    continue
        output.seek(0)
    except BaseException:
        output.close()
        raise
    return FileResponse(output, as_attachment=True, filename=filename)


@login_required
@require_GET
def download_all_videos(request):
    return video_archive(completed_videos(), "recordings.zip")


@login_required
@require_GET
def download_selected_videos(request):
    try:
        ids = [int(value) for value in request.GET.get("ids", "").split(",")]
    except ValueError:
        return JsonResponse({"error": "请选择有效的录像。"}, status=400)
    return video_archive(
        completed_videos().filter(id__in=ids), "selected-recordings.zip"
    )


@login_required
@require_POST
def delete_selected_videos(request):
    try:
        ids = json.loads(request.body)["ids"]
        if (
            not isinstance(ids, list)
            or not ids
            or any(type(value) is not int for value in ids)
        ):
            raise ValueError
    except (ValueError, TypeError, KeyError):
        return JsonResponse({"error": "请选择有效的录像。"}, status=400)
    deleted = failures = 0
    for video in completed_videos().filter(id__in=ids):
        try:
            video.delete()
            deleted += 1
        except OSError:
            logger.exception("无法删除录像 %s", video.id)
            failures += 1
    message = f"已删除 {deleted} 个录像。"
    if failures:
        message += f"另有 {failures} 个录像无法删除，请查看日志。"
    return JsonResponse({"success": True, "message": message})


@login_required
@require_GET
def get_config(request):
    key = request.GET.get("key", "retention_hours")
    value = SystemConfig.get_value(
        key, str(DEFAULT_RETENTION) if key == "retention_hours" else None
    )
    if value is None:
        return JsonResponse({"error": "配置不存在。"}, status=404)
    return JsonResponse({"key": key, "value": value})


@login_required
@require_POST
def set_config(request):
    try:
        data = json.loads(request.body)
        if data.get("key") != "retention_hours":
            raise ValueError
        hours = int(str(data["value"]))
        if not 1 <= hours <= 8760:
            raise ValueError
    except (AttributeError, TypeError, KeyError, ValueError):
        return JsonResponse({"error": "保留时间必须是 1–8760 小时的整数。"}, status=400)
    SystemConfig.set_value("retention_hours", str(hours), "录像保留时间（小时）")
    return JsonResponse({"success": True})
