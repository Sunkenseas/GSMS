import asyncio
import base64
from contextlib import suppress
import logging
import time

from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncJsonWebsocketConsumer

from accounts.middleware import is_blocked
from .detection_window import DetectionWindow
from .detector import ObjectDetector, model_path
from .frame_buffer import FRAME_HEADER, FRAME_SHAPE, open_frame_buffer
from .models import DetectionLog

logger = logging.getLogger("detection")
stream_logger = logging.getLogger(__name__)


def encode_frame(buffer, detector):
    import cv2
    import numpy as np

    frame = np.ndarray(
        FRAME_SHAPE, dtype=np.uint8, buffer=buffer.buf, offset=FRAME_HEADER.size
    ).copy()
    labels = set()
    if detector:
        for x1, y1, x2, y2, confidence, class_id in detector.detect(frame):
            label = detector.get_class_name(int(class_id))
            labels.add(label)
            cv2.rectangle(
                frame, (int(x1), int(y1)), (int(x2), int(y2)), (0, 108, 84), 2
            )
            cv2.putText(
                frame,
                f"{label} {confidence:.2f}",
                (int(x1), max(16, int(y1) - 8)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.55,
                (0, 108, 84),
                2,
            )
    ok, jpeg = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 80])
    if not ok:
        return None, labels
    return base64.b64encode(jpeg).decode("ascii"), labels


class VideoConsumer(AsyncJsonWebsocketConsumer):
    frame_task = None
    detector = None

    async def connect(self):
        user = self.scope["user"]
        if not user.is_authenticated or await database_sync_to_async(is_blocked)(user):
            await self.close(code=4403)
            return
        self.log_window = DetectionWindow()
        await self.accept()
        self.frame_task = asyncio.create_task(self.send_frames())

    async def disconnect(self, close_code):
        if self.frame_task:
            self.frame_task.cancel()
            with suppress(asyncio.CancelledError):
                await self.frame_task

    async def receive_json(self, data, **kwargs):
        if not isinstance(data, dict):
            return
        if data.get("type") == "log_config":
            interval = data.get("interval_seconds")
            if type(interval) is not int or not 1 <= interval <= 300:
                return
            self.log_window.configure(
                interval if data.get("enabled") is True else None, time.monotonic()
            )
            return
        if data.get("type") != "detection_mode":
            return
        self.detector = None
        if data.get("value") is True:
            try:
                self.detector = await asyncio.to_thread(
                    ObjectDetector, model_path(data.get("model"))
                )
            except Exception:
                stream_logger.exception("无法加载识别模型")
                await self.send_json(
                    {
                        "type": "detection_error",
                        "message": "无法加载所选模型，请检查模型文件及计算设备。",
                    }
                )
                return
        await self.send_json(
            {
                "type": "detection_mode",
                "enabled": self.detector is not None,
                "device": self.detector.device if self.detector else None,
            }
        )

    async def flush_log(self, now):
        labels = self.log_window.due(now)
        if not labels:
            return
        try:
            entry = await database_sync_to_async(DetectionLog.record_labels)(labels)
        except Exception:
            self.log_window.add(labels)
            stream_logger.exception("无法保存识别日志")
            await self.send_json({"type": "log_error"})
            return
        message = entry.display_message
        logger.info("%s", message)
        await self.send_json(
            {
                "type": "detection_log",
                "message": message,
                "timestamp": int(entry.timestamp.timestamp() * 1000),
            }
        )

    async def send_frames(self):
        next_detection = last_frame = 0
        status = None
        buffer = None
        try:
            while True:
                if buffer is None:
                    with suppress(FileNotFoundError):
                        buffer = open_frame_buffer()
                timestamp, raw_id = (
                    FRAME_HEADER.unpack_from(buffer.buf) if buffer else (0, b"")
                )
                camera_id = raw_id.rstrip(b"\0").decode("ascii")
                now = time.monotonic()
                await self.flush_log(now)
                online = timestamp > 0 and now - timestamp < 3
                if status != (online, camera_id):
                    status = (online, camera_id)
                    await self.send_json(
                        {
                            "type": "camera_status",
                            "online": online,
                            "camera_id": camera_id,
                        }
                    )
                if not online:
                    if buffer:
                        buffer.close()
                        buffer = None
                    await asyncio.sleep(1)
                    continue
                if timestamp != last_frame:
                    last_frame = timestamp
                    detector = self.detector if now >= next_detection else None
                    try:
                        # Keep frame processing serialized with buffer cleanup on cancellation.
                        task = asyncio.create_task(
                            asyncio.to_thread(encode_frame, buffer, detector)
                        )
                        try:
                            frame, labels = await asyncio.shield(task)
                        except asyncio.CancelledError:
                            await task
                            raise
                    except Exception:
                        stream_logger.exception("视频帧处理失败")
                        self.detector = None
                        await self.send_json(
                            {"type": "detection_error", "message": "视频帧处理失败。"}
                        )
                        await asyncio.sleep(1)
                        continue
                    if detector:
                        next_detection = now + 0.2
                    if FRAME_HEADER.unpack_from(buffer.buf)[1] != raw_id:
                        continue
                    if detector is self.detector and labels:
                        await self.flush_log(time.monotonic())
                        self.log_window.add(labels)
                        await self.send_json(
                            {"type": "detections", "classes": sorted(labels)}
                        )
                    if frame:
                        await self.send_json({"type": "video_frame", "frame": frame})
                await asyncio.sleep(0.04)
        finally:
            if buffer:
                buffer.close()
