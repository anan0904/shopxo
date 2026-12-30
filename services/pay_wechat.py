"""微信支付 APIv3（Native 扫码）渠道（原 payment/weixin 插件）。

实现要点（与微信支付 APIv3 文档一致）：
    1. 下单：POST /v3/pay/transactions/native，请求头 Authorization 使用商户私钥
       对「方法\\nURL\\ntimestamp\\nnonce\\nbody\\n」做 SHA256withRSA 签名，返回 code_url；
    2. 回调：请求体为 JSON，先用平台证书/公钥验签（Wechatpay-Signature），
       再用 APIv3 密钥对 resource 做 AES-256-GCM 解密，校验 out_trade_no 与金额；
    3. 配置缺失时该渠道在收银台不可用（不会跳过验签）；仅显式开启调试开关时才回退模拟支付。

配置项（后台「插件市场 -> 微信支付 -> 配置」）：
    app_id / mch_id / merchant_serial_no / merchant_private_key / api_v3_key
    platform_public_key  平台证书或公钥（PEM），用于回调验签；缺失时渠道视为未配置、回调一律拒收
    notify_url           异步通知地址（必须是 https 公网地址）
"""
from __future__ import annotations

import base64
import json
import time
import urllib.error
import urllib.request
import uuid

from services.common import fail, ok
from services.pay import BaseGateway, register_gateway

API_HOST = "https://api.mch.weixin.qq.com"
NATIVE_PATH = "/v3/pay/transactions/native"


# --------------------------------------------------------------------------
# 加解密工具
# --------------------------------------------------------------------------
def _load_private_key(pem: str):
    from cryptography.hazmat.primitives import serialization

    key = (pem or "").strip()
    if "-----BEGIN" not in key:
        body = "\n".join(key[i:i + 64] for i in range(0, len(key), 64))
        key = f"-----BEGIN PRIVATE KEY-----\n{body}\n-----END PRIVATE KEY-----\n"
    return serialization.load_pem_private_key(key.encode("utf-8"), password=None)


def load_platform_key(pem: str):
    """平台回调验签公钥：支持证书 PEM 或公钥 PEM。"""
    from cryptography import x509
    from cryptography.hazmat.primitives import serialization

    text = (pem or "").strip()
    if not text:
        raise ValueError("未配置平台证书/公钥")
    if "-----BEGIN CERTIFICATE-----" in text:
        return x509.load_pem_x509_certificate(text.encode("utf-8")).public_key()
    if "-----BEGIN PUBLIC KEY-----" in text:
        return serialization.load_pem_public_key(text.encode("utf-8"))
    body = "\n".join(text[i:i + 64] for i in range(0, len(text), 64))
    wrapped = f"-----BEGIN PUBLIC KEY-----\n{body}\n-----END PUBLIC KEY-----\n"
    return serialization.load_pem_public_key(wrapped.encode("utf-8"))


def aes_gcm_decrypt(api_v3_key: str, nonce: str, ciphertext: str, associated_data: str = "") -> str:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    key = (api_v3_key or "").encode("utf-8")
    if len(key) != 32:
        raise ValueError("APIv3 密钥必须为 32 位")
    data = base64.b64decode(ciphertext)
    plain = AESGCM(key).decrypt(
        (nonce or "").encode("utf-8"), data, (associated_data or "").encode("utf-8") or None
    )
    return plain.decode("utf-8")


def signature_of(method: str, url_path: str, timestamp: str, nonce: str, body: str,
                 private_key: str) -> str:
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import padding

    message = f"{method}\n{url_path}\n{timestamp}\n{nonce}\n{body}\n"
    signature = _load_private_key(private_key).sign(
        message.encode("utf-8"), padding.PKCS1v15(), hashes.SHA256()
    )
    return base64.b64encode(signature).decode("utf-8")


def verify_notify(timestamp: str, nonce: str, body: str, signature: str, platform_key: str) -> bool:
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import padding

    message = f"{timestamp}\n{nonce}\n{body}\n"
    try:
        load_platform_key(platform_key).verify(
            base64.b64decode(signature), message.encode("utf-8"),
            padding.PKCS1v15(), hashes.SHA256(),
        )
        return True
    except (InvalidSignature, ValueError, TypeError):
        return False


def notify_signature(timestamp: str, nonce: str, body: str, private_key: str) -> str:
    """按回调验签串（timestamp\\nnonce\\nbody\\n）生成签名，供本地自测/联调使用。"""
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import padding

    message = f"{timestamp}\n{nonce}\n{body}\n"
    signature = _load_private_key(private_key).sign(
        message.encode("utf-8"), padding.PKCS1v15(), hashes.SHA256()
    )
    return base64.b64encode(signature).decode("utf-8")


# --------------------------------------------------------------------------
# 渠道实现
# --------------------------------------------------------------------------
class WeChatGateway(BaseGateway):
    payment = "WeChat"
    name = "微信支付"

    @classmethod
    def is_configured(cls, config: dict) -> bool:
        # platform_public_key 用于回调验签，缺失即视为未配置（回调必须拒收）
        return all(str(config.get(key, "")).strip()
                   for key in ("app_id", "mch_id", "merchant_serial_no",
                               "merchant_private_key", "api_v3_key", "platform_public_key"))

    # ------------------------------------------------------------ 下单
    def pay(self, pay_log) -> dict:
        base_url = str(self.config.get("_base_url", "") or "").rstrip("/")
        notify_url = str(self.config.get("notify_url", "")).strip() or f"{base_url}/pay/notify/WeChat/"
        if not notify_url.startswith("http"):
            return fail("微信支付异步通知地址无效，请在插件配置中填写公网 https 地址")

        body = json.dumps({
            "appid": str(self.config.get("app_id", "")).strip(),
            "mchid": str(self.config.get("mch_id", "")).strip(),
            "description": (pay_log.subject or f"订单 {pay_log.log_no}")[:127],
            "out_trade_no": pay_log.log_no,
            "notify_url": notify_url,
            "amount": {"total": _to_cents(pay_log.total_price), "currency": "CNY"},
        }, ensure_ascii=False, separators=(",", ":"))

        timestamp = str(int(time.time()))
        nonce = uuid.uuid4().hex.upper()
        try:
            signature = signature_of("POST", NATIVE_PATH, timestamp, nonce, body,
                                     str(self.config.get("merchant_private_key", "")))
        except Exception as exc:  # noqa: BLE001
            return fail(f"微信支付签名失败：{exc}")

        authorization = (
            'WECHATPAY2-SHA256-RSA2048 '
            f'mchid="{self.config.get("mch_id", "")}",'
            f'nonce_str="{nonce}",signature="{signature}",'
            f'timestamp="{timestamp}",serial_no="{self.config.get("merchant_serial_no", "")}"'
        )
        status, payload = _request_json(NATIVE_PATH, body, authorization)
        if status != 200 or not isinstance(payload, dict) or not payload.get("code_url"):
            return fail(f"微信支付下单失败：{payload.get('message') if isinstance(payload, dict) else payload}")

        # 记录 code_url 供收银台渲染二维码，并保留原始响应方便排查
        pay_log.request_params = json.dumps({
            "channel": "wechat",
            "code_url": payload["code_url"],
            "response": payload,
        }, ensure_ascii=False)
        pay_log.save(update_fields=["request_params"])
        return ok({
            "log_no": pay_log.log_no,
            "gateway_url": f"/pay/wechat/{pay_log.log_no}/",
            "code_url": payload["code_url"],
            "channel": "wechat",
        }, "请使用微信扫码支付")

    # ------------------------------------------------------------ 回调
    def notify(self, params: dict) -> dict:
        headers = params.get("_headers") or {}
        body = params.get("_body") or ""
        timestamp = _header(headers, "Wechatpay-Timestamp")
        nonce = _header(headers, "Wechatpay-Nonce")
        signature = _header(headers, "Wechatpay-Signature")
        platform_key = str(self.config.get("platform_public_key", "")).strip()

        # 平台证书/公钥是验签的唯一凭据，缺失时直接拒收，绝不跳过验签
        if not platform_key:
            return _fail_respond("未配置平台证书/公钥，拒绝回调")
        if not (timestamp and nonce and signature and body):
            return _fail_respond("回调缺少验签参数")

        try:
            ts_value = int(str(timestamp).strip())
        except (TypeError, ValueError):
            return _fail_respond("回调时间戳非法")
        if abs(int(time.time()) - ts_value) > 300:
            return _fail_respond("回调时间戳已过期")

        if not verify_notify(timestamp, nonce, body, signature, platform_key):
            return _fail_respond("微信支付回调验签失败")

        try:
            payload = json.loads(body or "{}")
        except ValueError:
            return _fail_respond("回调内容不是合法 JSON")

        resource = payload.get("resource") or {}
        try:
            plain = aes_gcm_decrypt(
                str(self.config.get("api_v3_key", "")),
                resource.get("nonce", ""),
                resource.get("ciphertext", ""),
                resource.get("associated_data", ""),
            )
            data = json.loads(plain)
        except Exception as exc:  # noqa: BLE001
            return _fail_respond(f"回调解密失败：{exc}")

        # 商户号 / 应用号必须与本地配置一致，避免串号回调
        mch_id = str(self.config.get("mch_id", "")).strip()
        app_id = str(self.config.get("app_id", "")).strip()
        if data.get("mchid") and mch_id and data.get("mchid") != mch_id:
            return _fail_respond("回调商户号不匹配")
        if data.get("appid") and app_id and data.get("appid") != app_id:
            return _fail_respond("回调应用号不匹配")

        if data.get("trade_state") != "SUCCESS":
            return _fail_respond(f"交易状态未成功：{data.get('trade_state')}")

        pay_log = self.log_by_no(data.get("out_trade_no", ""))
        if not pay_log:
            return _fail_respond("支付日志不存在")
        state = self.log_state(pay_log)
        if state == "paid":
            return _success()
        if state == "closed":
            return _fail_respond("支付单已关闭")

        amount = (data.get("amount") or {}).get("total")
        if amount is not None and int(amount) != _to_cents(pay_log.total_price):
            return _fail_respond("回调金额与支付单金额不一致")

        ret = self.mark_success(
            pay_log,
            trade_no=data.get("transaction_id", ""),
            buyer=(data.get("payer") or {}).get("openid", ""),
            return_params=json.dumps({"data": data, "resource": resource}, ensure_ascii=False),
        )
        if ret["code"] != 0:
            return _fail_respond(ret["msg"])
        return _success()


def _to_cents(price) -> int:
    return int(round(float(price) * 100))


def _header(headers: dict, name: str) -> str:
    for key, value in (headers or {}).items():
        if str(key).lower() == name.lower():
            return str(value)
    return ""


def _request_json(path: str, body: str, authorization: str) -> tuple[int, dict | str]:
    request = urllib.request.Request(
        f"{API_HOST}{path}",
        data=body.encode("utf-8"),
        headers={
            "Authorization": authorization,
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "ShopXO-Django/1.0",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            return response.status, json.loads(response.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as exc:
        text = exc.read().decode("utf-8", "ignore")
        try:
            return exc.code, json.loads(text)
        except ValueError:
            return exc.code, text
    except Exception as exc:  # noqa: BLE001
        return 0, str(exc)


def _success() -> dict:
    return {
        "code": 0, "msg": "支付成功",
        "data": {"respond": json.dumps({"code": "SUCCESS", "message": "成功"}),
                 "respond_type": "application/json"},
    }


def _fail_respond(message: str) -> dict:
    return {
        "code": -1, "msg": message,
        "data": {"respond": json.dumps({"code": "FAIL", "message": message}, ensure_ascii=False),
                 "respond_type": "application/json"},
    }


register_gateway("WeChat", WeChatGateway)
