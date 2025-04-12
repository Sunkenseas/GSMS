import os
import sys
import time
import logging
import signal
from django.core.management.base import BaseCommand
from django.conf import settings
from cam_app.video_manager import VideoManager

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s',
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler(os.path.join(settings.BASE_DIR, 'video_service.log'))
    ]
)
logger = logging.getLogger(__name__)

class Command(BaseCommand):
    help = '运行视频录制服务'

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.video_manager = None
        self._setup_signal_handlers()

    def _setup_signal_handlers(self):
        """设置信号处理器"""
        signal.signal(signal.SIGINT, self._handle_signal)
        signal.signal(signal.SIGTERM, self._handle_signal)

    def _handle_signal(self, signum, frame):
        """处理终止信号"""
        logger.info(f"收到信号 {signum}，正在停止服务...")
        if self.video_manager:
            self.video_manager.stop()
        sys.exit(0)

    def handle(self, *args, **options):
        """命令入口点"""
        try:
            logger.info("正在启动视频录制服务...")
            
            # 检查是否已有实例在运行
            pid_file = os.path.join(settings.BASE_DIR, 'video_service.pid')
            if os.path.exists(pid_file):
                with open(pid_file, 'r') as f:
                    old_pid = int(f.read().strip())
                try:
                    # 检查进程是否存在
                    os.kill(old_pid, 0)
                    logger.error(f"视频录制服务已在运行 (PID: {old_pid})")
                    return
                except OSError:
                    # 进程不存在，删除过期的PID文件
                    os.remove(pid_file)
            
            # 写入当前PID
            with open(pid_file, 'w') as f:
                f.write(str(os.getpid()))
            
            # 初始化视频管理器
            self.video_manager = VideoManager.get_instance()
            logger.info("视频录制服务已启动")
            
            # 保持服务运行
            while True:
                time.sleep(1)
                if not self.video_manager.is_recording:
                    logger.warning("视频录制已停止，尝试重新启动...")
                    self.video_manager.start()
        
        except Exception as e:
            logger.error(f"视频录制服务出错: {str(e)}", exc_info=True)
            if self.video_manager:
                self.video_manager.stop()
            # 删除PID文件
            if os.path.exists(pid_file):
                os.remove(pid_file)
            raise 