from django.db import models
from django.utils import timezone
import json
import os
from pathlib import Path


class VideoRecord(models.Model):
    """视频记录模型"""

    file_path = models.CharField(max_length=255)  # 视频文件路径
    start_time = models.DateTimeField()  # 录制开始时间
    end_time = models.DateTimeField()  # 录制结束时间

    class Meta:
        ordering = ["-start_time"]  # 按开始时间倒序排序

    def __str__(self):
        return f"Video from {self.start_time} to {self.end_time}"


class VideoSegment(models.Model):
    """视频片段模型"""

    STATUS_CHOICES = [
        ("recording", "录制中"),
        ("completed", "已完成"),
        ("processing", "处理中"),
        ("error", "错误"),
    ]

    start_time = models.DateTimeField(verbose_name="开始时间")
    end_time = models.DateTimeField(verbose_name="结束时间", null=True, blank=True)
    file_path = models.CharField(verbose_name="文件路径", max_length=255)
    file_size = models.BigIntegerField(verbose_name="文件大小(字节)", default=0)
    duration = models.IntegerField(verbose_name="时长(秒)", default=0)
    status = models.CharField(
        verbose_name="状态", max_length=20, choices=STATUS_CHOICES, default="recording"
    )
    created_at = models.DateTimeField(verbose_name="创建时间", auto_now_add=True)
    updated_at = models.DateTimeField(verbose_name="更新时间", auto_now=True)

    class Meta:
        ordering = ["-start_time"]
        verbose_name = "视频片段"
        verbose_name_plural = "视频片段"

    def __str__(self):
        return f"视频片段 {self.start_time.strftime('%Y-%m-%d %H:%M:%S')} ({self.get_status_display()})"

    def get_file_size_display(self):
        """获取友好的文件大小显示"""
        if self.file_size < 1024:
            return f"{self.file_size}B"
        elif self.file_size < 1024 * 1024:
            return f"{self.file_size / 1024:.1f}KB"
        elif self.file_size < 1024 * 1024 * 1024:
            return f"{self.file_size / (1024 * 1024):.1f}MB"
        else:
            return f"{self.file_size / (1024 * 1024 * 1024):.1f}GB"

    def get_duration_display(self):
        """获取友好的时长显示"""
        hours = self.duration // 3600
        minutes = (self.duration % 3600) // 60
        seconds = self.duration % 60
        if hours > 0:
            return f"{hours:02d}:{minutes:02d}:{seconds:02d}"
        else:
            return f"{minutes:02d}:{seconds:02d}"

    def update_file_info(self):
        """更新文件信息"""
        if os.path.exists(self.file_path):
            self.file_size = os.path.getsize(self.file_path)
            if self.end_time and self.start_time:
                self.duration = int((self.end_time - self.start_time).total_seconds())
            self.save()

    def delete(self, *args, **kwargs):
        Path(self.file_path).unlink(missing_ok=True)
        return super().delete(*args, **kwargs)

    def file_exists(self):
        try:
            return Path(self.file_path).stat().st_size > 0
        except FileNotFoundError:
            return False


class SystemConfig(models.Model):
    """系统配置模型"""

    key = models.CharField(max_length=50, unique=True, verbose_name="配置键")
    value = models.CharField(max_length=255, verbose_name="配置值")
    description = models.CharField(max_length=255, blank=True, verbose_name="配置描述")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="更新时间")

    class Meta:
        verbose_name = "系统配置"
        verbose_name_plural = "系统配置"

    def __str__(self):
        return f"{self.key}: {self.value}"

    @classmethod
    def get_value(cls, key, default=None):
        """获取配置值"""
        try:
            return cls.objects.get(key=key).value
        except cls.DoesNotExist:
            if default is not None:
                cls.objects.create(key=key, value=str(default))
                return str(default)
            return None

    @classmethod
    def set_value(cls, key, value, description=""):
        """设置配置值"""
        obj, created = cls.objects.update_or_create(
            key=key, defaults={"value": str(value), "description": description}
        )
        return obj


class DetectionLog(models.Model):
    """检测日志模型"""

    message = models.TextField(verbose_name="日志内容")
    timestamp = models.DateTimeField(verbose_name="时间戳")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="创建时间")

    class Meta:
        ordering = ["-timestamp"]
        verbose_name = "检测日志"
        verbose_name_plural = "检测日志"

    def __str__(self):
        return (
            f"{self.timestamp.strftime('%Y-%m-%d %H:%M:%S')} - {self.display_message}"
        )

    @classmethod
    def record_labels(cls, labels):
        message = json.dumps(
            {"detections": [{"label": label, "count": 1} for label in labels]},
            ensure_ascii=False,
        )
        return cls.objects.create(message=message, timestamp=timezone.now())

    @property
    def display_message(self):
        if self.message.startswith('{"detections":'):
            labels = [
                entry["label"]
                for entry in self.detections
                if isinstance(entry, dict) and isinstance(entry.get("label"), str)
            ]
            if labels:
                return "识别到 " + "、".join(labels)
        return self.message

    @property
    def detections(self):
        """解析日志消息，提取检测到的对象类型和数量"""
        # 尝试解析JSON格式的日志
        try:
            data = json.loads(self.message)
            if isinstance(data, dict) and isinstance(data.get("detections"), list):
                return data["detections"]
            elif isinstance(data, list):
                return data
        except:
            pass

        if self.message.startswith("识别到 "):
            return [{"label": self.message.removeprefix("识别到 ").strip(), "count": 1}]

        # 尝试使用正则表达式解析非JSON格式的日志
        import re

        detections = []

        # 匹配"检测到X个[类别]"格式
        matches = re.findall(r"检测到(\d+)个([^\s,;]+)", self.message)
        for count, label in matches:
            detections.append({"label": label, "count": int(count)})

        # 匹配"[类别]: X"格式
        matches = re.findall(r"([^\s:,;]+):\s*(\d+)", self.message)
        for label, count in matches:
            detections.append({"label": label, "count": int(count)})

        # 匹配"识别到 [类别]"格式
        matches = re.findall(r"识别到\s+([^\s,;]+)", self.message)
        for label in matches:
            detections.append({"label": label, "count": 1})

        # 如果找不到匹配，但消息中包含"识别到"，尝试提取后面的整个字符串作为标签
        if not detections and "识别到" in self.message:
            try:
                label = self.message.split("识别到")[1].strip()
                if label:
                    detections.append({"label": label, "count": 1})
            except:
                pass

        return detections
