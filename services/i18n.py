"""多语言服务（原 app/lang + sxo_i18n_value 数据表）。

原系统通过 lang 目录下的 PHP 数组做语言包，业务数据（商品标题、文章标题等）
的多语言内容存在 sxo_i18n_value。Django 版保留同一张表，分两种用法：

    1. 语言包：table_name = "lang_pack"，field 为语言键，value 为翻译文案；
    2. 业务数据：table_name 为业务表名（goods/article/...），
       business_id 为业务主键，field 为字段名，value 为对应语言的翻译内容。

未翻译时统一回退到 DEFAULT_PACK 或调用方传入的默认文案，保证页面不会露出语言键。
"""
from __future__ import annotations

import json

from apps.core.models import I18nValue
from services import config as config_service
from services.common import now_ts

DEFAULT_LANG = "zh-CN"
LANG_PACK = "lang_pack"
CONFIG_KEY = "common_default_lang"

LANGUAGES = [
    {"code": "zh-CN", "name": "简体中文", "short": "简"},
    {"code": "en-US", "name": "English", "short": "EN"},
    {"code": "zh-TW", "name": "繁體中文", "short": "繁"},
]
_LANG_MAP = {item["code"]: item for item in LANGUAGES}

# 内置语言包（数据库无对应记录时使用，保证开箱即用）
DEFAULT_PACK = {
    "zh-CN": {
        "site_name": "ShopXO 商城",
        "welcome": "欢迎来到",
        "nav_home": "首页",
        "nav_category": "全部分类",
        "nav_brand": "品牌专区",
        "nav_article": "商城资讯",
        "search_placeholder": "搜索商品名称、型号、关键字",
        "search": "搜索",
        "cart": "购物车",
        "my_orders": "我的订单",
        "favorites": "我的收藏",
        "login": "登录",
        "register": "注册",
        "logout": "退出",
        "user_center": "用户中心",
        "admin": "管理后台",
        "buy_now": "立即购买",
        "add_to_cart": "加入购物车",
        "hot_goods": "热销推荐",
        "new_goods": "新品上架",
        "view_more": "查看更多",
        "notice": "公告",
        "empty_goods": "暂无商品",
        "language": "语言",
        "after_sale": "退款/售后",
        "submit_order": "提交订单",
        "pay_now": "立即支付",
        "confirm": "确认",
        "cancel": "取消",
        "delete": "删除",
        "save": "保存",
        "back": "返回",
        "status": "状态",
        "total": "合计",
        "loading": "加载中…",
    },
    "en-US": {
        "site_name": "ShopXO Store",
        "welcome": "Welcome to",
        "nav_home": "Home",
        "nav_category": "Categories",
        "nav_brand": "Brands",
        "nav_article": "News",
        "search_placeholder": "Search products, models, keywords",
        "search": "Search",
        "cart": "Cart",
        "my_orders": "My Orders",
        "favorites": "Favorites",
        "login": "Sign in",
        "register": "Sign up",
        "logout": "Sign out",
        "user_center": "Account",
        "admin": "Admin",
        "buy_now": "Buy now",
        "add_to_cart": "Add to cart",
        "hot_goods": "Best sellers",
        "new_goods": "New arrivals",
        "view_more": "More",
        "notice": "Notice",
        "empty_goods": "No products",
        "language": "Language",
        "after_sale": "Refunds",
        "submit_order": "Place order",
        "pay_now": "Pay now",
        "confirm": "Confirm",
        "cancel": "Cancel",
        "delete": "Delete",
        "save": "Save",
        "back": "Back",
        "status": "Status",
        "total": "Total",
        "loading": "Loading…",
    },
    "zh-TW": {
        "site_name": "ShopXO 商城",
        "welcome": "歡迎來到",
        "nav_home": "首頁",
        "nav_category": "全部分類",
        "nav_brand": "品牌專區",
        "nav_article": "商城資訊",
        "search_placeholder": "搜尋商品名稱、型號、關鍵字",
        "search": "搜尋",
        "cart": "購物車",
        "my_orders": "我的訂單",
        "favorites": "我的收藏",
        "login": "登入",
        "register": "註冊",
        "logout": "登出",
        "user_center": "會員中心",
        "admin": "管理後台",
        "buy_now": "立即購買",
        "add_to_cart": "加入購物車",
        "hot_goods": "熱銷推薦",
        "new_goods": "新品上架",
        "view_more": "查看更多",
        "notice": "公告",
        "empty_goods": "暫無商品",
        "language": "語言",
        "after_sale": "退款/售後",
        "submit_order": "提交訂單",
        "pay_now": "立即支付",
        "confirm": "確認",
        "cancel": "取消",
        "delete": "刪除",
        "save": "儲存",
        "back": "返回",
        "status": "狀態",
        "total": "合計",
        "loading": "載入中…",
    },
}

_pack_cache: dict[str, dict] = {}


# --------------------------------------------------------------------------
# 语言
# --------------------------------------------------------------------------
def languages() -> list:
    return [dict(item) for item in LANGUAGES]


def is_valid(lang: str) -> bool:
    return str(lang) in _LANG_MAP


def lang_name(lang: str) -> str:
    return _LANG_MAP.get(str(lang), {}).get("name", str(lang))


def default_lang() -> str:
    lang = config_service.get(CONFIG_KEY, DEFAULT_LANG)
    return lang if is_valid(lang) else DEFAULT_LANG


def current(request) -> str:
    lang = request.session.get("lang") if hasattr(request, "session") else None
    return lang if lang and is_valid(lang) else default_lang()


def set_lang(request, lang: str) -> bool:
    if not is_valid(lang):
        return False
    request.session["lang"] = lang
    request.session.modified = True
    return True


def set_default_lang(lang: str) -> None:
    if is_valid(lang):
        config_service.set_value(CONFIG_KEY, lang)


# --------------------------------------------------------------------------
# 语言包
# --------------------------------------------------------------------------
def load_pack(lang: str, force: bool = False) -> dict:
    key = str(lang)
    if key in _pack_cache and not force:
        return _pack_cache[key]
    pack = dict(DEFAULT_PACK.get(key, {}))
    rows = I18nValue.objects.filter(lang=key, table_name=LANG_PACK, business_id=0)
    for row in rows:
        if row.value:
            pack[row.field] = row.value
    _pack_cache[key] = pack
    return pack


def t(key: str, lang: str | None = None, default: str = "") -> str:
    """翻译语言键，未命中时返回 default -> 中文内置包 -> key。"""
    lang = lang or default_lang()
    pack = load_pack(lang)
    if key in pack and pack[key]:
        return pack[key]
    if default:
        return default
    return DEFAULT_PACK.get(DEFAULT_LANG, {}).get(key, key)


def clear_cache() -> None:
    _pack_cache.clear()


# --------------------------------------------------------------------------
# sxo_i18n_value 读写
# --------------------------------------------------------------------------
def save_value(lang: str, table_name: str, business_id: int, field: str, value: str,
               plugins: str = "") -> I18nValue:
    now = now_ts()
    row, created = I18nValue.objects.get_or_create(
        lang=str(lang), table_name=str(table_name), business_id=int(business_id or 0),
        plugins=plugins or "", field=str(field),
        defaults={"value": value or "", "add_time": now, "upd_time": now},
    )
    if not created:
        row.value = value or ""
        row.upd_time = now
        row.save(update_fields=["value", "upd_time"])
    clear_cache()
    return row


def delete_value(value_id: int) -> bool:
    row = I18nValue.objects.filter(id=int(value_id)).first()
    if not row:
        return False
    row.delete()
    clear_cache()
    return True


def business(lang: str, table_name: str, business_id: int, field: str, default: str = "") -> str:
    """业务字段翻译：无记录时返回原文。"""
    row = I18nValue.objects.filter(
        lang=str(lang), table_name=str(table_name), business_id=int(business_id or 0),
        field=str(field), plugins="",
    ).first()
    if row and row.value:
        return row.value
    return default


def business_map(lang: str, table_name: str, ids, field: str) -> dict:
    """批量取业务翻译，返回 {business_id: value}。"""
    ids = [int(i) for i in ids]
    if not ids:
        return {}
    rows = I18nValue.objects.filter(
        lang=str(lang), table_name=str(table_name), business_id__in=ids, field=str(field),
    )
    return {row.business_id: row.value for row in rows if row.value}


def rows(lang: str = "", table_name: str = "", keyword: str = ""):
    qs = I18nValue.objects.all()
    if lang:
        qs = qs.filter(lang=lang)
    if table_name:
        qs = qs.filter(table_name=table_name)
    if keyword:
        from django.db.models import Q

        qs = qs.filter(Q(field__icontains=keyword) | Q(value__icontains=keyword))
    return qs.order_by("table_name", "lang", "business_id", "field")


def table_options() -> list:
    names = list(I18nValue.objects.values_list("table_name", flat=True).distinct())
    for name in (LANG_PACK, "goods", "article", "goods_category"):
        if name not in names:
            names.append(name)
    return sorted(names)


# --------------------------------------------------------------------------
# 初始化
# --------------------------------------------------------------------------
def seed_pack(lang: str, pack: dict | None = None) -> int:
    """写入内置语言包（已存在的不覆盖，避免覆盖运营修改）。"""
    pack = pack or DEFAULT_PACK.get(lang, {})
    count = 0
    for key, value in pack.items():
        if I18nValue.objects.filter(lang=lang, table_name=LANG_PACK, business_id=0, field=key).exists():
            continue
        I18nValue.objects.create(
            lang=lang, table_name=LANG_PACK, business_id=0, plugins="", field=key,
            value=value, add_time=now_ts(), upd_time=now_ts(),
        )
        count += 1
    clear_cache()
    return count


def seed_all() -> int:
    total = 0
    for lang in DEFAULT_PACK:
        total += seed_pack(lang)
    return total


def pack_json(lang: str) -> str:
    """导出语言包（JSON），便于交付给翻译。"""
    return json.dumps(load_pack(lang), ensure_ascii=False, indent=2)
