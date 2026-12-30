"""购物车服务（原 GoodsCartService）。

规则与原系统保持一致：
- 仅上架、未删除商品可加入购物车；
- 同商品同规格累加数量，受库存与限购数量约束；
- 购物车保存商品价格快照，结算时以规格基础价为准重新校验。
"""
from __future__ import annotations

from apps.cart.models import Cart
from apps.goods.models import Goods
from services import goods as goods_service
from services.common import now_ts, price_float, safe_int, spec_json, spec_load, spec_text


def cart_queryset(user_id: int):
    return Cart.objects.filter(user_id=user_id).order_by("-id")


def cart_total(user_id: int) -> int:
    return Cart.objects.filter(user_id=user_id).count()


def cart_count_total(user_id: int) -> int:
    return sum(Cart.objects.filter(user_id=user_id).values_list("stock", flat=True)) if user_id else 0


def cart_list(user_id: int) -> list:
    """购物车列表，附带商品实时状态（是否下架/库存不足）。"""
    rows = list(cart_queryset(user_id))
    goods_map = goods_service.goods_by_ids([r.goods_id for r in rows])
    result = []
    for row in rows:
        goods = goods_map.get(row.goods_id)
        item = {
            "id": row.id,
            "goods_id": row.goods_id,
            "title": row.title,
            "images": row.images or "/static/images/goods-placeholder.svg",
            "price": price_float(row.price),
            "original_price": price_float(row.original_price),
            "stock": row.stock,
            "spec": spec_load(row.spec),
            "spec_text": spec_text(row.spec),
            "total_price": round(price_float(row.price) * row.stock, 2),
            "is_invalid": 0,
            "invalid_reason": "",
            "inventory": 0,
        }
        if not goods:
            item["is_invalid"] = 1
            item["invalid_reason"] = "商品已删除"
        elif goods.is_shelves != 1:
            item["is_invalid"] = 1
            item["invalid_reason"] = "商品已下架"
        else:
            base, err = goods_service.spec_base_resolve(goods, item["spec"])
            if err:
                item["is_invalid"] = 1
                item["invalid_reason"] = err
            else:
                item["inventory"] = base["inventory"]
                item["price"] = base["price"]
                item["original_price"] = base["original_price"]
                item["total_price"] = round(base["price"] * row.stock, 2)
                if base["inventory"] < row.stock:
                    item["is_invalid"] = 1
                    item["invalid_reason"] = "库存不足"
        result.append(item)
    return result


def cart_summary(user_id: int, ids=None) -> dict:
    items = cart_list(user_id)
    if ids:
        items = [i for i in items if i["id"] in ids]
    valid = [i for i in items if not i["is_invalid"]]
    return {
        "items": items,
        "count": sum(i["stock"] for i in valid),
        "total_price": round(sum(i["total_price"] for i in valid), 2),
    }


def save(user_id: int, goods_id: int, stock: int = 1, spec=None) -> dict:
    from services.common import safe_int,  fail, ok

    try:
        stock = int(stock)
    except (TypeError, ValueError):
        stock = 0
    if stock < 1:
        return fail("购买数量不能小于1")

    goods = Goods.objects.filter(id=safe_int(goods_id), is_shelves=1, is_delete_time=0).first()
    if not goods:
        return fail("商品不存在或已下架", -2)

    spec = spec_load(spec) if not isinstance(spec, list) else spec
    base, err = goods_service.spec_base_resolve(goods, spec)
    if err:
        return fail(err)

    images = goods_service.spec_images(goods.id, spec) or goods.images
    buy_max_number = base["buy_max_number"]
    if buy_max_number and stock > buy_max_number:
        stock = buy_max_number
    if stock > base["inventory"]:
        return fail("库存不足")

    spec_data = spec_json(spec) if spec else ""
    row = Cart.objects.filter(user_id=user_id, goods_id=goods.id, spec=spec_data).first()
    if row is None:
        Cart.objects.create(
            user_id=user_id,
            goods_id=goods.id,
            title=goods.title,
            images=images,
            original_price=base["original_price"],
            price=base["price"],
            stock=stock,
            spec=spec_data,
            add_time=now_ts(),
        )
        return ok({"cart_total": cart_total(user_id)}, "加入购物车成功")

    if row.stock >= base["inventory"]:
        return fail(f"购物车数量已达库存上限({row.stock}>{base['inventory']})")
    if buy_max_number and row.stock >= buy_max_number:
        return fail(f"购物车数量已达限购上限({row.stock}>{buy_max_number})")

    row.stock = row.stock + stock
    if row.stock > base["inventory"]:
        row.stock = base["inventory"]
    if buy_max_number and row.stock > buy_max_number:
        row.stock = buy_max_number
    row.price = base["price"]
    row.original_price = base["original_price"]
    row.upd_time = now_ts()
    row.save(update_fields=["stock", "price", "original_price", "upd_time"])
    return ok({"cart_total": cart_total(user_id)}, "加入购物车成功")


def update_stock(user_id: int, cart_id: int, stock: int) -> dict:
    from services.common import safe_int,  fail, ok

    row = Cart.objects.filter(id=safe_int(cart_id), user_id=user_id).first()
    if not row:
        return fail("购物车数据不存在")
    try:
        stock = int(stock)
    except (TypeError, ValueError):
        return fail("购买数量有误")
    if stock < 1:
        return fail("购买数量不能小于1")

    goods = Goods.objects.filter(id=row.goods_id, is_shelves=1, is_delete_time=0).first()
    if not goods:
        return fail("商品不存在或已下架")
    base, err = goods_service.spec_base_resolve(goods, spec_load(row.spec))
    if err:
        return fail(err)
    if stock > base["inventory"]:
        return fail("库存不足")
    if base["buy_max_number"] and stock > base["buy_max_number"]:
        return fail("超过限购数量")

    row.stock = stock
    row.price = base["price"]
    row.original_price = base["original_price"]
    row.upd_time = now_ts()
    row.save(update_fields=["stock", "price", "original_price", "upd_time"])
    return ok({"stock": stock, "total_price": round(base["price"] * stock, 2)}, "更新成功")


def delete(user_id: int, ids) -> dict:
    from services.common import safe_int,  fail, ok

    if isinstance(ids, str):
        ids = [i for i in ids.split(",") if i.strip().isdigit()]
    ids = [int(i) for i in ids or []]
    if not ids:
        return fail("请选择要删除的数据")
    Cart.objects.filter(user_id=user_id, id__in=ids).delete()
    return ok({"cart_total": cart_total(user_id)}, "删除成功")
