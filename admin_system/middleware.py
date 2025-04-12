from django.shortcuts import redirect
from django.contrib import messages
from django.urls import resolve
import logging

logger = logging.getLogger(__name__)

class AccessControlMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.user.is_authenticated:
            current_url = resolve(request.path_info).url_name
            protected_urls = ['monitor', 'video_management', 'annotation']
            
            if current_url in protected_urls:
                # 超级管理员永远有权限
                if request.user.is_superuser:
                    logger.info(f"超级管理员 {request.user.username} 访问 {current_url}")
                    return self.get_response(request)
                
                # 检查用户是否有访问控制记录
                if hasattr(request.user, 'useraccesscontrol'):
                    if request.user.useraccesscontrol.is_blocked:
                        logger.warning(f"被禁用的用户 {request.user.username} 尝试访问 {current_url}")
                        messages.error(request, '您的账号已被禁止访问监控系统')
                        if current_url != 'monitor':
                            return redirect('monitor')
                else:
                    # 如果用户没有访问控制记录，可能是数据库同步问题
                    # 这里自动创建一个未禁用的记录
                    from admin_system.models import UserAccessControl
                    UserAccessControl.objects.get_or_create(user=request.user, defaults={'is_blocked': False})
                    logger.info(f"为用户 {request.user.username} 创建了访问控制记录")

        response = self.get_response(request)
        return response 