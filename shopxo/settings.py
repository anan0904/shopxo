"""ShopXO Django 工程配置。

配置项通过环境变量覆盖，便于本地与生产部署：
    SHOPXO_SECRET_KEY / SHOPXO_DEBUG / SHOPXO_DB_ENGINE / SHOPXO_DB_NAME /
    SHOPXO_DB_USER / SHOPXO_DB_PASSWORD / SHOPXO_DB_HOST / SHOPXO_DB_PORT
默认使用 SQLite，可直接运行；设置 SHOPXO_DB_ENGINE=mysql 即切换到 MySQL。
"""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def env_bool(name: str, default: bool = False) -> bool:
    return os.environ.get(name, "1" if default else "0").lower() in ("1", "true", "yes", "on")


SECRET_KEY = os.environ.get(
    "SHOPXO_SECRET_KEY",
    "django-insecure-shopxo-refactor-0bq8m2x7v1n4k9s6p3r5t8w0y2z4a6c8e0g2i4k6",
)
DEBUG = env_bool("SHOPXO_DEBUG", True)
ALLOWED_HOSTS = [h for h in os.environ.get("SHOPXO_ALLOWED_HOSTS", "*").split(",") if h]

INSTALLED_APPS = [
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.staticfiles",
    "apps.core",
    "apps.goods",
    "apps.cart",
    "apps.order",
    "apps.user",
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

SESSION_ENGINE = "django.contrib.sessions.backends.db"
SESSION_COOKIE_NAME = "shopxo_sessionid"
SESSION_COOKIE_AGE = 60 * 60 * 24 * 7
SESSION_SAVE_EVERY_REQUEST = False
CSRF_COOKIE_NAME = "shopxo_csrftoken"
CSRF_FAILURE_VIEW = "apps.core.views.csrf_failure"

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
