"""登录安全工具：失败限速与跳转地址校验。

- 登录限速：同一「帐号 + IP」连续失败 5 次后锁定 10 分钟（缓存计数）；
- 客户端 IP：默认只信任 REMOTE_ADDR；仅当 REMOTE_ADDR 命中
  settings.SHOPXO_TRUSTED_PROXIES（可信反向代理）时才读取 X-Forwarded-For，
  避免伪造 XFF 换 IP 绕过限速；
- 跳转校验：只允许站内相对路径，避免 ?referer=//evil.com 之类的开放重定向。
"""
from __future__ import annotations

from django.conf import settings
from django.core.cache import cache

from services.common import now_ts

LOGIN_MAX_FAILS = 5
LOGIN_LOCK_SECONDS = 600


def _trusted_proxies() -> list:
    values = getattr(settings, "SHOPXO_TRUSTED_PROXIES", []) or []
    if isinstance(values, str):
        values = values.split(",")
    return [str(item).strip() for item in values if str(item).strip()]


def client_ip(request) -> str:
    remote = (request.META.get("REMOTE_ADDR") or "").strip()
    if remote and remote in _trusted_proxies():
        forwarded = (request.META.get("HTTP_X_FORWARDED_FOR") or "").split(",")[0].strip()
        if forwarded:
            return forwarded
    return remote or "unknown"


def _key(scope: str, account: str, ip: str) -> str:
    return f"shopxo:login:fail:{scope}:{account}:{ip}"


def locked_seconds(scope: str, account: str, ip: str) -> int:
    """剩余锁定秒数，0 表示未锁定。"""
    if not account:
        return 0
    data = cache.get(_key(scope, account, ip)) or {}
    return max(0, int(data.get("locked_until", 0)) - now_ts())


def record_failure(scope: str, account: str, ip: str) -> int:
    """记录一次登录失败，达到阈值后锁定并返回剩余锁定秒数。"""
    key = _key(scope, account, ip)
    data = cache.get(key) or {"count": 0, "locked_until": 0}
    data["count"] = int(data.get("count", 0)) + 1
    if data["count"] >= LOGIN_MAX_FAILS:
        data["locked_until"] = now_ts() + LOGIN_LOCK_SECONDS
        data["count"] = 0
    cache.set(key, data, LOGIN_LOCK_SECONDS)
    return max(0, int(data["locked_until"]) - now_ts())


def clear_failures(scope: str, account: str, ip: str) -> None:
    cache.delete(_key(scope, account, ip))


def safe_redirect_url(url, default: str = "/") -> str:
    """只允许站内相对路径，阻止 //evil、http://evil、反斜杠等开放重定向写法。"""
    text = str(url or "").strip()
    if not text:
        return default
    if not text.startswith("/") or text.startswith("//"):
        return default
    if "\\" in text or "://" in text or "\r" in text or "\n" in text:
        return default
    return text
