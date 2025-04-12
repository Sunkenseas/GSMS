from django.http import JsonResponse
from django.contrib.auth.decorators import login_required
from django.views.decorators.csrf import csrf_exempt
from django.utils import timezone
from datetime import datetime, timedelta
import json
import os
import psutil
import GPUtil
import traceback
from .models import DetectionLog, SystemConfig

@login_required
def start_detection(request):
    """启动目标检测"""
    if request.method != 'POST':
        return JsonResponse({'error': '不支持的请求方法'}, status=405)
    
    try:
        data = json.loads(request.body)
        # 处理启动检测的逻辑
        return JsonResponse({'success': True, 'message': '已启动检测'})
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)})

@login_required
def stop_detection(request):
    """停止目标检测"""
    if request.method != 'POST':
        return JsonResponse({'error': '不支持的请求方法'}, status=405)
    
    try:
        # 处理停止检测的逻辑
        return JsonResponse({'success': True, 'message': '已停止检测'})
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)})

@login_required
def detection_status(request):
    """获取检测状态"""
    try:
        # 获取当前检测状态的逻辑
        return JsonResponse({'success': True, 'status': 'running'})
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)})

@login_required
def recognition(request):
    """处理识别请求"""
    if request.method != 'POST':
        return JsonResponse({'error': '不支持的请求方法'}, status=405)
    
    try:
        data = json.loads(request.body)
        # 处理识别请求的逻辑
        return JsonResponse({'success': True, 'results': []})
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)})

@login_required
@csrf_exempt
def update_settings(request):
    """更新系统设置"""
    if request.method != 'POST':
        return JsonResponse({'error': '不支持的请求方法'}, status=405)
    
    try:
        data = json.loads(request.body)
        settings = data.get('settings', {})
        
        # 处理设置更新逻辑
        for key, value in settings.items():
            SystemConfig.set_value(key, value)
            
        return JsonResponse({'success': True, 'message': '设置已更新'})
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)})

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
            # 获取查询日期参数（默认今天）
            try:
                year = int(request.GET.get('year', timezone.now().year))
                month = int(request.GET.get('month', timezone.now().month))
                day = int(request.GET.get('day', timezone.now().day))
                query_date = timezone.datetime(year, month, day)
            except (ValueError, TypeError):
                query_date = timezone.now()
            
            # 调整为该日0点
            start_time = timezone.datetime(
                query_date.year, 
                query_date.month, 
                query_date.day, 
                0, 0, 0, 
                tzinfo=timezone.get_current_timezone()
            )
            end_time = start_time + timedelta(days=1)
            
            # 准备24小时数据
            time_series = []
            labels = set()  # 使用集合避免重复
            
            # 创建24个小时间隔
            for hour in range(24):
                hour_start = start_time + timedelta(hours=hour)
                hour_end = start_time + timedelta(hours=hour + 1)
                
                # 查询此小时内的日志
                logs = DetectionLog.objects.filter(
                    timestamp__gte=hour_start,
                    timestamp__lt=hour_end
                )
                
                # 按标签分组统计
                label_counts = {}
                for log in logs:
                    for detection in log.detections:
                        label = detection.get('label', '未知')
                        if label not in label_counts:
                            label_counts[label] = 0
                            labels.add(label)
                        label_counts[label] += 1
                
                # 添加到时间序列
                time_series.append({
                    'time': f"{hour:02d}:00",
                    'counts': label_counts
                })
            
            return JsonResponse({
                'success': True,
                'period': 'day',
                'date': start_time.strftime('%Y-%m-%d'),
                'time_series': time_series,
                'labels': list(labels)
            })
        
        elif period == 'month':
            # 获取查询年月参数（默认本月）
            try:
                year = int(request.GET.get('year', timezone.now().year))
                month = int(request.GET.get('month', timezone.now().month))
            except (ValueError, TypeError):
                year = timezone.now().year
                month = timezone.now().month
            
            # 计算月初和月末
            start_date = timezone.datetime(year, month, 1, tzinfo=timezone.get_current_timezone())
            if month == 12:
                end_date = timezone.datetime(year + 1, 1, 1, tzinfo=timezone.get_current_timezone())
            else:
                end_date = timezone.datetime(year, month + 1, 1, tzinfo=timezone.get_current_timezone())
            
            # 获取该月天数
            import calendar
            days_in_month = calendar.monthrange(year, month)[1]
            
            time_series = []
            labels = set()  # 使用集合避免重复
            
            # 为该月每一天创建数据点
            for day in range(1, days_in_month + 1):
                day_start = timezone.datetime(year, month, day, tzinfo=timezone.get_current_timezone())
                if day < days_in_month:
                    day_end = timezone.datetime(year, month, day + 1, tzinfo=timezone.get_current_timezone())
                else:
                    # 月末的情况
                    day_end = end_date
                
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
                        if label not in label_counts:
                            label_counts[label] = 0
                            labels.add(label)
                        label_counts[label] += 1
                
                # 添加到时间序列
                time_series.append({
                    'date': f"{day:02d}",  # 只保留日，前端会处理
                    'counts': label_counts
                })
            
            # 检查是否有数据
            if not labels:
                # 添加一些测试数据，以便前端开发和测试
                import random
                test_labels = ["人", "汽车", "猫", "狗"]
                for day in range(len(time_series)):
                    for label in test_labels:
                        # 随机生成0-100的数字
                        count = random.randint(0, 100)
                        if count > 0:  # 只添加非零数据
                            if label not in time_series[day]['counts']:
                                time_series[day]['counts'][label] = 0
                            time_series[day]['counts'][label] += count
                            labels.add(label)
            
            return JsonResponse({
                'success': True,
                'period': 'month',
                'year': year,
                'month': month,
                'time_series': time_series,
                'labels': list(labels)
            })
        
        else:
            return JsonResponse({
                'success': False,
                'error': '无效的时间段参数'
            })
    
    except Exception as e:
        import traceback
        return JsonResponse({
            'success': False,
            'error': str(e),
            'traceback': traceback.format_exc()
        })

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