from contextlib import contextmanager
import logging
import os
import signal
from threading import Event

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError


@contextmanager
def recorder_lock():
    with (settings.LOG_DIR / "video-service.lock").open("a+b") as stream:
        stream.seek(0)
        try:
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise CommandError("已有录像服务正在运行。") from exc
        yield


class Command(BaseCommand):
    help = "运行本机摄像头录制服务。"
    requires_migrations_checks = True

    def add_arguments(self, parser):
        parser.add_argument("--camera-index", type=int, help="覆盖上次选择的摄像头索引")

    def handle(self, *args, **options):
        from monitoring.cameras import select_camera
        from monitoring.video_manager import VideoManager

        index = options["camera_index"]
        if index is not None and not 0 <= index <= 2**31 - 1:
            raise CommandError("摄像头索引须为非负的 32 位整数。")
        stop_event = Event()
        signals = [signal.SIGTERM, signal.SIGINT]
        if os.name == "nt":
            signals.append(signal.SIGBREAK)
        old_handlers = {
            signum: signal.signal(signum, lambda *_: stop_event.set())
            for signum in signals
        }
        logging.basicConfig(
            level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s"
        )
        try:
            with recorder_lock():
                if index is not None:
                    select_camera(f"index:{index}")
                VideoManager(stop_event).run()
        finally:
            for signum, handler in old_handlers.items():
                signal.signal(signum, handler)
