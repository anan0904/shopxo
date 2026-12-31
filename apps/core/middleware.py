"""站点上下文中间件。

原系统在 BaseController 初始化时加载用户信息、站点配置、购物车数量等，
并校验站点开关状态（home_site_web_state）。Django 版用中间件 + 上下文处理器实现。
"""
from __future__ import annotations

from django.shortcuts import render

from services import config as config_service
from services.common import current_admin, current_user


class ShopContextMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.shop_user = current_user(request)
        request.shop_admin = current_admin(request)

        # 站点关闭时仅允许后台/登录页访问（对应原系统前台关闭逻辑）
        path = request.path
        allow_prefix = ("/admin", "/static", "/media", "/api/user/login", "/api/index")
        if (
            config_service.get("home_site_web_state", "1") != "1"
            and request.shop_admin is None
            and not path.startswith(allow_prefix)
        ):
            from services import richtext as richtext_service

            return render(request, "closed.html", {
                "close_reason": richtext_service.clean_basic(
                    config_service.get("home_site_close_reason", "站点升级中...")
                ),
            }, status=503)

        return self.get_response(request)
