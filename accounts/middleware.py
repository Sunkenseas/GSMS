from django.http import HttpResponseForbidden
from django.shortcuts import render

from .models import UserAccessControl


class AccessControlMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)

    def process_view(self, request, view_func, view_args, view_kwargs):
        user = request.user
        if not user.is_authenticated or user.is_superuser:
            return None

        path = request.path_info
        restricted_page = request.resolver_match.url_name in {
            "monitor",
            "video_management",
            "annotation_page",
            "dashboard",
        }
        if (restricted_page or path.startswith(("/api/", "/videos/"))) and is_blocked(
            user
        ):
            if restricted_page:
                return render(request, "access_denied.html", status=403)
            return HttpResponseForbidden("此账号的监控访问权限已停用。")
        return None


def is_blocked(user):
    return (
        not user.is_superuser
        and UserAccessControl.objects.filter(user=user, is_blocked=True).exists()
    )
