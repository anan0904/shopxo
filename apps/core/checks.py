"""Django system checks（deploy/运行时自检）。

替代在 AppConfig.ready() 中查库：`manage.py check` / `runserver` 启动检查时会执行，
数据库尚未就绪（如首次 migrate）时静默跳过，不影响启动。
"""
from __future__ import annotations

from django.core.checks import Warning, register


@register()
def pay_channel_check(app_configs, **kwargs):
    """真实支付渠道已启用但配置不完整时给出告警（不阻断启动）。"""
    from services import pay as pay_service

    try:
        problems = pay_service.check_channels()
    except Exception:  # noqa: BLE001 数据库不可用（首次 migrate）时跳过
        return []
    return [
        Warning(
            message,
            id="shopxo.W001",
            hint="在后台「插件市场 -> 渠道配置」补全参数，或显式开启调试开关后回退模拟支付",
        )
        for message in problems
    ]
