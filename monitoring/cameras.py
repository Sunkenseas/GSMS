"""Enumerate capture devices on the GSMS host and store the selected source."""

from dataclasses import dataclass, replace
from hashlib import sha256
import os
import re

from .models import SystemConfig

SELECTION_KEY = "camera_source"
DEFAULT_CAMERA = "index:0"


@dataclass(frozen=True)
class Camera:
    id: str
    name: str
    index: int
    backend: int
    alternates: tuple[tuple[int, int], ...] = ()


def selected_camera():
    return SystemConfig.get_value(SELECTION_KEY, DEFAULT_CAMERA)


def select_camera(camera_id):
    SystemConfig.set_value(SELECTION_KEY, camera_id, "当前录像摄像头")


def cameras_on_host():
    import cv2
    from cv2_enumerate_cameras import enumerate_cameras, supported_backends

    registry = cv2.videoio_registry
    cameras = {}
    for backend in sorted(supported_backends, key=lambda value: value != cv2.CAP_DSHOW):
        if not registry.hasBackend(backend):
            continue
        for info in enumerate_cameras(backend):
            key = info.path
            if key and os.name == "nt":
                # DirectShow and Media Foundation expose different interface GUIDs for the same device.
                key = re.sub(
                    r"#\{[0-9a-f-]{36}\}(?:\\global)?$",
                    "",
                    key.casefold().removeprefix("@device:pnp:"),
                )
            key = key or f"{backend}:{info.index}:{info.name}"
            camera_id = "camera:" + sha256(key.encode()).hexdigest()[:24]
            existing = cameras.get(camera_id)
            if existing:
                option = (info.index, backend)
                if (
                    option != (existing.index, existing.backend)
                    and option not in existing.alternates
                ):
                    cameras[camera_id] = replace(
                        existing, alternates=(*existing.alternates, option)
                    )
            else:
                cameras[camera_id] = Camera(camera_id, info.name, info.index, backend)
    return list(cameras.values())


def camera_for_index(camera_id):
    match = re.fullmatch(r"index:(\d{1,10})", camera_id)
    if not match or int(match[1]) > 2**31 - 1:
        return None
    index = int(match[1])
    return Camera(camera_id, f"摄像头 {index}（默认接口）", index, 0)


def resolve_camera(camera_id):
    configured = camera_for_index(camera_id)
    if configured:
        return configured
    return next(
        (camera for camera in cameras_on_host() if camera.id == camera_id), None
    )
