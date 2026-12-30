"""验证码与通知服务（原系统 sms/email 公共库 + sxo_sms_log / sxo_email_log）。

覆盖：
    1. 验证码：6 位数字、60 秒发送间隔、5 分钟有效、最多 5 次校验；
    2. 短信：调试模式（输出到服务端控制台/日志）与阿里云短信（HMAC-SHA1 签名）；
    3. 邮件：调试模式与 SMTP 发信（465 走 SSL，其余走 STARTTLS）；
    4. 日志：每次发送写入 sxo_sms_log / sxo_email_log，后台可查。

插件配置来自「插件市场 -> 短信通知 / 邮件通知」，未启用或未配置时自动使用调试模式。
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import os
import random
import smtplib
import time
import urllib.parse
import urllib.request
import uuid
from email.header import Header
from email.mime.text import MIMEText
from email.utils import formataddr

from django.conf import settings
from django.core.cache import cache

from apps.core.models import EmailLog, SmsLog
from services import config as config_service
from services import plugins as plugin_service
from services.common import fail, now_ts, ok, safe_int

logger = logging.getLogger("shopxo.notify")

CODE_LENGTH = 6
CODE_EXPIRE = 300      # 验证码有效期（秒）
SEND_INTERVAL = 60     # 同一帐号发送间隔（秒）
MAX_ATTEMPTS = 5       # 最多校验次数

CHANNEL_SMS = "sms"
CHANNEL_EMAIL = "email"

SCENES = {
    "register": "注册帐号",
    "login": "验证码登录",
    "reset": "找回密码",
    "bind": "绑定帐号",
}
SCENE_TEXT = {
    "sms": {"register": "注册验证码", "login": "登录验证码", "reset": "找回密码验证码", "bind": "绑定验证码"},
    "email": {"register": "注册验证码", "login": "登录验证码", "reset": "找回密码验证码", "bind": "绑定验证码"},
}


# --------------------------------------------------------------------------
# 验证码生成与缓存
# --------------------------------------------------------------------------
def gen_code() -> str:
    return "".join(random.choice("0123456789") for _ in range(CODE_LENGTH))


def _code_key(channel: str, account: str, scene: str) -> str:
    return f"shopxo:code:{channel}:{scene}:{account}"


def _limit_key(channel: str, account: str, scene: str) -> str:
    return f"shopxo:code:limit:{channel}:{scene}:{account}"


def code_ttl(channel: str, account: str, scene: str) -> int:
    data = cache.get(_code_key(channel, account, scene))
    if not data:
        return 0
    left = int(data.get("expire", 0) - now_ts())
    return max(0, left)


def peek_code(channel: str, account: str, scene: str) -> str:
    """仅用于调试/测试：读取当前验证码（生产环境请勿对外暴露）。"""
    data = cache.get(_code_key(channel, account, scene))
    return (data or {}).get("code", "")


def store_code(channel: str, account: str, scene: str, code: str) -> None:
    now = now_ts()
    cache.set(_code_key(channel, account, scene), {
        "code": code, "attempts": 0, "sent_at": now, "expire": now + CODE_EXPIRE,
    }, CODE_EXPIRE)
    cache.set(_limit_key(channel, account, scene), 1, SEND_INTERVAL)


# --------------------------------------------------------------------------
# 帐号校验
# --------------------------------------------------------------------------
def validate_account(channel: str, account: str) -> tuple[bool, str]:
    account = (account or "").strip()
    if channel == CHANNEL_SMS:
        digits = account.replace("+", "").replace("-", "").replace(" ", "")
        if not (digits.isdigit() and 6 <= len(digits) <= 15):
            return False, "手机号码格式不正确"
    else:
        if "@" not in account or len(account) < 6 or "." not in account.split("@")[-1]:
            return False, "邮箱地址格式不正确"
    return True, ""


def _mask(account: str) -> str:
    account = account or ""
    if "@" in account:
        name, _, host = account.partition("@")
        return f"{name[:2]}***@{host}"
    if len(account) > 7:
        return f"{account[:3]}****{account[-4:]}"
    return account


def mask_code(code: str) -> str:
    """验证码脱敏：保留首尾各一位，用于日志展示，避免明文落库。"""
    text = str(code or "")
    if len(text) <= 2:
        return "*" * len(text)
    return f"{text[0]}{'*' * (len(text) - 2)}{text[-1]}"


def console_mode_allowed() -> bool:
    """短信调试（console）模式是否允许：验证码会被打印到服务端控制台。

    DEBUG 下默认允许；生产（DEBUG=0）必须显式开启：
        - 环境变量 SHOPXO_SMS_DEBUG=1，或
        - 后台配置 common_sms_console_allow=1
    否则发送直接失败，避免线上把验证码打到 stdout。
    """
    if getattr(settings, "DEBUG", False):
        return True
    if str(os.environ.get("SHOPXO_SMS_DEBUG", "")).strip() in ("1", "true", "on", "yes"):
        return True
    return str(config_service.get("common_sms_console_allow", "0")).strip() in ("1", "true", "on", "yes")


def email_console_allowed() -> bool:
    """邮件调试（console）模式是否允许：规则与短信一致，生产默认拒绝。"""
    if getattr(settings, "DEBUG", False):
        return True
    if str(os.environ.get("SHOPXO_EMAIL_DEBUG", "")).strip().lower() in ("1", "true", "on", "yes"):
        return True
    return str(config_service.get("common_email_console_allow", "0")).strip().lower() in (
        "1", "true", "on", "yes",
    )


# --------------------------------------------------------------------------
# 短信
# --------------------------------------------------------------------------
def sms_config() -> dict:
    if not plugin_service.is_enabled("sms_notice"):
        return {"platform": "console"}
    return plugin_service.config("sms_notice")


def send_sms(mobile: str, code: str, scene: str = "register") -> dict:
    """发送短信验证码，返回 {code,msg,data}；失败时写入 sxo_sms_log.reason。

    日志中的验证码一律脱敏，避免明文验证码落库；调试模式在生产默认被拒绝。
    """
    config = sms_config()
    platform = (config.get("platform") or "console").strip()
    template = SCENE_TEXT[CHANNEL_SMS].get(scene, "验证码")
    content = f"【{config.get('sign_name') or 'ShopXO'}】您的{template}为 {code}，{CODE_EXPIRE // 60} 分钟内有效。"
    masked_content = content.replace(code, mask_code(code)) if code else content
    start = time.time()
    row = SmsLog.objects.create(
        platform=platform, status=0, mobile=mobile, sign_name=config.get("sign_name", ""),
        template_value=config.get("template_code", "") or template,
        template_var=json.dumps({"code": mask_code(code), "masked": True}, ensure_ascii=False),
        request_url="", request_params="", response_data="",
        add_time=now_ts(), upd_time=now_ts(),
    )

    if platform == "aliyun":
        ok_send, reason, response = _aliyun_send(config, mobile, code)
    elif not console_mode_allowed():
        logger.warning("短信调试模式已被拒绝：生产环境未显式开启调试开关，手机号 %s", _mask(mobile))
        ok_send, reason, response = False, "生产环境禁止短信调试模式，请配置短信平台或显式开启调试开关", ""
    else:
        logger.info("【短信验证码-调试模式】手机号 %s，内容：%s", _mask(mobile), content)
        print(f"[SMS] {mobile} -> {content}", flush=True)
        ok_send, reason, response = True, "", json.dumps({"mode": "console", "content": masked_content},
                                                          ensure_ascii=False)

    row.status = 1 if ok_send else 2
    row.reason = reason or ""
    row.response_data = response or ""
    row.request_params = json.dumps({"scene": scene, "content": masked_content}, ensure_ascii=False)
    row.tsc = int(time.time() - start)
    row.upd_time = now_ts()
    row.save()
    if not ok_send:
        return fail(f"短信发送失败：{reason}")
    return ok({"mobile": _mask(mobile), "channel": CHANNEL_SMS}, "验证码已发送")


def _aliyun_send(config: dict, mobile: str, code: str) -> tuple[bool, str, str]:
    """阿里云短信 SendSms（RPC 签名 HMAC-SHA1）。"""
    access_key = str(config.get("access_key_id", "")).strip()
    access_secret = str(config.get("access_key_secret", "")).strip()
    template_code = str(config.get("template_code", "")).strip()
    sign_name = str(config.get("sign_name", "")).strip() or "ShopXO"
    if not (access_key and access_secret and template_code):
        return False, "阿里云短信未配置 AccessKey/模板 CODE", ""

    params = {
        "AccessKeyId": access_key,
        "Action": "SendSms",
        "Format": "JSON",
        "PhoneNumbers": mobile,
        "RegionId": "cn-hangzhou",
        "SignName": sign_name,
        "SignatureMethod": "HMAC-SHA1",
        "SignatureNonce": uuid.uuid4().hex,
        "SignatureVersion": "1.0",
        "TemplateCode": template_code,
        "TemplateParam": json.dumps({"code": code}, ensure_ascii=False),
        "Timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "Version": "2017-05-25",
    }
    canonical = "&".join(
        f"{urllib.parse.quote_plus(k)}={urllib.parse.quote_plus(str(params[k]))}"
        for k in sorted(params)
    )
    string_to_sign = f"GET&%2F&{urllib.parse.quote_plus(canonical)}"
    signature = base64.b64encode(
        hmac.new(f"{access_secret}&".encode("utf-8"), string_to_sign.encode("utf-8"),
                 hashlib.sha1).digest()
    ).decode()
    url = "https://dysmsapi.aliyuncs.com/?Signature=" + urllib.parse.quote_plus(signature) + "&" + canonical
    try:
        with urllib.request.urlopen(url, timeout=10) as response:
            body = response.read().decode("utf-8", "ignore")
        data = json.loads(body)
        if data.get("Code") == "OK":
            return True, "", body
        return False, data.get("Message", "发送失败"), body
    except Exception as exc:  # noqa: BLE001
        return False, str(exc), ""


# --------------------------------------------------------------------------
# 邮件
# --------------------------------------------------------------------------
def email_config() -> dict:
    if not plugin_service.is_enabled("email_notice"):
        return {}
    return plugin_service.config("email_notice")


def send_email(to_email: str, code: str, scene: str = "register") -> dict:
    """发送邮件验证码；日志中验证码脱敏，生产环境禁止调试模式。"""
    config = email_config()
    title = f"【{config.get('smtp_send_name') or 'ShopXO'}】{SCENE_TEXT[CHANNEL_EMAIL].get(scene, '验证码')}"
    content = (
        f"<p>您好！</p><p>您的{SCENE_TEXT[CHANNEL_EMAIL].get(scene, '验证码')}为："
        f"<strong style=\"font-size:20px;color:#e93b3d\">{code}</strong></p>"
        f"<p>{CODE_EXPIRE // 60} 分钟内有效，请勿泄露给他人。</p>"
    )
    masked_content = content.replace(code, mask_code(code)) if code else content
    start = time.time()
    row = EmailLog.objects.create(
        smtp_host=config.get("smtp_host", ""), smtp_port=config.get("smtp_port", ""),
        smtp_name=config.get("smtp_user", ""), smtp_account=config.get("smtp_from", ""),
        smtp_send_name=config.get("smtp_send_name", ""), status=0, email=to_email,
        title=title, template_value=masked_content,
        template_var=json.dumps({"code": mask_code(code), "masked": True}, ensure_ascii=False),
        add_time=now_ts(), upd_time=now_ts(),
    )

    host = str(config.get("smtp_host", "")).strip()
    if host:
        ok_send, reason = _smtp_send(config, to_email, title, content)
    elif not email_console_allowed():
        logger.warning("邮件调试模式已被拒绝：生产环境未显式开启调试开关，收件人 %s", _mask(to_email))
        ok_send, reason = False, "生产环境禁止邮件调试模式，请配置 SMTP 或显式开启调试开关"
    else:
        logger.info("【邮件验证码-调试模式】收件人 %s，验证码 %s", _mask(to_email), code)
        print(f"[EMAIL] {to_email} -> {title} / {code}", flush=True)
        ok_send, reason = True, ""

    row.status = 1 if ok_send else 2
    row.reason = reason or ""
    row.tsc = int(time.time() - start)
    row.upd_time = now_ts()
    row.save()
    if not ok_send:
        return fail(f"邮件发送失败：{reason}")
    return ok({"email": _mask(to_email), "channel": CHANNEL_EMAIL}, "验证码已发送")


def _smtp_send(config: dict, to_email: str, title: str, content: str) -> tuple[bool, str]:
    host = str(config.get("smtp_host", "")).strip()
    port = int(str(config.get("smtp_port", "465") or 465))
    user = str(config.get("smtp_user", "")).strip()
    password = str(config.get("smtp_password", ""))
    from_addr = str(config.get("smtp_from", "")).strip() or user
    send_name = str(config.get("smtp_send_name", "")).strip() or "ShopXO"

    message = MIMEText(content, "html", "utf-8")
    message["Subject"] = Header(title, "utf-8")
    message["From"] = formataddr((send_name, from_addr))
    message["To"] = to_email

    try:
        if port == 465:
            server = smtplib.SMTP_SSL(host, port, timeout=15)
        else:
            server = smtplib.SMTP(host, port, timeout=15)
            server.starttls()
        if user:
            server.login(user, password)
        server.sendmail(from_addr, [to_email], message.as_string())
        server.quit()
        return True, ""
    except Exception as exc:  # noqa: BLE001
        return False, str(exc)


# --------------------------------------------------------------------------
# 统一入口
# --------------------------------------------------------------------------
def channel_for(account: str) -> str:
    return CHANNEL_EMAIL if "@" in (account or "") else CHANNEL_SMS


def send_code(channel: str, account: str, scene: str = "register") -> dict:
    """发送验证码：校验帐号 -> 限频 -> 生成并发送 -> 写入缓存。"""
    channel = channel or CHANNEL_SMS
    scene = scene or "register"
    account = (account or "").strip()
    if channel not in (CHANNEL_SMS, CHANNEL_EMAIL):
        return fail("不支持的发送渠道")
    if scene not in SCENES:
        return fail("验证码场景不正确")
    allowed, reason = validate_account(channel, account)
    if not allowed:
        return fail(reason)
    if cache.get(_limit_key(channel, account, scene)):
        left = SEND_INTERVAL - int(now_ts() - int((cache.get(_code_key(channel, account, scene)) or {}).get("sent_at", 0)))
        return fail(f"发送过于频繁，请 {max(1, left)} 秒后再试")

    code = gen_code()
    if channel == CHANNEL_SMS:
        ret = send_sms(account, code, scene)
    else:
        ret = send_email(account, code, scene)
    if ret["code"] != 0:
        return ret
    store_code(channel, account, scene, code)
    ret["data"]["expire"] = CODE_EXPIRE
    ret["data"]["interval"] = SEND_INTERVAL
    return ret


def check_code(channel: str, account: str, scene: str, code: str) -> dict:
    """校验验证码：错误次数超过限制后作废，成功后立即失效。"""
    channel = channel or CHANNEL_SMS
    scene = scene or "register"
    account = (account or "").strip()
    code = (code or "").strip()
    if not code:
        return fail("请填写验证码")
    key = _code_key(channel, account, scene)
    data = cache.get(key)
    if not data:
        return fail("验证码已过期，请重新获取")
    if int(data.get("attempts", 0)) >= MAX_ATTEMPTS:
        cache.delete(key)
        return fail("验证码错误次数过多，请重新获取")
    if code != data.get("code"):
        data["attempts"] = int(data.get("attempts", 0)) + 1
        left = MAX_ATTEMPTS - data["attempts"]
        ttl = max(1, int(data.get("expire", 0) - now_ts()))
        cache.set(key, data, min(CODE_EXPIRE, ttl))
        return fail(f"验证码错误，还可尝试 {max(0, left)} 次")
    cache.delete(key)
    cache.delete(_limit_key(channel, account, scene))
    return ok(msg="验证码校验通过")


def register_need_code() -> bool:
    return str(config_service.get("common_register_need_verify", "0")) in ("1", "true", "on")


# --------------------------------------------------------------------------
# 日志查询（后台）
# --------------------------------------------------------------------------
def sms_logs(status="", keyword: str = ""):
    from django.db.models import Q

    qs = SmsLog.objects.all()
    if status not in (None, "", "all"):
        qs = qs.filter(status=safe_int(status, -1))
    if keyword:
        qs = qs.filter(Q(mobile__icontains=keyword) | Q(reason__icontains=keyword))
    return qs.order_by("-id")


def email_logs(status="", keyword: str = ""):
    from django.db.models import Q

    qs = EmailLog.objects.all()
    if status not in (None, "", "all"):
        qs = qs.filter(status=safe_int(status, -1))
    if keyword:
        qs = qs.filter(Q(email__icontains=keyword) | Q(title__icontains=keyword))
    return qs.order_by("-id")


STATUS_TEXT = {0: "未发送", 1: "已发送", 2: "已失败"}
