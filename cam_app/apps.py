from django.apps import AppConfig


class CamAppConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "cam_app"

    def ready(self):
        """应用启动时初始化"""
        pass
