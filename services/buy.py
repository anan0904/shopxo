"""下单确认服务（原 BuyService::BuyGoods / BuyCart / BuyGoodsHandle）。

职责：把「立即购买」或「购物车结算」统一成下单商品清单，
重新按规格基础值计算价格与库存，并给出确认页所需的地址、支付方式数据。
"""
from __future__ import annotations

from apps.cart.models import Cart
from apps.goods.models import Goods
from apps.order.models import Payment
from apps.user.models import UserAddress
from services import cart as cart_service
from services import goods as goods_service
from services.common import fail, ok, price_float, safe_int, spec_json, spec_load, spec_text

SESSION_BUY_KEY = "buy_data"


def payment_list() -> list:
    return list(Payment.objects.filter(is_enable=1).order_by("sort", "id"))


def address_list(user_id: int) -> list:
    return list(UserAddress.objects.filter(user_id=user_id).order_by("-is_default", "-id"))


def _build_item(goods: Goods, spec: list, stock: int) -> tuple[dict | None, str]:
    if goods.is_delete_time:
        return None, f"商品已删除[{goods.title}]"
    if goods.is_shelves != 1:
        return None, f"商品已下架[{goods.title}]"

    try:
        stock = int(stock)
    except (TypeError, ValueError):
        stock = 0
    if stock < 1:
        return None, f"购买数量有误[{goods.title}]"

    base, err = goods_service.spec_base_resolve(goods, spec)
    if err:
        return None, f"{err}[{goods.title}]"
    if base["inventory"] < stock:
        return None, f"库存不足[{goods.title}]"

    min_number = base["buy_min_number"] or 1
    if stock < min_number:
        return None, f"购买数量不能小于{min_number}[{goods.title}]"
    if base["buy_max_number"] and stock > base["buy_max_number"]:
        return None, f"购买数量不能大于{base['buy_max_number']}[{goods.title}]"

    images = goods_service.spec_images(goods.id, spec) or goods.images
    price = base["price"]
    return {
        "goods_id": goods.id,
        "title": goods.title,
        "images": images or "/static/images/goods-placeholder.svg",
        "price": price,
        "original_price": base["original_price"],
        "stock": stock,
        "spec": spec,
        "spec_text": spec_text(spec_json(spec)) if spec else "",
        "total_price": round(price * stock, 2),
        "inventory_unit": base["inventory_unit"],
        "buy_min_number": min_number,
        "buy_max_number": base["buy_max_number"],
    }, ""


def from_goods(goods_id: int, spec, stock: int) -> dict:
    goods = Goods.objects.filter(id=safe_int(goods_id)).first()
    if not goods:
        return fail("商品不存在")
    spec = spec if isinstance(spec, list) else spec_load(spec)
    item, err = _build_item(goods, spec, stock)
    if err:
        return fail(err)
    return ok({"items": [item], "buy_type": "goods"})


def from_cart(user_id: int, ids) -> dict:
    if isinstance(ids, str):
        ids = [i for i in ids.split(",") if i.strip().isdigit()]
    ids = [int(i) for i in ids or []]
    if not ids:
        return fail("请选择要结算的商品")

    rows = list(Cart.objects.filter(user_id=user_id, id__in=ids))
    if not rows:
        return fail("购物车数据不存在")
    goods_map = goods_service.goods_by_ids([r.goods_id for r in rows])

    items = []
    for row in rows:
        goods = goods_map.get(row.goods_id)
        if not goods:
            return fail(f"商品不存在[{row.title}]")
        item, err = _build_item(goods, spec_load(row.spec), row.stock)
        if err:
            return fail(err)
        item["cart_id"] = row.id
        items.append(item)
    return ok({"items": items, "buy_type": "cart", "cart_ids": ids})


def summary(items: list) -> dict:
    total = round(sum(i["total_price"] for i in items), 2)
    return {
        "items": items,
        "goods_count": len(items),
        "buy_count": sum(i["stock"] for i in items),
        "total_price": total,
        "actual_price": total,
        "preferential_price": 0.0,
    }


def save_buy_data(request, data: dict) -> None:
    request.session[SESSION_BUY_KEY] = data
    request.session.modified = True


def read_buy_data(request) -> dict:
    return request.session.get(SESSION_BUY_KEY) or {}


def clear_buy_data(request) -> None:
    request.session.pop(SESSION_BUY_KEY, None)


def confirm_context(request, user) -> dict:
    """确认页上下文：商品清单 + 地址 + 支付方式 + 汇总。"""
    data = read_buy_data(request)
    items = data.get("items") or []
    addresses = address_list(user.id)
    payments = payment_list()
    default_address = addresses[0] if addresses else None
    return {
        "buy_data": data,
        "items": items,
        "summary": summary(items),
        "addresses": addresses,
        "default_address": default_address,
        "payments": payments,
        "price_total": price_float(summary(items)["total_price"]) if items else 0.0,
    }
