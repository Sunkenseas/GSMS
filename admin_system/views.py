from django.shortcuts import render, redirect
from django.contrib.auth.decorators import login_required, user_passes_test
from django.http import JsonResponse
from django.contrib.auth.models import User
from django.utils import timezone
from .models import InviteCode, UserAccessControl
from django.views.decorators.http import require_POST
import json
import uuid

def is_superuser(user):
    return user.is_superuser

@login_required
@user_passes_test(is_superuser)
def admin_panel(request):
    users = User.objects.all().order_by('-date_joined')
    return render(request, 'admin_panel.html', {'users': users})

@login_required
@user_passes_test(is_superuser)
@require_POST
def generate_invite_code(request):
    # 禁用之前的所有邀请码
    InviteCode.objects.filter(is_active=True).update(is_active=False)
    
    # 生成新的邀请码
    code = str(uuid.uuid4())[:12]
    InviteCode.objects.create(
        code=code,
        created_by=request.user
    )
    
    return JsonResponse({'success': True, 'code': code})

@login_required
@user_passes_test(is_superuser)
@require_POST
def update_user_access(request):
    try:
        data = json.loads(request.body)
        user_id = data.get('user_id')
        is_blocked = data.get('is_blocked')
        
        print(f"更新用户访问权限：用户ID={user_id}, 禁止访问={is_blocked}")
        
        user = User.objects.get(id=user_id)
        if user.is_superuser:
            print(f"无法修改超级管理员{user.username}的访问权限")
            return JsonResponse({
                'success': False,
                'error': '不能修改超级管理员的访问权限'
            })
        
        access_control, created = UserAccessControl.objects.get_or_create(user=user)
        print(f"用户访问控制记录：{'新建' if created else '已存在'}")
        
        access_control.is_blocked = is_blocked
        access_control.blocked_at = timezone.now() if is_blocked else None
        access_control.save()
        
        print(f"已更新用户{user.username}的访问权限，禁止访问={is_blocked}")
        return JsonResponse({'success': True})
    except User.DoesNotExist:
        print(f"用户ID={user_id}不存在")
        return JsonResponse({'success': False, 'error': f'用户ID={user_id}不存在'})
    except Exception as e:
        import traceback
        print(f"更新用户访问权限出错: {str(e)}")
        print(traceback.format_exc())
        return JsonResponse({'success': False, 'error': str(e)})
