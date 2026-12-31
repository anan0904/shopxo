"""ShopXO Django 工程配置。

配置项通过环境变量覆盖，便于本地与生产部署：
    SHOPXO_SECRET_KEY        生产必填（DEBUG=False 且未设置时启动报错）
    SHOPXO_DEBUG             是否调试模式，默认 0；本地开发请显式设置 SHOPXO_DEBUG=1
    SHOPXO_ALLOWED_HOSTS     允许访问的域名，逗号分隔，默认 localhost,127.0.0.1,[::1]
    SHOPXO_HTTPS             站点是否走 HTTPS（1 时开启安全 Cookie / HSTS / 跳转）
    SHOPXO_HSTS_SECONDS      HSTS 有效期，默认开启 HTTPS 时 31536000
    SHOPXO_CSRF_TRUSTED_ORIGINS  CSRF 可信来源，逗号分隔
    SHOPXO_TRUSTED_PROXIES   可信反向代理地址，逗号分隔（默认空 = 不信任 X-Forwarded-For）
    SHOPXO_ORDER_AUTO_CLOSE_MINUTES  未支付订单超时关单分钟数（覆盖站点配置）
    SHOPXO_PAY_MOCK_FALLBACK 未配置真实渠道时允许回退模拟支付（仅调试）
    SHOPXO_SMS_DEBUG / SHOPXO_EMAIL_DEBUG  短信/邮件调试模式显式开关（生产默认拒绝）
    SHOPXO_DB_ENGINE / SHOPXO_DB_NAME / SHOPXO_DB_USER / SHOPXO_DB_PASSWORD /
    SHOPXO_DB_HOST / SHOPXO_DB_PORT
默认使用 SQLite，可直接运行；设置 SHOPXO_DB_ENGINE=mysql 即切换到 MySQL。
"""
import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent


def env_bool(name: str, default: bool = False) -> bool:
    return os.environ.get(name, "1" if default else "0").lower() in ("1", "true", "yes", "on")


DEBUG = env_bool("SHOPXO_DEBUG", False)

SECRET_KEY = os.environ.get("SHOPXO_SECRET_KEY", "").strip()
if not SECRET_KEY:
    if not DEBUG:
        raise ImproperlyConfigured(
            "生产环境（SHOPXO_DEBUG=0）必须通过环境变量 SHOPXO_SECRET_KEY 提供 SECRET_KEY"
        )
    # 仅供本地调试使用；生产环境禁止使用该默认值
    SECRET_KEY = "django-insecure-local-debug-only-shopxo-refactor-do-not-use-in-production"

ALLOWED_HOSTS = [
    host.strip()
    for host in os.environ.get("SHOPXO_ALLOWED_HOSTS", "localhost,127.0.0.1,[::1]").split(",")
    if host.strip()
]

INSTALLED_APPS = [
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.staticfiles",
    "apps.core",
    "apps.goods",
    "apps.cart",
    "apps.order",
    "apps.user",
    "apps.care",
    "apps.adminpanel",
    "apps.design",
    "apps.plugins",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "apps.core.middleware.ShopContextMiddleware",
]

ROOT_URLCONF = "shopxo.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": False,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "apps.core.context_processors.shop_context",
            ],
        },
    },
]

WSGI_APPLICATION = "shopxo.wsgi.application"

if os.environ.get("SHOPXO_DB_ENGINE", "sqlite") == "mysql":
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.mysql",
            "NAME": os.environ.get("SHOPXO_DB_NAME", "shopxo"),
            "USER": os.environ.get("SHOPXO_DB_USER", "root"),
            "PASSWORD": os.environ.get("SHOPXO_DB_PASSWORD", ""),
            "HOST": os.environ.get("SHOPXO_DB_HOST", "127.0.0.1"),
            "PORT": os.environ.get("SHOPXO_DB_PORT", "3306"),
            "OPTIONS": {"charset": "utf8mb4"},
        }
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": os.environ.get("SHOPXO_DB_NAME", BASE_DIR / "db.sqlite3"),
        }
    }

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

LANGUAGE_CODE = "zh-hans"
TIME_ZONE = "Asia/Shanghai"
USE_I18N = False
USE_TZ = False

STATIC_URL = "/static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"

# 生产缓存：配置 SHOPXO_REDIS_URL 时使用 Redis（登录限速、验证码、锁等统一走缓存）。
# 例：SHOPXO_REDIS_URL=redis://127.0.0.1:6379/1（需额外安装 redis 包）
SHOPXO_REDIS_URL = os.environ.get("SHOPXO_REDIS_URL", "").strip()
if SHOPXO_REDIS_URL:
    try:
        import redis
    except ImportError as exc:  # 启动即失败，避免请求期 500
        from django.core.exceptions import ImproperlyConfigured

        raise ImproperlyConfigured(
            "已设置 SHOPXO_REDIS_URL，但未安装 redis 依赖：请执行 pip install redis "
            "（或移除 SHOPXO_REDIS_URL 使用本地内存缓存）"
        ) from exc
    try:
        # 启动时连通性自检：地址/密码/服务不可用时立即失败，而不是登录时才 500
        redis.Redis.from_url(SHOPXO_REDIS_URL, socket_connect_timeout=2, socket_timeout=2).ping()
    except Exception as exc:  # noqa: BLE001
        from django.core.exceptions import ImproperlyConfigured

        raise ImproperlyConfigured(
            f"SHOPXO_REDIS_URL 无法连接（{SHOPXO_REDIS_URL}）：请确认 Redis 服务已启动、"
            f"地址与密码正确，或移除该环境变量使用本地内存缓存（{exc}）"
        ) from exc
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.redis.RedisCache",
            "LOCATION": SHOPXO_REDIS_URL,
        }
    }

SESSION_ENGINE = "django.contrib.sessions.backends.db"
SESSION_COOKIE_NAME = "shopxo_sessionid"
SESSION_COOKIE_AGE = 60 * 60 * 24 * 7
SESSION_SAVE_EVERY_REQUEST = False
CSRF_COOKIE_NAME = "shopxo_csrftoken"
CSRF_FAILURE_VIEW = "apps.core.views.csrf_failure"

# --------------------------------------------------------------------------
# 安全相关配置（生产通过 SHOPXO_HTTPS=1 启用；本地 HTTP 调试保持关闭）
# --------------------------------------------------------------------------
HTTPS_ENABLED = env_bool("SHOPXO_HTTPS", False)
SECURE_SSL_REDIRECT = HTTPS_ENABLED and env_bool("SHOPXO_SSL_REDIRECT", True)
SESSION_COOKIE_SECURE = HTTPS_ENABLED
CSRF_COOKIE_SECURE = HTTPS_ENABLED
SESSION_COOKIE_HTTPONLY = True
CSRF_COOKIE_HTTPONLY = False
SECURE_HSTS_SECONDS = int(os.environ.get("SHOPXO_HSTS_SECONDS", "31536000" if HTTPS_ENABLED else "0"))
SECURE_HSTS_INCLUDE_SUBDOMAINS = HTTPS_ENABLED
SECURE_HSTS_PRELOAD = HTTPS_ENABLED
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
# 默认禁止页面被嵌套；DIY 预览视图单独使用 @xframe_options_sameorigin 放开同源嵌套
X_FRAME_OPTIONS = "DENY"
if HTTPS_ENABLED:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
CSRF_TRUSTED_ORIGINS = [
    origin.strip()
    for origin in os.environ.get("SHOPXO_CSRF_TRUSTED_ORIGINS", "").split(",")
    if origin.strip()
]
# 可信反向代理地址列表：只有 REMOTE_ADDR 落在该列表时才读取 X-Forwarded-For，
# 否则客户端可伪造 XFF 绕过登录限速等基于 IP 的安全策略。
SHOPXO_TRUSTED_PROXIES = [
    addr.strip()
    for addr in os.environ.get("SHOPXO_TRUSTED_PROXIES", "").split(",")
    if addr.strip()
]

# 原系统配置常量（config/shopxo.php / app/lang/zh.php）
SHOPXO = {
    "under_line_list": ["CashPayment", "DeliveryPayment", "ChargePayment"],
    "order_status": {
        0: "待确认",
        1: "待付款",
        2: "待发货",
        3: "待收货",
        4: "已完成",
        5: "已取消",
        6: "已关闭",
    },
    "order_pay_status": {0: "待支付", 1: "已支付", 2: "已退款", 3: "部分退款"},
    "deduction_inventory_rules": {0: "订单确认成功", 1: "订单支付成功", 2: "订单发货"},
    "sales_count_inc_rules": {0: "订单支付", 1: "订单收货"},
    "client_type": "pc",
    "system_type": "default",
}

DEFAULT_AUTO_FIELD_WARNING = None

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": "INFO"},
}
