"""商品服务（原 GoodsService / GoodsCategoryService / BrandService 的核心子集）。

包含：分类树、商品列表筛选、商品详情（相册/规格/参数/评价）、规格基础值匹配。
"""
from __future__ import annotations

import json
from decimal import Decimal

from django.db.models import Q

from apps.goods.models import (
    Brand,
    Goods,
    GoodsCategory,
    GoodsCategoryJoin,
    GoodsComments,
    GoodsParams,
    GoodsPhoto,
    GoodsSpecBase,
    GoodsSpecType,
    GoodsSpecValue,
)
from services.common import attachment_url, price_float, safe_decimal, safe_int, spec_load

SORT_MAP = {
    "default": ("-sort_level", "-id"),
    "sales": ("-sales_count", "-id"),
    "access": ("-access_count", "-id"),
    "price": ("min_price", "-id"),
    "price_desc": ("-min_price", "-id"),
    "new": ("-id",),
}


# --------------------------------------------------------------------------
# 分类
# --------------------------------------------------------------------------
def category_queryset(enabled_only: bool = True):
    qs = GoodsCategory.objects.all()
    if enabled_only:
        qs = qs.filter(is_enable=1)
    return qs.order_by("sort", "id")


def category_map() -> dict:
    return {c.id: c for c in category_queryset()}


def category_tree(root_pid: int = 0, enabled_only: bool = True) -> list:
    """返回多层分类树：[{...category, children: [...]}]。"""
    categories = list(category_queryset(enabled_only))
    children: dict[int, list] = {}
    for c in categories:
        children.setdefault(c.pid, []).append(c)

    def build(pid, depth=0, max_depth=3):
        nodes = []
        for c in children.get(pid, []):
            node = {"category": c, "children": build(c.id, depth + 1, max_depth)}
            nodes.append(node)
        return nodes

    return build(root_pid)


def category_ids_with_children(category_id: int) -> list:
    ids = [safe_int(category_id)]
    pending = [safe_int(category_id)]
    all_rows = list(GoodsCategory.objects.values_list("id", "pid"))
    while pending:
        current = pending.pop()
        for cid, pid in all_rows:
            if pid == current and cid not in ids:
                ids.append(cid)
                pending.append(cid)
    return ids


def category_goods_ids(category_id: int) -> list:
    return list(
        GoodsCategoryJoin.objects.filter(category_id__in=category_ids_with_children(category_id))
        .values_list("goods_id", flat=True)
        .distinct()
    )


# --------------------------------------------------------------------------
# 商品列表
# --------------------------------------------------------------------------
def goods_queryset(
    category_id=None,
    brand_id=None,
    keyword: str = "",
    min_price=None,
    max_price=None,
    order_by: str = "default",
    only_shelves: bool = True,
):
    qs = Goods.objects.filter(is_delete_time=0)
    if only_shelves:
        qs = qs.filter(is_shelves=1)
    category_id = safe_int(category_id, 0)
    if category_id:
        goods_ids = category_goods_ids(category_id)
        qs = qs.filter(id__in=goods_ids)
    brand_id = safe_int(brand_id, 0)
    if brand_id:
        qs = qs.filter(brand_id=brand_id)
    if keyword:
        qs = qs.filter(
            Q(title__icontains=keyword)
            | Q(simple_desc__icontains=keyword)
            | Q(seo_keywords__icontains=keyword)
            | Q(model__icontains=keyword)
        )
    min_value = safe_decimal(min_price)
    if min_value is not None:
        qs = qs.filter(min_price__gte=min_value)
    max_value = safe_decimal(max_price)
    if max_value is not None:
        qs = qs.filter(min_price__lte=max_value)
    return qs.order_by(*SORT_MAP.get(order_by or "default", SORT_MAP["default"]))


def goods_card(goods: Goods, categories: dict | None = None) -> dict:
    """列表项展示数据（价格展示、图片、分类名）。"""
    categories = categories if categories is not None else category_map()
    category_names = []
    for join in GoodsCategoryJoin.objects.filter(goods_id=goods.id)[:3]:
        category = categories.get(join.category_id)
        if category:
            category_names.append(category.name)
    return {
        "id": goods.id,
        "title": goods.title,
        "simple_desc": goods.simple_desc,
        "images": attachment_url(goods.images),
        "price": goods.price or f"{goods.min_price:.2f}",
        "original_price": goods.original_price or "",
        "min_price": price_float(goods.min_price),
        "sales_count": goods.sales_count,
        "access_count": goods.access_count,
        "inventory": goods.inventory,
        "is_shelves": goods.is_shelves,
        "brand_id": goods.brand_id,
        "category_names": category_names,
    }


def goods_cards(queryset, limit: int | None = None) -> list:
    categories = category_map()
    rows = queryset[:limit] if limit else queryset
    return [goods_card(g, categories) for g in rows]


def recommend_goods(limit: int = 8) -> list:
    return goods_cards(goods_queryset(order_by="default"), limit)


def new_goods(limit: int = 8) -> list:
    return goods_cards(goods_queryset(order_by="new"), limit)


def hot_goods(limit: int = 8) -> list:
    return goods_cards(goods_queryset(order_by="sales"), limit)


def goods_by_ids(ids) -> dict:
    if not ids:
        return {}
    return {g.id: g for g in Goods.objects.filter(id__in=ids, is_delete_time=0)}


# --------------------------------------------------------------------------
# 商品详情
# --------------------------------------------------------------------------
def spec_types(goods_id: int) -> list:
    """规格类型与可选值，值形如 [{'name': '白色', 'images': ''}]。"""
    result = []
    for row in GoodsSpecType.objects.filter(goods_id=goods_id).order_by("id"):
        try:
            values = json.loads(row.value) if row.value else []
        except (TypeError, ValueError):
            values = []
        result.append({
            "name": row.name,
            "values": [
                {"name": v.get("name", ""), "images": attachment_url(v.get("images", ""))}
                for v in values if isinstance(v, dict) and v.get("name")
            ],
        })
    return result


def goods_detail(goods_id: int) -> dict | None:
    goods = Goods.objects.filter(id=safe_int(goods_id), is_delete_time=0).first()
    if not goods:
        return None
    # 富文本在服务层统一清洗，页面与 API 共用同一份安全内容
    from services import richtext as richtext_service

    goods.content_web = richtext_service.clean(goods.content_web)

    photos = [attachment_url(p.images) for p in GoodsPhoto.objects.filter(goods_id=goods.id, is_show=1).order_by("sort", "id")]
    images = [attachment_url(goods.images)] if goods.images else []
    for p in photos:
        if p and p not in images:
            images.append(p)

    params = [
        {"name": p.name, "value": p.value}
        for p in GoodsParams.objects.filter(goods_id=goods.id, scope__in=[0, 1]).order_by("id")
    ]
    brand = Brand.objects.filter(id=goods.brand_id).first()
    categories = [
        c for c in (category_map().get(j.category_id) for j in GoodsCategoryJoin.objects.filter(goods_id=goods.id))
        if c
    ]
    spec_base_qs = GoodsSpecBase.objects.filter(goods_id=goods.id).order_by("id")
    base_list = [
        {
            "id": b.id,
            "price": price_float(b.price),
            "original_price": price_float(b.original_price),
            "inventory": b.inventory,
            "buy_min_number": b.buy_min_number or goods.buy_min_number or 1,
            "buy_max_number": b.buy_max_number or goods.buy_max_number or 0,
            "inventory_unit": b.inventory_unit or goods.inventory_unit,
            "weight": str(b.weight),
            "coding": b.coding,
            "barcode": b.barcode,
        }
        for b in spec_base_qs
    ]
    # 规格组合 -> 基础值 id，便于前端选择后即时切换价格库存
    spec_index = {}
    for value in GoodsSpecValue.objects.filter(goods_id=goods.id).order_by("id"):
        if not value.value:
            continue
        spec_index.setdefault(value.goods_spec_base_id, []).append(value.value)

    comments = list(
        GoodsComments.objects.filter(goods_id=goods.id, is_show=1).order_by("-id")[:5]
    )
    comment_list = [
        {
            "content": c.content,
            "rating": c.rating,
            "add_time": c.add_time,
            "reply": c.reply,
        }
        for c in comments
    ]

    return {
        "goods": goods,
        "images": images or ["/static/images/goods-placeholder.svg"],
        "photos": photos,
        "spec_types": spec_types(goods.id),
        "spec_bases": base_list,
        "spec_values": spec_index,
        "params": params,
        "brand": brand,
        "categories": categories,
        "comments": comment_list,
        "comment_total": GoodsComments.objects.filter(goods_id=goods.id, is_show=1).count(),
        "min_number": goods.buy_min_number or 1,
        "max_number": goods.buy_max_number or 0,
        "spec_text": goods.spec_desc,
    }


def spec_base_resolve(goods: Goods, spec: list) -> tuple[dict | None, str]:
    """按规格值组合解析规格基础值（价格/库存）。

    对应原系统 GoodsService::GoodsSpecDetail：多规格商品必须命中组合，
    单规格商品直接取默认规格基础值。
    """
    bases = list(GoodsSpecBase.objects.filter(goods_id=goods.id).order_by("id"))
    if not bases:
        return None, "商品规格数据不存在"

    values = [str(item.get("value", "")).strip() for item in spec if isinstance(item, dict)]
    values = [v for v in values if v]

    if not values:
        if goods.is_exist_many_spec == 1:
            return None, "请选择商品规格"
        base = bases[0]
        return {
            "id": base.id,
            "price": price_float(base.price),
            "original_price": price_float(base.original_price),
            "inventory": base.inventory,
            "buy_min_number": base.buy_min_number or goods.buy_min_number or 1,
            "buy_max_number": base.buy_max_number or goods.buy_max_number or 0,
            "weight": str(base.weight),
            "volume": str(base.volume),
            "coding": base.coding,
            "barcode": base.barcode,
            "inventory_unit": base.inventory_unit or goods.inventory_unit,
        }, ""

    if goods.is_exist_many_spec != 1:
        return None, "该商品不支持选择规格"

    candidate_ids = None
    for value in values:
        ids = set(
            GoodsSpecValue.objects.filter(goods_id=goods.id, value=value)
            .values_list("goods_spec_base_id", flat=True)
        )
        candidate_ids = ids if candidate_ids is None else candidate_ids & ids
    candidate_ids = candidate_ids or set()

    if not candidate_ids:
        return None, "商品规格不存在"

    matched = None
    for base_id in candidate_ids:
        base_values = list(
            GoodsSpecValue.objects.filter(goods_spec_base_id=base_id).values_list("value", flat=True)
        )
        if sorted(base_values) == sorted(values):
            matched = base_id
            break
    if matched is None:
        return None, "商品规格不存在"

    base = GoodsSpecBase.objects.filter(id=matched).first()
    if not base:
        return None, "商品规格不存在"
    return {
        "id": base.id,
        "price": price_float(base.price),
        "original_price": price_float(base.original_price),
        "inventory": base.inventory,
        "buy_min_number": base.buy_min_number or goods.buy_min_number or 1,
        "buy_max_number": base.buy_max_number or goods.buy_max_number or 0,
        "weight": str(base.weight),
        "volume": str(base.volume),
        "coding": base.coding,
        "barcode": base.barcode,
        "inventory_unit": base.inventory_unit or goods.inventory_unit,
    }, ""


def spec_base_by_id(goods_id: int, base_id: int) -> GoodsSpecBase | None:
    return GoodsSpecBase.objects.filter(goods_id=goods_id, id=base_id).first()


def spec_images(goods_id: int, spec: list) -> str:
    """按已选规格取规格图（原 BuyService::BuyGoodsSpecImages）。"""
    mapping = {}
    for row in GoodsSpecType.objects.filter(goods_id=goods_id):
        try:
            values = json.loads(row.value) if row.value else []
        except (TypeError, ValueError):
            continue
        for value in values:
            if isinstance(value, dict) and value.get("images"):
                mapping[(row.name, value.get("name"))] = value["images"]
    for item in spec:
        if not isinstance(item, dict):
            continue
        image = mapping.get((item.get("type"), item.get("value")))
        if image:
            return attachment_url(image)
    return ""


def brands(enabled_only: bool = True) -> list:
    qs = Brand.objects.all()
    if enabled_only:
        qs = qs.filter(is_enable=1)
    return list(qs.order_by("sort", "id"))
