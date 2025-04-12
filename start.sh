#!/bin/bash

# 设置环境变量
export PYTHONPATH=/app:$PYTHONPATH
export DJANGO_SETTINGS_MODULE=cam_project.settings

# 等待函数
wait_for_exit() {
    local pid=$1
    wait $pid
    return $?
}

# 错误处理函数
handle_error() {
    echo "Error: $1 failed with exit code $2"
    exit $2
}

# 启动Django服务器
echo "Starting Django development server..."
python manage.py runserver_plus &
DJANGO_PID=$!

# 启动视频服务
echo "Starting video service..."
python manage.py runvideoservice &
VIDEO_PID=$!

# 监控进程
wait_for_exit $DJANGO_PID || handle_error "Django server" $?
wait_for_exit $VIDEO_PID || handle_error "Video service" $? 