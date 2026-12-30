"""支付宝电脑网站支付渠道（原 payment/alipay 插件）。

实现要点（与支付宝开放平台文档一致）：
    1. 下单：alipay.trade.page.pay，参数按 ASCII 排序后用应用私钥做 SHA256withRSA(RSA2) 签名，
       拼接到网关地址跳转；
    2. 异步通知：校验 sign / sign_type，验签通过后校验 app_id、out_trade_no、total_amount，
       再推进订单支付状态；
    3. 配置缺失时（services.plugins.is_configured 为 False）由 services/pay.py 回退模拟支付。

配置项（后台「插件市场 -> 支付宝 -> 配置」）：
    app_id                 应用 APPID
    merchant_private_key   应用私钥（PKCS8 或 PKCS1，支持不带 BEGIN 头的纯 base64）
    alipay_public_key      支付宝公钥
    gateway                网关地址（默认正式环境，可改沙箱）
    notify_url             异步通知地址（留空按站点地址生成）
"""
from __future__ import annotations

import base64
import json
from urllib.parse import urlencode

from services.common import fail, ok, price_format
from services.pay import BaseGateway, register_gateway

DEFAULT_GATEWAY = "https://openapi.alipay.com/gateway.do"


# --------------------------------------------------------------------------
# 密钥处理
# --------------------------------------------------------------------------
def _wrap_pem(key: str, kind: str) -> bytes:
    key = (key or "").strip()
    if "-----BEGIN" in key:
        return key.encode("utf-8")
    header = {
        "private_pkcs8": "PRIVATE KEY",
        "private_pkcs1": "RSA PRIVATE KEY",
        "public": "PUBLIC KEY",
    }[kind]
    body = "\n".join(key[i:i + 64] for i in range(0, len(key), 64))
    return f"-----BEGIN {header}-----\n{body}\n-----END {header}-----\n".encode("utf-8")


def load_private_key(pem: str):
    from cryptography.hazmat.primitives import serialization

    errors = []
    for kind in ("private_pkcs8", "private_pkcs1"):
        try:
            return serialization.load_pem_private_key(_wrap_pem(pem, kind), password=None)
        except Exception as exc:  # noqa: BLE001
            errors.append(str(exc))
    raise ValueError("应用私钥格式不正确：" + " / ".join(errors))


def load_public_key(pem: str):
    from cryptography.hazmat.primitives import serialization

    return serialization.load_pem_public_key(_wrap_pem(pem, "public"))


def sign_content(params: dict) -> str:
    """待签名串：剔除 sign / sign_type 与空值，按参数名 ASCII 升序拼接。"""
    items = []
    for key in sorted(params.keys()):
        if key in ("sign", "sign_type"):
            continue
        value = params[key]
        if value is None or value == "":
            continue
        items.append(f"{key}={value}")
    return "&".join(items)


def rsa2_sign(content: str, private_key: str) -> str:
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import padding

    key = load_private_key(private_key)
    signature = key.sign(content.encode("utf-8"), padding.PKCS1v15(), hashes.SHA256())
    return base64.b64encode(signature).decode("utf-8")


def rsa2_verify(content: str, signature: str, public_key: str) -> bool:
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import padding

    try:
        key = load_public_key(public_key)
        key.verify(base64.b64decode(signature), content.encode("utf-8"),
                   padding.PKCS1v15(), hashes.SHA256())
        return True
    except (InvalidSignature, ValueError, TypeError):
        return False


# --------------------------------------------------------------------------
# 渠道实现
# --------------------------------------------------------------------------
class AlipayGateway(BaseGateway):
    payment = "Alipay"
    name = "支付宝"

    @classmethod
    def is_configured(cls, config: dict) -> bool:
        return all(str(config.get(key, "")).strip()
                   for key in ("app_id", "merchant_private_key", "alipay_public_key"))

    # ------------------------------------------------------------ 下单
    def pay(self, pay_log) -> dict:
        base_url = str(self.config.get("_base_url", "") or "").rstrip("/")
        notify_url = str(self.config.get("notify_url", "")).strip() or \
            f"{base_url}/pay/notify/Alipay/"
        return_url = f"{base_url}/order/pay/result/?order_id=0"
        gateway = str(self.config.get("gateway", "")).strip() or DEFAULT_GATEWAY

        biz_content = {
            "out_trade_no": pay_log.log_no,
            "total_amount": price_format(pay_log.total_price),
            "subject": (pay_log.subject or f"订单支付 {pay_log.log_no}")[:120],
            "product_code": "FAST_INSTANT_TRADE_PAY",
        }
        params = {
            "app_id": str(self.config.get("app_id", "")).strip(),
            "method": "alipay.trade.page.pay",
            "format": "JSON",
            "charset": "utf-8",
            "sign_type": "RSA2",
            "timestamp": _timestamp(),
            "version": "1.0",
            "notify_url": notify_url,
            "return_url": return_url,
            "biz_content": json.dumps(biz_content, ensure_ascii=False),
        }
        try:
            params["sign"] = rsa2_sign(sign_content(params), self.config.get("merchant_private_key", ""))
        except Exception as exc:  # noqa: BLE001
            return fail(f"支付宝签名失败：{exc}")

        url = f"{gateway}?{urlencode(params)}"
        return ok({"log_no": pay_log.log_no, "gateway_url": url, "channel": "alipay"}, "正在跳转支付宝")

    # ------------------------------------------------------------ 回调
    def notify(self, params: dict) -> dict:
        data = {k: v for k, v in (params or {}).items() if not str(k).startswith("_")}
        signature = data.pop("sign", "")
        data.pop("sign_type", None)
        if not signature:
            return fail("缺少签名参数")

        public_key = str(self.config.get("alipay_public_key", ""))
        if not rsa2_verify(sign_content(data), signature, public_key):
            return fail("支付宝回调验签失败")

        app_id = str(self.config.get("app_id", "")).strip()
        if app_id and data.get("app_id") and data.get("app_id") != app_id:
            return fail("支付宝回调 app_id 不匹配")

        trade_status = data.get("trade_status", "")
        if trade_status not in ("TRADE_SUCCESS", "TRADE_FINISHED"):
            return fail(f"交易状态未成功：{trade_status}")

        pay_log = self.log_by_no(data.get("out_trade_no", ""))
        if not pay_log:
            return fail("支付日志不存在")
        state = self.log_state(pay_log)
        if state == "paid":
            return _success("success")
        if state == "closed":
            return {"code": -1, "msg": "支付单已关闭", "data": {"respond": "failure", "respond_type": "text"}}

        amount = data.get("total_amount", "")
        if amount and float(amount) != float(pay_log.total_price):
            return fail("回调金额与支付单金额不一致")

        ret = self.mark_success(
            pay_log,
            trade_no=data.get("trade_no", ""),
            buyer=buyer_of(data),
            return_params=json.dumps(data, ensure_ascii=False),
        )
        if ret["code"] != 0:
            return ret
        return _success("success")


def buyer_of(data: dict) -> str:
    # 支付宝新版回调使用 buyer_open_id，旧版为 buyer_logon_id / buyer_email
    return data.get("buyer_logon_id") or data.get("buyer_email") or data.get("buyer_open_id") or ""


def _timestamp() -> str:
    import time

    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime())


def _success(respond: str) -> dict:
    return {"code": 0, "msg": "支付成功", "data": {"respond": respond, "respond_type": "text"}}


register_gateway("Alipay", AlipayGateway)
