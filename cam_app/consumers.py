import json
import asyncio
from channels.generic.websocket import AsyncWebsocketConsumer
from channels.layers import get_channel_layer
from asgiref.sync import sync_to_async
import cv2
import base64
import numpy as np
from multiprocessing import shared_memory
import torch
import os
from django.conf import settings
from datetime import datetime
import logging
from .detector import ObjectDetector
import time

# 配置日志
logger = logging.getLogger(__name__)
file_handler = logging.FileHandler(os.path.join(settings.BASE_DIR, 'logs', 'detection.log'))
file_handler.setFormatter(logging.Formatter('%(asctime)s - %(message)s'))
logger.addHandler(file_handler)
logger.setLevel(logging.INFO)

class VideoConsumer(AsyncWebsocketConsumer):
    """视频流WebSocket消费者"""
    
    # 类变量用于存储共享的状态
    connected_clients = set()
    detector = None
    detection_mode = False
    
    # 共享内存配置
    FRAME_WIDTH = 640
    FRAME_HEIGHT = 480
    frame_shape = (FRAME_HEIGHT, FRAME_WIDTH, 3)
    frame_size = np.prod(frame_shape)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.detector = None
        self.detection_enabled = False
        self.current_model = None
        self.frame_available = None
        self.shared_frame = None
        self.last_detection_time = 0
        self.detection_interval = 0.5  # 检测间隔（秒）

    async def connect(self):
        """建立WebSocket连接"""
        await self.accept()
        self.frame_available = asyncio.Event()
        
        try:
            self.shared_frame = shared_memory.SharedMemory(name='video_frame')
        except Exception as e:
            logger.error(f"连接共享内存失败: {str(e)}")
            await self.close()
            return
        
        # 启动帧发送任务
        asyncio.create_task(self.send_frames())

    async def disconnect(self, close_code):
        """断开WebSocket连接"""
        if self.shared_frame:
            self.shared_frame.close()
        if self.detector:
            self.detector = None

    async def receive(self, text_data):
        """接收WebSocket消息"""
        try:
            data = json.loads(text_data)
            if data['type'] == 'detection_mode':
                await self.handle_detection_mode(data)
        except Exception as e:
            logger.error(f"处理WebSocket消息时出错: {str(e)}")

    async def handle_detection_mode(self, data):
        """处理检测模式切换"""
        try:
            self.detection_enabled = data['value']
            model_path = os.path.join(settings.BASE_DIR, 'model_cache', data['model'])
            
            if self.detection_enabled:
                if not os.path.exists(model_path):
                    logger.error(f"模型文件不存在: {model_path}")
                    return
                
                if self.current_model != model_path:
                    self.detector = ObjectDetector(model_path)
                    self.current_model = model_path
                logger.info(f"启用检测，使用模型: {data['model']}")
            else:
                self.detector = None
                self.current_model = None
                logger.info("关闭检测")
        
        except Exception as e:
            logger.error(f"切换检测模式时出错: {str(e)}")
            self.detection_enabled = False
            self.detector = None

    async def send_frames(self):
        """发送视频帧"""
        frame_shape = (480, 640, 3)  # 与VideoManager中的设置保持一致
        last_detection_time = 0
        detection_interval = 0.1  # 检测间隔（秒）
        
        while True:
            try:
                # 从共享内存读取帧
                frame_array = np.ndarray(
                    frame_shape,
                    dtype=np.uint8,
                    buffer=self.shared_frame.buf
                ).copy()  # 创建副本避免内存冲突
                
                current_time = time.time()
                should_detect = (self.detection_enabled and self.detector and 
                               current_time - last_detection_time >= detection_interval)
                
                if should_detect:
                    # 在单独的帧上执行检测
                    detection_frame = frame_array.copy()
                    detections = self.detector.detect(detection_frame)
                    last_detection_time = current_time
                    
                    # 在原始帧上绘制检测结果
                    for det in detections:
                        x1, y1, x2, y2, conf, cls = det
                        label = self.detector.get_class_name(int(cls))
                        
                        # 记录检测日志
                        logger.info(f"检测到 {label}，置信度：{conf:.2f}")
                        
                        # 发送检测结果到前端
                        await self.send(json.dumps({
                            'type': 'detection',
                            'class_name': label,
                            'confidence': float(conf)
                        }))
                        
                        # 在帧上绘制边界框
                        cv2.rectangle(
                            frame_array,
                            (int(x1), int(y1)),
                            (int(x2), int(y2)),
                            (0, 255, 0),
                            2
                        )
                        cv2.putText(
                            frame_array,
                            f"{label} {conf:.2f}",
                            (int(x1), int(y1) - 10),
                            cv2.FONT_HERSHEY_SIMPLEX,
                            0.5,
                            (0, 255, 0),
                            2
                        )
                
                # 将帧编码为JPEG
                _, buffer = cv2.imencode('.jpg', frame_array, [cv2.IMWRITE_JPEG_QUALITY, 80])
                jpg_as_text = base64.b64encode(buffer).decode('utf-8')
                
                # 发送帧到前端
                await self.send(json.dumps({
                    'type': 'video_frame',
                    'frame': jpg_as_text
                }))
                
                # 控制帧率
                await asyncio.sleep(1/30)  # 30 FPS
                
            except Exception as e:
                logger.error(f"处理视频帧时出错: {str(e)}")
                await asyncio.sleep(1)  # 发生错误时等待1秒再继续 