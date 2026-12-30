"""支付服务（原 PaymentService / PayLogService）。

重构说明：原系统通过 plugins 目录下的支付插件对接支付宝、微信等渠道，
插件机制不适合直接照搬。这里保留统一的支付入口与支付日志（sxo_pay_log），
内置一个「模拟支付网关」（MockGateway）实现完整的下单 -> 支付 -> 异步回调链路，
真实渠道可通过实现 BaseGateway 子类接入，业务层代码无需改动。
"""
from __future__ import annotations

from apps.order.models import Order, PayLog, PayLogValue, Payment
from services import order as order_service
from services.common import fail, now_ts, ok


class BaseGateway:
    """支付渠道抽象基类。"""

    payment = ""
    name = ""

    def pay(self, pay_log: PayLog) -> dict:
        raise NotImplementedError

    def notify(self, pay_log: PayLog, params: dict) -> dict:
        raise NotImplementedError


class MockGateway(BaseGateway):
    """模拟支付网关：跳转到本地收银台，用户点击后回调支付成功。"""

    payment = "MockPay"
    name = "模拟支付"

    def pay(self, pay_log: PayLog) -> dict:
        return ok({"log_no": pay_log.log_no, "gateway_url": f"/pay/gateway/{pay_log.log_no}/"},
                  "创建支付请求成功")

    def notify(self, pay_log: PayLog, params: dict) -> dict:
        order_ids = list(
            PayLogValue.objects.filter(pay_log_id=pay_log.id).values_list("business_id", flat=True)
        )
        payment = Payment.objects.filter(payment=pay_log.payment).first()
        return order_service.order_pay_success(order_ids, payment, trade_no=params.get("trade_no", ""), pay_log=pay_log)


class UnderLineGateway(BaseGateway):
    """线下支付（货到付款/门店付款），直接标记已收款。"""

    payment = "CashPayment"
    name = "货到付款"

    def pay(self, pay_log: PayLog) -> dict:
        return self.notify(pay_log, {"trade_no": f"OFFLINE{now_ts()}"})

    def notify(self, pay_log: PayLog, params: dict) -> dict:
        order_ids = list(
            PayLogValue.objects.filter(pay_log_id=pay_log.id).values_list("business_id", flat=True)
        )
        payment = Payment.objects.filter(payment=pay_log.payment).first()
        return order_service.order_pay_success(order_ids, payment, trade_no=params.get("trade_no", ""), pay_log=pay_log)


GATEWAYS = {
    "MockPay": MockGateway,
    "Alipay": MockGateway,
    "WeChat": MockGateway,
    "CashPayment": UnderLineGateway,
    "DeliveryPayment": UnderLineGateway,
    "ChargePayment": UnderLineGateway,
}


def gateway_for(payment: Payment) -> BaseGateway:
    return GATEWAYS.get(payment.payment, MockGateway)()


def available_payments() -> list:
    return list(Payment.objects.filter(is_enable=1).order_by("sort", "id"))


def pay_begin(user, order_ids, payment_id: int, client_type: str = "pc") -> dict:
    """发起支付：校验订单 -> 创建支付日志 -> 调用渠道。"""
    if not order_ids:
        return fail("请选择需要支付的订单")
    orders = list(Order.objects.filter(id__in=order_ids, user_id=user.id, pay_status=0))
    if not orders:
        return fail("没有需要支付的订单")
    if any(o.status not in (0, 1) for o in orders):
        return fail("存在不可支付的订单")

    payment = Payment.objects.filter(id=int(payment_id), is_enable=1).first()
    if not payment:
        return fail("支付方式不存在")

    ret = order_service.order_pay_log_create(user, orders, payment, client_type)
    if ret["code"] != 0:
        return ret

    pay_log = PayLog.objects.filter(log_no=ret["data"]["log_no"]).first()
    gateway = gateway_for(payment)
    result = gateway.pay(pay_log)
    if result["code"] != 0:
        return result
    result["data"]["pay_log_id"] = pay_log.id
    result["data"]["payment_name"] = payment.name
    return result


def pay_notify(payment_code: str, params: dict) -> dict:
    """支付异步回调（对应原系统 pay/notify/<payment> 接口）。"""
    log_no = params.get("log_no", "")
    pay_log = PayLog.objects.filter(log_no=log_no).first()
    if not pay_log:
        return fail("支付日志不存在")
    if pay_log.status == 1:
        return ok(msg="支付成功")

    gateway_cls = GATEWAYS.get(payment_code) or GATEWAYS.get(pay_log.payment) or MockGateway
    return gateway_cls().notify(pay_log, params)


def order_pay_status_text(pay_status: int) -> str:
    return {0: "待支付", 1: "已支付", 2: "已退款", 3: "部分退款"}.get(int(pay_status), "")
