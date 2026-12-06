from django.contrib import messages
from django.contrib.auth import authenticate, login
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.shortcuts import redirect, render
from django.utils.http import url_has_allowed_host_and_scheme

from accounts.forms import CustomUserCreationForm


def index(request):
    """初始页面"""
    return render(request, "index.html")


def register(request):
    """用户注册视图"""
    if request.method == "POST":
        form = CustomUserCreationForm(request.POST)
        if form.is_valid():
            try:
                form.save()
            except ValidationError as exc:
                form.add_error("invite_code", exc)
            else:
                messages.success(request, "注册成功！")
                return redirect("index")
        messages.error(request, "注册失败，请检查输入。")
    else:
        form = CustomUserCreationForm()
    return render(request, "registration/register.html", {"form": form})


def user_login(request):
    """用户登录视图"""
    if request.method == "POST":
        username = request.POST.get("username")
        password = request.POST.get("password")
        user = authenticate(request, username=username, password=password)
        if user is not None:
            login(request, user)
            target = request.POST.get("next", "")
            if url_has_allowed_host_and_scheme(
                target, {request.get_host()}, require_https=request.is_secure()
            ):
                return redirect(target)
            return redirect("monitor")
        else:
            messages.error(request, "用户名或密码错误。")
    return render(
        request,
        "registration/login.html",
        {"next": request.POST.get("next", request.GET.get("next", ""))},
    )


@login_required
def monitor(request):
    """监控中心视图"""
    return render(request, "monitor.html")


@login_required
def video_management(request):
    """视频管理页面"""
    return render(request, "video_management.html")


@login_required
def annotation_page(request):
    """图片标注页面"""
    return render(request, "annotation.html")


@login_required
def dashboard(request):
    """仪表盘视图，显示系统资源监控和日志统计"""
    return render(request, "dashboard.html")
