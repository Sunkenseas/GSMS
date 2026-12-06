"""Shared memory layout for the capture process and WebSocket readers."""

from multiprocessing import resource_tracker, shared_memory
import os
import struct
import sys

FRAME_WIDTH = 640
FRAME_HEIGHT = 480
FRAME_SHAPE = (FRAME_HEIGHT, FRAME_WIDTH, 3)
FRAME_BYTES = FRAME_WIDTH * FRAME_HEIGHT * 3
FRAME_HEADER = struct.Struct("d32s")
FRAME_NAME = "gsms_video_frame_v2"


def open_frame_buffer(*, create=False):
    kwargs = {"track": create} if sys.version_info >= (3, 13) else {}
    buffer = shared_memory.SharedMemory(
        name=FRAME_NAME, create=create, size=FRAME_HEADER.size + FRAME_BYTES, **kwargs
    )
    if not create and os.name == "posix" and sys.version_info < (3, 13):
        # The independently launched capture process owns this block.
        resource_tracker.unregister(buffer._name, "shared_memory")
    return buffer
