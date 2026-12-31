"""商品前台视图（原 app/index/controller/Goods.php、Category.php、Search.php、Brand.php）。"""
from __future__ import annotations

import json

from django.http import JsonResponse
from django.shortcuts import render

from apps.goods.models import Brand, GoodsBrowse, GoodsComments
from services import goods as goods_service
from services import user as user_service
from services.common import is_ajax, now_ts, paginate, page_size_default, safe_int


def _goods_page_context(request, queryset, title: str, extra: dict | None = None):
    page_data = paginate(queryset, request.GET.get("page", 1), page_size_default())
    categories = goods_service.category_map()
    cards = [goods_service.goods_card(g, categories) for g in page_data["data"]]

    if is_ajax(request):
        return JsonResponse({"code": 0, "msg": "success", "data": {
            "data": cards,
            "total": page_data["total"],
            "page": page_data["page"],
            "page_total": page_data["page_total"],
            "has_next": page_data["has_next"],
        }}, json_dumps_params={"ensure_ascii": False})

    context = {
        "cards": cards,
        "page_data": page_data,
        "title": title,
        "order_by": request.GET.get("order_by", "default"),
        "keyword": request.GET.get("keyword", ""),
    }
    context.update(extra or {})
    return render(request, "goods_list.html", context)


def category(request, category_id=None):
    raw_id = category_id if category_id is not None else (
        request.GET.get("category_id") or request.GET.get("id")
    )
    # 非法参数容错：忽略非数字分类 id，展示全部商品
    category_id = safe_int(raw_id, 0) or None
    order_by = request.GET.get("order_by", "default")
    categories = goods_service.category_tree(0)

    current = None
    title = "全部商品"
    if category_id:
        from apps.goods.models import GoodsCategory

        current = GoodsCategory.objects.filter(id=category_id).first()
        if not current:
            return render(request, "404.html", status=404)
        title = current.name

    queryset = goods_service.goods_queryset(category_id=category_id, order_by=order_by)
    return _goods_page_context(request, queryset, title, {
        "categories": categories,
        "current_category": current,
        "brands": goods_service.brands()[:12],
    })


def search(request):
    keyword = (request.GET.get("keyword") or request.GET.get("q") or "").strip()
    order_by = request.GET.get("order_by", "default")
    queryset = goods_service.goods_queryset(keyword=keyword, order_by=order_by)
    return _goods_page_context(request, queryset, f"搜索：{keyword}" if keyword else "搜索", {
        "categories": goods_service.category_tree(0),
        "brand_id": request.GET.get("brand_id", ""),
    })


def brand_list(request, brand_id=None):
    raw_id = brand_id if brand_id is not None else request.GET.get("brand_id")
    brand_id = safe_int(raw_id, 0) or None
    order_by = request.GET.get("order_by", "default")
    queryset = goods_service.goods_queryset(brand_id=brand_id, order_by=order_by) if brand_id \
        else goods_service.goods_queryset(order_by=order_by)
    current = Brand.objects.filter(id=brand_id).first() if brand_id else None
    return _goods_page_context(request, queryset, current.name if current else "品牌专区", {
        "brands": goods_service.brands(),
        "current_brand": current,
    })


def detail(request, goods_id):
    data = goods_service.goods_detail(goods_id)
    if not data:
        return render(request, "404.html", status=404)

    goods = data["goods"]
    # 业务数据多语言：优先取 sxo_i18n_value 中当前语言的标题/简介，未翻译则用原文
    from services import i18n as i18n_service

    lang = i18n_service.current(request)
    goods.title = i18n_service.business(lang, "goods", goods.id, "title", goods.title)
    goods.simple_desc = i18n_service.business(lang, "goods", goods.id, "simple_desc", goods.simple_desc)
    # 富文本输出前白名单清洗，阻断 script / on* 事件注入
    from services import richtext as richtext_service

    goods.content_web = richtext_service.clean(goods.content_web)
    # 访问统计：仅登录用户写入浏览记录与访问量，避免匿名流量放大数据库写
    if getattr(request, "shop_user", None):
        GoodsBrowse.objects.create(goods_id=goods.id, user_id=request.shop_user.id,
                                   access_count=1, add_time=now_ts(), upd_time=now_ts())
        goods.access_count = goods.access_count + 1
        goods.save(update_fields=["access_count"])

    is_favor = 0
    if getattr(request, "shop_user", None):
        is_favor = 1 if goods.id in user_service.favor_ids(request.shop_user.id) else 0

    data.update({
        "is_favor": is_favor,
        # 下架商品按原系统逻辑不展示购买入口
        "can_buy": goods.is_shelves == 1,
        "spec_bases_json": json.dumps(data["spec_bases"], ensure_ascii=False),
        "spec_values_json": json.dumps(
            {str(k): v for k, v in data["spec_values"].items()}, ensure_ascii=False
        ),
        "related": goods_service.goods_cards(
            goods_service.goods_queryset(category_id=None, order_by="sales").exclude(id=goods.id), 4
        ),
    })
    return render(request, "goods_detail.html", data)


def comments(request, goods_id):
    queryset = GoodsComments.objects.filter(goods_id=safe_int(goods_id), is_show=1).order_by("-id")
    page_data = paginate(queryset, request.GET.get("page", 1), 10)
    return render(request, "goods_comments.html", {
        "page_data": page_data,
        "comments": page_data["data"],
        "goods_id": goods_id,
    })
