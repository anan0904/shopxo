"""售后/退款服务（原 app/index/controller/OrderAftersale.php + OrderService 退款逻辑）。

工单流转（对应 sxo_order_aftersale.status）：
    0 待确认  —— 用户提交申请
    1 待退货  —— 后台同意「退货退款」，等待用户寄回
    2 待审核  —— 用户填写退货快递，等待后台确认收货
    3 已完成  —— 后台确认收货并退款（写入 sxo_refund_log）
    4 已拒绝  —— 后台拒绝，记录拒绝原因
    5 已取消  —— 用户取消申请

规则：
    - 仅已支付订单可申请；订单状态需为待发货/待收货/已完成之一；
    - 申请时限由配置 common_aftersale_time（天）控制，从支付/发货/收货时间起算；
    - 退款数量不能超过该订单明细可退数量（扣除已申请/已退部分）；
    - 退款金额按明细单价 × 数量计算，退款后回写订单 refund_price / pay_status。
"""
from __future__ import annotations

import json

from django.db import transaction
from django.db.models import Sum

from apps.order.models import (
    Order,
    OrderAftersale,
    OrderAftersaleStatusHistory,
    OrderDetail,
    PayLog,
    PayLogValue,
    Payment,
    RefundLog,
)
from services import config as config_service
from services import order as order_service
from services import pay as pay_service
from services.common import fail, now_ts, ok, price_float, safe_int, to_decimal

STATUS_TEXT = {
    0: "待确认",
    1: "待退货",
    2: "待审核",
    3: "已完成",
    4: "已拒绝",
    5: "已取消",
}
TYPE_TEXT = {0: "仅退款", 1: "退货退款"}
REFUNDMENT_TEXT = {0: "原路退回", 1: "退至钱包", 2: "手动处理"}
ACTIVE_STATUS = (0, 1, 2)

REASONS = ["商品质量问题", "商品与描述不符", "发错货/漏发", "不喜欢/不想要", "物流问题", "其他原因"]


def status_text(status: int) -> str:
    return STATUS_TEXT.get(int(status), "未知状态")


def type_text(biz_type: int) -> str:
    return TYPE_TEXT.get(int(biz_type), "")


def time_limit_days() -> int:
    value = config_service.get_int("common_aftersale_time", 15)
    return value if value > 0 else 15


def _history(aftersale: OrderAftersale, original, new, msg: str, creator: int = 0,
             creator_name: str = "系统") -> None:
    OrderAftersaleStatusHistory.objects.create(
        order_aftersale_id=aftersale.id,
        original_status="" if original is None else str(original),
        new_status="" if new is None else str(new),
        msg=msg,
        creator=creator,
        creator_name=creator_name,
        add_time=now_ts(),
    )


def _refunded_number(detail_id: int) -> int:
    """该订单明细已申请（未拒绝/未取消）的退款数量。"""
    total = OrderAftersale.objects.filter(
        order_detail_id=int(detail_id), status__in=ACTIVE_STATUS + (3,)
    ).aggregate(total=Sum("number"))["total"]
    return int(total or 0)


def can_apply(order: Order) -> tuple[bool, str]:
    # 部分退款（pay_status=3）的订单仍可对剩余商品继续申请
    if order.pay_status not in (1, 3):
        return False, "订单未支付或已全额退款，不能申请售后"
    if order.status not in (2, 3, 4):
        return False, "当前订单状态不支持售后申请"
    base = order.collect_time or order.delivery_time or order.pay_time or order.add_time
    limit = time_limit_days() * 86400
    if base and now_ts() - int(base) > limit:
        return False, f"已超过售后申请期限（{time_limit_days()} 天）"
    return True, ""


def apply(user, order_detail_id, biz_type: int, number: int, reason: str, msg: str = "",
          images: str = "", refundment: int = 0) -> dict:
    detail = OrderDetail.objects.filter(id=safe_int(order_detail_id)).first()
    if not detail:
        return fail("订单商品不存在")
    order = Order.objects.filter(id=detail.order_id, user_id=user.id).first()
    if not order:
        return fail("订单不存在")

    allowed, reason_text = can_apply(order)
    if not allowed:
        return fail(reason_text)

    try:
        biz_type = int(biz_type)
        number = int(number)
        refundment = int(refundment)
    except (TypeError, ValueError):
        return fail("参数格式不正确")
    if biz_type not in (0, 1):
        return fail("请选择售后类型")
    if number < 1:
        return fail("退款数量必须大于 0")

    remain = int(detail.buy_number) - _refunded_number(detail.id)
    if number > remain:
        return fail(f"最多可退 {max(0, remain)} 件")

    if not (reason or "").strip():
        return fail("请填写申请原因")

    # 单价按明细实付金额均摊，保留两位小数
    unit_price = to_decimal(price_float(detail.total_price) / max(1, int(detail.buy_number)))
    price = to_decimal(price_float(unit_price * number))

    now = now_ts()
    with transaction.atomic():
        aftersale = OrderAftersale.objects.create(
            order_no=order.order_no,
            order_detail_id=detail.id,
            order_id=order.id,
            goods_id=detail.goods_id,
            user_id=user.id,
            system_type="default",
            status=0,
            type=biz_type,
            refundment=refundment,
            reason=(reason or "")[:255],
            number=number,
            price=price,
            msg=msg or "",
            images=images or "",
            apply_time=now,
            add_time=now,
            upd_time=now,
        )
        _history(aftersale, None, 0, f"用户提交{type_text(biz_type)}申请", user.id,
                 user.nickname or user.username)
        order_service.message_add(
            order.user_id, "售后申请已提交",
            f"订单 {order.order_no} 的售后申请已提交，等待商家处理", aftersale.id, "aftersale",
        )
    return ok({"id": aftersale.id}, "售后申请已提交")


def cancel(user_id: int, aftersale_id) -> dict:
    aftersale = OrderAftersale.objects.filter(id=safe_int(aftersale_id), user_id=user_id).first()
    if not aftersale:
        return fail("售后单不存在")
    if aftersale.status not in (0, 1):
        return fail("当前状态不可取消")
    with transaction.atomic():
        original = aftersale.status
        aftersale.status = 5
        aftersale.cancel_time = now_ts()
        aftersale.upd_time = now_ts()
        aftersale.save(update_fields=["status", "cancel_time", "upd_time"])
        _history(aftersale, original, 5, "用户取消售后申请", user_id, "用户")
    return ok(msg="售后申请已取消")


def delivery(aftersale_id, user_id: int, express_name: str, express_number: str) -> dict:
    """用户填写退货快递信息：待退货 -> 待审核。"""
    aftersale = OrderAftersale.objects.filter(id=safe_int(aftersale_id), user_id=user_id).first()
    if not aftersale:
        return fail("售后单不存在")
    if aftersale.status != 1:
        return fail("当前状态不可填写退货物流")
    if not (express_number or "").strip():
        return fail("请填写快递单号")
    with transaction.atomic():
        aftersale.express_name = (express_name or "").strip()
        aftersale.express_number = (express_number or "").strip()
        aftersale.status = 2
        aftersale.delivery_time = now_ts()
        aftersale.upd_time = now_ts()
        aftersale.save(update_fields=["express_name", "express_number", "status", "delivery_time", "upd_time"])
        _history(aftersale, 1, 2, "用户已寄回商品", user_id, "用户")
    return ok(msg="退货物流已提交")


# --------------------------------------------------------------------------
# 后台处理
# --------------------------------------------------------------------------
def admin_operate(aftersale_id, action: str, admin_name: str = "管理员",
                  refuse_reason: str = "", refundment: int | None = None) -> dict:
    aftersale = OrderAftersale.objects.filter(id=safe_int(aftersale_id)).first()
    if not aftersale:
        return fail("售后单不存在")

    if action == "refuse":
        if aftersale.status not in ACTIVE_STATUS:
            return fail("当前状态不可拒绝")
        if not (refuse_reason or "").strip():
            return fail("请填写拒绝原因")
        with transaction.atomic():
            original = aftersale.status
            aftersale.status = 4
            aftersale.refuse_reason = refuse_reason[:230]
            aftersale.audit_time = now_ts()
            aftersale.upd_time = now_ts()
            aftersale.save(update_fields=["status", "refuse_reason", "audit_time", "upd_time"])
            _history(aftersale, original, 4, f"商家拒绝：{refuse_reason}", 0, admin_name)
            order_service.message_add(
                aftersale.user_id, "售后申请被拒绝",
                f"售后单（订单 {aftersale.order_no}）被拒绝：{refuse_reason}",
                aftersale.id, "aftersale",
            )
        return ok(msg="已拒绝该售后申请")

    if action == "agree":
        if aftersale.status != 0:
            return fail("仅待确认的售后单可同意")
        if refundment is not None:
            aftersale.refundment = safe_int(refundment)
        if aftersale.type == 1:
            # 退货退款：等待用户寄回
            with transaction.atomic():
                aftersale.status = 1
                aftersale.confirm_time = now_ts()
                aftersale.upd_time = now_ts()
                aftersale.save(update_fields=["status", "confirm_time", "refundment", "upd_time"])
                _history(aftersale, 0, 1, "商家同意退货退款，等待用户寄回", 0, admin_name)
                order_service.message_add(
                    aftersale.user_id, "售后申请已通过",
                    f"请尽快寄回商品并在售后单中填写快递单号（订单 {aftersale.order_no}）",
                    aftersale.id, "aftersale",
                )
            return ok(msg="已同意，等待用户退货")
        # 仅退款：直接退款完成
        return _refund(aftersale, 0, 3, "商家同意仅退款", admin_name)

    if action in ("receive", "refund"):
        if aftersale.status not in (1, 2):
            return fail("当前状态不可确认退款")
        return _refund(aftersale, aftersale.status, 3, "商家确认收到退货并退款", admin_name)

    return fail("未知操作")


def _refund(aftersale: OrderAftersale, original_status: int, new_status: int, msg: str,
            admin_name: str) -> dict:
    order = Order.objects.filter(id=aftersale.order_id).first()
    if not order:
        return fail("订单不存在")

    payment = Payment.objects.filter(id=order.payment_id).first() if order.payment_id else None
    pay_log = _find_pay_log(order.id)
    # 渠道以支付日志记录的历史渠道为准：插件停用或配置变更后仍能识别真实渠道交易
    channel = (pay_log.payment if pay_log else "") or (payment.payment if payment else "")
    # 真实渠道（支付宝/微信）退款 API 尚未接入：默认阻止，避免把真实交易按模拟渠道记账；
    # 运营需先在渠道后台原路退款，再把退款方式改为「手动处理」确认。
    real_channel = _real_channel_paid(pay_log, channel) if pay_log else (
        bool(channel) and pay_service.is_real_channel(channel)
        and (order.pay_status in (1, 3) or pay_service.channel_configured(channel))
    )
    manual = int(aftersale.refundment or 0) == 2
    if real_channel and not manual:
        return fail(
            f"「{payment.name if payment else channel}」为真实支付渠道，系统未接入渠道退款接口，"
            "请先在渠道后台完成原路退款，再将退款方式改为「手动处理」后确认"
        )
    now = now_ts()
    refund_price = to_decimal(aftersale.price)

    with transaction.atomic():
        aftersale.status = new_status
        aftersale.audit_time = now
        aftersale.upd_time = now
        aftersale.save(update_fields=["status", "audit_time", "upd_time"])

        order_refund = to_decimal(order.refund_price) + refund_price
        order.refund_price = order_refund
        order.returned_quantity = int(order.returned_quantity or 0) + int(aftersale.number)
        pay_price = to_decimal(order.pay_price or order.total_price)
        if order_refund >= pay_price > 0:
            order.pay_status = 2
        elif order_refund > 0:
            order.pay_status = 3
        # 未发货订单全额退款后直接关闭，并回滚预占/已扣库存
        original_order_status = order.status
        if order.pay_status == 2 and order.status in (1, 2):
            order.status = 6
            order.close_time = now
        order.upd_time = now
        order.save()
        if order.status == 6 and original_order_status in (1, 2):
            order_service.inventory_rollback(order)

        RefundLog.objects.create(
            pay_id=pay_log.id if pay_log else 0,
            user_id=aftersale.user_id,
            business_id=order.id,
            business_type="order",
            trade_no=pay_log.trade_no if pay_log else "",
            buyer_user=pay_log.buyer_user if pay_log else "",
            refund_price=refund_price,
            pay_price=to_decimal(order.pay_price or order.total_price),
            msg=f"售后单 #{aftersale.id} {msg}",
            payment=payment.payment if payment else (pay_log.payment if pay_log else ""),
            payment_name=payment.name if payment else (pay_log.payment_name if pay_log else ""),
            refundment=aftersale.refundment,
            request_params=json.dumps({
                "order_id": order.id,
                "aftersale_id": aftersale.id,
                "number": aftersale.number,
            }, ensure_ascii=False),
            return_params=json.dumps({
                "mode": "manual" if real_channel else "mock",
                "channel": channel,
                "real_channel": real_channel,
                "refund_price": str(refund_price),
                "note": (
                    "真实支付渠道人工退款：系统仅记账，实际退款请在渠道后台操作"
                    if real_channel else
                    "退款已按模拟渠道记账，真实渠道可在此调用原路退款接口"
                ),
            }, ensure_ascii=False),
            add_time=now,
        )

        _history(aftersale, original_status, new_status, msg, 0, admin_name)
        order_service.history_add(
            order.id, original_order_status, order.status,
            f"售后退款 {refund_price:.2f} 元（售后单 #{aftersale.id}）", 0, admin_name,
        )
        order_service.message_add(
            aftersale.user_id, "退款已完成",
            f"订单 {order.order_no} 已退款 {refund_price:.2f} 元", aftersale.id, "aftersale",
        )
    return ok({"refund_price": str(refund_price)}, "退款完成")


def _find_pay_log(order_id: int) -> PayLog | None:
    value = PayLogValue.objects.filter(business_id=order_id).order_by("-id").first()
    if not value:
        return None
    return PayLog.objects.filter(id=value.pay_log_id).first()


def _pay_log_fallback(pay_log: PayLog | None) -> bool:
    """支付日志是否记录了「未配置渠道回退模拟支付」。"""
    if not pay_log:
        return False
    try:
        data = json.loads(pay_log.request_params or "{}")
    except (TypeError, ValueError):
        return False
    return bool(data.get("fallback_mock"))


def _real_channel_paid(pay_log: PayLog | None, channel: str) -> bool:
    """按支付日志的历史渠道判定是否为真实渠道支付（不受当前插件停用/配置变更影响）。"""
    if not channel or not pay_service.is_real_channel(channel):
        return False
    return not _pay_log_fallback(pay_log)


def refund_channel_state(order: Order | None) -> tuple[str, str, bool]:
    """订单退款渠道：返回 (渠道标记, 渠道名称, 是否为真实渠道支付)。

    优先按支付日志的历史渠道判断，插件停用/改配置后仍能正确提示需人工退款。
    """
    if order is None:
        return "", "", False
    payment = Payment.objects.filter(id=order.payment_id).first() if order.payment_id else None
    pay_log = _find_pay_log(order.id)
    channel = (pay_log.payment if pay_log else "") or (payment.payment if payment else "")
    name = payment.name if payment else (pay_log.payment_name if pay_log else "")
    if not channel:
        return "", "", False
    if pay_log:
        return channel, name, _real_channel_paid(pay_log, channel)
    # 无支付日志但订单已支付：真实渠道交易按已支付事实判定，避免改配置后误按 mock 记账
    real = pay_service.is_real_channel(channel) and (
        order.pay_status in (1, 3) or pay_service.channel_configured(channel)
    )
    return channel, name, real


# --------------------------------------------------------------------------
# 查询
# --------------------------------------------------------------------------
def user_queryset(user_id: int, status=None):
    qs = OrderAftersale.objects.filter(user_id=user_id)
    if status not in (None, "", "all"):
        value = safe_int(status, -1)
        qs = qs.filter(status=value) if value >= 0 else qs.none()
    return qs.order_by("-id")


def admin_queryset(status=None, keyword: str = ""):
    from django.db.models import Q

    qs = OrderAftersale.objects.all()
    if status not in (None, "", "all"):
        value = safe_int(status, -1)
        qs = qs.filter(status=value) if value >= 0 else qs.none()
    if keyword:
        qs = qs.filter(Q(order_no__icontains=keyword) | Q(reason__icontains=keyword))
    return qs.order_by("-id")


def detail_data(aftersale: OrderAftersale) -> dict:
    order = Order.objects.filter(id=aftersale.order_id).first()
    detail = OrderDetail.objects.filter(id=aftersale.order_detail_id).first()
    histories = list(
        OrderAftersaleStatusHistory.objects.filter(order_aftersale_id=aftersale.id).order_by("id")
    )
    history_rows = [
        {
            "add_time": row.add_time,
            "msg": row.msg,
            "creator_name": row.creator_name,
            "original_status": STATUS_TEXT.get(_int(row.original_status), ""),
            "new_status": STATUS_TEXT.get(_int(row.new_status), ""),
        }
        for row in histories
    ]
    refund_logs = list(RefundLog.objects.filter(
        business_id=aftersale.order_id, business_type="order"
    ).order_by("-id")[:5])
    return {
        "aftersale": aftersale,
        "order": order,
        "detail": detail,
        "history": history_rows,
        "refund_logs": refund_logs,
        "status_text": status_text(aftersale.status),
        "type_text": type_text(aftersale.type),
        "refundment_text": REFUNDMENT_TEXT.get(int(aftersale.refundment), ""),
        "images": _parse_images(aftersale.images),
        "can_cancel": aftersale.status in (0, 1),
        "can_delivery": aftersale.status == 1,
        "can_audit": aftersale.status in (0, 1, 2),
    }


def _parse_images(text: str) -> list:
    if not text:
        return []
    try:
        data = json.loads(text)
        return data if isinstance(data, list) else []
    except (TypeError, ValueError):
        return [text]


def _int(value, default: int = -1) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def order_item_rows(order: Order, user_id: int) -> list:
    """订单详情页的商品行，附带是否可申请售后的判断。"""
    rows = []
    for detail in OrderDetail.objects.filter(order_id=order.id).order_by("id"):
        refunded = _refunded_number(detail.id)
        rows.append({
            "detail": detail,
            "refunded": refunded,
            "remain": max(0, int(detail.buy_number) - refunded),
        })
    return rows
