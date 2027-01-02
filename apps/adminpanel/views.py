"""后台管理视图（原 app/admin/controller/* 的核心子集）。

登录、仪表盘、商品/分类/品牌管理、订单管理、用户管理、支付方式、站点设置。
"""
from __future__ import annotations

import json
import re
import secrets
from decimal import Decimal, InvalidOperation

from django.db.models import Count, Sum
from django.http import HttpResponseRedirect
from django.shortcuts import render
from django.views.decorators.http import require_POST

from apps.care.models import Booking, ServicePoint, Staff, TimeSlot
from apps.core.models import Article, Express
from apps.goods.models import (
    Brand,
    Goods,
    GoodsCategory,
    GoodsCategoryJoin,
    GoodsPhoto,
    GoodsSpecBase,
)
from apps.order.models import Order, OrderAddress, Payment
from apps.user.models import User
from services import booking as booking_service
from services import config as config_service
from services import goods as goods_service
from services import order as order_service
from services.common import (
    admin_login_required,
    current_admin,
    is_ajax,
    json_response,
    now_ts,
    ok,
    paginate,
    page_size_default,
    safe_int,
)

GOODS_FIELDS = [
    "title", "brand_id", "simple_desc", "images", "price", "original_price",
    "inventory", "inventory_unit", "buy_min_number", "buy_max_number",
    "is_shelves", "content_web", "seo_title", "seo_keywords", "seo_desc", "sort_level",
]


# --------------------------------------------------------------------------
# 登录
# --------------------------------------------------------------------------
def login_view(request):
    if current_admin(request):
        return HttpResponseRedirect("/admin/")
    error = ""
    if request.method == "POST":
        from apps.adminpanel.models import Admin
        from services import security
        from services import user as user_service

        accounts = (request.POST.get("accounts") or "").strip()
        pwd = request.POST.get("pwd") or ""
        ip = security.client_ip(request)
        left = security.locked_seconds("admin", accounts, ip)
        if left > 0:
            error = f"登录失败次数过多，请 {left} 秒后再试"
            return render(request, "admin/login.html", {"error": error})

        admin = Admin.objects.filter(username=accounts, status=0).first() or \
            Admin.objects.filter(mobile=accounts, status=0).first() or \
            Admin.objects.filter(email=accounts, status=0).first()
        if not admin:
            security.record_failure("admin", accounts, ip)
            error = "管理员帐号不存在"
        elif not user_service.pwd_verify(admin.login_pwd, admin.login_salt, pwd):
            left = security.record_failure("admin", accounts, ip)
            error = f"密码错误次数过多，请 {left} 秒后再试" if left > 0 else "密码错误"
        else:
            security.clear_failures("admin", accounts, ip)
            # 登录成功后把旧 md5 口令透明升级为 Django PBKDF2
            if not user_service.is_django_hash(admin.login_pwd):
                admin.login_pwd = user_service.pwd_make(pwd)
            admin.login_total = admin.login_total + 1
            admin.login_time = now_ts()
            admin.save(update_fields=["login_pwd", "login_total", "login_time"])
            # 防会话固定：后台登录成功后更换 session key
            request.session.cycle_key()
            request.session["admin_id"] = admin.id
            request.session.modified = True
            return HttpResponseRedirect("/admin/")
    return render(request, "admin/login.html", {"error": error})


def logout_view(request):
    request.session.pop("admin_id", None)
    request.session.modified = True
    return HttpResponseRedirect("/admin/login/")


@admin_login_required
def password_view(request):
    """管理员修改自己的登录密码（PBKDF2 存储，兼容旧 md5 校验）。"""
    from apps.adminpanel.models import Admin
    from services import user as user_service

    message = ""
    success = False
    if request.method == "POST":
        admin = Admin.objects.filter(id=request.session.get("admin_id")).first()
        old_pwd = request.POST.get("old_pwd") or ""
        new_pwd = request.POST.get("new_pwd") or ""
        confirm_pwd = request.POST.get("confirm_pwd") or ""
        if not admin:
            message = "管理员不存在"
        elif not user_service.pwd_verify(admin.login_pwd, admin.login_salt, old_pwd):
            message = "原密码错误"
        elif not new_pwd or len(new_pwd) < 6:
            message = "新密码长度不能小于6位"
        elif new_pwd != confirm_pwd:
            message = "两次新密码输入不一致"
        else:
            admin.login_pwd = user_service.pwd_make(new_pwd)
            admin.save(update_fields=["login_pwd"])
            success = True
            message = "密码修改成功"
    return render(request, "admin/password.html", {"message": message, "success": success})


# --------------------------------------------------------------------------
# 仪表盘
# --------------------------------------------------------------------------
@admin_login_required
def dashboard(request):
    order_stats = {
        "total": Order.objects.count(),
        "today": Order.objects.filter(add_time__gte=_today_start()).count(),
        "unpaid": Order.objects.filter(status=1).count(),
        "undelivered": Order.objects.filter(status=2).count(),
        "finished": Order.objects.filter(status=4).count(),
    }
    sales_total = Order.objects.filter(pay_status=1).aggregate(total=Sum("pay_price"))["total"] or 0
    goods_stats = {
        "total": Goods.objects.filter(is_delete_time=0).count(),
        "on_shelf": Goods.objects.filter(is_delete_time=0, is_shelves=1).count(),
        "off_shelf": Goods.objects.filter(is_delete_time=0, is_shelves=0).count(),
    }
    recent_orders = [
        order_service.order_summary(o) for o in Order.objects.order_by("-id")[:8]
    ]
    top_goods = list(Goods.objects.filter(is_delete_time=0).order_by("-sales_count")[:5])
    return render(request, "admin/dashboard.html", {
        "order_stats": order_stats,
        "goods_stats": goods_stats,
        "sales_total": float(sales_total),
        "recent_orders": recent_orders,
        "top_goods": top_goods,
        "user_total": User.objects.filter(is_delete_time=0).count(),
        "pending_comment": Order.objects.filter(status=4, user_is_comments=0).count(),
    })


def _today_start() -> int:
    import time

    tm = time.localtime()
    return int(time.mktime((tm.tm_year, tm.tm_mon, tm.tm_mday, 0, 0, 0, 0, 0, -1)))


# --------------------------------------------------------------------------
# 商品
# --------------------------------------------------------------------------
@admin_login_required
def goods_list(request):
    keyword = (request.GET.get("keyword") or "").strip()
    category_id = request.GET.get("category_id") or ""
    shelves = request.GET.get("is_shelves", "")

    queryset = Goods.objects.filter(is_delete_time=0)
    if keyword:
        queryset = queryset.filter(title__icontains=keyword)
    if category_id:
        queryset = queryset.filter(
            id__in=GoodsCategoryJoin.objects.filter(category_id=safe_int(category_id)).values_list("goods_id", flat=True)
        )
    if shelves in ("0", "1"):
        queryset = queryset.filter(is_shelves=int(shelves))
    queryset = queryset.order_by("-id")

    page_data = paginate(queryset, request.GET.get("page", 1), page_size_default())
    return render(request, "admin/goods_list.html", {
        "page_data": page_data,
        "goods_list": page_data["data"],
        "keyword": keyword,
        "category_id": category_id,
        "is_shelves": shelves,
        "categories": goods_service.category_queryset(enabled_only=False).order_by("pid", "sort"),
    })


def _decimal(value, default=None):
    try:
        return Decimal(str(value).strip())
    except (InvalidOperation, TypeError, ValueError):
        return default


def parse_price_range(text: str, fallback: tuple[str, str] = ("0.00", "0.00")) -> tuple[str, str]:
    """解析价格输入，兼容单值与区间写法（如 4500.00-5500.00 / 4500~5500）。

    返回 (最低价, 最高价) 的两位小数字符串；无法解析时回落到 fallback。
    """
    raw = (text or "").strip().replace("～", "-").replace("~", "-").replace("—", "-").replace("－", "-")
    values = []
    for chunk in re.split(r"\s*-\s*", raw):
        number = _decimal(chunk)
        if number is not None and number >= 0:
            values.append(number)
    if not values:
        return fallback
    low, high = min(values), max(values)
    return f"{low:.2f}", f"{high:.2f}"


def sync_goods_price_summary(goods: Goods) -> None:
    """按规格基础值回写商品价格区间与总库存，保证价格筛选与库存展示一致。"""
    bases = list(GoodsSpecBase.objects.filter(goods_id=goods.id))
    if not bases:
        return
    prices = [p for p in (_decimal(b.price) for b in bases) if p is not None]
    originals = [o for o in (_decimal(b.original_price) for b in bases) if o is not None]
    if prices:
        goods.min_price = min(prices)
        goods.max_price = max(prices)
        if len(bases) > 1:
            # 多规格商品展示区间价（与原系统一致）
            goods.price = f"{min(prices):.2f}-{max(prices):.2f}" if min(prices) != max(prices) \
                else f"{max(prices):.2f}"
    if originals:
        goods.min_original_price = min(originals)
        goods.max_original_price = max(originals)
    goods.inventory = sum(int(b.inventory or 0) for b in bases)
    goods.upd_time = now_ts()
    goods.save(update_fields=[
        "min_price", "max_price", "price", "min_original_price", "max_original_price",
        "inventory", "upd_time",
    ])


@admin_login_required
def goods_form(request, goods_id=None):
    goods = Goods.objects.filter(id=safe_int(goods_id)).first() if goods_id else None
    if goods_id and not goods:
        return render(request, "admin/error.html", {"message": "商品不存在"})

    if request.method == "POST":
        data = request.POST
        title = (data.get("title") or "").strip()
        if not title:
            return render(request, "admin/goods_form.html", _goods_form_context(goods, error="商品标题不能为空"))

        payload = {
            "title": title,
            "brand_id": safe_int(data.get("brand_id")),
            "simple_desc": (data.get("simple_desc") or "").strip(),
            "images": (data.get("images") or "").strip(),
            "price": (data.get("price") or "0").strip(),
            "original_price": (data.get("original_price") or "0").strip(),
            "inventory": safe_int(data.get("inventory")),
            "inventory_unit": (data.get("inventory_unit") or "").strip(),
            "buy_min_number": safe_int(data.get("buy_min_number"), 1),
            "buy_max_number": safe_int(data.get("buy_max_number")),
            "is_shelves": 1 if str(data.get("is_shelves", "")) in ("1", "on") else 0,
            "content_web": data.get("content_web") or "",
            "seo_title": (data.get("seo_title") or "").strip(),
            "seo_keywords": (data.get("seo_keywords") or "").strip(),
            "seo_desc": (data.get("seo_desc") or "").strip(),
            "sort_level": safe_int(data.get("sort_level")),
            "upd_time": now_ts(),
        }
        # 价格允许「4500.00-5500.00」区间写法，Decimal 字段只接受单个数值
        price_min, price_max = parse_price_range(payload["price"])
        original_min, original_max = parse_price_range(payload["original_price"])

        if goods is None:
            goods = Goods.objects.create(**payload, is_exist_many_spec=0, add_time=now_ts(),
                                         min_price=price_min, max_price=price_max,
                                         min_original_price=original_min,
                                         max_original_price=original_max)
            GoodsSpecBase.objects.create(
                goods_id=goods.id,
                price=price_min,
                original_price=original_min,
                inventory=payload["inventory"],
                inventory_unit=payload["inventory_unit"],
                add_time=now_ts(),
            )
        else:
            for key, value in payload.items():
                setattr(goods, key, value)
            goods.min_price = price_min
            goods.max_price = price_max
            goods.min_original_price = original_min
            goods.max_original_price = original_max
            goods.save()
            bases = list(GoodsSpecBase.objects.filter(goods_id=goods.id).order_by("id"))
            if len(bases) <= 1:
                # 单规格：主表单价格/库存即规格值
                if bases:
                    base = bases[0]
                    base.price = price_min
                    base.original_price = original_min
                    base.inventory = payload["inventory"]
                    base.inventory_unit = payload["inventory_unit"]
                    base.save()
                else:
                    GoodsSpecBase.objects.create(
                        goods_id=goods.id, price=price_min,
                        original_price=original_min,
                        inventory=payload["inventory"], add_time=now_ts(),
                    )

        # 分类关联
        category_ids = [int(i) for i in data.getlist("category_ids") if str(i).strip().isdigit()]
        GoodsCategoryJoin.objects.filter(goods_id=goods.id).delete()
        for category_id in category_ids:
            GoodsCategoryJoin.objects.create(goods_id=goods.id, category_id=category_id, add_time=now_ts())

        # 多规格商品的价格/库存维护
        for base in GoodsSpecBase.objects.filter(goods_id=goods.id):
            price = data.get(f"spec_price_{base.id}")
            inventory = data.get(f"spec_inventory_{base.id}")
            if price not in (None, "") or inventory not in (None, ""):
                if price not in (None, ""):
                    base.price = _decimal(price, base.price)
                if inventory not in (None, ""):
                    try:
                        base.inventory = int(inventory)
                    except (TypeError, ValueError):
                        pass
                base.save()

        # 多规格商品：按规格基础值回写价格区间/总库存，避免区间被抹平破坏价格筛选
        sync_goods_price_summary(goods)
        return HttpResponseRedirect("/admin/goods/")

    return render(request, "admin/goods_form.html", _goods_form_context(goods))


def _goods_form_context(goods, error=""):
    categories = goods_service.category_queryset(enabled_only=False).order_by("pid", "sort")
    selected = []
    spec_bases = []
    photos = []
    if goods:
        selected = list(GoodsCategoryJoin.objects.filter(goods_id=goods.id).values_list("category_id", flat=True))
        spec_bases = list(GoodsSpecBase.objects.filter(goods_id=goods.id).order_by("id"))
        photos = list(GoodsPhoto.objects.filter(goods_id=goods.id).order_by("sort", "id"))
    return {
        "goods": goods,
        "categories": categories,
        "selected_categories": selected,
        "brands": goods_service.brands(enabled_only=False),
        "spec_bases": spec_bases,
        "photos": photos,
        "error": error,
    }


@admin_login_required
@require_POST
def goods_delete(request):
    goods = Goods.objects.filter(id=safe_int(request.POST.get("id"))).first()
    if not goods:
        return json_response({"code": -1, "msg": "商品不存在", "data": None})
    goods.is_delete_time = now_ts()
    goods.save(update_fields=["is_delete_time"])
    return json_response(ok(msg="删除成功"))


@admin_login_required
@require_POST
def goods_status(request):
    goods = Goods.objects.filter(id=safe_int(request.POST.get("id"))).first()
    if not goods:
        return json_response({"code": -1, "msg": "商品不存在", "data": None})
    goods.is_shelves = 1 if goods.is_shelves == 0 else 0
    goods.upd_time = now_ts()
    goods.save(update_fields=["is_shelves", "upd_time"])
    return json_response(ok({"is_shelves": goods.is_shelves}, "操作成功"))


# --------------------------------------------------------------------------
# 商品分类
# --------------------------------------------------------------------------
@admin_login_required
def category_list(request):
    from django.db.models import Count

    categories = list(GoodsCategory.objects.order_by("pid", "sort", "id"))
    parent_map = {c.id: c.name for c in categories}
    # 一次性统计各分类的商品数，避免逐行 count 造成 N+1 查询
    counts = dict(
        GoodsCategoryJoin.objects.values_list("category_id")
        .annotate(total=Count("category_id"))
    )
    rows = []
    for c in categories:
        rows.append({
            "category": c,
            "parent_name": parent_map.get(c.pid, "顶级分类"),
            "goods_count": counts.get(c.id, 0),
        })
    return render(request, "admin/category_list.html", {"rows": rows, "categories": categories})


@admin_login_required
def category_form(request, category_id=None):
    category = GoodsCategory.objects.filter(id=safe_int(category_id)).first() if category_id else None
    if request.method == "POST":
        name = (request.POST.get("name") or "").strip()
        if not name:
            return render(request, "admin/category_form.html", {
                "category": category, "error": "分类名称不能为空",
                "categories": GoodsCategory.objects.order_by("sort", "id"),
            })
        payload = {
            "pid": safe_int(request.POST.get("pid")),
            "name": name,
            "vice_name": (request.POST.get("vice_name") or "").strip(),
            "describe": (request.POST.get("describe") or "").strip(),
            "icon": (request.POST.get("icon") or "").strip(),
            "sort": safe_int(request.POST.get("sort")),
            "is_enable": 1 if str(request.POST.get("is_enable", "1")) in ("1", "on") else 0,
            "is_home_recommended": 1 if str(request.POST.get("is_home_recommended", "0")) in ("1", "on") else 0,
            "upd_time": now_ts(),
        }
        if category is None:
            GoodsCategory.objects.create(**payload, add_time=now_ts())
        else:
            for key, value in payload.items():
                setattr(category, key, value)
            category.save()
        return HttpResponseRedirect("/admin/category/")
    return render(request, "admin/category_form.html", {
        "category": category,
        "categories": GoodsCategory.objects.exclude(id=category.id if category else 0).order_by("sort", "id"),
    })


@admin_login_required
@require_POST
def category_delete(request):
    category = GoodsCategory.objects.filter(id=safe_int(request.POST.get("id"))).first()
    if not category:
        return json_response({"code": -1, "msg": "分类不存在", "data": None})
    if GoodsCategory.objects.filter(pid=category.id).exists():
        return json_response({"code": -1, "msg": "请先删除子分类", "data": None})
    GoodsCategoryJoin.objects.filter(category_id=category.id).delete()
    category.delete()
    return json_response(ok(msg="删除成功"))


# --------------------------------------------------------------------------
# 品牌
# --------------------------------------------------------------------------
@admin_login_required
def brand_list(request):
    page_data = paginate(Brand.objects.order_by("sort", "id"), request.GET.get("page", 1), page_size_default())
    return render(request, "admin/brand_list.html", {"page_data": page_data, "brands": page_data["data"]})


@admin_login_required
def brand_form(request, brand_id=None):
    brand = Brand.objects.filter(id=int(brand_id)).first() if brand_id else None
    if request.method == "POST":
        name = (request.POST.get("name") or "").strip()
        if not name:
            return render(request, "admin/brand_form.html", {"brand": brand, "error": "品牌名称不能为空"})
        payload = {
            "name": name,
            "logo": (request.POST.get("logo") or "").strip(),
            "describe": (request.POST.get("describe") or "").strip(),
            "website_url": (request.POST.get("website_url") or "").strip(),
            "sort": safe_int(request.POST.get("sort")),
            "is_enable": 1 if str(request.POST.get("is_enable", "1")) in ("1", "on") else 0,
            "upd_time": now_ts(),
        }
        if brand is None:
            Brand.objects.create(**payload, add_time=now_ts())
        else:
            for key, value in payload.items():
                setattr(brand, key, value)
            brand.save()
        return HttpResponseRedirect("/admin/brand/")
    return render(request, "admin/brand_form.html", {"brand": brand})


@admin_login_required
@require_POST
def brand_delete(request):
    brand = Brand.objects.filter(id=safe_int(request.POST.get("id"))).first()
    if not brand:
        return json_response({"code": -1, "msg": "品牌不存在", "data": None})
    Goods.objects.filter(brand_id=brand.id).update(brand_id=0)
    brand.delete()
    return json_response(ok(msg="删除成功"))


# --------------------------------------------------------------------------
# 养老业务域：服务点 / 预约时段 / 服务人员（care 扩展表后台管理页）
# --------------------------------------------------------------------------

def _booking_counts(field: str) -> dict:
    counts = {}
    for row in Booking.objects.values_list(field).annotate(n=Count("id")):
        counts[row[0]] = row[1]
    return counts


@admin_login_required
def servicepoint_list(request):
    page_data = paginate(ServicePoint.objects.order_by("sort", "id"), request.GET.get("page", 1), page_size_default())
    return render(request, "admin/servicepoint_list.html", {"page_data": page_data, "points": page_data["data"]})


@admin_login_required
def servicepoint_form(request, sp_id=None):
    sp = ServicePoint.objects.filter(id=int(sp_id)).first() if sp_id else None
    if request.method == "POST":
        name = (request.POST.get("name") or "").strip()
        if not name:
            return render(request, "admin/servicepoint_form.html", {"sp": sp, "error": "服务点名称不能为空"})
        lat, lng = _decimal(request.POST.get("latitude")), _decimal(request.POST.get("longitude"))
        if lat is None or lng is None or not (-90 <= lat <= 90 and -180 <= lng <= 180):
            return render(request, "admin/servicepoint_form.html", {"sp": sp, "error": "经纬度须为有效数值"})
        payload = {
            "name": name,
            "address": (request.POST.get("address") or "").strip(),
            "hours": (request.POST.get("hours") or "").strip(),
            "phone": (request.POST.get("phone") or "").strip(),
            "latitude": lat,
            "longitude": lng,
            "tags": (request.POST.get("tags") or "").strip(),
            "is_enable": 1 if str(request.POST.get("is_enable", "1")) in ("1", "on") else 0,
            "sort": safe_int(request.POST.get("sort")),
            "upd_time": now_ts(),
        }
        if sp is None:
            key = (request.POST.get("key") or "").strip() or f"sp{now_ts()}"
            ServicePoint.objects.create(key=key, **payload, add_time=now_ts())
        else:
            for key, value in payload.items():
                setattr(sp, key, value)
            sp.save()
        return HttpResponseRedirect("/admin/service-point/")
    return render(request, "admin/servicepoint_form.html", {"sp": sp})


@admin_login_required
@require_POST
def servicepoint_delete(request):
    sp = ServicePoint.objects.filter(id=safe_int(request.POST.get("id"))).first()
    if not sp:
        return json_response({"code": -1, "msg": "服务点不存在", "data": None})
    sp.delete()
    return json_response(ok(msg="删除成功"))


@admin_login_required
@require_POST
def servicepoint_status(request):
    sp = ServicePoint.objects.filter(id=safe_int(request.POST.get("id"))).first()
    if not sp:
        return json_response({"code": -1, "msg": "服务点不存在", "data": None})
    sp.is_enable = 1 if sp.is_enable == 0 else 0
    sp.upd_time = now_ts()
    sp.save(update_fields=["is_enable", "upd_time"])
    return json_response(ok({"is_enable": sp.is_enable}, "操作成功"))


@admin_login_required
def timeslot_list(request):
    page_data = paginate(TimeSlot.objects.order_by("sort", "id"), request.GET.get("page", 1), page_size_default())
    counts = _booking_counts("time_slot_id")
    return render(request, "admin/timeslot_list.html", {
        "page_data": page_data,
        "slots": [{"slot": s, "booking_count": counts.get(s.id, 0)} for s in page_data["data"]],
    })


@admin_login_required
def timeslot_form(request, ts_id=None):
    ts = TimeSlot.objects.filter(id=int(ts_id)).first() if ts_id else None
    if request.method == "POST":
        label = (request.POST.get("label") or "").strip()
        if not label:
            return render(request, "admin/timeslot_form.html", {"ts": ts, "error": "时段文案不能为空"})
        capacity = safe_int(request.POST.get("capacity"))
        remaining = safe_int(request.POST.get("remaining"))
        if capacity < 0 or remaining < 0:
            return render(request, "admin/timeslot_form.html", {"ts": ts, "error": "名额不能为负数"})
        remaining = min(remaining, capacity)
        payload = {
            "label": label,
            "capacity": capacity,
            "remaining": remaining,
            "is_enable": 1 if str(request.POST.get("is_enable", "1")) in ("1", "on") else 0,
            "sort": safe_int(request.POST.get("sort")),
            "upd_time": now_ts(),
        }
        if ts is None:
            key = (request.POST.get("key") or "").strip() or f"ts{now_ts()}"
            TimeSlot.objects.create(key=key, **payload, add_time=now_ts())
        else:
            for key, value in payload.items():
                setattr(ts, key, value)
            ts.save()
        return HttpResponseRedirect("/admin/time-slot/")
    return render(request, "admin/timeslot_form.html", {"ts": ts})


@admin_login_required
@require_POST
def timeslot_delete(request):
    ts = TimeSlot.objects.filter(id=safe_int(request.POST.get("id"))).first()
    if not ts:
        return json_response({"code": -1, "msg": "时段不存在", "data": None})
    if Booking.objects.filter(time_slot_id=ts.id).exists():
        return json_response({"code": -1, "msg": "该时段已被预约单引用，不能删除", "data": None})
    ts.delete()
    return json_response(ok(msg="删除成功"))


@admin_login_required
@require_POST
def timeslot_status(request):
    ts = TimeSlot.objects.filter(id=safe_int(request.POST.get("id"))).first()
    if not ts:
        return json_response({"code": -1, "msg": "时段不存在", "data": None})
    ts.is_enable = 1 if ts.is_enable == 0 else 0
    ts.upd_time = now_ts()
    ts.save(update_fields=["is_enable", "upd_time"])
    return json_response(ok({"is_enable": ts.is_enable}, "操作成功"))


@admin_login_required
def staff_list(request):
    page_data = paginate(Staff.objects.order_by("sort", "id"), request.GET.get("page", 1), page_size_default())
    counts = _booking_counts("staff_id")
    return render(request, "admin/staff_list.html", {
        "page_data": page_data,
        "staffs": [{"staff": s, "booking_count": counts.get(s.id, 0)} for s in page_data["data"]],
    })


@admin_login_required
def staff_form(request, staff_id=None):
    staff = Staff.objects.filter(id=int(staff_id)).first() if staff_id else None
    if request.method == "POST":
        name = (request.POST.get("name") or "").strip()
        if not name:
            return render(request, "admin/staff_form.html", {"staff": staff, "error": "姓名不能为空"})
        payload = {
            "name": name,
            "phone": (request.POST.get("phone") or "").strip(),
            "description": (request.POST.get("description") or "").strip(),
            "short": (request.POST.get("short") or "").strip() or name[:1],
            "sort": safe_int(request.POST.get("sort")),
            "upd_time": now_ts(),
        }
        if staff is None:
            key = (request.POST.get("key") or "").strip() or f"st{now_ts()}{secrets.token_hex(3)}"
            Staff.objects.create(key=key, token=secrets.token_urlsafe(24), **payload, add_time=now_ts())
        else:
            for key, value in payload.items():
                setattr(staff, key, value)
            staff.save()
        return HttpResponseRedirect("/admin/staff/")
    return render(request, "admin/staff_form.html", {"staff": staff})


@admin_login_required
@require_POST
def staff_delete(request):
    staff = Staff.objects.filter(id=safe_int(request.POST.get("id"))).first()
    if not staff:
        return json_response({"code": -1, "msg": "人员不存在", "data": None})
    if Booking.objects.filter(staff_id=staff.id).exists():
        return json_response({"code": -1, "msg": "该人员已被预约单引用，不能删除", "data": None})
    staff.delete()
    return json_response(ok(msg="删除成功"))


# --------------------------------------------------------------------------
# 预约派单（批次9：履约闭环状态机）
# --------------------------------------------------------------------------
@admin_login_required
def booking_list(request):
    status = request.GET.get("status", "all")
    queryset = Booking.objects.order_by("-id")
    if status != "all":
        queryset = queryset.filter(status=safe_int(status))
    page_data = paginate(queryset, request.GET.get("page", 1), page_size_default())
    bookings = page_data["data"]
    order_ids = [b.order_id for b in bookings]
    order_nos = {o.id: o.order_no for o in Order.objects.filter(id__in=order_ids)}
    addresses = {a.order_id: a for a in OrderAddress.objects.filter(order_id__in=order_ids).order_by("id")}
    staff_names = {s.id: s.name for s in Staff.objects.all()}
    slot_labels = {t.id: t.label for t in TimeSlot.objects.all()}
    recommend = {b.id: booking_service.recommend_staff(b.service_date) for b in bookings if b.status == 0}
    rows = []
    for b in bookings:
        addr = addresses.get(b.order_id)
        rec = recommend.get(b.id)
        rows.append({
            "booking": b,
            "order_no": order_nos.get(b.order_id, ""),
            "slot_label": slot_labels.get(b.time_slot_id, ""),
            "staff_name": staff_names.get(b.staff_id, ""),
            "status_text": booking_service.booking_status_text(b.status),
            "customer": f"{addr.name} {addr.tel}".strip() if addr else "",
            "address": addr.address if addr else "",
            "default_staff_id": rec[0].id if rec else b.staff_id,
        })
    return render(request, "admin/booking_list.html", {
        "page_data": page_data,
        "bookings": rows,
        "staffs": Staff.objects.order_by("sort", "id"),
        "status": status,
        "status_text_map": booking_service.BOOKING_STATUS_TEXT,
    })


@admin_login_required
@require_POST
def booking_assign(request):
    admin = request.admin
    creator_name = admin.username if admin else "管理员"
    return json_response(booking_service.booking_assign(
        safe_int(request.POST.get("id")), safe_int(request.POST.get("staff_id")), creator_name
    ))


@admin_login_required
@require_POST
def staff_token_reset(request):
    staff = Staff.objects.filter(id=safe_int(request.POST.get("id"))).first()
    if not staff:
        return json_response({"code": -1, "msg": "人员不存在", "data": None})
    staff.token = secrets.token_urlsafe(24)
    staff.upd_time = now_ts()
    staff.save(update_fields=["token", "upd_time"])
    return json_response(ok({"id": staff.id, "token": staff.token}, "令牌已重置，请复制保存"))


# --------------------------------------------------------------------------
# 订单
# --------------------------------------------------------------------------
@admin_login_required
def order_list(request):
    status = request.GET.get("status", "all")
    keyword = (request.GET.get("keyword") or "").strip()
    queryset = order_service.order_queryset(None, status=status, keyword=keyword)
    page_data = paginate(queryset, request.GET.get("page", 1), page_size_default())
    return render(request, "admin/order_list.html", {
        "page_data": page_data,
        "orders": [order_service.order_summary(o) for o in page_data["data"]],
        "status": status,
        "keyword": keyword,
        "status_text_map": order_service.STATUS_TEXT,
    })


@admin_login_required
def order_detail(request, order_id):
    order = Order.objects.filter(id=safe_int(order_id)).first()
    if not order:
        return render(request, "admin/error.html", {"message": "订单不存在"})
    data = order_service.order_detail_data(order)
    data["user"] = User.objects.filter(id=order.user_id).first()
    data["expresses"] = Express.objects.filter(is_enable=1).order_by("sort", "id")
    data["under_line_need_pay"] = order_service.under_line_delivery_need_pay()
    data["can_offline_pay"] = bool(order.is_under_line and order.pay_status == 0 and order.status in (1, 2))
    return render(request, "admin/order_detail.html", data)


@admin_login_required
@require_POST
def order_operate(request):
    action = request.POST.get("action", "")
    order_id = request.POST.get("id", 0)
    admin = request.admin
    creator_name = admin.username if admin else "管理员"

    if action == "confirm":
        ret = order_service.order_confirm(order_id, creator_name)
    elif action == "delivery":
        ret = order_service.order_delivery(
            order_id,
            safe_int(request.POST.get("express_id")),
            (request.POST.get("express_number") or "").strip(),
            (request.POST.get("note") or "").strip(),
            creator_name,
        )
    elif action == "close":
        ret = order_service.order_close(order_id, creator_name)
    elif action == "offline_pay":
        ret = order_service.under_line_pay_confirm(order_id, creator_name)
    elif action == "cancel":
        ret = order_service.order_cancel(order_id, None, creator_name)
    else:
        ret = {"code": -1, "msg": "未知操作", "data": None}

    if is_ajax(request):
        return json_response(ret)
    return HttpResponseRedirect(f"/admin/order/{order_id}/")


# --------------------------------------------------------------------------
# 用户
# --------------------------------------------------------------------------
@admin_login_required
def user_list(request):
    keyword = (request.GET.get("keyword") or "").strip()
    queryset = User.objects.filter(is_delete_time=0)
    if keyword:
        queryset = queryset.filter(username__icontains=keyword) | queryset.filter(mobile__icontains=keyword)
    queryset = queryset.order_by("-id")
    page_data = paginate(queryset, request.GET.get("page", 1), page_size_default())

    rows = []
    for user in page_data["data"]:
        rows.append({
            "user": user,
            "order_count": Order.objects.filter(user_id=user.id).count(),
        })
    return render(request, "admin/user_list.html", {"page_data": page_data, "rows": rows, "keyword": keyword})


@admin_login_required
@require_POST
def user_status(request):
    user = User.objects.filter(id=safe_int(request.POST.get("id"))).first()
    if not user:
        return json_response({"code": -1, "msg": "用户不存在", "data": None})
    user.status = 0 if user.status == 1 else 1
    user.upd_time = now_ts()
    user.save(update_fields=["status", "upd_time"])
    return json_response(ok({"status": user.status}, "操作成功"))


# --------------------------------------------------------------------------
# 支付方式 / 文章 / 设置
# --------------------------------------------------------------------------
@admin_login_required
def payment_list(request):
    from services import pay as pay_service
    from services import plugins as plugin_service

    payments = list(Payment.objects.order_by("sort", "id"))
    for payment in payments:
        # 关联到插件市场的配置页（支付方式由支付插件安装后生成）
        item = next((p for p in plugin_service.BUILTIN_PLUGINS if p.get("payment") == payment.payment), None)
        payment.plugins_code = item["plugins"] if item else ""
        # 渠道可用性标记（配置完整 / 调试回退 / 不可用）
        status = pay_service.channel_status(payment.payment)
        if not status["available"]:
            payment.channel_state = "不可用（配置不完整）"
        elif status["configured"]:
            payment.channel_state = "已配置"
        else:
            payment.channel_state = "模拟回退（调试）"
    return render(request, "admin/payment_list.html", {"payments": payments})


@admin_login_required
@require_POST
def payment_status(request):
    payment = Payment.objects.filter(id=safe_int(request.POST.get("id"))).first()
    if not payment:
        return json_response({"code": -1, "msg": "支付方式不存在", "data": None})
    payment.is_enable = 0 if payment.is_enable == 1 else 1
    payment.upd_time = now_ts()
    payment.save(update_fields=["is_enable", "upd_time"])
    return json_response(ok({"is_enable": payment.is_enable}, "操作成功"))


@admin_login_required
def article_list(request):
    page_data = paginate(Article.objects.order_by("-id"), request.GET.get("page", 1), page_size_default())
    return render(request, "admin/article_list.html", {"page_data": page_data, "articles": page_data["data"]})


SETTING_KEYS = [
    ("home_seo_site_title", "站点标题"),
    ("home_seo_site_keywords", "站点关键字"),
    ("home_seo_site_description", "站点描述"),
    ("home_site_name", "站点名称"),
    ("home_site_logo", "站点 LOGO 地址"),
    ("common_shop_notice", "商城公告"),
    ("home_site_web_state", "站点开关（1开启 0关闭）"),
    ("home_site_close_reason", "关闭原因"),
    ("home_footer_info", "底部版权信息"),
    ("common_shop_tel", "客服电话"),
    ("common_default_lang", "默认语言（zh-CN / en-US / zh-TW）"),
    ("common_aftersale_time", "售后申请时限（天）"),
    ("common_order_auto_close_time", "未支付订单自动关闭（分钟，0 不启用）"),
    ("common_under_line_delivery_need_pay", "线下支付订单发货前必须确认收款（1 必须，0 不强制）"),
    ("common_pay_mock_fallback_allow", "允许未配置的真实渠道回退模拟支付（1 允许，仅调试用）"),
    ("common_sms_console_allow", "允许短信调试模式（1 允许，0 禁止，仅开发用）"),
    ("common_email_console_allow", "允许邮件调试模式（1 允许，0 禁止，仅开发用）"),
    ("common_register_need_verify", "注册是否强制验证码（1 是，0 否）"),
]


# --------------------------------------------------------------------------
# 售后 / 退款
# --------------------------------------------------------------------------
@admin_login_required
def aftersale_list(request):
    from services import aftersale as aftersale_service

    status = request.GET.get("status", "all")
    keyword = (request.GET.get("keyword") or "").strip()
    queryset = aftersale_service.admin_queryset(status=status, keyword=keyword)
    page_data = paginate(queryset, request.GET.get("page", 1), page_size_default())
    return render(request, "admin/aftersale_list.html", {
        "page_data": page_data,
        "rows": [aftersale_service.detail_data(row) for row in page_data["data"]],
        "status": status,
        "keyword": keyword,
        "status_text_map": aftersale_service.STATUS_TEXT,
    })


@admin_login_required
def aftersale_detail(request, aftersale_id):
    from services import aftersale as aftersale_service

    row = aftersale_service.OrderAftersale.objects.filter(id=safe_int(aftersale_id)).first()
    if not row:
        return render(request, "admin/error.html", {"message": "售后单不存在"})
    data = aftersale_service.detail_data(row)
    data["refundments"] = aftersale_service.REFUNDMENT_TEXT
    order_row = aftersale_service.Order.objects.filter(id=row.order_id).first()
    _channel, channel_name, real_channel = aftersale_service.refund_channel_state(order_row)
    data["real_channel"] = real_channel
    data["real_channel_name"] = channel_name or _channel
    return render(request, "admin/aftersale_detail.html", data)


@admin_login_required
@require_POST
def aftersale_operate(request):
    from services import aftersale as aftersale_service

    action = request.POST.get("action", "")
    aftersale_id = request.POST.get("id", 0)
    admin = request.admin
    admin_name = admin.username if admin else "管理员"
    refundment = request.POST.get("refundment")
    ret = aftersale_service.admin_operate(
        aftersale_id, action, admin_name,
        (request.POST.get("refuse_reason") or "").strip(),
        int(refundment) if str(refundment or "").isdigit() else None,
    )
    if is_ajax(request):
        return json_response(ret)
    return HttpResponseRedirect(f"/admin/aftersale/{aftersale_id}/")


@admin_login_required
def setting(request):
    message = ""
    success = False
    if request.method == "POST":
        for key, _label in SETTING_KEYS:
            if key in request.POST:
                config_service.set_value(key, request.POST.get(key, ""))
        message = "保存成功"
        success = True
    rows = []
    for key, label in SETTING_KEYS:
        rows.append({
            "key": key,
            "label": label,
            "value": config_service.get(key, ""),
        })
    return render(request, "admin/setting.html", {"rows": rows, "message": message, "success": success})


# --------------------------------------------------------------------------
# 短信 / 邮件日志
# --------------------------------------------------------------------------
@admin_login_required
def notify_logs(request):
    from services import notify as notify_service

    tab = request.GET.get("tab", "sms")
    status = request.GET.get("status", "")
    keyword = (request.GET.get("keyword") or "").strip()
    if tab == "email":
        queryset = notify_service.email_logs(status, keyword)
    else:
        tab = "sms"
        queryset = notify_service.sms_logs(status, keyword)
    page_data = paginate(queryset, request.GET.get("page", 1), page_size_default())
    return render(request, "admin/notify_logs.html", {
        "tab": tab,
        "rows": page_data["data"],
        "page_data": page_data,
        "status": status,
        "keyword": keyword,
        "status_text": notify_service.STATUS_TEXT,
    })


# --------------------------------------------------------------------------
# 多语言维护（sxo_i18n_value）
# --------------------------------------------------------------------------
@admin_login_required
def i18n_list(request):
    from services import i18n as i18n_service

    lang = request.GET.get("lang", "")
    table_name = request.GET.get("table_name", "")
    keyword = (request.GET.get("keyword") or "").strip()
    queryset = i18n_service.rows(lang, table_name, keyword)
    page_data = paginate(queryset, request.GET.get("page", 1), 50)
    default_lang = config_service.get("common_default_lang", i18n_service.DEFAULT_LANG)
    return render(request, "admin/i18n_list.html", {
        "page_data": page_data,
        "rows": page_data["data"],
        "langs": i18n_service.languages(),
        "tables": i18n_service.table_options(),
        "lang": lang,
        "table_name": table_name,
        "keyword": keyword,
        "default_lang": default_lang,
        "lang_pack": i18n_service.LANG_PACK,
        "query": request.GET.urlencode(),
    })


@admin_login_required
@require_POST
def i18n_save(request):
    from services import i18n as i18n_service

    lang = (request.POST.get("lang") or "").strip()
    table_name = (request.POST.get("table_name") or "").strip()
    field = (request.POST.get("field") or "").strip()
    value = request.POST.get("value", "")
    business_id = request.POST.get("business_id") or 0
    if not i18n_service.is_valid(lang):
        return json_response({"code": -1, "msg": "语言标识不合法", "data": None})
    if not table_name or not field:
        return json_response({"code": -1, "msg": "数据表与字段名不能为空", "data": None})
    try:
        business_id = int(business_id)
    except (TypeError, ValueError):
        business_id = 0
    i18n_service.save_value(lang, table_name, business_id, field, value)
    return json_response(ok({"lang": lang, "table_name": table_name, "field": field}, "保存成功"))


@admin_login_required
@require_POST
def i18n_delete(request):
    from services import i18n as i18n_service

    if not i18n_service.delete_value(request.POST.get("id", 0)):
        return json_response({"code": -1, "msg": "翻译记录不存在", "data": None})
    return json_response(ok(msg="删除成功"))


@admin_login_required
@require_POST
def i18n_default(request):
    from services import i18n as i18n_service

    lang = (request.POST.get("lang") or "").strip()
    if not i18n_service.is_valid(lang):
        return json_response({"code": -1, "msg": "语言标识不合法", "data": None})
    i18n_service.set_default_lang(lang)
    return json_response(ok({"lang": lang}, "默认语言已更新"))


@admin_login_required
@require_POST
def i18n_seed(request):
    """补齐内置语言包（已存在的记录不覆盖）。"""
    from services import i18n as i18n_service

    count = i18n_service.seed_all()
    return json_response(ok({"count": count}, f"已补齐 {count} 条内置翻译"))
