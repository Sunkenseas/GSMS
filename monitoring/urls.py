# monitoring/urls.py
from django.urls import path, include
from django.contrib.auth import views as auth_views
from .views import cameras, detection, pages, recordings, statistics, training

urlpatterns = [
    path("", pages.index, name="index"),
    path("", include("accounts.urls")),
    path("register/", pages.register, name="register"),
    path("login/", pages.user_login, name="login"),
    path("logout/", auth_views.LogoutView.as_view(next_page="index"), name="logout"),
    path("monitor/", pages.monitor, name="monitor"),
    path("api/cameras/", cameras.camera_settings, name="camera_settings"),
    path("video-management/", pages.video_management, name="video_management"),
    path("videos/", recordings.get_video_list, name="get_video_list"),
    path("videos/latest/", recordings.get_latest_video, name="latest_video"),
    path(
        "videos/<int:video_id>/download/",
        recordings.download_video,
        name="download_video",
    ),
    path(
        "videos/download-all/",
        recordings.download_all_videos,
        name="download_all_videos",
    ),
    path(
        "videos/download-selected/",
        recordings.download_selected_videos,
        name="download_selected_videos",
    ),
    path(
        "videos/delete-selected/",
        recordings.delete_selected_videos,
        name="delete_selected_videos",
    ),
    # 新增的仪表盘路由
    path("dashboard/", pages.dashboard, name="dashboard"),
    path("api/stats/system/", statistics.get_system_stats, name="get_system_stats"),
    # 新增的数据集上传路由
    path("api/dataset/upload/", training.upload_dataset, name="upload_dataset"),
    # 新增的API路由
    path(
        "api/config/retention_hours/", recordings.get_config, name="get_retention_hours"
    ),
    path(
        "api/config/retention_hours/set/",
        recordings.set_config,
        name="set_retention_hours",
    ),
    path("api/model/classes/", detection.get_model_classes, name="get_model_classes"),
    path("annotation/", pages.annotation_page, name="annotation_page"),
    # 标注和训练相关的路由
    path("api/annotation/save/", training.save_annotation, name="save_annotation"),
    path(
        "api/annotation/save-multiple/",
        training.save_multiple_annotations,
        name="save_multiple_annotations",
    ),
    path(
        "api/annotation/count/",
        training.get_annotation_count,
        name="get_annotation_count",
    ),
    path("api/training/start/", training.start_training, name="start_training"),
    path(
        "api/training/status/", training.get_training_status, name="get_training_status"
    ),
    path(
        "api/training/clear-log/",
        training.clear_training_log,
        name="clear_training_log",
    ),
    # 模型和数据集管理路由
    path("api/model/import/", training.import_model, name="import_model"),
    path("api/dataset/clear/", training.clear_dataset, name="clear_dataset"),
    path("api/dataset/download/", training.download_dataset, name="download_dataset"),
    # 日志管理路由
    path("api/logs/", detection.get_logs, name="get_logs"),
    path("api/logs/save/", detection.save_log, name="save_log"),
    path("api/logs/clear/", detection.clear_logs, name="clear_logs"),
    path("api/logs/download/", detection.download_logs, name="download_logs"),
    # API 路由
    path(
        "api/stats/detection/",
        statistics.get_detection_stats,
        name="api_detection_stats",
    ),
]
