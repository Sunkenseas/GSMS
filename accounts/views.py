import json
import uuid

from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib.auth.models import User
from django.db import transaction
from django.http import JsonResponse
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .models import InviteCode, UserAccessControl


def is_superuser(user):
    return user.is_superuser


@login_required
@user_passes_test(is_superuser)
def admin_panel(request):
    users = User.objects.select_related("useraccesscontrol").order_by("-date_joined")
    return render(request, "admin_panel.html", {"users": users})


@login_required
@user_passes_test(is_superuser)
@require_POST
@transaction.atomic
def generate_invite_code(request):
    InviteCode.objects.filter(is_active=True).update(is_active=False)
    code = uuid.uuid4().hex[:12]
    InviteCode.objects.create(code=code, created_by=request.user)
    return JsonResponse({"success": True, "code": code})


@login_required
@user_passes_test(is_superuser)
@require_POST
def update_user_access(request):
    try:
        data = json.loads(request.body)
        user_id, blocked = data["user_id"], data["is_blocked"]
        if type(user_id) is not int or type(blocked) is not bool:
            raise ValueError
    except (ValueError, TypeError, KeyError):
        return JsonResponse(
            {"success": False, "error": "无效的账号或状态。"}, status=400
        )
    user = User.objects.filter(id=user_id).first()
    if user is None:
        return JsonResponse({"success": False, "error": "找不到该账号。"}, status=404)
    if user.is_superuser:
        return JsonResponse(
            {"success": False, "error": "超级管理员无法停用。"}, status=400
        )
    UserAccessControl.objects.update_or_create(
        user=user,
        defaults={
            "is_blocked": blocked,
            "blocked_at": timezone.now() if blocked else None,
        },
    )
    return JsonResponse({"success": True})
