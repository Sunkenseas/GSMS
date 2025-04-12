import cv2
import os
import time
from datetime import datetime, timedelta
from threading import Thread, Lock
from django.conf import settings
from .models import VideoRecord
import shutil

class VideoRecorder:
    """视频录制服务"""
    
    def __init__(self):
        self.is_recording = False
        self.lock = Lock()
        self.current_file = None
        self.current_start_time = None
        self.segment_duration = 3600  # 每个视频片段1小时
        self.retention_hours = 72  # 保留72小时的视频
        
        # 确保视频存储目录存在
        os.makedirs(settings.VIDEO_STORAGE_PATH, exist_ok=True)
    
    def start(self):
        """启动录制服务"""
        if not self.is_recording:
            self.is_recording = True
            Thread(target=self._record_loop, daemon=True).start()
            Thread(target=self._cleanup_loop, daemon=True).start()
    
    def stop(self):
        """停止录制服务"""
        self.is_recording = False
    
    def _record_loop(self):
        """录制循环"""
        cap = cv2.VideoCapture(0)
        fps = int(cap.get(cv2.CAP_PROP_FPS))
        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        
        while self.is_recording:
            # 创建新的视频文件
            current_time = datetime.now()
            filename = current_time.strftime('%Y%m%d_%H%M%S.mp4')
            filepath = os.path.join(settings.VIDEO_STORAGE_PATH, filename)
            
            # 创建视频写入器
            fourcc = cv2.VideoWriter_fourcc(*'mp4v')
            out = cv2.VideoWriter(filepath, fourcc, fps, (width, height))
            
            self.current_file = filepath
            self.current_start_time = current_time
            segment_frames = 0
            max_frames = self.segment_duration * fps
            
            while self.is_recording and segment_frames < max_frames:
                ret, frame = cap.read()
                if not ret:
                    break
                
                out.write(frame)
                segment_frames += 1
            
            # 关闭当前视频文件
            out.release()
            
            # 记录视频信息
            if os.path.exists(filepath):
                VideoRecord.objects.create(
                    file_path=filepath,
                    start_time=self.current_start_time,
                    end_time=datetime.now()
                )
        
        cap.release()
    
    def _cleanup_loop(self):
        """清理过期视频的循环"""
        while self.is_recording:
            try:
                # 获取过期时间点
                expire_time = datetime.now() - timedelta(hours=self.retention_hours)
                
                # 查找并删除过期视频
                expired_records = VideoRecord.objects.filter(start_time__lt=expire_time)
                for record in expired_records:
                    if os.path.exists(record.file_path):
                        os.remove(record.file_path)
                    record.delete()
                
            except Exception as e:
                print(f"清理视频时出错: {str(e)}")
            
            # 每小时检查一次
            time.sleep(3600)
    
    @classmethod
    def get_instance(cls):
        """获取单例实例"""
        if not hasattr(cls, '_instance'):
            cls._instance = cls()
        return cls._instance 