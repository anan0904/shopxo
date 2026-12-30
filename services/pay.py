"""支付服务（原 PaymentService / PayLogService + 支付插件机制）。

原系统把支付宝、微信等渠道做成独立插件，插件安装后向系统注册支付方式。
重构版用「网关注册表」还原这套机制：
    1. services/plugins.py 声明插件及其配置项（sxo_plugins / sxo_plugins_data_config）；
    2. 渠道实现继承 BaseGateway，通过 register_gateway() 注册到注册表；
    3. 业务层只依赖 pay_begin() / pay_notify()，不感知具体渠道。

真实渠道（支付宝 / 微信支付）配置不完整时，收银台默认**不可用并报错**，不会静默回退模拟支付；
仅当显式开启调试开关（`SHOPXO_PAY_MOCK_FALLBACK=1` 或后台 `common_pay_mock_fallback_allow=1`）
时才回退为「模拟支付」，便于本地联调。
"""
from __future__ import annotations

import json
import logging
import os

from django.db import transaction

from apps.order.models import Order, PayLog, PayLogValue, Payment
from services import config as config_service
from services import order as order_service
from services import plugins as plugin_service
from services.common import fail, now_ts, ok, safe_int

logger = logging.getLogger("shopxo.pay")

MOCK_FALLBACK_CONFIG = "common_pay_mock_fallback_allow"

# 渠道标识 -> 网关实现类（由各渠道模块注册）
_REGISTRY: dict[str, type["BaseGateway"]] = {}


def register_gateway(code: str, gateway_cls: type) -> None:
    """注册支付渠道（供插件式扩展，重复注册以最后一次为准）。"""
    _REGISTRY[str(code)] = gateway_cls


def registered_codes() -> list:
    return list(_REGISTRY.keys())


class BaseGateway:
    """支付渠道抽象基类。"""

    payment = ""
    name = ""

    def __init__(self, config: dict | None = None):
        self.config = config or {}

    # ---------------------------------------------------------------- 配置
    @classmethod
    def is_configured(cls, config: dict) -> bool:
        """渠道是否已配置真实接口参数（默认视为已配置）。"""
        return True

    # ---------------------------------------------------------------- 支付
    def pay(self, pay_log: PayLog) -> dict:
        raise NotImplementedError

    def notify(self, params: dict) -> dict:
        raise NotImplementedError

    # ---------------------------------------------------------------- 工具
    @staticmethod
    def log_by_no(log_no: str) -> PayLog | None:
        if not log_no:
            return None
        return PayLog.objects.filter(log_no=str(log_no)).first()

    @staticmethod
    def log_state(pay_log: PayLog) -> str:
        """支付日志状态：'' 可继续处理，'paid' 已支付（幂等），'closed' 已关闭。"""
        if pay_log.status == 1:
            return "paid"
        if pay_log.status == 2:
            return "closed"
        return ""

    def order_ids(self, pay_log: PayLog) -> list:
        return list(
            PayLogValue.objects.filter(pay_log_id=pay_log.id).values_list("business_id", flat=True)
        )

    def mark_success(self, pay_log: PayLog, trade_no: str = "", buyer: str = "",
                     return_params: str = "") -> dict:
        """统一写入支付结果并推进订单状态。"""
        payment = Payment.objects.filter(payment=pay_log.payment).first()
        pay_log.buyer_user = buyer or pay_log.buyer_user
        if return_params:
            pay_log.request_params = return_params
            pay_log.save(update_fields=["buyer_user", "request_params"])
        elif buyer:
            pay_log.save(update_fields=["buyer_user"])
        return order_service.order_pay_success(
            self.order_ids(pay_log), payment, trade_no=trade_no, pay_log=pay_log
        )


class MockGateway(BaseGateway):
    """模拟支付网关：跳转本地收银台，点击后触发回调完成支付。

    回调同样需要校验：支付单必须存在且未关闭，操作人必须是下单用户
    （防止匿名伪造 log_no 直接把订单改成已支付）。
    """

    payment = "MockPay"
    name = "模拟支付"

    def pay(self, pay_log: PayLog) -> dict:
        return ok({"log_no": pay_log.log_no, "gateway_url": f"/pay/gateway/{pay_log.log_no}/"},
                  "创建支付请求成功")

    def notify(self, params: dict) -> dict:
        pay_log = self.log_by_no(params.get("log_no", ""))
        if not pay_log:
            return fail("支付日志不存在")
        state = self.log_state(pay_log)
        if state == "paid":
            return ok(msg="支付成功")
        if state == "closed":
            return fail("支付单已关闭，不能重复支付")

        user_id = params.get("_user_id")
        if not user_id or int(user_id) != int(pay_log.user_id):
            return fail("无权操作该支付单", -403)

        return self.mark_success(pay_log, trade_no=params.get("trade_no", "") or f"MOCK{pay_log.log_no}")


class UnderLineGateway(BaseGateway):
    """线下支付（货到付款/门店付款）。

    与原系统一致：下单后订单进入「待发货 + 未支付」，由后台确认收款后才置为已支付，
    因此这里不写支付成功，只推进订单状态并关闭在线支付日志。
    """

    payment = "CashPayment"
    name = "货到付款"

    def pay(self, pay_log: PayLog) -> dict:
        order_ids = self.order_ids(pay_log)
        orders = list(Order.objects.filter(id__in=order_ids))
        if not orders:
            return fail("订单不存在")
        if any(order.status in (5, 6) for order in orders):
            return fail("订单已取消或关闭，不能发起支付")

        now = now_ts()
        with transaction.atomic():
            for order in orders:
                if order.pay_status != 0:
                    continue
                original_status = order.status
                order.is_under_line = 1
                if order.status <= 1:
                    order.status = 2
                    order.confirm_time = order.confirm_time or now
                order.upd_time = now
                order.save(update_fields=["is_under_line", "status", "confirm_time", "upd_time"])
                order_service.history_add(
                    order.id, original_status, order.status, "线下支付下单，待商家收款", 0, "系统",
                )
                order_service.message_add(
                    order.user_id, "订单已提交",
                    f"订单 {order.order_no} 为线下支付，请按约定方式付款", order.id,
                )
            # 关闭在线支付日志，避免线下订单被在线回调重复处理
            pay_log.status = 2
            pay_log.save(update_fields=["status"])

        first = orders[0]
        return ok({
            "log_no": pay_log.log_no,
            "order_id": first.id,
            "gateway_url": f"/order/pay/result/?order_id={first.id}",
            "under_line": True,
        }, "下单成功，请按线下支付方式付款")

    def notify(self, params: dict) -> dict:
        pay_log = self.log_by_no(params.get("log_no", ""))
        if not pay_log:
            return fail("支付日志不存在")
        if self.log_state(pay_log) == "paid":
            return ok(msg="支付成功")
        return fail("线下支付订单请由后台确认收款")


class FallbackGateway(MockGateway):
    """真实渠道的占位实现：渠道未接入/未配置时回退模拟支付。"""

    payment = ""
    name = "模拟支付（渠道未配置）"

    @classmethod
    def is_configured(cls, config: dict) -> bool:
        return False


# 内置渠道注册
register_gateway("MockPay", MockGateway)
register_gateway("CashPayment", UnderLineGateway)
register_gateway("DeliveryPayment", UnderLineGateway)
register_gateway("ChargePayment", UnderLineGateway)
# 真实渠道未接入前先注册占位实现，保证历史数据（Alipay/WeChat 支付方式）仍可下单
register_gateway("Alipay", FallbackGateway)
register_gateway("WeChat", FallbackGateway)

_CHANNELS_LOADED = False


def load_channels() -> None:
    """延迟加载真实渠道实现（支付宝 / 微信支付）。

    渠道模块依赖本模块的 BaseGateway 与 register_gateway，因此放在函数内导入，
    避免循环导入；缺少 cryptography 等可选依赖时保持占位实现（自动回退模拟支付）。
    """
    global _CHANNELS_LOADED
    if _CHANNELS_LOADED:
        return
    _CHANNELS_LOADED = True
    for module in ("services.pay_alipay", "services.pay_wechat"):
        try:
            __import__(module)
        except Exception:  # noqa: BLE001 缺少依赖或配置异常时不影响主流程
            continue


# --------------------------------------------------------------------------
# 渠道解析
# --------------------------------------------------------------------------
def mock_fallback_allowed() -> bool:
    """未配置的真实渠道是否允许回退模拟支付（仅显式调试开关）。"""
    env = str(os.environ.get("SHOPXO_PAY_MOCK_FALLBACK", "")).strip().lower()
    if env in ("1", "true", "on", "yes"):
        return True
    return str(config_service.get(MOCK_FALLBACK_CONFIG, "0")).strip().lower() in ("1", "true", "on", "yes")


def _resolve(code: str, base_url: str = "") -> dict:
    """解析支付渠道：返回 {gateway, configured, available, hint, missing}。

    available=False 表示真实渠道配置不完整且未开启调试开关：收银台不可用、下单会被拒绝。
    hint 为前台/接口可展示的通用文案（不包含具体缺失配置项）；missing 仅供后台与日志使用。
    """
    load_channels()
    gateway_cls = _REGISTRY.get(str(code))
    if gateway_cls is None:
        return {"gateway": MockGateway(), "configured": True, "available": True,
                "hint": "未知支付渠道，已使用模拟支付", "missing": []}
    # 支付方式标识（Alipay）与插件标识（alipay）不同，需要先映射
    plugin_code = plugin_service.plugin_code_for_payment(code) or str(code).lower()
    config = plugin_service.config(plugin_code)
    if base_url:
        config["_base_url"] = base_url
    if not gateway_cls.is_configured(config):
        missing = plugin_service.missing_fields(plugin_code)
        if is_real_channel(code) and not mock_fallback_allowed():
            logger.warning("支付渠道 %s 配置不完整，收银台已禁用（缺少：%s）", code,
                           "、".join(missing) or "-")
            return {"gateway": None, "configured": False, "available": False,
                    "hint": "该支付渠道暂不可用，请联系管理员", "missing": missing}
        return {"gateway": MockGateway(), "configured": False, "available": True,
                "hint": "渠道未配置，已回退模拟支付（调试模式）", "missing": missing}
    return {"gateway": gateway_cls(config), "configured": True, "available": True,
            "hint": "", "missing": []}


def check_channels() -> list:
    """渠道自检：真实渠道已启用但配置不完整时返回告警文案（同时写告警日志）。"""
    problems = []
    for payment in Payment.objects.filter(is_enable=1):
        resolved = _resolve(payment.payment)
        if not resolved.get("available", True):
            missing = "、".join(resolved.get("missing") or []) or "-"
            message = f"支付渠道 {payment.payment}（{payment.name}）配置不完整，缺少：{missing}"
            logger.warning(message)
            problems.append(message)
    return problems


def gateway_for(payment: Payment) -> BaseGateway:
    return _resolve(payment.payment)["gateway"]


def payment_hint(payment: Payment) -> str:
    """前台展示用：渠道不可用/回退提示（不包含具体缺失配置项）。"""
    return _resolve(payment.payment)["hint"]


def payment_admin_hint(payment: Payment) -> str:
    """后台展示用：在提示后补充具体缺失的配置项，便于运营排查。"""
    resolved = _resolve(payment.payment)
    text = resolved["hint"] or ""
    missing = resolved.get("missing") or []
    if missing:
        text = f"{text}（缺少：{'、'.join(missing)}）" if text else f"缺少：{'、'.join(missing)}"
    return text


def channel_status(code: str) -> dict:
    """后台支付方式页：渠道可用性（configured 已配置 / available 收银台可用）。"""
    resolved = _resolve(str(code))
    return {"configured": resolved["configured"], "available": resolved.get("available", True)}


def channel_hint(payment_code: str) -> str:
    """按渠道标识取未配置提示（支付日志页使用，前台文案不含缺失项）。"""
    return _resolve(str(payment_code))["hint"]


def available_payments() -> list:
    """可用支付方式：支付方式启用 + 对应插件已安装且启用。

    同时给每条记录挂上 hint（未配置提示）与 configured（是否已接入真实渠道），
    供模板直接展示。
    """
    payments = list(Payment.objects.filter(is_enable=1).order_by("sort", "id"))
    result = []
    for payment in payments:
        item = plugin_service.definition_for_payment(payment.payment)
        if item and not plugin_service.is_enabled(item["plugins"]):
            continue
        resolved = _resolve(payment.payment)
        if not resolved.get("available", True):
            continue
        payment.configured = resolved["configured"]
        payment.hint = resolved["hint"]
        result.append(payment)
    return result


# --------------------------------------------------------------------------
# 发起支付 / 回调
# --------------------------------------------------------------------------
def pay_begin(user, order_ids, payment_id: int, client_type: str = "pc",
              base_url: str = "") -> dict:
    """发起支付：校验订单 -> 创建支付日志 -> 调用渠道。

    base_url 用于真实渠道拼接异步通知/同步跳转地址（形如 http://host/）。
    """
    if not order_ids:
        return fail("请选择需要支付的订单")
    orders = list(Order.objects.filter(id__in=order_ids, user_id=user.id, pay_status=0))
    if not orders:
        return fail("没有需要支付的订单")
    if any(o.status not in (0, 1) for o in orders):
        return fail("存在不可支付的订单")

    payment = Payment.objects.filter(id=safe_int(payment_id), is_enable=1).first()
    if not payment:
        return fail("支付方式不存在")

    resolved = _resolve(payment.payment, base_url=base_url)
    if not resolved.get("available", True):
        # 真实渠道配置不完整且未开启调试开关：直接报错，不生成支付日志
        return fail(resolved["hint"])
    ret = order_service.order_pay_log_create(user, orders, payment, client_type)
    if ret["code"] != 0:
        return ret

    pay_log = PayLog.objects.filter(log_no=ret["data"]["log_no"]).first()
    gateway = resolved["gateway"]
    result = gateway.pay(pay_log)
    if result["code"] != 0:
        return result

    # 记录渠道与回退信息，便于后台排查（保留渠道写入的 code_url 等原始数据）
    request_params = {}
    try:
        request_params = json.loads(pay_log.request_params or "{}")
    except (TypeError, ValueError):
        request_params = {}
    request_params.update({
        "payment": payment.payment,
        "payment_name": payment.name,
        "client_type": client_type,
        "fallback_mock": not resolved["configured"],
        "hint": resolved["hint"],
    })
    pay_log.request_params = json.dumps(request_params, ensure_ascii=False)
    pay_log.save(update_fields=["request_params"])

    result["data"]["pay_log_id"] = pay_log.id
    result["data"]["payment_name"] = payment.name
    result["data"]["fallback"] = not resolved["configured"]
    result["data"]["hint"] = resolved["hint"]
    if not resolved["configured"]:
        result["msg"] = resolved["hint"]
    return result


def pay_notify(payment_code: str, params: dict) -> dict:
    """支付异步回调（对应原系统 pay/notify/<payment> 接口）。

    params 为完整回调数据：表单渠道传 POST 字段，微信 v3 传
    {"_body": 原始 JSON 字符串, "_headers": 请求头}。
    """
    load_channels()
    code = str(payment_code)
    gateway_cls = _REGISTRY.get(code)
    plugin_code = plugin_service.plugin_code_for_payment(code) or code.lower()
    config = plugin_service.config(plugin_code)

    if gateway_cls is None:
        return MockGateway(config).notify(params)
    if gateway_cls.is_configured(config):
        return gateway_cls(config).notify(params)
    if is_real_channel(code):
        # 未配置的真实渠道默认拒收回调；仅显式开启调试开关时允许本站收银台的模拟回调（mock=1）
        if str(params.get("mock", "")) == "1" and mock_fallback_allowed():
            return MockGateway(config).notify(params)
        return fail(f"{gateway_cls.name or code}渠道未配置，已拒绝回调")
    return MockGateway(config).notify(params)


REAL_CHANNELS = ("Alipay", "WeChat")


def is_real_channel(code: str) -> bool:
    return str(code) in REAL_CHANNELS


def channel_configured(code: str) -> bool:
    """真实渠道是否已完成配置（用于退款等场景判断）。"""
    load_channels()
    gateway_cls = _REGISTRY.get(str(code))
    if gateway_cls is None:
        return False
    plugin_code = plugin_service.plugin_code_for_payment(code) or str(code).lower()
    return gateway_cls.is_configured(plugin_service.config(plugin_code))


def order_pay_status_text(pay_status: int) -> str:
    return {0: "待支付", 1: "已支付", 2: "已退款", 3: "部分退款"}.get(int(pay_status), "")
