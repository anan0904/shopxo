"""系统配置读取（原 ConfigService / MyC）。

sxo_config 表以 only_tag 为键保存站点配置，这里做进程内缓存。
"""
from __future__ import annotations

_cache: dict | None = None


def load(force: bool = False) -> dict:
    global _cache
    if _cache is None or force:
        from apps.core.models import Config

        _cache = {row.only_tag: row.value for row in Config.objects.all()}
    return _cache


def get(name: str, default=None):
    data = load()
    if name in data and data[name] not in (None, ""):
        return data[name]
    return default


def get_int(name: str, default: int = 0) -> int:
    try:
        return int(get(name, default))
    except (TypeError, ValueError):
        return default


def get_list(name: str, sep: str = ",") -> list:
    value = get(name, "")
    if not value:
        return []
    return [v.strip() for v in str(value).split(sep) if v.strip()]


def set_value(only_tag: str, value: str) -> None:
    from apps.core.models import Config
    from services.common import now_ts

    Config.objects.update_or_create(only_tag=only_tag, defaults={"value": value, "upd_time": now_ts()})
    load(force=True)
