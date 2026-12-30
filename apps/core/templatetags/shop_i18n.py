"""前台模板使用的多语言标签。

    {% load shop_i18n %}
    {% t "nav_home" %}                        —— 语言包键值翻译
    {% tr "goods" goods.id "title" goods.title %}  —— 业务字段翻译
"""
from __future__ import annotations

from django import template

from services import i18n as i18n_service

register = template.Library()


@register.simple_tag(takes_context=True)
def t(context, key, default=""):
    lang = context.get("lang") or i18n_service.default_lang()
    return i18n_service.t(key, lang, default)


@register.simple_tag(takes_context=True)
def tr(context, table_name, business_id, field, default=""):
    lang = context.get("lang") or i18n_service.default_lang()
    return i18n_service.business(lang, table_name, business_id, field, default)


@register.filter
def lang_name(code):
    return i18n_service.lang_name(code)
