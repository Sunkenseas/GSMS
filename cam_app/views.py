# cam_app/views.py
from .detector import ObjectDetector
import cv2
from django.http import StreamingHttpResponse, HttpResponse
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import login, authenticate
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.http import JsonResponse, FileResponse, HttpResponseNotFound
from .models import VideoSegment, SystemConfig, DetectionLog
from django.utils import timezone
from datetime import datetime, timedelta
import os
import zipfile
from io import BytesIO
from django.views.decorators.csrf import csrf_exempt
import json
import shutil
import uuid
import subprocess
import time
import threading
from django.conf import settings
from .models import VideoSegment, SystemConfig
import traceback
import re
import tempfile
from admin_system.forms import CustomUserCreationForm
import psutil
import GPUtil

# 全局初始化检测器
detector = ObjectDetector(os.path.join(settings.BASE_DIR, 'model_cache/yolov5s.pt'))

def live_video(request):
    return render(request, 'live_video.html')

def gen_frames():
    cap = cv2.VideoCapture(0)
    while True:
        success, frame = cap.read()
        if not success:
            break
        
        # 执行人脸检测
        results = detector.detect(frame)
        
        # 绘制检测框
        for box in results:
            x1, y1, x2, y2, conf, cls = box
            # 获取类别名称
            class_name = detector.get_class_name(int(cls))
            # 绘制边界框
            cv2.rectangle(frame, 
                         (int(x1), int(y1)), 
                         (int(x2), int(y2)),
                         (0, 255, 0), 2)
            # 显示类别名称和置信度
            label = f"{class_name} {conf:.2f}"
            cv2.putText(frame,
                        label,
                        (int(x1), int(y1)-10),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        0.9, (0,255,0), 2)
        
        # 编码为JPEG
        ret, buffer = cv2.imencode('.jpg', frame)
        yield (b'--frame\r\n'
               b'Content-Type: image/jpeg\r\n\r\n' + buffer.tobytes() + b'\r\n')
        
def video_feed(request):
    return StreamingHttpResponse(gen_frames(), content_type='multipart/x-mixed-replace; boundary=frame')

def index(request):
    """初始页面"""
    return render(request, 'index.html')

def register(request):
    """用户注册视图"""
    if request.method == 'POST':
        form = CustomUserCreationForm(request.POST)
        if form.is_valid():
            user = form.save()
            messages.success(request, '注册成功！')
            return redirect('index')
        else:
            messages.error(request, '注册失败，请检查输入。')
    else:
        form = CustomUserCreationForm()
    return render(request, 'registration/register.html', {'form': form})

def user_login(request):
    """用户登录视图"""
    if request.method == 'POST':
        username = request.POST.get('username')
        password = request.POST.get('password')
        user = authenticate(request, username=username, password=password)
        if user is not None:
            login(request, user)
            return redirect('monitor')
        else:
            messages.error(request, '用户名或密码错误。')
    return render(request, 'registration/login.html')

@login_required
def monitor(request):
    """监控中心视图"""
    return render(request, 'monitor.html')

@login_required
def get_video_list(request):
    """获取视频列表"""
    try:
        # 获取查询参数
        start_date = request.GET.get('start_date')
        end_date = request.GET.get('end_date')
        
        # 构建查询条件
        query = {'status': 'completed'}
        if start_date:
            query['start_time__gte'] = datetime.strptime(start_date, '%Y-%m-%d')
        if end_date:
            query['end_time__lte'] = datetime.strptime(end_date, '%Y-%m-%d') + timedelta(days=1)
        
        # 默认显示最近72小时的视频
        if not start_date and not end_date:
            query['start_time__gte'] = timezone.now() - timedelta(hours=72)
        
        # 获取视频列表
        videos = VideoSegment.objects.filter(**query).order_by('-start_time')
        
        # 过滤出文件真实存在的视频
        valid_videos = []
        for video in videos:
            if video.file_exists():
                valid_videos.append({
                    'id': video.id,
                    'start_time': video.start_time.strftime('%Y-%m-%d %H:%M:%S'),
                    'end_time': video.end_time.strftime('%Y-%m-%d %H:%M:%S') if video.end_time else '录制中',
                    'duration': video.get_duration_display(),
                    'size': video.get_file_size_display(),
                    'status': video.get_status_display()
                })
            else:
                # 如果文件不存在，删除数据库记录
                video.delete()
        
        return JsonResponse({
            'videos': valid_videos,
            'total_count': len(valid_videos)
        })
    except Exception as e:
        return JsonResponse({
            'error': f'获取视频列表失败: {str(e)}'
        }, status=500)

@login_required
def download_video(request, video_id):
    """下载视频文件"""
    try:
        # 获取视频片段
        video = get_object_or_404(VideoSegment, id=video_id, status='completed')
        
        # 检查文件是否存在
        if not os.path.exists(video.file_path):
            messages.error(request, '视频文件不存在')
            return redirect('monitor')
        
        # 生成友好的文件名
        filename = f"监控视频_{video.start_time.strftime('%Y%m%d_%H%M%S')}.mp4"
        
        # 返回文件
        response = FileResponse(
            open(video.file_path, 'rb'),
            as_attachment=True,
            filename=filename
        )
        
        # 添加必要的响应头
        response['Content-Length'] = os.path.getsize(video.file_path)
        response['Content-Type'] = 'video/mp4'
        response['Access-Control-Allow-Origin'] = '*'
        
        return response
        
    except Exception as e:
        messages.error(request, f'下载失败: {str(e)}')
        return redirect('monitor')

@login_required
def get_latest_video(request):
    """获取最新的视频片段"""
    try:
        # 获取最新的已完成视频片段
        latest_videos = VideoSegment.objects.filter(
            status='completed'
        ).order_by('-end_time')
        
        # 查找第一个文件真实存在的视频
        latest_video = None
        for video in latest_videos:
            if video.file_exists():
                latest_video = video
                break
            else:
                # 如果文件不存在，删除数据库记录
                video.delete()
        
        if not latest_video:
            return JsonResponse({
                'error': '没有可用的视频片段'
            }, status=404)
        
        return JsonResponse({
            'id': latest_video.id,
            'start_time': latest_video.start_time.strftime('%Y-%m-%d %H:%M:%S'),
            'end_time': latest_video.end_time.strftime('%Y-%m-%d %H:%M:%S'),
            'duration': latest_video.get_duration_display(),
            'size': latest_video.get_file_size_display()
        })
    except Exception as e:
        return JsonResponse({
            'error': f'获取最新视频失败: {str(e)}'
        }, status=500)

@login_required
def video_management(request):
    """视频管理页面"""
    return render(request, 'video_management.html')

@login_required
def download_all_videos(request):
    """下载所有视频"""
    try:
        # 获取所有已完成的视频
        videos = VideoSegment.objects.filter(status='completed')
        
        # 创建一个内存中的ZIP文件
        zip_buffer = BytesIO()
        with zipfile.ZipFile(zip_buffer, 'w', zipfile.ZIP_DEFLATED) as zip_file:
            for video in videos:
                if os.path.exists(video.file_path):
                    # 使用视频的开始时间作为文件名
                    filename = f"监控视频_{video.start_time.strftime('%Y%m%d_%H%M%S')}.mp4"
                    zip_file.write(video.file_path, filename)
        
        # 准备响应
        response = HttpResponse(zip_buffer.getvalue(), content_type='application/zip')
        response['Content-Disposition'] = f'attachment; filename=所有监控视频_{timezone.now().strftime("%Y%m%d_%H%M%S")}.zip'
        return response
        
    except Exception as e:
        return JsonResponse({'error': str(e)}, status=500)

@login_required
def download_selected_videos(request):
    """下载选中的视频"""
    try:
        video_ids = request.GET.get('ids', '').split(',')
        videos = VideoSegment.objects.filter(id__in=video_ids, status='completed')
        
        # 创建一个内存中的ZIP文件
        zip_buffer = BytesIO()
        with zipfile.ZipFile(zip_buffer, 'w', zipfile.ZIP_DEFLATED) as zip_file:
            for video in videos:
                if os.path.exists(video.file_path):
                    filename = f"监控视频_{video.start_time.strftime('%Y%m%d_%H%M%S')}.mp4"
                    zip_file.write(video.file_path, filename)
        
        # 准备响应
        response = HttpResponse(zip_buffer.getvalue(), content_type='application/zip')
        response['Content-Disposition'] = f'attachment; filename=选中监控视频_{timezone.now().strftime("%Y%m%d_%H%M%S")}.zip'
        return response
        
    except Exception as e:
        return JsonResponse({'error': str(e)}, status=500)

@login_required
@csrf_exempt
def delete_selected_videos(request):
    """删除选中的视频"""
    if request.method != 'POST':
        return JsonResponse({'error': '不支持的请求方法'}, status=405)
    
    try:
        data = json.loads(request.body)
        video_ids = data.get('ids', [])
        
        videos = VideoSegment.objects.filter(id__in=video_ids)
        deleted_count = 0
        
        for video in videos:
            try:
                # 删除文件
                if os.path.exists(video.file_path):
                    os.remove(video.file_path)
                # 删除数据库记录
                video.delete()
                deleted_count += 1
            except Exception as e:
                print(f"删除视频时出错 {video.id}: {str(e)}")
        
        return JsonResponse({
            'success': True,
            'message': f'成功删除 {deleted_count} 个视频'
        })
        
    except Exception as e:
        return JsonResponse({
            'success': False,
            'error': str(e)
        }, status=500)

@login_required
def get_config(request):
    """获取系统配置"""
    if request.method != 'GET':
        return JsonResponse({'error': '不支持的请求方法'}, status=405)
    
    key = request.GET.get('key')
    if not key:
        return JsonResponse({'error': '缺少配置键'}, status=400)
    
    try:
        value = SystemConfig.get_value(key)
        if value is None:
            return JsonResponse({'error': '配置不存在'}, status=404)
        
        return JsonResponse({
            'key': key,
            'value': value
        })
    except Exception as e:
        return JsonResponse({'error': str(e)}, status=500)

@login_required
@csrf_exempt
def set_config(request):
    """设置系统配置"""
    if request.method != 'POST':
        return JsonResponse({'error': '不支持的请求方法'}, status=405)
    
    try:
        data = json.loads(request.body)
        key = data.get('key')
        value = data.get('value')
        description = data.get('description', '')
        
        if not key or value is None:
            return JsonResponse({'error': '缺少必要参数'}, status=400)
        
        # 对retention_hours进行特殊处理
        if key == 'retention_hours':
            try:
                hours = int(value)
                if hours < 1:
                    return JsonResponse({'error': '循环存储时间必须大于等于1小时'}, status=400)
            except ValueError:
                return JsonResponse({'error': '循环存储时间必须是有效的整数'}, status=400)
        
        SystemConfig.set_value(key, value, description)
        return JsonResponse({'success': True})
        
    except Exception as e:
        return JsonResponse({
            'success': False,
            'error': str(e)
        }, status=500)

@login_required
def get_model_classes(request):
    """获取模型可识别的类别"""
    if request.method != 'GET':
        return JsonResponse({'error': '不支持的请求方法'}, status=405)
    
    try:
        # 获取model_cache目录下的所有.pt文件
        model_files = []
        model_cache_dir = os.path.join(settings.BASE_DIR, 'model_cache')
        if os.path.exists(model_cache_dir):
            model_files = [f for f in os.listdir(model_cache_dir) if f.endswith('.pt')]
        
        if not model_files:
            return JsonResponse({'error': '没有找到可用的模型文件'}, status=404)
        
        # 如果指定了具体模型，则返回该模型的类别
        model_name = request.GET.get('model')
        if model_name and model_name in model_files:
            detector = ObjectDetector(os.path.join(model_cache_dir, model_name))
            classes = detector.get_classes()
            return JsonResponse({'classes': classes})
        
        # 否则返回所有可用的模型文件列表
        return JsonResponse({
            'models': model_files,
            'default_classes': ['person', 'car', 'dog', 'cat']  # 默认类别
        })
        
    except Exception as e:
        return JsonResponse({
            'error': str(e)
        }, status=500)

@login_required
def annotation_page(request):
    """图片标注页面"""
    return render(request, 'annotation.html')

@login_required
def save_annotation(request):
    """保存图片标注"""
    if request.method != 'POST':
        return JsonResponse({'error': '不支持的请求方法'}, status=405)
    
    try:
        image = request.FILES.get('image')
        bbox = json.loads(request.POST.get('bbox'))
        class_name = request.POST.get('class')
        
        if not all([image, bbox, class_name]):
            return JsonResponse({'error': '缺少必要参数'}, status=400)
        
        # 确保目录存在
        train_images_dir = os.path.join(settings.BASE_DIR, 'customization/dataset/images/train')
        train_labels_dir = os.path.join(settings.BASE_DIR, 'customization/dataset/labels/train')
        os.makedirs(train_images_dir, exist_ok=True)
        os.makedirs(train_labels_dir, exist_ok=True)
        
        # 保存图片
        image_name = f"{uuid.uuid4().hex[:8]}_{image.name}"
        image_path = os.path.join(train_images_dir, image_name)
        with open(image_path, 'wb+') as f:
            for chunk in image.chunks():
                f.write(chunk)
        
        # 保存标注（YOLO格式）
        label_name = os.path.splitext(image_name)[0] + '.txt'
        label_path = os.path.join(train_labels_dir, label_name)
        with open(label_path, 'w') as f:
            # 假设类别索引为0（单类别情况）
            f.write(f"0 {bbox['x']} {bbox['y']} {bbox['w']} {bbox['h']}\n")
        
        return JsonResponse({'success': True})
        
    except Exception as e:
        return JsonResponse({
            'success': False,
            'error': str(e)
        }, status=500)

@login_required
def save_multiple_annotations(request):
    """保存多个标注（一张图片多个目标）"""
    if request.method != 'POST':
        return JsonResponse({'error': '不支持的请求方法'}, status=405)
    
    try:
        image = request.FILES.get('image')
        annotations_json = request.POST.get('annotations')
        
        if not all([image, annotations_json]):
            return JsonResponse({'error': '缺少必要参数'}, status=400)
            
        annotations = json.loads(annotations_json)
        
        if not annotations or len(annotations) == 0:
            return JsonResponse({'error': '标注数据为空'}, status=400)
        
        # 确保目录存在
        train_images_dir = os.path.join(settings.BASE_DIR, 'customization/dataset/images/train')
        train_labels_dir = os.path.join(settings.BASE_DIR, 'customization/dataset/labels/train')
        os.makedirs(train_images_dir, exist_ok=True)
        os.makedirs(train_labels_dir, exist_ok=True)
        
        # 保存图片
        image_name = f"{uuid.uuid4().hex[:8]}_{image.name}"
        image_path = os.path.join(train_images_dir, image_name)
        with open(image_path, 'wb+') as f:
            for chunk in image.chunks():
                f.write(chunk)
        
        # 获取唯一的类别列表
        unique_classes = list(set([a['class'] for a in annotations]))
        class_to_index = {cls: idx for idx, cls in enumerate(unique_classes)}
        
        # 保存标注（YOLO格式）
        label_name = os.path.splitext(image_name)[0] + '.txt'
        label_path = os.path.join(train_labels_dir, label_name)
        with open(label_path, 'w') as f:
            for annotation in annotations:
                bbox = annotation['bbox']
                class_name = annotation['class']
                class_idx = class_to_index[class_name]
                f.write(f"{class_idx} {bbox['x']} {bbox['y']} {bbox['w']} {bbox['h']}\n")
        
        # 保存类别映射信息（方便以后查询）
        classes_file = os.path.join(settings.BASE_DIR, 'customization/dataset/classes.json')
        
        # 读取已有的类别映射（如果存在）
        existing_classes = {}
        if os.path.exists(classes_file):
            try:
                with open(classes_file, 'r') as f:
                    existing_classes = json.load(f)
            except:
                existing_classes = {}
        
        # 更新类别映射
        for cls_name, cls_idx in class_to_index.items():
            existing_classes[cls_name] = cls_idx
        
        # 保存更新后的类别映射
        with open(classes_file, 'w') as f:
            json.dump(existing_classes, f)
        
        return JsonResponse({
            'success': True,
            'message': f'已保存 {len(annotations)} 个标注'
        })
        
    except Exception as e:
        traceback.print_exc()  # 打印详细错误信息
        return JsonResponse({
            'success': False,
            'error': str(e)
        }, status=500)

@login_required
def get_annotation_count(request):
    """获取已标注的图片数量"""
    try:
        train_images_dir = os.path.join(settings.BASE_DIR, 'customization/dataset/images/train')
        count = len([f for f in os.listdir(train_images_dir) if f.endswith(('.jpg', '.jpeg', '.png'))])
        return JsonResponse({'count': count})
    except Exception as e:
        return JsonResponse({'error': str(e)}, status=500)

@login_required
def get_training_status(request):
    """获取训练状态"""
    if request.method != 'GET':
        return JsonResponse({'error': '不支持的请求方法'}, status=405)
    
    try:
        # 检查训练进程的输出文件
        log_file = os.path.join(settings.BASE_DIR, 'customization', 'training.log')
        if not os.path.exists(log_file):
            return JsonResponse({
                'status': 'not_started',
                'output': '训练尚未开始',
                'raw_output': ''
            })
        
        # 读取所有日志内容
        with open(log_file, 'r', encoding='utf-8', errors='replace') as f:
            raw_output = f.read()
        
        # 为兼容旧代码，仍然提供output字段
        # 只保留最后1000个字符用于简要显示
        if len(raw_output) > 1000:
            output = "..." + raw_output[-1000:]
        else:
            output = raw_output
        
        # 检查训练是否完成
        if 'Training completed' in raw_output or '训练完成' in raw_output:
            status = 'completed'
        elif 'error' in raw_output.lower() or 'traceback' in raw_output.lower():
            status = 'error'
        else:
            status = 'running'
        
        return JsonResponse({
            'status': status,
            'output': output,
            'raw_output': raw_output
        })
        
    except Exception as e:
        return JsonResponse({
            'status': 'error',
            'error': str(e),
            'raw_output': f"读取训练状态时出错: {str(e)}"
        })

@login_required
@csrf_exempt
def clear_training_log(request):
    """清空训练日志"""
    if request.method != 'POST':
        return JsonResponse({'error': '不支持的请求方法'}, status=405)
    
    try:
        log_file = os.path.join(settings.BASE_DIR, 'customization', 'training.log')
        
        # 检查日志文件是否存在
        if os.path.exists(log_file):
            # 清空日志文件
            open(log_file, 'w').close()
            
            return JsonResponse({
                'success': True,
                'message': '训练日志已清空'
            })
        else:
            return JsonResponse({
                'success': True,
                'message': '无训练日志可清空'
            })
    except Exception as e:
        return JsonResponse({
            'success': False,
            'error': str(e)
        }, status=500)

@login_required
def start_training(request):
    """启动模型训练"""
    if request.method != 'POST':
        return JsonResponse({'error': '不支持的请求方法'}, status=405)
    
    try:
        epochs = request.POST.get('epochs', '100')
        workers = request.POST.get('workers', '2')
        model_name = request.POST.get('model_name')
        
        if not model_name:
            return JsonResponse({'error': '缺少模型名称'}, status=400)
        
        # 检查验证集目录，如果为空则移动训练集的最后一个样本
        train_images_dir = os.path.join(settings.BASE_DIR, 'customization/dataset/images/train')
        train_labels_dir = os.path.join(settings.BASE_DIR, 'customization/dataset/labels/train')
        val_images_dir = os.path.join(settings.BASE_DIR, 'customization/dataset/images/val')
        val_labels_dir = os.path.join(settings.BASE_DIR, 'customization/dataset/labels/val')
        
        # 确保目录存在
        os.makedirs(val_images_dir, exist_ok=True)
        os.makedirs(val_labels_dir, exist_ok=True)
        
        # 如果验证集目录为空，移动最后一个样本
        if len(os.listdir(val_images_dir)) == 0 and len(os.listdir(val_labels_dir)) == 0:
            # 获取训练集中的图片文件
            train_images = sorted([f for f in os.listdir(train_images_dir) 
                                if f.endswith(('.jpg', '.jpeg', '.png'))])
            
            # 获取训练集中的标签文件
            train_labels = sorted([f for f in os.listdir(train_labels_dir) 
                                if f.endswith('.txt')])
            
            if train_images and train_labels:
                # 获取最后一个文件
                last_image = train_images[-1]
                # 找到对应的标签文件（可能文件名不完全一致，需要匹配基础名称）
                image_basename = os.path.splitext(last_image)[0]
                matching_labels = [label for label in train_labels 
                                 if os.path.splitext(label)[0] == image_basename]
                
                if matching_labels:
                    last_label = matching_labels[0]
                else:
                    # 如果没有匹配的标签，使用最后一个标签文件
                    last_label = train_labels[-1]
                
                # 移动文件
                shutil.move(
                    os.path.join(train_images_dir, last_image), 
                    os.path.join(val_images_dir, last_image)
                )
                shutil.move(
                    os.path.join(train_labels_dir, last_label), 
                    os.path.join(val_labels_dir, last_label)
                )
                
                with open(os.path.join(settings.BASE_DIR, 'customization', 'training.log'), 'a', encoding='utf-8') as f:
                    f.write(f"已将 {last_image} 和 {last_label} 移动到验证集\n")
        
        # 创建训练配置文件 - 不包含test部分
        data_yaml_path = os.path.join(settings.BASE_DIR, 'customization/data.yaml')
        
        # 获取所有类别
        classes = []
        classes_file = os.path.join(settings.BASE_DIR, 'customization/dataset/classes.json')
        if os.path.exists(classes_file):
            try:
                with open(classes_file, 'r') as f:
                    classes_dict = json.load(f)
                    # 按索引排序类别
                    sorted_classes = sorted([(name, idx) for name, idx in classes_dict.items()], 
                                          key=lambda x: x[1])
                    classes = [name for name, _ in sorted_classes]
            except:
                classes = ['object'] # 默认类别
        else:
            classes = ['object'] # 默认类别
        
        with open(data_yaml_path, 'w') as f:
            yaml_content = f"""
path: {os.path.join(settings.BASE_DIR, 'customization/dataset')}
train: images/train
val: images/val

nc: {len(classes)}  # 类别数量
names: {classes}  # 类别名称
            """
            f.write(yaml_content.strip())
        
        # 构建训练命令
        train_script = os.path.join(settings.BASE_DIR, 'yolov5/train.py')
        weights = os.path.join(settings.BASE_DIR, 'model_cache/yolov5s.pt')
        log_file = os.path.join(settings.BASE_DIR, 'customization', 'training.log')
        
        # 确保日志目录存在
        os.makedirs(os.path.dirname(log_file), exist_ok=True)
        
        # 获取当前目录相对于训练脚本的路径
        cwd_rel_to_train = os.path.relpath(settings.BASE_DIR, os.path.dirname(train_script))
        
        # 构建相对路径
        rel_data_path = os.path.join("..", "customization", "data.yaml")
        rel_weights_path = os.path.join("..", "weights", "yolov5s.pt")
        rel_project_path = os.path.join("..", "customization")
        
        # 记录开始训练的时间和命令
        with open(log_file, 'w', encoding='utf-8') as f:
            f.write(f"=== 训练开始于 {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} ===\n")
            f.write(f"执行命令: python train.py --img 640 --batch 16 --epochs {epochs} --data {rel_data_path} --weights {rel_weights_path} --cache disk --workers {workers}\n\n")
        
        # 构建Python命令
        python_cmd = [
            'python', 'train.py',
            '--img', '640',
            '--batch', '16',
            '--epochs', epochs,
            '--data', rel_data_path,
            '--weights', rel_weights_path,
            '--cache', 'disk',
            '--workers', workers,
            '--project', rel_project_path,
            '--name', 'exp'
        ]
        
        # 命令字符串（用于新终端）
        python_cmd_str = ' '.join(python_cmd)
        
        # 在新的终端窗口中启动训练进程
        try:
            if os.name == 'nt':  # Windows系统
                # 新建cmd窗口并执行命令，/k参数使命令执行后保持窗口开启
                # 使用 > 符号重定向标准输出到日志文件
                terminal_cmd = f'start cmd /k "cd /d {os.path.join(settings.BASE_DIR, "yolov5")} && {python_cmd_str} > "{log_file}" 2>&1 && echo 训练完成！请按任意键关闭窗口... >> "{log_file}" && pause"'
                subprocess.Popen(terminal_cmd, shell=True)
                
                # 记录到日志
                with open(log_file, 'a', encoding='utf-8') as f:
                    f.write(f"已在新终端窗口启动训练进程\n")
            else:  # Linux/Mac系统
                # Linux/Mac上的终端命令
                terminal_cmd = f"gnome-terminal -- bash -c 'cd {os.path.join(settings.BASE_DIR, 'yolov5')} && {python_cmd_str} | tee \"{log_file}\"; echo \"训练完成！按Enter键关闭窗口...\" >> \"{log_file}\"; read'"
                subprocess.Popen(terminal_cmd, shell=True)
                
                with open(log_file, 'a', encoding='utf-8') as f:
                    f.write(f"已在新终端窗口启动训练进程\n")
            
            # 返回成功响应
            return JsonResponse({
                'success': True,
                'message': '训练进程已在新窗口启动'
            })
        
        except Exception as e:
            with open(log_file, 'a', encoding='utf-8') as f:
                f.write(f"\n启动新终端窗口失败: {str(e)}\n")
                f.write(f"Traceback: {traceback.format_exc()}\n")
            return JsonResponse({
                'success': False,
                'error': f'启动新终端窗口失败: {str(e)}'
            })
        
    except Exception as e:
        # 捕获并记录启动过程中的任何错误
        try:
            with open(log_file, 'a', encoding='utf-8') as f:
                f.write(f"\n启动训练时出错: {str(e)}\n")
                f.write(f"Traceback: {traceback.format_exc()}\n")
        except:
            pass  # 如果无法写入日志，忽略错误
            
        return JsonResponse({
            'success': False,
            'error': str(e)
        }, status=500)

@login_required
def import_model(request):
    """导入训练好的模型到模型库"""
    if request.method != 'POST':
        return JsonResponse({'error': '不支持的请求方法'}, status=405)
    
    try:
        data = json.loads(request.body)
        model_name = data.get('model_name')
        confirmed = data.get('confirmed', False)
        
        if not model_name:
            return JsonResponse({'error': '缺少模型名称'}, status=400)
        
        # 确保模型名称以.pt结尾
        if not model_name.endswith('.pt'):
            model_name += '.pt'
        
        # 模型库目录
        model_cache_dir = os.path.join(settings.BASE_DIR, 'model_cache')
        os.makedirs(model_cache_dir, exist_ok=True)
        
        # 获取customization目录下的exp文件夹
        customization_dir = os.path.join(settings.BASE_DIR, 'customization')
        
        # 查找最新的exp文件夹
        exp_dirs = []
        exp_pattern = re.compile(r'exp(\d*)')
        
        for item in os.listdir(customization_dir):
            if os.path.isdir(os.path.join(customization_dir, item)) and exp_pattern.match(item):
                exp_dirs.append(item)
        
        if not exp_dirs:
            return JsonResponse({
                'error': '未找到任何训练结果文件夹',
                'success': False
            }, status=404)
        
        # 根据编号排序，找出最新的exp文件夹
        def get_exp_number(exp_name):
            match = exp_pattern.match(exp_name)
            if match.group(1):  # 如果有数字
                return int(match.group(1))
            return 0  # exp没有数字则返回0
        
        exp_dirs.sort(key=get_exp_number, reverse=True)
        latest_exp = exp_dirs[0]
        latest_exp_path = os.path.join(customization_dir, latest_exp)
        
        # 检查weights文件夹中是否有best.pt
        weights_dir = os.path.join(latest_exp_path, 'weights')
        best_model_path = os.path.join(weights_dir, 'best.pt')
        
        # 如果weights目录不存在或best.pt不存在
        if not os.path.exists(weights_dir) or not os.path.exists(best_model_path):
            # 为测试目的，如果没有weights目录或best.pt文件，我们创建一个虚拟的
            os.makedirs(weights_dir, exist_ok=True)
            
            # 检查是否存在last.pt
            last_model_path = os.path.join(weights_dir, 'last.pt')
            if os.path.exists(last_model_path):
                # 如果有last.pt但没有best.pt，复制last.pt为best.pt
                shutil.copy2(last_model_path, best_model_path)
            else:
                # 创建一个假的模型文件用于测试
                with open(best_model_path, 'w') as f:
                    f.write('This is a dummy model file for testing')
                
                return JsonResponse({
                    'error': f'未找到训练好的模型文件，已创建测试文件',
                    'success': False
                }, status=404)
        
        # 检查是否为新模型
        model_timestamp = os.path.getmtime(best_model_path)
        current_time = time.time()
        is_new_model = current_time - model_timestamp < 3600  # 1小时内认为是新模型
        
        # 目标文件路径
        target_model_path = os.path.join(model_cache_dir, model_name)
        
        # 如果是新模型或已确认，则复制文件
        if is_new_model or confirmed:
            # 复制模型文件
            shutil.copy2(best_model_path, target_model_path)
            
            return JsonResponse({
                'success': True,
                'message': f'模型 {model_name} 已成功导入到模型库'
            })
        else:
            # 如果不是新模型，需要用户确认
            return JsonResponse({
                'needs_confirmation': True,
                'message': f'发现的模型不是最近训练的，是否仍要添加到模型库？',
                'success': False
            })
            
    except Exception as e:
        return JsonResponse({
            'success': False,
            'error': str(e)
        }, status=500)

@login_required
def clear_dataset(request):
    """清空上轮数据库并重建目录结构"""
    if request.method != 'POST':
        return JsonResponse({'error': '不支持的请求方法'}, status=405)
    
    try:
        dataset_dir = os.path.join(settings.BASE_DIR, 'customization', 'dataset')
        
        # 如果目录存在则删除
        if os.path.exists(dataset_dir):
            shutil.rmtree(dataset_dir)
        
        # 创建新的目录结构
        os.makedirs(os.path.join(dataset_dir, 'images', 'train'), exist_ok=True)
        os.makedirs(os.path.join(dataset_dir, 'images', 'val'), exist_ok=True)
        os.makedirs(os.path.join(dataset_dir, 'labels', 'train'), exist_ok=True)
        os.makedirs(os.path.join(dataset_dir, 'labels', 'val'), exist_ok=True)
        
        return JsonResponse({
            'success': True,
            'message': '数据集已成功清空并重建'
        })
        
    except Exception as e:
        return JsonResponse({
            'success': False,
            'error': str(e)
        }, status=500)

@login_required
def download_dataset(request):
    """将dataset文件夹打包下载"""
    try:
        dataset_dir = os.path.join(settings.BASE_DIR, 'customization', 'dataset')
        
        if not os.path.exists(dataset_dir):
            return JsonResponse({
                'error': '数据集目录不存在'
            }, status=404)
        
        # 创建临时目录
        temp_dir = tempfile.mkdtemp()
        zip_filename = os.path.join(temp_dir, 'dataset.zip')
        
        # 创建zip文件
        with zipfile.ZipFile(zip_filename, 'w', zipfile.ZIP_DEFLATED) as zipf:
            for root, dirs, files in os.walk(dataset_dir):
                for file in files:
                    file_path = os.path.join(root, file)
                    relative_path = os.path.relpath(file_path, os.path.dirname(dataset_dir))
                    zipf.write(file_path, os.path.join('dataset', relative_path))
        
        # 设置响应头
        response = FileResponse(
            open(zip_filename, 'rb'),
            content_type='application/zip'
        )
        response['Content-Disposition'] = 'attachment; filename="dataset.zip"'
        
        # 返回下载响应
        return response
        
    except Exception as e:
        return JsonResponse({
            'error': str(e)
        }, status=500)

@login_required
@csrf_exempt
def save_log(request):
    """保存检测日志"""
    if request.method == 'POST':
        try:
            data = json.loads(request.body)
            message = data.get('message', '')
            timestamp = data.get('timestamp')
            
            # 创建日志记录
            if timestamp:
                timestamp = datetime.fromtimestamp(timestamp/1000)  # 毫秒转为datetime
            else:
                timestamp = timezone.now()
                
            DetectionLog.objects.create(
                message=message,
                timestamp=timestamp
            )
            
            return JsonResponse({'success': True})
        except Exception as e:
            return JsonResponse({'success': False, 'error': str(e)})
    return JsonResponse({'success': False, 'error': 'Only POST method is allowed'})

@login_required
def get_logs(request):
    """获取日志列表"""
    try:
        # 获取最近的1000条日志
        logs = DetectionLog.objects.all().order_by('-timestamp')[:1000]
        log_list = []
        
        for log in logs:
            log_list.append({
                'id': log.id,
                'message': log.message,
                'timestamp': int(log.timestamp.timestamp() * 1000)  # 转为毫秒级时间戳
            })
            
        return JsonResponse({'success': True, 'logs': log_list})
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)})

@login_required
@csrf_exempt
def clear_logs(request):
    """清空所有日志"""
    if request.method == 'POST':
        try:
            DetectionLog.objects.all().delete()
            return JsonResponse({'success': True})
        except Exception as e:
            return JsonResponse({'success': False, 'error': str(e)})
    return JsonResponse({'success': False, 'error': 'Only POST method is allowed'})

@login_required
def download_logs(request):
    """下载日志文件"""
    try:
        # 获取所有日志
        logs = DetectionLog.objects.all().order_by('-timestamp')
        
        # 创建一个临时文件来写入日志内容
        with tempfile.NamedTemporaryFile(mode='w+', suffix='.txt', delete=False) as tmp_file:
            tmp_file.write("检测日志导出\n")
            tmp_file.write("="*50 + "\n\n")
            
            for log in logs:
                log_time = log.timestamp.strftime('%Y-%m-%d %H:%M:%S')
                tmp_file.write(f"{log_time}: {log.message}\n")
        
        # 创建ZIP文件
        zip_buffer = BytesIO()
        with zipfile.ZipFile(zip_buffer, 'a', zipfile.ZIP_DEFLATED, False) as zip_file:
            zip_file.write(tmp_file.name, arcname='detection_logs.txt')
        
        # 删除临时文件
        os.unlink(tmp_file.name)
        
        # 准备响应
        response = HttpResponse(zip_buffer.getvalue(), content_type='application/zip')
        response['Content-Disposition'] = 'attachment; filename=detection_logs.zip'
        
        return response
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)})

@login_required
def dashboard(request):
    """仪表盘视图，显示系统资源监控和日志统计"""
    return render(request, 'dashboard.html')

@login_required
def get_system_stats(request):
    """获取系统资源使用统计数据"""
    try:
        # 获取当前进程ID
        current_pid = os.getpid()
        current_process = psutil.Process(current_pid)
        
        # CPU使用率 (系统)
        cpu_percent = psutil.cpu_percent(interval=1)
        
        # CPU使用率 (应用)
        app_cpu_percent = current_process.cpu_percent(interval=0.5)
        
        # 内存使用率 (系统)
        memory = psutil.virtual_memory()
        memory_percent = memory.percent
        
        # 内存使用率 (应用)
        app_memory = current_process.memory_info()
        app_memory_percent = (app_memory.rss / memory.total) * 100
        
        # 磁盘使用率 (系统)
        disk = psutil.disk_usage('/')
        disk_percent = disk.percent
        
        # 磁盘IO (应用)
        app_io = current_process.io_counters() if hasattr(current_process, 'io_counters') else None
        app_io_stats = {
            'read_bytes': app_io.read_bytes if app_io else 0,
            'write_bytes': app_io.write_bytes if app_io else 0
        }
        
        # GPU使用率（如果有）
        gpu_stats = []
        app_gpu_stats = []
        try:
            gpus = GPUtil.getGPUs()
            for gpu in gpus:
                gpu_stats.append({
                    'id': gpu.id,
                    'name': gpu.name,
                    'load': gpu.load * 100,  # 转换为百分比
                    'memory_total': gpu.memoryTotal,
                    'memory_used': gpu.memoryUsed,
                    'memory_percent': (gpu.memoryUsed / gpu.memoryTotal) * 100 if gpu.memoryTotal > 0 else 0
                })
                
                # 尝试获取应用对GPU的使用
                # 注意: 这种方法在所有系统上可能并不都有效
                try:
                    import subprocess
                    result = subprocess.run(
                        ['nvidia-smi', '--query-compute-apps=pid,used_memory', '--format=csv,noheader'],
                        capture_output=True, text=True
                    )
                    lines = result.stdout.strip().split('\n')
                    for line in lines:
                        parts = line.split(',')
                        if len(parts) >= 2:
                            pid = int(parts[0].strip())
                            if pid == current_pid:
                                memory_used = parts[1].strip()
                                app_gpu_stats.append({
                                    'id': gpu.id,
                                    'memory_used': memory_used
                                })
                except Exception as e:
                    # 忽略GPU应用获取错误
                    pass
        except Exception as e:
            # 无GPU或获取GPU信息出错
            pass
        
        # 进程数 (系统)
        process_count = len(psutil.pids())
        
        # 进程信息 (应用)
        app_threads = current_process.num_threads()
        app_children = len(current_process.children())
        
        # 网络使用情况 (应用)
        app_connections = len(current_process.connections()) if hasattr(current_process, 'connections') else 0
        
        return JsonResponse({
            'success': True,
            # 系统资源
            'cpu_percent': cpu_percent,
            'memory_percent': memory_percent,
            'disk_percent': disk_percent,
            'gpu_stats': gpu_stats,
            'process_count': process_count,
            # 应用资源
            'app_cpu_percent': app_cpu_percent,
            'app_memory_percent': app_memory_percent,
            'app_memory_mb': round(app_memory.rss / (1024 * 1024), 2),
            'app_threads': app_threads,
            'app_children': app_children,
            'app_connections': app_connections,
            'app_io_stats': app_io_stats,
            'app_gpu_stats': app_gpu_stats,
            'timestamp': timezone.now().isoformat()
        })
    except Exception as e:
        import traceback
        return JsonResponse({
            'success': False,
            'error': str(e),
            'traceback': traceback.format_exc()
        })

@login_required
def get_detection_stats(request):
    """获取检测日志统计数据"""
    try:
        # 获取查询参数
        period = request.GET.get('period', 'day')  # 'day', 'month'
        
        if period == 'day':
            # 获取过去24小时的统计，以半小时为间隔
            start_time = timezone.now() - timedelta(days=1)
            time_series = []
            labels = []
            
            # 创建48个半小时间隔
            for i in range(48):
                interval_start = start_time + timedelta(minutes=30 * i)
                interval_end = start_time + timedelta(minutes=30 * (i + 1))
                
                # 查询此时间段内的日志
                logs = DetectionLog.objects.filter(
                    timestamp__gte=interval_start,
                    timestamp__lt=interval_end
                )
                
                # 按标签分组统计
                label_counts = {}
                for log in logs:
                    for detection in log.detections:
                        label = detection.get('label', '未知')
                        if label in label_counts:
                            label_counts[label] += 1
                        else:
                            label_counts[label] = 1
                
                # 添加到时间序列
                time_series.append({
                    'time': interval_start.strftime('%H:%M'),
                    'counts': label_counts
                })
                
                # 更新标签列表
                for label in label_counts.keys():
                    if label not in labels:
                        labels.append(label)
            
            return JsonResponse({
                'success': True,
                'period': 'day',
                'time_series': time_series,
                'labels': labels
            })
        
        elif period == 'month':
            # 获取过去30天的统计，以天为间隔
            start_time = timezone.now() - timedelta(days=30)
            time_series = []
            labels = []
            
            for i in range(30):
                day_start = start_time + timedelta(days=i)
                day_end = start_time + timedelta(days=i + 1)
                
                # 查询此日期的日志
                logs = DetectionLog.objects.filter(
                    timestamp__gte=day_start,
                    timestamp__lt=day_end
                )
                
                # 按标签分组统计
                label_counts = {}
                for log in logs:
                    for detection in log.detections:
                        label = detection.get('label', '未知')
                        if label in label_counts:
                            label_counts[label] += 1
                        else:
                            label_counts[label] = 1
                
                # 添加到时间序列
                time_series.append({
                    'date': day_start.strftime('%m-%d'),
                    'counts': label_counts
                })
                
                # 更新标签列表
                for label in label_counts.keys():
                    if label not in labels:
                        labels.append(label)
            
            return JsonResponse({
                'success': True,
                'period': 'month',
                'time_series': time_series,
                'labels': labels
            })
        
        else:
            return JsonResponse({
                'success': False,
                'error': '无效的时间段参数'
            })
    
    except Exception as e:
        return JsonResponse({
            'success': False,
            'error': str(e)
        })

@login_required
@csrf_exempt
def upload_dataset(request):
    """处理数据集上传"""
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': '只支持POST请求'})
    
    try:
        # 创建临时目录存储上传的文件
        with tempfile.TemporaryDirectory() as temp_dir:
            for file_obj in request.FILES.getlist('files'):
                # 构建文件路径，保持目录结构
                file_path = os.path.join(temp_dir, file_obj.name)
                
                # 确保目录存在
                os.makedirs(os.path.dirname(file_path), exist_ok=True)
                
                # 保存文件
                with open(file_path, 'wb+') as destination:
                    for chunk in file_obj.chunks():
                        destination.write(chunk)
            
            # 确保目标目录存在
            dataset_dir = os.path.join(settings.BASE_DIR, 'customization', 'dataset')
            os.makedirs(dataset_dir, exist_ok=True)
            
            # 清空目标目录（如果存在）
            if os.path.exists(dataset_dir):
                shutil.rmtree(dataset_dir)
            
            # 复制临时目录内容到目标目录
            shutil.copytree(temp_dir, dataset_dir)
            
        return JsonResponse({'success': True})
    
    except Exception as e:
        traceback.print_exc()
        return JsonResponse({'success': False, 'error': str(e)})