"""公共工具：统一返回结构、价格处理、登录校验、分页。

对应原系统 app/common.php 中的 DataReturn / PriceNumberFormat / MyC 等辅助函数，
以及 app/BaseController.php 的登录校验逻辑。
"""
from __future__ import annotations

import time
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from functools import wraps

from django.http import JsonResponse
from django.shortcuts import redirect

from . import config as config_service


# --------------------------------------------------------------------------
# 返回值：与原系统 DataReturn($msg, $code, $data) 结构保持一致
# --------------------------------------------------------------------------
def data_return(msg: str = "", code: int = 0, data=None) -> dict:
    return {"code": code, "msg": msg, "data": data}


def ok(data=None, msg: str = "操作成功") -> dict:
    return data_return(msg, 0, data)


def fail(msg: str, code: int = -1) -> dict:
    return data_return(msg, code, None)


def is_ok(ret: dict) -> bool:
    return ret.get("code") == 0


def json_response(ret: dict, status: int = 200) -> JsonResponse:
    return JsonResponse(ret, json_dumps_params={"ensure_ascii": False}, status=status)


# --------------------------------------------------------------------------
# 时间/金额
# --------------------------------------------------------------------------
def now_ts() -> int:
    return int(time.time())


def ts_format(ts) -> str:
    if not ts:
        return ""
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(int(ts)))


def to_decimal(value, default: str = "0.00") -> Decimal:
    if value in (None, ""):
        value = default
    try:
        return Decimal(str(value))
    except Exception:
        return Decimal(default)


def price_format(value) -> str:
    """金额格式化为两位小数字符串（原 PriceNumberFormat）。"""
    return str(to_decimal(value).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def price_float(value) -> float:
    return float(to_decimal(value))


# --------------------------------------------------------------------------
# 参数容错
# --------------------------------------------------------------------------
def safe_int(value, default: int = 0) -> int:
    """把外部参数转成 int，非法值返回默认值（避免 500）。"""
    try:
        text = str(value).strip()
        if not text:
            return default
        return int(float(text))
    except (TypeError, ValueError):
        return default


def safe_decimal(value, default=None):
    """把外部参数转成 Decimal，非法值返回默认值。"""
    try:
        text = str(value).strip()
        if not text:
            return default
        return Decimal(text)
    except (InvalidOperation, TypeError, ValueError):
        return default


# --------------------------------------------------------------------------
# 分页
# --------------------------------------------------------------------------
def paginate(queryset, page: int, page_size: int = 20, max_size: int = 100) -> dict:
    page = max(1, safe_int(page, 1))
    page_size = min(max(1, safe_int(page_size, 20)), max_size)
    total = queryset.count()
    start = (page - 1) * page_size
    items = list(queryset[start:start + page_size])
    page_total = (total + page_size - 1) // page_size if total else 0
    return {
        "data": items,
        "total": total,
        "page": page,
        "page_size": page_size,
        "page_total": page_total,
        "has_prev": page > 1,
        "has_next": page < page_total,
    }


def page_size_default() -> int:
    try:
        return int(config_service.get("common_page_size", 20) or 20)
    except (TypeError, ValueError):
        return 20


# --------------------------------------------------------------------------
# 登录态
# --------------------------------------------------------------------------
def current_user(request):
    from apps.user.models import User

    uid = request.session.get("user_id")
    if not uid:
        return None
    if not hasattr(request, "_cached_user"):
        request._cached_user = User.objects.filter(id=uid, status=0, is_delete_time=0).first()
    return request._cached_user


def current_admin(request):
    from apps.adminpanel.models import Admin

    aid = request.session.get("admin_id")
    if not aid:
        return None
    if not hasattr(request, "_cached_admin"):
        request._cached_admin = Admin.objects.filter(id=aid, status=0).first()
    return request._cached_admin


def is_ajax(request) -> bool:
    return request.headers.get("X-Requested-With") == "XMLHttpRequest" or request.path.startswith("/api/")


def login_required(view):
    """前台登录校验，未登录时页面跳转、接口返回 -100（与原系统一致）。"""

    @wraps(view)
    def wrapper(request, *args, **kwargs):
        user = current_user(request)
        if user is None:
            if is_ajax(request):
                return json_response(fail("请先登录", -100))
            return redirect(f"/user/login/?referer={request.get_full_path()}")
        request.user = user
        return view(request, *args, **kwargs)

    return wrapper


def admin_login_required(view):
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        admin = current_admin(request)
        if admin is None:
            return redirect("/admin/login/")
        request.admin = admin
        return view(request, *args, **kwargs)

    return wrapper


# --------------------------------------------------------------------------
# 图片地址处理
# --------------------------------------------------------------------------
def attachment_url(path: str, default: str = "") -> str:
    """原系统字段直接存 /static/upload/... 相对地址，这里做空值与多图兼容。"""
    if not path:
        return default
    path = str(path).strip()
    if path.startswith("http://") or path.startswith("https://") or path.startswith("/"):
        return path
    return "/" + path.lstrip("./")


def spec_json(spec) -> str:
    import json

    if not spec:
        return ""
    return json.dumps(spec, ensure_ascii=False)


def spec_load(spec) -> list:
    import json

    if not spec:
        return []
    if isinstance(spec, (list, tuple)):
        return list(spec)
    try:
        data = json.loads(spec)
        return data if isinstance(data, list) else []
    except (TypeError, ValueError):
        return []


def spec_text(spec) -> str:
    """规格快照文本，形如 颜色:白色，尺码:M（原系统 spec_text）。"""
    items = []
    for item in spec_load(spec):
        if isinstance(item, dict) and item.get("type") and item.get("value"):
            items.append(f"{item['type']}:{item['value']}")
    return "，".join(items)
