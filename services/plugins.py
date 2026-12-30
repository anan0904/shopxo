"""插件服务（原 app/plugins + 后台应用商店）。

原系统的插件是独立目录下的 PHP 类，安装后写入 sxo_plugins，配置写入
sxo_plugins_data_config。Django 版把「内置插件」以声明式定义放在本模块：
    - 支付类插件与 sxo_payment 表一一对应，安装后即可在收银台选择；
    - 工具类插件（短信/邮件通知）只提供配置项，由对应服务读取。

数据结构：
    Plugins            插件安装记录（启用状态、排序）
    PluginsCategory    插件分类（支付、功能）
    PluginsDataConfig  插件配置键值（键为 plugins + only_tag）
"""
from __future__ import annotations

import json

from apps.plugins.models import Plugins, PluginsCategory, PluginsDataConfig
from services.common import now_ts

CATEGORY_PAYMENT = "payment"
CATEGORY_TOOL = "tool"

CATEGORY_NAMES = {
    CATEGORY_PAYMENT: "支付渠道",
    CATEGORY_TOOL: "功能扩展",
}

# --------------------------------------------------------------------------
# 内置插件定义
# --------------------------------------------------------------------------
BUILTIN_PLUGINS = [
    {
        "plugins": "mockpay",
        "name": "模拟支付",
        "category": CATEGORY_PAYMENT,
        "payment": "MockPay",
        "desc": "本地模拟支付渠道，跳转收银台点击即支付成功，用于演示与联调。",
        "author": "ShopXO Django",
        "version": "1.0.0",
        "apply_terminal": "pc,h5",
        "sort": 0,
        "is_enable": 1,
        "config": [],
    },
    {
        "plugins": "alipay",
        "name": "支付宝",
        "category": CATEGORY_PAYMENT,
        "payment": "Alipay",
        "desc": "支付宝电脑网站支付（alipay.trade.page.pay），RSA2 签名 + 异步通知验签。",
        "author": "ShopXO Django",
        "version": "1.0.0",
        "apply_terminal": "pc,h5",
        "sort": 1,
        "is_enable": 1,
        "config": [
            {"key": "app_id", "name": "应用 APPID", "type": "text", "required": True,
             "placeholder": "2021xxxxxxxxxxxx", "desc": "支付宝开放平台创建应用后获取"},
            {"key": "merchant_private_key", "name": "应用私钥", "type": "textarea", "required": True,
             "placeholder": "-----BEGIN RSA PRIVATE KEY-----", "desc": "PKCS8 未加密私钥（RSA2）"},
            {"key": "alipay_public_key", "name": "支付宝公钥", "type": "textarea", "required": True,
             "placeholder": "-----BEGIN PUBLIC KEY-----", "desc": "用于验证异步通知签名"},
            {"key": "gateway", "name": "网关地址", "type": "text", "required": False,
             "placeholder": "https://openapi.alipay.com/gateway.do", "desc": "沙箱环境请改为 openapi.alipaydev.com"},
            {"key": "notify_url", "name": "异步通知地址", "type": "text", "required": False,
             "placeholder": "https://your-domain/pay/notify/Alipay/", "desc": "留空则按当前站点自动生成"},
        ],
    },
    {
        "plugins": "weixin",
        "name": "微信支付",
        "category": CATEGORY_PAYMENT,
        "payment": "WeChat",
        "desc": "微信支付 APIv3 Native 扫码下单，回调使用平台证书验签 + AES-256-GCM 解密。",
        "author": "ShopXO Django",
        "version": "1.0.0",
        "apply_terminal": "pc,h5",
        "sort": 2,
        "is_enable": 1,
        "config": [
            {"key": "app_id", "name": "应用 APPID", "type": "text", "required": True,
             "placeholder": "wx8888888888888888", "desc": "公众号/开放平台应用 APPID"},
            {"key": "mch_id", "name": "商户号", "type": "text", "required": True,
             "placeholder": "1900000001", "desc": "微信支付商户号"},
            {"key": "merchant_serial_no", "name": "商户证书序列号", "type": "text", "required": True,
             "placeholder": "5157F09EFDC096DE15EBE81A47057A72", "desc": "API 证书序列号"},
            {"key": "merchant_private_key", "name": "商户私钥", "type": "textarea", "required": True,
             "placeholder": "-----BEGIN PRIVATE KEY-----", "desc": "apiclient_key.pem 内容"},
            {"key": "api_v3_key", "name": "APIv3 密钥", "type": "text", "required": True,
             "placeholder": "32 位密钥", "desc": "用于解密回调 resource 数据"},
            {"key": "platform_public_key", "name": "平台证书/公钥", "type": "textarea", "required": True,
             "placeholder": "-----BEGIN CERTIFICATE-----",
             "desc": "微信支付平台证书 PEM，用于回调验签；缺失时渠道视为未配置、回调一律拒收"},
            {"key": "notify_url", "name": "异步通知地址", "type": "text", "required": False,
             "placeholder": "https://your-domain/pay/notify/WeChat/", "desc": "必须是 https 公网地址"},
        ],
    },
    {
        "plugins": "cash",
        "name": "货到付款",
        "category": CATEGORY_PAYMENT,
        "payment": "CashPayment",
        "desc": "线下支付方式，下单即视为已收款（门店付款、货到付款）。",
        "author": "ShopXO Django",
        "version": "1.0.0",
        "apply_terminal": "pc,h5",
        "sort": 3,
        "is_enable": 1,
        "config": [],
    },
    {
        "plugins": "sms_notice",
        "name": "短信通知",
        "category": CATEGORY_TOOL,
        "desc": "短信验证码/通知插件，支持阿里云短信与调试模式（验证码输出到控制台）。",
        "author": "ShopXO Django",
        "version": "1.0.0",
        "apply_terminal": "pc,h5",
        "sort": 10,
        "is_enable": 0,
        "config": [
            {"key": "platform", "name": "短信平台", "type": "select", "options": ["console", "aliyun"],
             "value": "console", "required": True,
             "desc": "console 为调试模式（验证码输出到控制台，生产默认禁用，需显式开关且日志脱敏）"},
            {"key": "access_key_id", "name": "AccessKeyId", "type": "text", "required": False,
             "desc": "阿里云短信平台为必填"},
            {"key": "access_key_secret", "name": "AccessKeySecret", "type": "password", "required": False},
            {"key": "sign_name", "name": "短信签名", "type": "text", "required": False, "value": "ShopXO"},
            {"key": "template_code", "name": "模板 CODE", "type": "text", "required": False,
             "placeholder": "SMS_000000001"},
        ],
    },
    {
        "plugins": "email_notice",
        "name": "邮件通知",
        "category": CATEGORY_TOOL,
        "desc": "邮件验证码/通知插件，支持 SMTP 发信与调试模式（调试模式生产默认禁用，日志脱敏）。",
        "author": "ShopXO Django",
        "version": "1.0.0",
        "apply_terminal": "pc,h5",
        "sort": 11,
        "is_enable": 0,
        "config": [
            {"key": "smtp_host", "name": "SMTP 服务器", "type": "text", "required": False,
             "placeholder": "smtp.example.com"},
            {"key": "smtp_port", "name": "SMTP 端口", "type": "text", "required": False, "value": "465"},
            {"key": "smtp_user", "name": "邮箱帐号", "type": "text", "required": False},
            {"key": "smtp_password", "name": "邮箱密码/授权码", "type": "password", "required": False},
            {"key": "smtp_from", "name": "发件人邮箱", "type": "text", "required": False},
            {"key": "smtp_send_name", "name": "发件人名称", "type": "text", "required": False,
             "value": "ShopXO 商城"},
        ],
    },
]

_DEFINITION_MAP = {item["plugins"]: item for item in BUILTIN_PLUGINS}
# 支付方式标识（如 Alipay）-> 插件定义（支付方式由支付插件安装后生成）
_PAYMENT_MAP = {item["payment"]: item for item in BUILTIN_PLUGINS if item.get("payment")}


# --------------------------------------------------------------------------
# 定义/安装
# --------------------------------------------------------------------------
def definitions() -> list:
    return [dict(item) for item in BUILTIN_PLUGINS]


def definition(code: str) -> dict:
    return _DEFINITION_MAP.get(str(code), {})


def definition_for_payment(payment_code: str) -> dict:
    """按支付方式标识（sxo_payment.payment）取所属支付插件定义。"""
    return _PAYMENT_MAP.get(str(payment_code), {})


def plugin_code_for_payment(payment_code: str) -> str:
    item = _PAYMENT_MAP.get(str(payment_code))
    return item["plugins"] if item else ""


def category_id(code: str, name: str) -> int:
    """按分类标识取（或创建）插件分类 id。"""
    row = PluginsCategory.objects.filter(name=name).first()
    if row:
        return row.id
    row = PluginsCategory.objects.create(name=name, is_enable=1, sort=0, add_time=now_ts(), upd_time=now_ts())
    return row.id


def sync_builtin() -> int:
    """把内置插件写入 sxo_plugins / sxo_payment（幂等，不覆盖已有配置）。"""
    from apps.order.models import Payment

    now = now_ts()
    count = 0
    for item in BUILTIN_PLUGINS:
        cat_id = category_id(item["category"], CATEGORY_NAMES.get(item["category"], item["category"]))
        defaults = {
            "name": item["name"],
            "plugins_category_id": cat_id,
            "is_enable": item.get("is_enable", 1),
            "sort": item.get("sort", 0),
            "upd_time": now,
        }
        row, created = Plugins.objects.get_or_create(
            plugins=item["plugins"],
            defaults=dict(defaults, add_time=now, data=json.dumps({"desc": item.get("desc", ""),
                                                                  "version": item.get("version", "1.0.0")},
                                                                 ensure_ascii=False)),
        )
        if not created:
            # 只同步名称与分类，启用状态交给运营维护
            row.name = item["name"]
            row.plugins_category_id = cat_id
            row.upd_time = now
            row.save(update_fields=["name", "plugins_category_id", "upd_time"])
        count += 1

        if item.get("payment"):
            Payment.objects.update_or_create(
                payment=item["payment"],
                defaults={
                    "name": item["name"],
                    "desc": item.get("desc", "")[:255],
                    "version": item.get("version", "1.0.0"),
                    "author": item.get("author", "ShopXO Django"),
                    "apply_terminal": item.get("apply_terminal", "pc"),
                    "sort": item.get("sort", 0),
                    "upd_time": now,
                },
            )
    return count


def installed_map() -> dict:
    sync_builtin()
    return {row.plugins: row for row in Plugins.objects.all()}


def get(code: str) -> Plugins | None:
    return Plugins.objects.filter(plugins=str(code)).first()


def is_enabled(code: str) -> bool:
    row = get(code)
    return bool(row and row.is_enable == 1)


def enable(code: str, enabled: bool) -> dict:
    from services.common import fail, ok

    row = get(code)
    if not row:
        return fail("插件未安装")
    row.is_enable = 1 if enabled else 0
    row.upd_time = now_ts()
    row.save(update_fields=["is_enable", "upd_time"])
    # 支付插件同步更新支付方式的可用状态
    item = definition(code)
    if item.get("payment"):
        from apps.order.models import Payment

        Payment.objects.filter(payment=item["payment"]).update(
            is_enable=1 if enabled else 0, upd_time=now_ts()
        )
    return ok(msg="插件已启用" if enabled else "插件已停用")


def uninstall(code: str) -> dict:
    from services.common import fail, ok

    row = get(code)
    if not row:
        return fail("插件未安装")
    item = definition(code)
    PluginsDataConfig.objects.filter(plugins=code).delete()
    row.delete()
    if item.get("payment"):
        from apps.order.models import Payment

        Payment.objects.filter(payment=item["payment"]).update(is_enable=0, upd_time=now_ts())
    return ok(msg="插件已卸载")


def install(code: str) -> dict:
    from services.common import fail, ok

    item = definition(code)
    if not item:
        return fail("插件不存在")
    sync_builtin()
    enable(code, True)
    return ok(msg="安装成功")


# --------------------------------------------------------------------------
# 配置读写
# --------------------------------------------------------------------------
def config(code: str) -> dict:
    """读取插件配置：数据库值优先，缺省回落到定义中的默认值。"""
    item = definition(code)
    result = {}
    for field in item.get("config", []):
        result[field["key"]] = field.get("value", "")
    rows = PluginsDataConfig.objects.filter(plugins=str(code))
    for row in rows:
        result[row.only_tag] = row.value
    return result


def save_config(code: str, data: dict) -> dict:
    from services.common import fail, ok

    if not get(code):
        return fail("插件未安装")
    item = definition(code)
    now = now_ts()
    for field in item.get("config", []):
        key = field["key"]
        if key not in data:
            continue
        value = str(data.get(key) or "").strip()
        PluginsDataConfig.objects.update_or_create(
            plugins=str(code), only_tag=key,
            defaults={"value": value, "upd_time": now, "add_time": now},
        )
    return ok(msg="配置已保存")


def is_configured(code: str) -> bool:
    """必填配置是否齐全（用于判断渠道是否已接入真实接口）。"""
    item = definition(code)
    values = config(code)
    for field in item.get("config", []):
        if field.get("required") and not str(values.get(field["key"], "")).strip():
            return False
    return True


def missing_fields(code: str) -> list:
    item = definition(code)
    values = config(code)
    return [f["name"] for f in item.get("config", [])
            if f.get("required") and not str(values.get(f.get("key"), "")).strip()]


def plugin_rows() -> list:
    """插件市场列表数据：定义 + 安装状态 + 分类名。"""
    rows = []
    for item in BUILTIN_PLUGINS:
        row = Plugins.objects.filter(plugins=item["plugins"]).first()
        rows.append({
            "plugins": item["plugins"],
            "name": item["name"],
            "desc": item.get("desc", ""),
            "category": item["category"],
            "category_name": CATEGORY_NAMES.get(item["category"], item["category"]),
            "payment": item.get("payment", ""),
            "author": item.get("author", ""),
            "version": item.get("version", ""),
            "installed": row is not None,
            "is_enable": bool(row and row.is_enable == 1),
            "configured": is_configured(item["plugins"]) if item.get("config") else True,
            "fields": item.get("config", []),
            "values": config(item["plugins"]),
        })
    rows.sort(key=lambda r: (r["category"] != CATEGORY_PAYMENT, r["plugins"]))
    return rows


def category_options() -> list:
    return [{"key": CATEGORY_PAYMENT, "name": CATEGORY_NAMES[CATEGORY_PAYMENT]},
            {"key": CATEGORY_TOOL, "name": CATEGORY_NAMES[CATEGORY_TOOL]}]
