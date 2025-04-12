# cam_app/detector.py
import cv2
import torch
from pathlib import Path
import os
from django.conf import settings
import numpy as np


class ObjectDetector:
    """通用对象检测器"""
    
    def __init__(self, model_path):
        """初始化检测器"""
        self.device = 'cuda' if torch.cuda.is_available() else 'cpu'
        try:
            self.model = torch.hub.load('ultralytics/yolov5', 'custom', 
                                      path=model_path)
            self.model.to(self.device)
            self.model.eval()
        except Exception as e:
            print(f"加载模型失败: {str(e)}")
            raise
    
    def detect(self, frame):
        """执行目标检测"""
        try:
            # 转换为RGB格式
            if len(frame.shape) == 3:
                frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            
            # 执行检测
            results = self.model(frame)
            
            # 获取检测结果
            pred = results.xyxy[0].cpu().numpy()
            return pred  # 返回格式：[x1, y1, x2, y2, confidence, class_id]
            
        except Exception as e:
            print(f"检测失败: {str(e)}")
            return []
    
    def get_class_name(self, class_id):
        """获取类别名称"""
        try:
            return self.model.names[class_id]
        except Exception as e:
            print(f"获取类别名称失败: {str(e)}")
            return f"class_{class_id}"
    
    def get_classes(self):
        """获取所有类别"""
        try:
            return list(self.model.names.values())
        except Exception as e:
            print(f"获取类别列表失败: {str(e)}")
            return []