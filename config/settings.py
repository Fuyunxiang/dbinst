"""
数据库实例管理系统 - Django 配置

配置来源与优先级：
    环境变量（可选 .env）  >  config.ini  >  本文件里的默认值

config.ini 不存在时也能启动（全部走默认值），方便 CI 与容器环境只注入环境变量。
"""

import configparser
import os
from datetime import timedelta
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

# ---------------------------------------------------------------- 配置读取
CONFIG_FILE = Path(os.environ.get("CONFIG_FILE") or (BASE_DIR / "config.ini"))

_parser = configparser.ConfigParser(interpolation=None)
# 文件不存在时 read() 不报错；编码固定 utf-8，避免 Windows 默认 GBK 读不了中文注释
_parser.read(CONFIG_FILE, encoding="utf-8")


def cfg(section: str, key: str, default=None):
    """读 config.ini；空字符串视为未配置，返回默认值。"""
    try:
        value = _parser.get(section, key)
    except (configparser.NoSectionError, configparser.NoOptionError):
        return default
    value = value.strip()
    return value if value != "" else default


def env(key: str, default=None):
    """读环境变量（含 .env 载入的值）。"""
    return os.environ.get(key, default)


def setting(env_key: str, section: str, key: str, default=None):
    """环境变量优先，其次 config.ini，最后默认值。"""
    return env(env_key, cfg(section, key, default))


def setting_bool(env_key: str, section: str, key: str, default: bool = False) -> bool:
    return str(setting(env_key, section, key, default)).lower() in ("1", "true", "yes", "on")


def setting_int(env_key: str, section: str, key: str, default: int) -> int:
    try:
        return int(setting(env_key, section, key, default))
    except (TypeError, ValueError):
        return default


def setting_float(env_key: str, section: str, key: str, default: float) -> float:
    try:
        return float(setting(env_key, section, key, default))
    except (TypeError, ValueError):
        return default


def _load_dotenv(path: Path) -> None:
    """极简 .env 加载：KEY=VALUE，忽略注释与空行；已存在的环境变量优先。"""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip("\"'"))


_load_dotenv(BASE_DIR / ".env")

# ---------------------------------------------------------------- 基础
SECRET_KEY = setting(
    "DJANGO_SECRET_KEY", "django", "secret_key",
    "django-insecure-dev-key-please-change-in-production",
)
DEBUG = setting_bool("DJANGO_DEBUG", "django", "debug", True)
ALLOWED_HOSTS = [
    h.strip()
    for h in setting("DJANGO_ALLOWED_HOSTS", "django", "allowed_hosts", "*").split(",")
    if h.strip()
]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # 第三方
    "rest_framework",
    "corsheaders",
    "django_filters",
    "drf_spectacular",
    # 定时任务的调度记录（celery beat 从这几张表读周期任务）
    "django_celery_beat",
    # 业务
    "apps.core",
    "apps.inventory",
    "apps.stats",
    "apps.jobs",
]

MIDDLEWARE = [
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.security.SecurityMiddleware",
    # 请求耗时统计：尽量靠前，才能把整条链路（含视图）都算进去
    "apps.core.middleware.RequestTimingMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

# ---------------------------------------------------------------- 数据库
DB_ENGINE = setting("DB_ENGINE", "database", "engine", "django.db.backends.mysql")

if "sqlite" in DB_ENGINE:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": env("SQLITE_PATH", BASE_DIR / "db.sqlite3"),
        }
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": DB_ENGINE,
            "NAME": setting("DB_NAME", "database", "name", "dbinst"),
            "USER": setting("DB_USER", "database", "user", "root"),
            "PASSWORD": setting("DB_PASSWORD", "database", "password", ""),
            "HOST": setting("DB_HOST", "database", "host", "127.0.0.1"),
            "PORT": setting("DB_PORT", "database", "port", "3306"),
            "CONN_MAX_AGE": setting_int(
                "DB_CONN_MAX_AGE", "database", "conn_max_age", 60
            ),
            "OPTIONS": {
                "charset": "utf8mb4",
                # 严格模式，避免 MySQL 静默截断字段
                "init_command": "SET sql_mode='STRICT_TRANS_TABLES'",
            },
        }
    }

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
]

LANGUAGE_CODE = setting("DJANGO_LANGUAGE", "django", "language", "zh-hans")
TIME_ZONE = setting("TZ", "django", "time_zone", "Asia/Shanghai")
USE_I18N = True
USE_TZ = True

STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# 页面（定时任务管理）未登录时跳到这里
LOGIN_URL = "/admin/login/"

# ---------------------------------------------------------------- DRF
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": (
        "rest_framework_simplejwt.authentication.JWTAuthentication",
        # 定时任务管理页面用 Session，所以这里保留
        "rest_framework.authentication.SessionAuthentication",
    ),
    "DEFAULT_PERMISSION_CLASSES": ("rest_framework.permissions.IsAuthenticated",),
    "DEFAULT_PAGINATION_CLASS": "apps.core.pagination.StandardPagination",
    "PAGE_SIZE": 20,
    "DEFAULT_FILTER_BACKENDS": (
        "django_filters.rest_framework.DjangoFilterBackend",
        "rest_framework.filters.SearchFilter",
        "rest_framework.filters.OrderingFilter",
    ),
    "DATETIME_FORMAT": "%Y-%m-%d %H:%M:%S",
    "DATE_FORMAT": "%Y-%m-%d",
    "EXCEPTION_HANDLER": "apps.core.exceptions.api_exception_handler",
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
}

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(hours=12),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=7),
    "ROTATE_REFRESH_TOKENS": False,
    "AUTH_HEADER_TYPES": ("Bearer",),
}

SPECTACULAR_SETTINGS = {
    "TITLE": "数据库实例管理系统 API",
    "DESCRIPTION": (
        "企业内数据库实例管理：部门 / 集群 / 实例 CRUD、TCP 端口探测、"
        "账号密码加密存储与 12 小时自动轮换、按部门与集群维度的每日实例统计、"
        "请求耗时记录与定时任务管理。"
    ),
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "SWAGGER_UI_SETTINGS": {"defaultModelsExpandDepth": 1, "docExpansion": "none"},
    "COMPONENT_SPLIT_REQUEST": True,
    "TAGS": [
        {"name": "auth", "description": "登录与当前用户"},
        {"name": "departments", "description": "部门"},
        {"name": "clusters", "description": "集群"},
        {"name": "instances", "description": "数据库实例（含探测、密码）"},
        {"name": "stats", "description": "每日实例统计"},
        {"name": "jobs", "description": "定时任务与执行日志"},
        {"name": "monitor", "description": "请求耗时监控"},
    ],
}

# ---------------------------------------------------------------- CORS
if DEBUG:
    CORS_ALLOW_ALL_ORIGINS = True
else:
    CORS_ALLOWED_ORIGINS = [
        o.strip()
        for o in setting("CORS_ALLOWED_ORIGINS", "security", "cors_allowed_origins", "").split(",")
        if o.strip()
    ]
CORS_ALLOW_CREDENTIALS = True

# ---------------------------------------------------------------- 业务配置
# 实例密码加密密钥：Fernet key（base64 32 字节）。
# 不配置时由 SECRET_KEY 派生（开箱即用），生产建议单独设置并妥善保管。
PASSWORD_ENCRYPTION_KEY = setting(
    "PASSWORD_ENCRYPTION_KEY", "security", "password_encryption_key", ""
)

# 密码轮换时生成的密码长度
INSTANCE_PASSWORD_LENGTH = setting_int(
    "INSTANCE_PASSWORD_LENGTH", "app", "instance_password_length", 20
)

# TCP 探测默认超时（秒）
TCP_PROBE_TIMEOUT = setting_float("TCP_PROBE_TIMEOUT", "app", "tcp_probe_timeout", 3.0)

# 请求耗时日志：可整体关闭或只记录慢请求
REQUEST_LOG_ENABLED = setting_bool("REQUEST_LOG_ENABLED", "app", "request_log_enabled", True)
# 0 表示全部记录；例如设 500 则只记录耗时 >= 500ms 的请求
REQUEST_LOG_MIN_MS = setting_int("REQUEST_LOG_MIN_MS", "app", "request_log_min_ms", 0)
# 超过该耗时的请求额外在应用日志里打一条 warning
REQUEST_LOG_SLOW_MS = setting_int("REQUEST_LOG_SLOW_MS", "app", "request_log_slow_ms", 1000)
# 这些前缀的请求不落库（静态资源、健康检查），避免日志被噪音淹没
REQUEST_LOG_EXCLUDE_PREFIXES = (
    "/static/",
    "/media/",
    "/favicon.ico",
    "/healthz",
    "/readyz",
    "/api/schema/",
    "/api/docs/",
)

# ---------------------------------------------------------------- Celery
CELERY_BROKER_URL = setting(
    "CELERY_BROKER_URL", "celery", "broker_url", "amqp://guest:guest@127.0.0.1:5672//"
)
# 任务结果不落地：执行结果已经在 JobRunLog 里，省一套结果表
CELERY_RESULT_BACKEND = setting("CELERY_RESULT_BACKEND", "celery", "result_backend", "rpc://")
CELERY_TASK_IGNORE_RESULT = True
CELERY_TASK_TRACK_STARTED = False
CELERY_TASK_TIME_LIMIT = setting_int("CELERY_TASK_TIME_LIMIT", "celery", "task_time_limit", 1800)
CELERY_TASK_SOFT_TIME_LIMIT = max(CELERY_TASK_TIME_LIMIT - 300, 60)
# 测试时可设 true，让任务在进程内同步执行（不需要 worker）
CELERY_TASK_ALWAYS_EAGER = setting_bool(
    "CELERY_TASK_ALWAYS_EAGER", "celery", "always_eager", False
)
CELERY_TASK_EAGER_PROPAGATES = True
CELERY_TIMEZONE = TIME_ZONE
CELERY_ENABLE_UTC = True
CELERY_BROKER_CONNECTION_RETRY_ON_STARTUP = True
CELERY_BROKER_HEARTBEAT = 30
CELERY_WORKER_PREFETCH_MULTIPLIER = 1
# beat 用数据库调度器，周期任务存在 django_celery_beat 表里，页面改完即时生效
CELERY_BEAT_SCHEDULER = "apps.jobs.beat_scheduler:OpsmsDatabaseScheduler"

# 查询 worker 是否在线的超时（秒）
CELERY_WORKER_PING_TIMEOUT = setting_float(
    "CELERY_WORKER_PING_TIMEOUT", "celery", "worker_ping_timeout", 0.6
)

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "simple": {"format": "[{levelname}] {asctime} {name}: {message}", "style": "{"},
    },
    "handlers": {
        "console": {"class": "logging.StreamHandler", "formatter": "simple"},
    },
    "root": {
        "handlers": ["console"],
        "level": setting("LOG_LEVEL", "django", "log_level", "INFO"),
    },
    "loggers": {
        "django.db.backends": {"level": "WARNING", "propagate": False, "handlers": ["console"]},
    },
}
