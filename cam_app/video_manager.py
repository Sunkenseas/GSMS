import cv2
import os
import time
import signal
import atexit
from datetime import datetime, timedelta
from threading import Thread, Lock, Event
from django.conf import settings
from django.utils import timezone
from .models import VideoSegment, SystemConfig
import shutil
import numpy as np
from multiprocessing import shared_memory
import json

class VideoManager:
    """视频管理器"""
    _instance = None
    FRAME_WIDTH = 640  # 固定帧大小
    FRAME_HEIGHT = 480
    
    def __init__(self):
        self.is_recording = False
        self.lock = Lock()
        self.stop_event = Event()
        self.camera = None
        self.current_writer = None
        self.current_segment = None
        self.retention_hours = 72
        
        # 配置
        self.segment_duration = 300  # 5分钟一个片段
        self.fps = 20               # 帧率
        
        # 共享内存配置
        self.frame_shape = (self.FRAME_HEIGHT, self.FRAME_WIDTH, 3)
        self.frame_size = int(np.prod(self.frame_shape))
        try:
            self.shared_frame = shared_memory.SharedMemory(
                name='video_frame',
                create=True,
                size=self.frame_size
            )
        except FileExistsError:
            try:
                existing_shm = shared_memory.SharedMemory(name='video_frame')
                existing_shm.close()
                existing_shm.unlink()
                self.shared_frame = shared_memory.SharedMemory(
                    name='video_frame',
                    create=True,
                    size=self.frame_size
                )
            except Exception as e:
                print(f"重新创建共享内存失败: {str(e)}")
                raise
        
        self.frame_available = Event()
        
        # 确保目录存在
        self.current_dir = os.path.join(settings.MEDIA_ROOT, 'videos', 'current')
        self.segments_dir = os.path.join(settings.MEDIA_ROOT, 'videos', 'segments')
        os.makedirs(self.current_dir, exist_ok=True)
        os.makedirs(self.segments_dir, exist_ok=True)
        
        # 注册清理函数
        atexit.register(self.cleanup)
        signal.signal(signal.SIGINT, self.signal_handler)
        signal.signal(signal.SIGTERM, self.signal_handler)

        # 初始化时立即启动录制
        self.start()
    
    def get_retention_hours(self):
        """获取视频保留时间（小时）"""
        return int(SystemConfig.get_value('retention_hours', '72'))
    
    def get_storage_limit(self):
        """获取存储限制（字节）"""
        # 假设每小时视频大约占用 1GB 空间
        hours = self.get_retention_hours()
        return hours * 1024 * 1024 * 1024  # 转换为字节
    
    def check_storage(self):
        """检查存储空间并在必要时删除旧视频"""
        try:
            total_size = 0
            segments = VideoSegment.objects.filter(
                status='completed'
            ).order_by('start_time')
            
            # 计算当前存储大小
            for segment in segments:
                if os.path.exists(segment.file_path):
                    total_size += os.path.getsize(segment.file_path)
            
            # 如果超过限制，删除最旧的视频
            storage_limit = self.get_storage_limit()
            while total_size > storage_limit and segments:
                oldest = segments[0]
                if os.path.exists(oldest.file_path):
                    file_size = os.path.getsize(oldest.file_path)
                    oldest.delete()  # 这会同时删除文件
                    total_size -= file_size
                segments = segments[1:]
                
        except Exception as e:
            print(f"检查存储空间时出错: {str(e)}")
    
    def signal_handler(self, signum, frame):
        """处理系统信号"""
        print(f"收到信号 {signum}，正在安全关闭...")
        self.cleanup()
    
    def cleanup(self):
        """清理资源"""
        print("正在清理资源...")
        self.stop()
        if self.camera is not None:
            self.camera.release()
        if self.current_writer is not None:
            self.current_writer.release()
        cv2.destroyAllWindows()
        
        # 清理共享内存
        try:
            self.shared_frame.close()
            self.shared_frame.unlink()
        except Exception as e:
            print(f"清理共享内存时出错: {str(e)}")
        
        # 完成当前片段
        if self.current_segment:
            self.finish_current_segment()
    
    def start(self):
        """启动录制服务"""
        print("正在启动视频录制服务...")
        if not self.is_recording:
            self.is_recording = True
            self.stop_event.clear()
            
            # 启动录制线程
            record_thread = Thread(target=self._record_loop, daemon=True)
            record_thread.start()
            
            # 启动清理线程
            cleanup_thread = Thread(target=self._cleanup_loop, daemon=True)
            cleanup_thread.start()
            
            print("视频录制服务已启动")
    
    def stop(self):
        """停止录制服务"""
        if self.is_recording:
            print("正在停止视频录制服务...")
            self.is_recording = False
            self.stop_event.set()
            
            # 完成当前片段
            if self.current_segment:
                self.finish_current_segment()
    
    def finish_current_segment(self):
        """完成当前视频片段"""
        with self.lock:
            if self.current_writer is not None:
                self.current_writer.release()
                self.current_writer = None
            
            if self.current_segment:
                try:
                    # 更新片段信息
                    self.current_segment.end_time = timezone.now()
                    self.current_segment.status = 'completed'
                    self.current_segment.update_file_info()
                    
                    # 移动文件到segments目录
                    filename = f"{self.current_segment.start_time.strftime('%Y%m%d_%H%M%S')}.mp4"
                    new_path = os.path.join(self.segments_dir, filename)
                    if os.path.exists(self.current_segment.file_path):
                        shutil.move(self.current_segment.file_path, new_path)
                        self.current_segment.file_path = new_path
                        self.current_segment.save()
                        print(f"完成视频片段: {filename}")
                    else:
                        print(f"警告：视频文件不存在: {self.current_segment.file_path}")
                except Exception as e:
                    print(f"完成视频片段时出错: {str(e)}")
                    self.current_segment.status = 'error'
                    self.current_segment.save()
                finally:
                    self.current_segment = None
    
    def _record_loop(self):
        """录制循环"""
        print("开始录制循环...")
        try:
            # 初始化摄像头
            self.camera = cv2.VideoCapture(0)
            if not self.camera.isOpened():
                raise Exception("无法打开摄像头")
            
            # 设置固定的分辨率
            self.camera.set(cv2.CAP_PROP_FRAME_WIDTH, self.FRAME_WIDTH)
            self.camera.set(cv2.CAP_PROP_FRAME_HEIGHT, self.FRAME_HEIGHT)
            
            # 获取实际的视频参数
            width = int(self.camera.get(cv2.CAP_PROP_FRAME_WIDTH))
            height = int(self.camera.get(cv2.CAP_PROP_FRAME_HEIGHT))
            print(f"摄像头已打开，分辨率: {width}x{height}")
            
            while self.is_recording and not self.stop_event.is_set():
                try:
                    # 创建新的视频片段
                    current_time = timezone.now()
                    filename = f"recording_{current_time.strftime('%Y%m%d_%H%M%S')}.mp4"
                    filepath = os.path.join(self.current_dir, filename)
                    
                    print(f"开始新片段录制: {filename}")
                    
                    # 创建数据库记录
                    self.current_segment = VideoSegment.objects.create(
                        start_time=current_time,
                        file_path=filepath,
                        status='recording'
                    )
                    
                    # 创建视频写入器
                    fourcc = cv2.VideoWriter_fourcc(*'mp4v')
                    self.current_writer = cv2.VideoWriter(
                        filepath, fourcc, self.fps, (width, height)
                    )
                    
                    frame_count = 0
                    segment_start_time = time.time()
                    
                    while (self.is_recording and 
                           time.time() - segment_start_time < self.segment_duration and 
                           not self.stop_event.is_set()):
                        ret, frame = self.camera.read()
                        if not ret:
                            print("读取视频帧失败")
                            break
                        
                        # 写入视频文件
                        self.current_writer.write(frame)
                        frame_count += 1
                        
                        # 更新共享内存中的帧
                        frame_bytes = frame.tobytes()
                        self.shared_frame.buf[:len(frame_bytes)] = frame_bytes
                        self.frame_available.set()  # 通知新帧可用
                        
                        # 控制帧率
                        time.sleep(max(0, 1.0/self.fps - 0.001))
                    
                    print(f"片段录制完成，共 {frame_count} 帧")
                    # 完成当前片段
                    self.finish_current_segment()
                    
                except Exception as e:
                    print(f"录制过程出错: {str(e)}")
                    if self.current_segment:
                        self.current_segment.status = 'error'
                        self.current_segment.save()
                    time.sleep(1)
            
        except Exception as e:
            print(f"录制循环出错: {str(e)}")
        finally:
            if self.camera is not None:
                self.camera.release()
            if self.current_writer is not None:
                self.current_writer.release()
            print("录制循环结束")
    
    def _cleanup_loop(self):
        """清理过期视频的循环"""
        while self.is_recording and not self.stop_event.is_set():
            try:
                # 获取过期时间点
                expire_time = timezone.now() - timedelta(hours=self.retention_hours)
                
                # 查找并删除过期视频
                expired_segments = VideoSegment.objects.filter(
                    start_time__lt=expire_time,
                    status='completed'
                )
                
                for segment in expired_segments:
                    try:
                        segment.delete()  # 这会同时删除文件
                        print(f"已删除过期视频: {os.path.basename(segment.file_path)}")
                    except Exception as e:
                        print(f"删除过期视频时出错: {str(e)}")
                
            except Exception as e:
                print(f"清理视频时出错: {str(e)}")
            
            # 每小时检查一次
            self.stop_event.wait(3600)
    
    @classmethod
    def get_instance(cls):
        """获取单例实例"""
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance 