from django.urls import path
from . import views

urlpatterns = [
    path("admin-panel/", views.admin_panel, name="admin_panel"),
    path(
        "api/generate-invite-code/",
        views.generate_invite_code,
        name="generate_invite_code",
    ),
    path(
        "api/update-user-access/", views.update_user_access, name="update_user_access"
    ),
]
