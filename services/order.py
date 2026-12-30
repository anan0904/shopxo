"""订单服务（原 OrderService + BuyService 下单部分）。

覆盖：下单、库存扣减/回滚、状态流转（确认/支付/发货/收货/取消/关闭）、
订单列表与详情、状态历史、消息通知、销量统计。
"""
from __future__ import annotations

import os
import random
import time
from decimal import Decimal

from django.db import transaction
from django.db.models import Count, F, Q

from apps.goods.models import Goods, GoodsSpecBase, Warehouse
from apps.order.models import (
    Order,
    OrderAddress,
    OrderDetail,
    OrderExpress,
    OrderGoodsInventoryLog,
    OrderStatusHistory,
    PayLog,
    PayLogValue,
    Payment,
)
from apps.user.models import Message, User, UserAddress
from services import config as config_service
from services import goods as goods_service
from services.common import fail, now_ts, ok, price_float, safe_int, spec_json, spec_load, spec_text

STATUS_TEXT = {
    0: "待确认",
    1: "待付款",
    2: "待发货",
    3: "待收货",
    4: "已完成",
    5: "已取消",
    6: "已关闭",
}
PAY_STATUS_TEXT = {0: "待支付", 1: "已支付", 2: "已退款", 3: "部分退款"}
SYSTEM_NAME = "系统"
# 未支付订单超时自动关闭（分钟），0 表示关闭该功能
AUTO_CLOSE_MINUTES_DEFAULT = 30


def status_text(status: int) -> str:
    return STATUS_TEXT.get(int(status), "未知状态")


def pay_status_text(status: int) -> str:
    return PAY_STATUS_TEXT.get(int(status), "")


def order_no_create() -> str:
    return time.strftime("%Y%m%d%H%M%S") + "".join(random.choice("0123456789") for _ in range(6))


def default_warehouse_id() -> int:
    warehouse = Warehouse.objects.filter(is_enable=1, is_delete_time=0).order_by("level", "id").first()
    return warehouse.id if warehouse else 0


def is_under_line(payment: Payment | None) -> int:
    if not payment:
        return 0
    return 1 if payment.payment in ["CashPayment", "DeliveryPayment", "ChargePayment"] else 0


def under_line_delivery_need_pay() -> bool:
    """线下支付订单发货前是否必须先确认收款。

    配置 common_under_line_delivery_need_pay：1 必须（门店付款场景推荐），默认 0 不强制（货到付款）。
    """
    value = str(config_service.get("common_under_line_delivery_need_pay", "0")).strip().lower()
    return value in ("1", "true", "on", "yes")


# --------------------------------------------------------------------------
# 状态历史 / 消息
# --------------------------------------------------------------------------
def history_add(order_id: int, original_status, new_status, msg: str = "", creator: int = 0, creator_name: str = "") -> None:
    OrderStatusHistory.objects.create(
        order_id=order_id,
        original_status="" if original_status is None else str(original_status),
        new_status="" if new_status is None else str(new_status),
        msg=msg,
        creator=creator,
        creator_name=creator_name,
        add_time=now_ts(),
    )


def message_add(user_id: int, title: str, detail: str, business_id: int = 0, business_type: str = "order") -> None:
    Message.objects.create(
        user_id=user_id,
        title=title[:60],
        detail=detail,
        business_id=business_id,
        business_type=business_type,
        type=0,
        is_read=0,
        add_time=now_ts(),
    )


# --------------------------------------------------------------------------
# 库存
# --------------------------------------------------------------------------
def inventory_log(order_id: int, detail: OrderDetail, original: int, new: int, order_status: int) -> None:
    OrderGoodsInventoryLog.objects.create(
        order_id=order_id,
        order_detail_id=detail.id,
        goods_id=detail.goods_id,
        order_status=order_status,
        original_inventory=original,
        new_inventory=new,
        add_time=now_ts(),
    )


class InventoryShortage(Exception):
    """库存不足：在事务中抛出以回滚下单/发货。"""


def inventory_deduct(order: Order, opt_type: str = "pay") -> dict:
    """按订单明细扣减（或预占）库存，写入库存变更日志。

    使用「条件更新 + 行锁语义」（inventory__gte 才更新）保证并发下不会超卖；
    同一订单已存在未回滚的库存日志时直接跳过，避免支付/发货重复扣减。
    """
    if config_service.get_int("common_is_deduction_inventory", 1) != 1:
        return ok(msg="未开启库存扣减")
    if OrderGoodsInventoryLog.objects.filter(order_id=order.id, is_rollback=0).exists():
        return ok(msg="库存已预占，无需重复扣减")

    try:
        with transaction.atomic():
            for detail in OrderDetail.objects.filter(order_id=order.id):
                goods = Goods.objects.filter(id=detail.goods_id).first()
                if not goods or goods.is_deduction_inventory != 1:
                    continue
                spec = spec_load(detail.spec)
                base, err = goods_service.spec_base_resolve(goods, spec)
                if err or not base:
                    continue
                need = int(detail.buy_number)
                updated = GoodsSpecBase.objects.filter(
                    id=base["id"], inventory__gte=need
                ).update(inventory=F("inventory") - need)
                if not updated:
                    raise InventoryShortage(f"商品「{goods.title}」库存不足")
                Goods.objects.filter(id=goods.id, inventory__gte=need).update(
                    inventory=F("inventory") - need
                )
                spec_base = GoodsSpecBase.objects.filter(id=base["id"]).first()
                goods.refresh_from_db(fields=["inventory"])
                inventory_log(
                    order.id, detail, spec_base.inventory + need, spec_base.inventory, order.status,
                )
    except InventoryShortage as exc:
        return fail(str(exc))
    return ok(msg="库存扣减成功")


def inventory_rollback(order: Order) -> dict:
    """取消/关闭订单时回滚库存（以未回滚的库存日志为准）。"""
    logs = OrderGoodsInventoryLog.objects.filter(order_id=order.id, is_rollback=0)
    for log in logs:
        detail = OrderDetail.objects.filter(id=log.order_detail_id).first()
        if not detail:
            continue
        goods = Goods.objects.filter(id=log.goods_id).first()
        if goods:
            spec = spec_load(detail.spec)
            base, err = goods_service.spec_base_resolve(goods, spec)
            spec_base = GoodsSpecBase.objects.filter(id=base["id"]).first() if base else None
            if spec_base:
                spec_base.inventory = spec_base.inventory + (log.original_inventory - log.new_inventory)
                spec_base.save(update_fields=["inventory"])
            goods.inventory = goods.inventory + (log.original_inventory - log.new_inventory)
            goods.save(update_fields=["inventory"])
        log.is_rollback = 1
        log.rollback_time = now_ts()
        log.save(update_fields=["is_rollback", "rollback_time"])
    return ok(msg="库存回滚成功")


def sales_count_inc(order: Order, opt_type: str = "pay") -> None:
    rule = config_service.get_int("common_goods_sales_count_inc_rules", 1)
    if rule == 0 and opt_type != "pay":
        return
    if rule == 1 and opt_type != "collect":
        return
    for detail in OrderDetail.objects.filter(order_id=order.id):
        goods = Goods.objects.filter(id=detail.goods_id).first()
        if goods:
            goods.sales_count = goods.sales_count + detail.buy_number
            goods.save(update_fields=["sales_count"])


# --------------------------------------------------------------------------
# 下单
# --------------------------------------------------------------------------
def _address_snapshot(address: UserAddress | None) -> dict:
    if not address:
        return {}
    return {
        "address_id": address.id,
        "alias": address.alias,
        "name": address.name,
        "tel": address.tel,
        "province": address.province,
        "city": address.city,
        "county": address.county,
        "address": address.address,
        "lng": address.lng,
        "lat": address.lat,
    }


def create_order(user: User, items: list, address: UserAddress | None, payment: Payment | None,
                 user_note: str = "", client_type: str = "pc", cart_ids=None) -> dict:
    """创建订单（单订单；原系统按仓库拆单，这里保持同一入口便于扩展）。"""
    if not items:
        return fail("请选择需要购买的商品")

    total_price = round(sum(price_float(i["total_price"]) for i in items), 2)
    buy_count = sum(int(i["stock"]) for i in items)
    payment_id = payment.id if payment else 0
    under_line = is_under_line(payment)
    booking = config_service.get_int("common_order_is_booking", 0) == 1

    if total_price > 0 and not booking and not payment:
        return fail("请选择支付方式")
    if total_price > 0 and payment and not booking:
        status = 1
    elif total_price <= 0:
        status = 2
    else:
        status = 0 if booking else 1

    now = now_ts()
    try:
        with transaction.atomic():
            order = Order.objects.create(
                order_no=order_no_create(),
                user_id=user.id,
                warehouse_id=default_warehouse_id(),
                payment_id=payment_id,
                system_type="default",
                status=status,
                pay_status=0,
                buy_number_count=buy_count,
                increase_price=Decimal("0.00"),
                preferential_price=Decimal("0.00"),
                price=Decimal(str(total_price)),
                total_price=Decimal(str(total_price)),
                pay_price=Decimal("0.00"),
                refund_price=Decimal("0.00"),
                client_type=client_type,
                order_model=0,
                is_under_line=under_line,
                user_note=user_note or "",
                confirm_time=now if status >= 1 else 0,
                add_time=now,
                upd_time=now,
            )

            for item in items:
                detail = OrderDetail.objects.create(
                    user_id=user.id,
                    order_id=order.id,
                    goods_id=item["goods_id"],
                    title=item["title"],
                    images=item["images"],
                    original_price=Decimal(str(item["original_price"])),
                    price=Decimal(str(item["price"])),
                    total_price=Decimal(str(item["total_price"])),
                    spec=spec_json(item["spec"]) if item["spec"] else "",
                    buy_number=item["stock"],
                    inventory_unit=item.get("inventory_unit", ""),
                    add_time=now,
                    upd_time=now,
                )
                # 记录规格快照文本，便于展示（原系统 spec 字段同时用于匹配）
                if item["spec"]:
                    detail.spec_desc = item["spec_text"] or spec_text(spec_json(item["spec"]))
                    detail.save(update_fields=["spec_desc"])

            if address:
                snapshot = _address_snapshot(address)
                OrderAddress.objects.create(
                    order_id=order.id,
                    user_id=user.id,
                    address_id=snapshot["address_id"],
                    alias=snapshot["alias"],
                    name=snapshot["name"],
                    tel=snapshot["tel"],
                    province=snapshot["province"],
                    city=snapshot["city"],
                    county=snapshot["county"],
                    address=snapshot["address"],
                    lng=snapshot["lng"],
                    lat=snapshot["lat"],
                    add_time=now,
                    upd_time=now,
                )

            # 零元订单直接完成支付
            if total_price <= 0:
                order.pay_status = 1
                order.pay_price = Decimal("0.00")
                order.pay_time = now
                order.save(update_fields=["pay_status", "pay_price", "pay_time"])
                history_add(order.id, "", status, "支付成功（0元订单）", 0, SYSTEM_NAME)
            else:
                history_add(order.id, "", status, "创建订单", 0, SYSTEM_NAME)

            # 库存规则：0=下单确认时扣减，1=支付时扣减（这里统一在下单时预占，避免超卖），
            # 2=发货时扣减（发货阶段做条件扣减校验）
            rule = config_service.get_int("common_deduction_inventory_rules", 1)
            if rule in (0, 1) and status in (1, 2):
                result = inventory_deduct(order, "confirm" if rule == 0 else "pay")
                if result["code"] != 0:
                    raise InventoryShortage(result["msg"])

            if cart_ids:
                from apps.cart.models import Cart

                Cart.objects.filter(user_id=user.id, id__in=cart_ids).delete()

            message_add(user.id, "订单提交成功", f"订单号 {order.order_no}，金额 {total_price:.2f} 元", order.id)
            return ok({"order_id": order.id, "order_no": order.order_no, "total_price": total_price,
                       "status": order.status}, "提交成功")
    except InventoryShortage as exc:
        return fail(str(exc))
    except Exception as exc:  # noqa: BLE001
        return fail(f"订单提交失败：{exc}")


# --------------------------------------------------------------------------
# 支付
# --------------------------------------------------------------------------
def order_pay_log_create(user: User, orders: list, payment: Payment, client_type: str = "pc") -> dict:
    total = round(sum(float(o.total_price) for o in orders), 2)
    now = now_ts()
    pay_log = PayLog.objects.create(
        log_no=order_no_create(),
        user_id=user.id,
        system_type="default",
        client_type=client_type,
        business_type="order",
        status=0,
        payment=payment.payment,
        payment_name=payment.name,
        subject=f"订单支付（{len(orders)}笔）",
        total_price=Decimal(str(total)),
        pay_price=Decimal("0.00"),
        add_time=now,
    )
    for order in orders:
        PayLogValue.objects.create(
            pay_log_id=pay_log.id,
            business_id=order.id,
            business_no=order.order_no,
            add_time=now,
        )
    return ok({"log_no": pay_log.log_no, "pay_log_id": pay_log.id, "total_price": total,
               "payment": payment.payment, "payment_name": payment.name})


def order_pay_success(order_ids, payment: Payment | None = None, trade_no: str = "",
                      pay_log: PayLog | None = None) -> dict:
    """支付成功处理（原 OrderService::OrderPayHandle）。"""
    now = now_ts()
    orders = list(Order.objects.filter(id__in=order_ids))
    if not orders:
        return fail("订单不存在")
    # 已取消/已关闭的订单不允许再被回调置为已支付
    if any(o.status in (5, 6) and o.pay_status == 0 for o in orders):
        return fail("订单已取消或关闭，不能支付")

    with transaction.atomic():
        if pay_log:
            pay_log.status = 1
            pay_log.trade_no = trade_no or f"MOCK{trade_no or now}"
            pay_log.pay_price = pay_log.total_price
            pay_log.pay_time = now
            pay_log.save(update_fields=["status", "trade_no", "pay_price", "pay_time"])

        for order in orders:
            if order.pay_status != 0:
                continue
            original_status = order.status
            order.pay_status = 1
            order.pay_price = order.total_price
            order.pay_time = now
            order.upd_time = now
            if order.status <= 1:
                order.status = 2
            if payment:
                order.payment_id = payment.id
                order.is_under_line = is_under_line(payment)
            order.save()

            history_add(order.id, original_status, order.status, "支付成功", 0, SYSTEM_NAME)
            message_add(order.user_id, "订单支付成功", f"订单 {order.order_no} 已支付 {order.total_price} 元", order.id)

            if config_service.get_int("common_deduction_inventory_rules", 1) == 1:
                inventory_deduct(order, "pay")
            sales_count_inc(order, "pay")
    return ok(msg="支付成功")


# --------------------------------------------------------------------------
# 状态操作
# --------------------------------------------------------------------------
def order_cancel(order_id: int, user_id: int | None = None, creator_name: str = "用户") -> dict:
    qs = Order.objects.filter(id=safe_int(order_id))
    if user_id:
        qs = qs.filter(user_id=user_id)
    order = qs.first()
    if not order:
        return fail("订单不存在")
    if order.status not in (0, 1):
        return fail("当前订单状态不可取消")
    if order.pay_status == 1:
        return fail("订单已支付，不可取消")

    with transaction.atomic():
        original = order.status
        order.status = 5
        order.cancel_time = now_ts()
        order.upd_time = now_ts()
        order.save(update_fields=["status", "cancel_time", "upd_time"])
        history_add(order.id, original, 5, "订单取消", 0, creator_name)
        inventory_rollback(order)
        message_add(order.user_id, "订单已取消", f"订单 {order.order_no} 已取消", order.id)
    return ok(msg="订单取消成功")


def order_collect(order_id: int, user_id: int) -> dict:
    order = Order.objects.filter(id=safe_int(order_id), user_id=user_id).first()
    if not order:
        return fail("订单不存在")
    if order.status != 3:
        return fail("当前订单状态不可收货")

    with transaction.atomic():
        order.status = 4
        order.collect_time = now_ts()
        order.upd_time = now_ts()
        order.save(update_fields=["status", "collect_time", "upd_time"])
        history_add(order.id, 3, 4, "确认收货", 0, "用户")
        sales_count_inc(order, "collect")
        message_add(order.user_id, "订单已完成", f"订单 {order.order_no} 已确认收货", order.id)
    return ok(msg="确认收货成功")


def order_confirm(order_id: int, creator_name: str = "管理员") -> dict:
    """待确认 -> 待付款（预约模式/后台确认）。"""
    order = Order.objects.filter(id=safe_int(order_id)).first()
    if not order:
        return fail("订单不存在")
    if order.status != 0:
        return fail("当前订单状态不可确认")
    order.status = 1
    order.confirm_time = now_ts()
    order.upd_time = now_ts()
    order.save(update_fields=["status", "confirm_time", "upd_time"])
    if config_service.get_int("common_deduction_inventory_rules", 1) == 0:
        inventory_deduct(order, "confirm")
    history_add(order.id, 0, 1, "订单确认", 0, creator_name)
    return ok(msg="订单确认成功")


def order_delivery(order_id: int, express_id: int = 0, express_number: str = "", note: str = "",
                   creator_name: str = "管理员") -> dict:
    """待发货 -> 待收货（后台发货）。"""
    order = Order.objects.filter(id=safe_int(order_id)).first()
    if not order:
        return fail("订单不存在")
    if order.status != 2:
        return fail("当前订单状态不可发货")
    if express_number and not express_id:
        return fail("请选择快递公司")
    if order.is_under_line == 1 and order.pay_status == 0 and under_line_delivery_need_pay():
        return fail("线下支付订单尚未确认收款，请先确认收款后再发货（可在站点设置关闭该限制）")

    try:
        with transaction.atomic():
            order.status = 3
            order.delivery_time = now_ts()
            order.upd_time = now_ts()
            order.save(update_fields=["status", "delivery_time", "upd_time"])
            if express_number:
                OrderExpress.objects.create(
                    order_id=order.id,
                    user_id=order.user_id,
                    express_id=int(express_id),
                    express_number=express_number,
                    note=note,
                    add_time=now_ts(),
                )
            if config_service.get_int("common_deduction_inventory_rules", 1) == 2:
                result = inventory_deduct(order, "delivery")
                if result["code"] != 0:
                    raise InventoryShortage(result["msg"])
            history_add(order.id, 2, 3, "订单发货", 0, creator_name)
            message_add(order.user_id, "订单已发货", f"订单 {order.order_no} 已发货", order.id)
    except InventoryShortage as exc:
        return fail(f"发货失败：{exc}")
    return ok(msg="发货成功")


def order_close(order_id: int, creator_name: str = "管理员") -> dict:
    order = Order.objects.filter(id=safe_int(order_id)).first()
    if not order:
        return fail("订单不存在")
    if order.status in (4, 5, 6):
        return fail("当前订单状态不可关闭")
    # 已支付订单必须走退款：全额退款后由售后退款流程自动关闭，避免只关单不退款
    if order.pay_status in (1, 3):
        return fail("订单已支付，请通过售后/退款流程处理（全额退款后系统自动关闭订单）")
    with transaction.atomic():
        original = order.status
        order.status = 6
        order.close_time = now_ts()
        order.upd_time = now_ts()
        order.save(update_fields=["status", "close_time", "upd_time"])
        history_add(order.id, original, 6, "订单关闭", 0, creator_name)
        inventory_rollback(order)
        message_add(order.user_id, "订单已关闭", f"订单 {order.order_no} 已关闭", order.id)
    return ok(msg="订单关闭成功")


# --------------------------------------------------------------------------
# 超时未支付自动关闭（释放预占库存）
# --------------------------------------------------------------------------
def auto_close_minutes() -> int:
    """超时关单分钟数：优先环境变量，其次站点配置，<=0 表示不启用。"""
    env = os.environ.get("SHOPXO_ORDER_AUTO_CLOSE_MINUTES", "").strip()
    if env:
        return max(0, safe_int(env, AUTO_CLOSE_MINUTES_DEFAULT))
    return max(0, config_service.get_int("common_order_auto_close_time", AUTO_CLOSE_MINUTES_DEFAULT))


def _close_order_pay_logs(order_id: int) -> int:
    """关闭订单关联的未支付支付日志，避免关单后收银台仍可打开/回调。"""
    log_ids = list(
        PayLogValue.objects.filter(business_id=order_id).values_list("pay_log_id", flat=True)
    )
    if not log_ids:
        return 0
    return PayLog.objects.filter(id__in=log_ids, status=0).update(status=2)


def _auto_close_one(order: Order, minutes: int) -> dict:
    """关闭单笔超时订单：条件更新状态、回滚预占库存、写日志与站内消息。"""
    now = now_ts()
    original_status = order.status
    with transaction.atomic():
        updated = Order.objects.filter(
            id=order.id, status=1, pay_status=0
        ).update(status=6, close_time=now, upd_time=now)
        if not updated:
            return fail("订单状态已变化")
        order.refresh_from_db()
        history_add(order.id, original_status, 6, f"超时 {minutes} 分钟未支付，系统自动关闭", 0, SYSTEM_NAME)
        inventory_rollback(order)
        _close_order_pay_logs(order.id)
        message_add(
            order.user_id, "订单已自动关闭",
            f"订单 {order.order_no} 超过 {minutes} 分钟未支付，已自动关闭并释放库存", order.id,
        )
    return ok({"order_id": order.id})


def order_auto_close(timeout_minutes: int | None = None, limit: int = 200) -> dict:
    """批量关闭超时未支付订单（供管理命令/定时任务调用）。"""
    minutes = auto_close_minutes() if timeout_minutes is None else safe_int(timeout_minutes, 0)
    if minutes <= 0:
        return ok({"closed": 0, "order_ids": []}, "未启用订单超时自动关闭")

    deadline = now_ts() - minutes * 60
    candidates = (
        # 仅处理「待付款」订单；待确认（status=0）订单未进入支付环节，不参与超时关单
        Order.objects.filter(status=1, pay_status=0, add_time__lte=deadline)
        .exclude(is_under_line=1)  # 线下支付订单等待商家收款，不做超时关闭
        .order_by("id")[:max(1, limit)]
    )
    closed, skipped = [], []
    for order in candidates:
        ret = _auto_close_one(order, minutes)
        if ret["code"] == 0:
            closed.append(order.id)
        else:
            skipped.append(order.id)
    return ok({
        "closed": len(closed),
        "order_ids": closed,
        "skipped": skipped,
        "timeout_minutes": minutes,
    }, f"已自动关闭 {len(closed)} 笔超时未支付订单")


def order_delete(order_id: int, user_id: int) -> dict:
    order = Order.objects.filter(id=safe_int(order_id), user_id=user_id).first()
    if not order:
        return fail("订单不存在")
    if order.status not in (4, 5, 6):
        return fail("当前订单状态不可删除")
    order.user_is_delete_time = now_ts()
    order.save(update_fields=["user_is_delete_time"])
    return ok(msg="删除成功")


def under_line_pay_confirm(order_id: int, creator_name: str = "管理员") -> dict:
    """后台确认线下支付收款。"""
    order = Order.objects.filter(id=safe_int(order_id)).first()
    if not order:
        return fail("订单不存在")
    if order.pay_status == 1:
        return fail("订单已支付")
    return order_pay_success([order.id], None, trade_no=f"OFFLINE{now_ts()}")


# --------------------------------------------------------------------------
# 查询
# --------------------------------------------------------------------------
def order_queryset(user_id: int | None = None, status=None, keyword: str = "", pay_status=None):
    qs = Order.objects.all()
    if user_id is not None:
        qs = qs.filter(user_id=user_id, user_is_delete_time=0)
    else:
        qs = qs.filter(is_delete_time=0)
    if status not in (None, "", "all"):
        status_value = safe_int(status, -1)
        qs = qs.filter(status=status_value) if status_value >= 0 else qs.none()
    if pay_status not in (None, ""):
        pay_value = safe_int(pay_status, -1)
        qs = qs.filter(pay_status=pay_value) if pay_value >= 0 else qs.none()
    if keyword:
        qs = qs.filter(Q(order_no__icontains=keyword) | Q(user_note__icontains=keyword))
    return qs.order_by("-id")


def order_detail_data(order: Order) -> dict:
    details = list(OrderDetail.objects.filter(order_id=order.id).order_by("id"))
    address = OrderAddress.objects.filter(order_id=order.id).first()
    express = OrderExpress.objects.filter(order_id=order.id).order_by("-id").first()
    history = list(OrderStatusHistory.objects.filter(order_id=order.id).order_by("id"))
    items = []
    for detail in details:
        items.append({
            "id": detail.id,
            "goods_id": detail.goods_id,
            "title": detail.title,
            "images": detail.images or "/static/images/goods-placeholder.svg",
            "price": float(detail.price),
            "original_price": float(detail.original_price),
            "buy_number": detail.buy_number,
            "total_price": float(detail.total_price),
            "spec": spec_load(detail.spec),
            "spec_text": spec_text(detail.spec) or detail.spec_desc,
            "inventory_unit": detail.inventory_unit,
        })
    payment = Payment.objects.filter(id=order.payment_id).first() if order.payment_id else None
    return {
        "order": order,
        "items": items,
        "address": address,
        "express": express,
        "history": history,
        "payment": payment,
        "status_text": status_text(order.status),
        "pay_status_text": pay_status_text(order.pay_status),
        "can_cancel": order.status in (0, 1) and order.pay_status == 0,
        "can_pay": order.pay_status == 0 and order.status in (0, 1),
        "can_collect": order.status == 3,
        "can_delete": order.status in (4, 5, 6),
        "can_comment": order.status == 4 and order.user_is_comments == 0,
    }


def order_summary(order: Order) -> dict:
    first = OrderDetail.objects.filter(order_id=order.id).order_by("id").first()
    count = OrderDetail.objects.filter(order_id=order.id).count()
    return {
        "id": order.id,
        "order_no": order.order_no,
        "status": order.status,
        "status_text": status_text(order.status),
        "pay_status": order.pay_status,
        "total_price": float(order.total_price),
        "buy_number_count": order.buy_number_count,
        "add_time": order.add_time,
        "is_under_line": order.is_under_line,
        "title": first.title if first else "",
        "images": (first.images if first else "") or "/static/images/goods-placeholder.svg",
        "goods_count": count,
    }


def order_status_counts(user_id: int) -> dict:
    counts = {0: 0, 1: 0, 2: 0, 3: 0, 4: 0, 5: 0, 6: 0}
    for row in Order.objects.filter(user_id=user_id, user_is_delete_time=0).values("status").annotate(n=Count("id")):
        counts[int(row["status"])] = row["n"]
    return counts
