from calendar import monthrange
from collections import Counter
import csv
from datetime import datetime, timedelta
import os
import subprocess

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.http import require_GET
import psutil

from ..models import DetectionLog


def gpu_stats():
    try:
        result = subprocess.run(
            [
                "nvidia-smi",
                "--query-gpu=index,name,utilization.gpu,memory.total,memory.used",
                "--format=csv,noheader,nounits",
            ],
            check=True,
            capture_output=True,
            text=True,
            timeout=2,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
    except (OSError, subprocess.SubprocessError):
        return []
    cards = []
    for row in csv.reader(result.stdout.splitlines(), skipinitialspace=True):
        try:
            index, name, load, total, used = row
            total, used = float(total), float(used)
            cards.append(
                {
                    "id": int(index),
                    "name": name,
                    "load": float(load),
                    "memory_total": total,
                    "memory_used": used,
                    "memory_percent": used / total * 100 if total else 0,
                }
            )
        except ValueError:
            continue
    return cards


@login_required
@require_GET
def get_system_stats(request):
    process = psutil.Process()
    process.cpu_percent()
    system_cpu = psutil.cpu_percent(interval=0.15)
    memory = psutil.virtual_memory()
    rss = process.memory_info().rss
    try:
        io = process.io_counters()
        read, written = io.read_bytes, io.write_bytes
    except (AttributeError, psutil.Error):
        read = written = 0
    try:
        connections = len(process.net_connections())
    except psutil.Error:
        connections = 0
    return JsonResponse(
        {
            "success": True,
            "cpu_percent": system_cpu,
            "memory_percent": memory.percent,
            "disk_percent": psutil.disk_usage(str(settings.BASE_DIR)).percent,
            "gpu_stats": gpu_stats(),
            "process_count": len(psutil.pids()),
            "app_cpu_percent": process.cpu_percent(),
            "app_memory_percent": rss / memory.total * 100,
            "app_memory_mb": round(rss / (1024 * 1024), 2),
            "app_threads": process.num_threads(),
            "app_children": len(process.children()),
            "app_connections": connections,
            "app_io_stats": {"read_bytes": read, "write_bytes": written},
            "app_gpu_stats": [],
            "timestamp": timezone.now().isoformat(),
        }
    )


@login_required
@require_GET
def get_detection_stats(request):
    period = request.GET.get("period", "day")
    now = timezone.localtime()
    if period == "day":
        step = timedelta(minutes=30)
        count, start = 48, now - timedelta(days=1)
        label_key, fmt = "time", "%H:%M"
    elif period == "month":
        try:
            year = int(request.GET.get("year", now.year))
            month = int(request.GET.get("month", now.month))
            start = timezone.make_aware(datetime(year, month, 1))
            count = monthrange(year, month)[1]
            start + timedelta(days=count)
        except (ValueError, OverflowError):
            return JsonResponse({"success": False, "error": "无效的年月。"}, status=400)
        step, label_key, fmt = timedelta(days=1), "date", "%m-%d"
    else:
        return JsonResponse({"success": False, "error": "无效的统计周期。"}, status=400)

    groups = [Counter() for _ in range(count)]
    labels = set()
    selection = DetectionLog.objects.filter(
        timestamp__gte=start, timestamp__lt=start + step * count
    )
    for log in selection.iterator():
        group = groups[(log.timestamp - start) // step]
        for detection in log.detections:
            if not isinstance(detection, dict):
                continue
            label = detection.get("label")
            quantity = detection.get("count", 1)
            if isinstance(label, str) and isinstance(quantity, int) and quantity > 0:
                group[label] += quantity
                labels.add(label)
    return JsonResponse(
        {
            "success": True,
            "period": period,
            "labels": sorted(labels),
            "time_series": [
                {label_key: (start + step * index).strftime(fmt), "counts": group}
                for index, group in enumerate(groups)
            ],
        }
    )
