import logging
from datetime import timedelta
from multiprocessing import shared_memory
from pathlib import Path
from threading import Event
import time

import cv2
from django.conf import settings
from django.utils import timezone

from .cameras import resolve_camera, selected_camera
from .frame_buffer import (
    FRAME_HEADER,
    FRAME_HEIGHT,
    FRAME_NAME,
    FRAME_WIDTH,
    open_frame_buffer,
)
from .models import SystemConfig, VideoSegment

logger = logging.getLogger(__name__)


def open_camera(source):
    for index, backend in ((source.index, source.backend), *source.alternates):
        try:
            camera = cv2.VideoCapture(index, backend)
        except cv2.error:
            logger.warning(
                "无法打开摄像头接口 %s（索引 %s）。", backend, index, exc_info=True
            )
            continue
        try:
            if camera.isOpened():
                camera.set(cv2.CAP_PROP_FRAME_WIDTH, FRAME_WIDTH)
                camera.set(cv2.CAP_PROP_FRAME_HEIGHT, FRAME_HEIGHT)
                readable, _ = camera.read()
                if readable:
                    return camera
        except cv2.error:
            logger.warning(
                "无法读取摄像头接口 %s（索引 %s）。", backend, index, exc_info=True
            )
        camera.release()
    return None


class VideoManager:
    """Record five-minute segments and publish the latest camera frame."""

    segment_seconds = 300
    fps = 20

    def __init__(self, stop_event: Event):
        self.stop_event = stop_event
        self.next_selection_check = 0.0
        self.current_dir = Path(settings.VIDEO_STORAGE_PATH) / "current"
        self.segments_dir = Path(settings.VIDEO_STORAGE_PATH) / "segments"
        self.current_dir.mkdir(parents=True, exist_ok=True)
        self.segments_dir.mkdir(parents=True, exist_ok=True)

    def run(self):
        try:
            frame_buffer = open_frame_buffer(create=True)
        except FileExistsError:
            # The command has the recorder lock. An old POSIX buffer can survive a crash.
            stale = shared_memory.SharedMemory(name=FRAME_NAME)
            stale.close()
            stale.unlink()
            frame_buffer = open_frame_buffer(create=True)

        try:
            while not self.stop_event.is_set():
                camera_id = self.requested_camera = selected_camera()
                FRAME_HEADER.pack_into(
                    frame_buffer.buf, 0, 0, camera_id.encode("ascii")
                )
                try:
                    source = resolve_camera(camera_id)
                except Exception:
                    logger.exception("无法解析选定的摄像头")
                    self.wait_for_camera(camera_id)
                    continue
                if source is None:
                    self.wait_for_camera(camera_id)
                    continue

                camera = open_camera(source)
                if camera is None:
                    logger.warning("无法从摄像头 %s 读取画面，稍后重试。", source.name)
                    self.wait_for_camera(camera_id)
                    continue
                try:
                    logger.info("摄像头 %s 已打开。", source.name)
                    while not self.stop_event.is_set() and not self.selection_changed(
                        camera_id
                    ):
                        self.clear_old_segments()
                        if not self.record_segment(camera, frame_buffer, camera_id):
                            logger.warning("无法读取或保存视频帧，5 秒后重试。")
                            break
                finally:
                    FRAME_HEADER.pack_into(
                        frame_buffer.buf, 0, 0, camera_id.encode("ascii")
                    )
                    camera.release()
                self.wait_for_camera(camera_id)
        finally:
            frame_buffer.close()
            frame_buffer.unlink()

    def selection_changed(self, camera_id):
        now = time.monotonic()
        if now >= self.next_selection_check:
            self.requested_camera = selected_camera()
            self.next_selection_check = now + 0.5
        return self.requested_camera != camera_id

    def wait_for_camera(self, camera_id):
        for _ in range(10):
            if self.selection_changed(camera_id) or self.stop_event.wait(0.5):
                break

    def record_segment(self, camera, frame_buffer, camera_id):
        started_at = timezone.now()
        filename = started_at.strftime("%Y%m%d_%H%M%S_%f.mp4")
        temporary = self.current_dir / filename
        final = self.segments_dir / filename
        writer = cv2.VideoWriter(
            str(temporary),
            cv2.VideoWriter_fourcc(*"mp4v"),
            self.fps,
            (FRAME_WIDTH, FRAME_HEIGHT),
        )
        frames = 0
        healthy = writer.isOpened()
        deadline = time.monotonic() + self.segment_seconds
        try:
            while (
                healthy
                and not self.stop_event.is_set()
                and time.monotonic() < deadline
                and not self.selection_changed(camera_id)
            ):
                started = time.monotonic()
                healthy, frame = camera.read()
                if not healthy:
                    break
                if frame.shape[:2] != (FRAME_HEIGHT, FRAME_WIDTH):
                    frame = cv2.resize(frame, (FRAME_WIDTH, FRAME_HEIGHT))
                writer.write(frame)
                frames += 1
                frame_buffer.buf[FRAME_HEADER.size :] = frame.tobytes()
                FRAME_HEADER.pack_into(
                    frame_buffer.buf, 0, started, camera_id.encode("ascii")
                )
                self.stop_event.wait(
                    max(0, 1 / self.fps - (time.monotonic() - started))
                )
        finally:
            writer.release()
            if frames:
                temporary.replace(final)
                finished_at = timezone.now()
                VideoSegment.objects.create(
                    file_path=str(final),
                    start_time=started_at,
                    end_time=finished_at,
                    duration=int((finished_at - started_at).total_seconds()),
                    file_size=final.stat().st_size,
                    status="completed",
                )
            else:
                temporary.unlink(missing_ok=True)
        return healthy

    def clear_old_segments(self):
        hours = int(SystemConfig.get_value("retention_hours", "72"))
        cutoff = timezone.now() - timedelta(hours=hours)
        completed = VideoSegment.objects.filter(status="completed").order_by(
            "start_time"
        )
        for segment in completed.filter(start_time__lt=cutoff).iterator():
            self.remove_segment(segment)
        segments = list(completed)
        total = sum(segment.file_size for segment in segments if segment.file_exists())
        for segment in segments:
            if total <= hours * 1024**3:
                break
            size = segment.file_size if segment.file_exists() else 0
            if self.remove_segment(segment):
                total -= size

    @staticmethod
    def remove_segment(segment):
        try:
            segment.delete()
            return True
        except OSError:
            logger.exception("无法清理录像 %s", segment.id)
            return False
