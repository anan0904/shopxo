from django.apps import AppConfig


class CoreConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.core"
    verbose_name = "core"

    def ready(self):
        """启动自检：真实支付渠道已启用但配置不完整时输出告警日志。"""
        from services import pay as pay_service

        try:
            pay_service.check_channels()
        except Exception:  # noqa: BLE001 数据库尚未就绪（首次 migrate）时跳过自检
            pass
