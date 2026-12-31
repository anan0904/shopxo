"""模板全局上下文：站点配置、导航、分类、购物车数量、登录用户、语言。"""
from __future__ import annotations

from apps.core.models import Navigation
from services import cart as cart_service
from services import config as config_service
from services import goods as goods_service
from services import i18n as i18n_service
from services.common import attachment_url


def _rich(value: str) -> str:
    """站点公告/版权等富文本输出前清洗，避免后台配置注入脚本。"""
    from services import richtext as richtext_service

    return richtext_service.clean(value)


def shop_context(request):
    user = getattr(request, "shop_user", None)
    cart_total = cart_service.cart_count_total(user.id) if user else 0

    navs = [
        {
            "name": n.name,
            "url": n.url or "#",
            "is_new_window_open": n.is_new_window_open,
        }
        for n in Navigation.objects.filter(is_show=1).order_by("sort", "id")[:10]
    ]

    lang = i18n_service.current(request)
    return {
        "shop_user": user,
        "cart_total": cart_total,
        "lang": lang,
        "langs": i18n_service.languages(),
        "lang_name": i18n_service.lang_name(lang),
        "site": {
            "title": config_service.get("home_seo_site_title", "ShopXO 商城"),
            "keywords": config_service.get("home_seo_site_keywords", ""),
            "description": config_service.get("home_seo_site_description", ""),
            "name": config_service.get("home_site_name", "ShopXO 商城"),
            "logo": attachment_url(config_service.get("home_site_logo", ""), "/static/images/logo.svg"),
            "notice": _rich(config_service.get("common_shop_notice", "")),
            "copyright": _rich(config_service.get("home_footer_info", "ShopXO")),
            "phone": config_service.get("home_site_company_tel", ""),
            "email": config_service.get("home_site_company_email", ""),
        },
        "top_categories": goods_service.category_tree(0),
        "navs": navs,
    }
