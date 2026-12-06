"""Django settings for the local GSMS application."""


import os
from pathlib import Path
from django.core.management.utils import get_random_secret_key

# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent


LOG_DIR = BASE_DIR / "logs"
LOG_DIR.mkdir(exist_ok=True)
SECRET_KEY = os.environ.get("GSMS_SECRET_KEY")
if not SECRET_KEY:
    key_file = LOG_DIR / ".secret-key"
    if not key_file.exists():
        from tempfile import NamedTemporaryFile

        with NamedTemporaryFile(dir=LOG_DIR, delete=False) as stream:
            stream.write(get_random_secret_key().encode("ascii"))
        try:
            os.link(stream.name, key_file)
        except FileExistsError:
            pass
        finally:
            os.unlink(stream.name)
    SECRET_KEY = key_file.read_text(encoding="utf-8").strip()

DEBUG = os.environ.get("GSMS_DEBUG", "1") == "1"
ALLOWED_HOSTS = ["localhost", "127.0.0.1", "[::1]"]
ALLOWED_HOSTS += [
    host.strip()
    for host in os.environ.get("GSMS_ALLOWED_HOSTS", "").split(",")
    if host.strip()
]
LOGIN_URL = "login"


# Application definition

INSTALLED_APPS = [
    "daphne",
    "accounts",
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "monitoring",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "accounts.middleware.AccessControlMiddleware",
]

ROOT_URLCONF = "gsms_project.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

# Channels配置
ASGI_APPLICATION = "gsms_project.asgi.application"
CHANNEL_LAYERS = {"default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}}

WSGI_APPLICATION = "gsms_project.wsgi.application"


# Database

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "db.sqlite3",
    }
}


# Password validation

AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.CommonPasswordValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.NumericPasswordValidator",
    },
]


# Internationalization

LANGUAGE_CODE = "zh-hans"

TIME_ZONE = "Asia/Shanghai"

USE_I18N = True

USE_TZ = True


# Static files (CSS, JavaScript, Images)

STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [
    BASE_DIR / "static",
]

# 媒体文件设置
MEDIA_URL = "/media/"
MEDIA_ROOT = os.path.join(BASE_DIR, "media")

# 视频存储路径
VIDEO_STORAGE_PATH = os.path.join(MEDIA_ROOT, "videos")

# 日志配置
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "verbose": {
            "format": "{asctime} - {levelname} - {message}",
            "style": "{",
        },
    },
    "handlers": {
        "detection_file": {
            "class": "logging.FileHandler",
            "filename": LOG_DIR / "detection.log",
            "formatter": "verbose",
            "encoding": "utf-8",
            "delay": True,
        },
    },
    "loggers": {
        "detection": {
            "handlers": ["detection_file"],
            "level": "INFO",
            "propagate": True,
        },
    },
}

# 模型缓存目录
MODEL_CACHE_DIR = BASE_DIR / "model_cache"
MODEL_WEIGHTS = MODEL_CACHE_DIR / "yolov5s.pt"
YOLOV5_DIR = BASE_DIR / "yolov5"
TRAINING_DIR = BASE_DIR / "customization"
CUSTOM_DATASET_DIR = TRAINING_DIR / "dataset"
DETECTION_LOG = LOG_DIR / "detection.log"

# Default primary key field type

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
