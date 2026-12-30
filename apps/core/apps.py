from django.apps import AppConfig


class CoreConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.core"
    verbose_name = "core"

    def ready(self):
        # 注册系统检查（支付渠道配置自检），不在 ready 阶段查库，避免 RuntimeWarning
        from apps.core import checks  # noqa: F401
