# cam_app/urls.py
from django.urls import path, include
from django.contrib.auth import views as auth_views
from . import views
from django.conf import settings
from django.conf.urls.static import static
from . import api_views

urlpatterns = [
    path('', views.index, name='index'),
    path('', include('admin_system.urls')),
    path('register/', views.register, name='register'),
    path('login/', views.user_login, name='login'),
    path('logout/', auth_views.LogoutView.as_view(next_page='index'), name='logout'),
    path('monitor/', views.monitor, name='monitor'),
    path('video-management/', views.video_management, name='video_management'),
    path('videos/', views.get_video_list, name='get_video_list'),
    path('videos/latest/', views.get_latest_video, name='latest_video'),
    path('videos/<int:video_id>/download/', views.download_video, name='download_video'),
    path('videos/download-all/', views.download_all_videos, name='download_all_videos'),
    path('videos/download-selected/', views.download_selected_videos, name='download_selected_videos'),
    path('videos/delete-selected/', views.delete_selected_videos, name='delete_selected_videos'),
    
    # 新增的仪表盘路由
    path('dashboard/', views.dashboard, name='dashboard'),
    path('api/stats/system/', views.get_system_stats, name='get_system_stats'),
    
    # 新增的数据集上传路由
    path('api/dataset/upload/', views.upload_dataset, name='upload_dataset'),
    
    # 新增的API路由
    path('api/config/retention_hours/', views.get_config, name='get_retention_hours'),
    path('api/config/retention_hours/set/', views.set_config, name='set_retention_hours'),
    path('api/model/classes/', views.get_model_classes, name='get_model_classes'),
    path('annotation/', views.annotation_page, name='annotation_page'),
    
    # 标注和训练相关的路由
    path('api/annotation/save/', views.save_annotation, name='save_annotation'),
    path('api/annotation/save-multiple/', views.save_multiple_annotations, name='save_multiple_annotations'),
    path('api/annotation/count/', views.get_annotation_count, name='get_annotation_count'),
    path('api/training/start/', views.start_training, name='start_training'),
    path('api/training/status/', views.get_training_status, name='get_training_status'),
    path('api/training/clear-log/', views.clear_training_log, name='clear_training_log'),
    
    # 模型和数据集管理路由
    path('api/model/import/', views.import_model, name='import_model'),
    path('api/dataset/clear/', views.clear_dataset, name='clear_dataset'),
    path('api/dataset/download/', views.download_dataset, name='download_dataset'),
    
    # 日志管理路由
    path('api/logs/', views.get_logs, name='get_logs'),
    path('api/logs/save/', views.save_log, name='save_log'),
    path('api/logs/clear/', views.clear_logs, name='clear_logs'),
    path('api/logs/download/', views.download_logs, name='download_logs'),
    
    # API 路由
    path('api/detection/start/', api_views.start_detection, name='api_start_detection'),
    path('api/detection/stop/', api_views.stop_detection, name='api_stop_detection'),
    path('api/detection/status/', api_views.detection_status, name='api_detection_status'),
    path('api/recognition/', api_views.recognition, name='api_recognition'),
    path('api/settings/update/', api_views.update_settings, name='api_update_settings'),
    path('api/stats/system/', api_views.get_system_stats, name='api_system_stats'),
    path('api/stats/detection/', api_views.get_detection_stats, name='api_detection_stats'),
    path('api/logs/', api_views.get_logs, name='api_logs'),
    path('api/logs/clear/', api_views.clear_logs, name='api_clear_logs'),
] + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

# # cam_project/urls.py
# from django.contrib import admin
# from django.urls import include, path

# urlpatterns = [
#     path('', views.live_video, name='live_video'),  # 根路径
#     path('video_feed/', views.video_feed, name='video_feed'),
# ]